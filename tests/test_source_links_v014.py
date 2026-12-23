import json
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from bs4 import BeautifulSoup
import pytest
from meditip.collect.source_links import resolve_source_link,approval_search_url
from meditip.collect.adapters.approval_records import parse_approval_page
from meditip.core.db import connect,setup,ensure_edition,edition_rows
from meditip.collect.adapters.approval_records import import_approval_bytes
from meditip.review.editorial_review import prepare
from meditip.preview.rendering import render
from meditip.edit.edition_confirmation import confirm,confirmed_html

ROOT=Path(__file__).resolve().parents[1]
TEMPLATE=ROOT/'meditip/preview/templates/892_slots_original.html'
START,END='2026-11-16','2026-11-22'

def query(url):return parse_qs(urlsplit(url).query)

@pytest.mark.parametrize('kind',['clinical','treatment','drug'])
def test_actual_public_fixture_links(kind):
    html=(ROOT/'fixtures'/f'approval_{kind}_20261116_page1.html').read_text(encoding='utf8')
    _,rows,_skipped=parse_approval_page(html,kind,START,END)
    first=rows[0]
    row=dict(source_key='official_live_'+kind,source_group=kind,title=first['title'],
             published_at=first['approved'],url=approval_search_url(kind,START,END),
             original_metadata=json.dumps({'approval_row':first['raw'],'source_url':first['href']}))
    url,mode=resolve_source_link(row)
    if kind=='drug':
        assert mode=='detail' and url==first['href']
    elif kind=='clinical':
        # 상세 페이지는 점검 알림으로 막혀 있어 기간·제품 조건 검색 목록으로 연결한다.
        assert mode=='search' and 'nexacroPageOpen' not in url
    else:
        assert mode=='search'
        assert query(url)['prductName']==[first['raw']['제품명']]
        assert query(url)['applyEntpName']==[first['raw']['신청인']]
        assert query(url)['approvalDtStart']==query(url)['approvalDtEnd']==[first['approved']]
    # Reject unrelated metadata URLs, fall back to official search.
    row['original_metadata']=json.dumps({'approval_row':first['raw'],'source_url':'https://evil.example/anything'})
    url,mode=resolve_source_link(row)
    assert mode=='search' and urlsplit(url).hostname=='nedrug.mfds.go.kr'

def test_original_url_and_csv_search_encoding():
    row=dict(source_key='medicaltimes',source_group='industry',url='https://www.medicaltimes.com/Main/News/NewsView.html?ID=1172075')
    assert resolve_source_link(row)==(row['url'],'detail')
    assert not resolve_source_link({**row,'url':'javascript:alert(1)'})[0]
    row=dict(source_key='official_csv_clinical',source_group='clinical',title='원본 제목 & A+B',
             title_override='편집된 제목',published_at='2026-11-20',
             url='https://nedrug.mfds.go.kr/searchClinic',original_metadata='{}')
    url,mode=resolve_source_link(row)
    assert mode=='search' and query(url)['searchKeyword']==['원본 제목 & A+B']
    assert query(url)['searchType']==['ST3']
    assert resolve_source_link({**row,'published_at':None})==('https://nedrug.mfds.go.kr/searchClinic','source')

def test_both_templates_and_snapshot(tmp_path):
    with connect(tmp_path/'links.db') as con:
        setup(con);ensure_edition(con,'week',START,END)
        from meditip.core.db import get_edition
        ed=get_edition(con,'week')
        for kind,data in [('clinical','임상시험제목,제품명,승인일\nTrial-A,SRP-9001,2026-11-20\n'),
                          ('treatment','제품명,신청인,승인일\nDrug & A,Hospital+B,2026-11-20\n'),
                          ('drug','품목명,업체명,허가일자\nDrug-B,Maker & Co,2026-11-20\n')]:
            assert import_approval_bytes(con,data.encode(),kind,ed)['imported']==1
        prepare(con,'week')
        rows=edition_rows(con,'week')
        original={r['id']:r['url'] for r in rows}
        links={resolve_source_link(r)[0] for r in rows}
        weekly={approval_search_url(k,START,END) for k in ('clinical','treatment','drug')}
        for mode in ('classic','outlook_cards'):
            soup=BeautifulSoup(render(con,'week',TEMPLATE,preview=True,template_id=mode),'html.parser')
            urls={a['href'] for a in soup.select('a[href]')}
            assert links<=urls and weekly<=urls
        confirm(con,'week',TEMPLATE,'tester','998')
        frozen=confirmed_html(con,'week')
        assert all(original[r['id']]==r['url'] for r in edition_rows(con,'week'))
        assert links<={a['href'] for a in BeautifulSoup(frozen,'html.parser').select('a[href]')}


def test_public_screen_query_defaults_preserve_dynamic_dates_and_page():
    start,end='2026-12-14','2026-12-20'
    clinical=parse_qs(urlsplit(approval_search_url('clinical',start,end,page=3)).query,keep_blank_values=True)
    assert clinical['page']==['3'] and clinical['localList']==['000']
    assert clinical['approvalDtStart']==[start] and clinical['approvalDtEnd']==[end]
    assert clinical['searchYn']==['true'] and clinical['searchType']==['ST3']
    assert all(clinical[key]==[''] for key in ('approvalStart','approvalEnd','searchKeyword','clinicStepCode','examFinish','domestic','gender','age','localList2'))
    treatment=parse_qs(urlsplit(approval_search_url('treatment',start,end,page=3)).query,keep_blank_values=True)
    assert treatment['page']==['3'] and treatment['limit']==['10'] and treatment['searchYn']==['true']
    assert treatment['approvalDtStart']==[start] and treatment['approvalDtEnd']==[end]
    assert all(treatment[key]==[''] for key in ('sort','sortOrder','clinicFlagName','applyEntpName','targetDisease','prductName','genName','btnSearch'))
    assert 'totalPages' not in treatment
    drug=parse_qs(urlsplit(approval_search_url('drug',start,end,page=3)).query,keep_blank_values=True)
    assert drug['page']==['3'] and drug['searchYn']==['true'] and drug['sortOrder']==['true']
    assert drug['sDateGb']==['date'] and drug['sPermitDateStart']==[start] and drug['sPermitDateEnd']==[end]
    assert all(drug[key]==[''] for key in ('limit','sort','garaInputBox','sItemName','sEntpName','btnSearch'))
    assert not ({'sYear','sMonth','sWeek'} & drug.keys())


def test_editor_fallback_approval_links_share_official_query_contract():
    from meditip.core.ui_assets import read_editor
    path=ROOT/'meditip/ui/editor.html'
    assert 'https://nedrug.mfds.go.kr/' not in path.read_text(encoding='utf8')
    soup=BeautifulSoup(read_editor(path),'html.parser')
    for kind,element in [('clinical','approvalClinicalLink'),('treatment','approvalTreatmentLink'),('drug','approvalDrugLink')]:
        assert soup.select_one('#'+element)['href']==approval_search_url(kind,None,None)
