"""섹션 간 중복 제거와 날짜+제목 들여쓰기 회귀."""
from pathlib import Path
from meditip.core.db import connect, setup, ensure_edition, save_item, edition_rows
from meditip.review.editorial_review import prepare
from meditip.edit.decisions import set_top_order, update_decision
from meditip.preview.rendering import render
from meditip.preview.content_blocks import approval_table, dedupe_sections

ROOT=Path(__file__).resolve().parents[1]
TEMPLATE=ROOT/'meditip'/'preview'/'templates'/'892_slots_original.html'

def _row(id_,title,url,date='2026-11-18',group='industry',key='dailypharm'):
    return {'id':id_,'title':title,'url':url,'published_at':date,
            'source_group':group,'source_key':key,'original_metadata':'{}',
            'title_override':None,'summary_override':None,'summary_source':''}

def test_dedupe_sections_by_url_and_title():
    a=_row('1','같은 기사','https://example.org/news/1?utm_source=x')
    b=_row('2','같은 기사','https://example.org/news/1',key='yakup')
    c=_row('3','10 같은 기사','https://example.org/other',key='yakup')
    tops,company,detail=dedupe_sections([a],[b],[c])
    assert [x['id'] for x in tops]==['1']
    assert company==[] and detail==[]

def test_approval_table_dedupes_and_hanging_indent():
    rows=[_row('1','긴 임상시험 제목 '*10,'https://example.org/c/1',group='clinical',key='clinical'),
          _row('2','긴 임상시험 제목 '*10,'https://example.org/c/1',group='treatment',key='treatment')]
    html=approval_table(rows,'clinical')
    assert html.count('긴 임상시험 제목')==10
    assert 'white-space:nowrap' in html and '2026-11-18' in html

def test_same_article_once_across_sections(tmp_path):
    db=tmp_path/'newsletter.db'
    with connect(db) as con:
        setup(con);ensure_edition(con,'w','2026-11-16','2026-11-22')
        save_item(con,{'source_key':'dailypharm','source_group':'industry',
            'section':'industry.market','url':'https://www.dailypharm.com/user/news/777',
            'title':'중복 기사 제목','published_at':'2026-11-18'})
        con.commit();prepare(con,'w')
        item=next(x for x in edition_rows(con,'w') if x['source_group']=='industry')
        update_decision(con,'w',item['id'],{'include_detail':True,'company_selected':True})
        set_top_order(con,'w',[item['id']])
        for template_id in ('classic','outlook_cards'):
            con.execute("UPDATE editions SET template_id=? WHERE id='w'",(template_id,));con.commit()
            html=render(con,'w',TEMPLATE,preview=True)
            assert html.count('중복 기사 제목')==1,template_id
            assert 'target="_blank"' in html and 'rel="noopener"' in html,template_id


def test_approval_table_collapses_identical_display_lines():
    # 접수번호(source_id)가 달라도 날짜+제목이 같으면 한 줄만 나온다.
    rows=[dict(_row('1','같은 임상시험 제목','https://nedrug.mfds.go.kr/searchClinic',group='clinical',key='official_live_clinical'),source_id='1:2:3:2026-11-18'),
          dict(_row('2','같은 임상시험 제목','https://nedrug.mfds.go.kr/searchClinic',group='clinical',key='official_live_clinical'),source_id='1:2:4:2026-11-18'),
          dict(_row('3','같은 임상시험 제목','https://nedrug.mfds.go.kr/searchClinic',date='2026-11-19',group='clinical',key='official_live_clinical'),source_id='1:2:5:2026-11-19')]
    html=approval_table(rows,'clinical')
    assert html.count('같은 임상시험 제목')==2

def test_approval_table_collapses_spacing_variants():
    rows=[dict(_row('1','ATB200 and AT2221','https://nedrug.mfds.go.kr/pbp/CCBBQ01/getList',group='treatment',key='official_live_treatment'),source_id='1'),
          dict(_row('2','ATB200  and AT2221 ','https://nedrug.mfds.go.kr/pbp/CCBBQ01/getList',group='treatment',key='official_live_treatment'),source_id='2')]
    html=approval_table(rows,'treatment')
    # 제목 링크 텍스트만 센다(URL 파라미터 prductName의 ATB200은 제외).
    assert html.count('>ATB200 and AT2221</a>')==1
    assert html.count('<tr')==1

def test_empty_sections_leave_no_box_or_heading(tmp_path):
    db=tmp_path/'newsletter.db'
    with connect(db) as con:
        setup(con);ensure_edition(con,'w','2026-11-16','2026-11-22');con.commit();prepare(con,'w')
        html=render(con,'w',TEMPLATE,preview=True)
        assert 'data-slot="mfds_all"' not in html
        assert 'data-slot="industry_all"' not in html
        assert 'data-approval-slot' not in html
        assert '임상시험승인현황' not in html
        assert '주간 허가현황' not in html and '주간허가현황' not in html
