"""Regression fixtures modeled on observed public list/detail markup; body text is synthetic."""
import json
from pathlib import Path
import pytest
from bs4 import BeautifulSoup
from meditip.collect.strategies.article_list import parse_public_list
from meditip.collect.adapters.medicaltimes import parse_medicaltimes_detail, medicaltimes_next_url
from meditip.collect.strategies.date_parsing import norm_date
from meditip.core.metadata_quality import title_needs_review
from meditip.core.db import connect,setup,ensure_edition,save_item,edition_rows
from meditip.review.editorial_review import prepare, repair_medicaltimes_metadata, group_proposal
from meditip.edit.decisions import update_decision, set_top_order
from meditip.edit.edition_confirmation import confirm,confirmed_html
from meditip.preview.rendering import render

ROOT=Path(__file__).resolve().parents[1]
TEMPLATE=ROOT/'meditip/preview/templates/892_slots_original.html'
BASE='https://www.medicaltimes.com/Main/News/List.html'
URL='https://www.medicaltimes.com/Main/News/NewsView.html?ID=1172075'
TITLE='노을 메디카서 해외 공급 논의…유통망 확대 추진'
DETAIL=f'<div class="viewTitle_wrap"><h3 id="NewsTitle">{TITLE}</h3><div class="date_info"><span>발행날짜: 2026-11-23 13:32:43</span><span>수정날짜: 2026-11-24</span></div></div>'

def test_dedicated_medicaltimes_list_and_duplicate_sidebar():
    html=f'''<article class="newsList_cont clearfix"><a href="{URL}">
    <div class="newsList_cont_txt"><h4 class="headLine">{TITLE}</h4><div class="list_txt">[메디칼타임즈=기자] 합성 본문 2020-01-01</div></div>
    <span class="newsList_cont_date">2026-11-23 13:32:43<span>진단</span></span></a></article>
    <aside><a href="{URL}">다른 제목</a></aside>'''
    rows=parse_public_list(html,BASE,'medicaltimes','industry','industry.unclassified')
    assert len(rows)==1
    assert rows[0]['title']==TITLE and rows[0]['published_at']=='2026-11-23'
    assert rows[0]['verification']=='metadata_only'
    assert '합성 본문' not in json.dumps(rows[0],ensure_ascii=False)

def test_missing_dedicated_fields_do_not_use_body_or_sidebar():
    html=f'''<article class="newsList_cont clearfix"><a href="{URL}">
    <div class="list_txt">[메디칼타임즈=기자] 합성 본문 2026-11-23 13:32:43</div></a></article>
    <aside><a href="{URL}"><h4>관련 기사 제목</h4></a></aside>'''
    row=parse_public_list(html,BASE,'medicaltimes','industry','industry.unclassified')[0]
    assert row['verification']=='needs_title_review' and row['published_at'] is None
    assert group_proposal(row)[:3]==('industry.unclassified','review_needed',False)
    assert title_needs_review({'source_key':'medicaltimes','title':'정상처럼 보이는 제목 [메디칼타임즈=기자] 본문'})
    assert title_needs_review({'source_key':'medicaltimes','title':'정상처럼 보이는 제목 2026-11-23 13:32:43 진단'})

def test_detail_requires_explicit_publication_label():
    assert parse_medicaltimes_detail(DETAIL,URL)==dict(title=TITLE,published_at='2026-11-23')
    with pytest.raises(ValueError):parse_medicaltimes_detail(DETAIL.replace('발행날짜:','수정날짜:'),URL)
    with pytest.raises(ValueError):parse_medicaltimes_detail('<h3>다른 제목</h3>',URL)
    with pytest.raises(ValueError):parse_medicaltimes_detail(DETAIL,'https://example.org/')

def test_repair_preserves_human_decisions_and_frozen_issue(tmp_path):
    with connect(tmp_path/'repair.db') as con:
        setup(con)
        for eid in ('draft','archive'):ensure_edition(con,eid,'2026-11-16','2026-11-22')
        old=TITLE+' [메디칼타임즈=기자] 합성 본문'
        iid=save_item(con,dict(source_key='medicaltimes',source_group='industry',section='industry.unclassified',
             url=URL,title=old,source_id='1172075',published_at=None,verification='needs_title_review'))
        con.commit()
        for eid in ('draft','archive'):
            prepare(con,eid,extra_ids=[iid])
            update_decision(con,eid,iid,{'include_detail':True,'title_override':'담당자 편집 제목','summary_override':'담당자 요약',
                                      'section_override':'industry.market','company_selected':True})
            set_top_order(con,eid,[iid])
        con.execute("UPDATE decisions SET ai_score=77,ai_reason='이전 분석',ai_recommended=1 WHERE edition_id='draft'")
        con.commit()
        confirm(con,'archive',TEMPLATE,'편집자','893')
        frozen=confirmed_html(con,'archive')
        old_sha=edition_rows(con,'draft')[0]['content_sha']
        result=repair_medicaltimes_metadata(con,'draft',iid,old_sha,parse_medicaltimes_detail(DETAIL,URL))
        assert result['changed'] and result['out_of_period']
        row=edition_rows(con,'draft')[0]
        assert row['title']==TITLE and row['published_at']=='2026-11-23'
        assert row['title_override']=='담당자 편집 제목' and row['summary_override']=='담당자 요약'
        assert row['section_override']=='industry.market' and row['include_detail'] and row['company_selected'] and row['top_selected']
        assert row['rule_section']!='industry.unclassified' and row['ai_score'] is None and not row['ai_recommended']
        assert con.execute("SELECT COUNT(*) FROM item_versions WHERE item_id=?",(iid,)).fetchone()[0]==2
        assert confirmed_html(con,'archive')==frozen
        snapshot=json.loads(con.execute("SELECT raw_json FROM edition_confirmations WHERE edition_id='archive'").fetchone()[0])
        assert snapshot['items'][0]['title']==old
        with pytest.raises(ValueError):repair_medicaltimes_metadata(con,'draft',iid,old_sha,parse_medicaltimes_detail(DETAIL,URL))
        with pytest.raises(ValueError):repair_medicaltimes_metadata(con,'archive',iid,row['content_sha'],parse_medicaltimes_detail(DETAIL,URL))
        soup=BeautifulSoup(render(con,'draft',TEMPLATE,preview=True),'html.parser')
        contact=soup.select_one('[data-contact-slot]')
        footer=soup.select_one('[data-image-slot="footer"]')
        assert contact.parent.parent==footer.parent.parent and contact.parent!=footer.parent


def _pagination(labels,href):
    return ''.join(f'<a href="{href.format(n=n)}">{n}</a>' for n in labels)

def test_next_url_uses_numeric_label_not_href_order():
    # Unrecognised parameter name: href sorting would visit 1, then 10, then 2.
    html=_pagination(range(1,11),'https://www.medicaltimes.com/Main/News/List.html?PageNum={n}')
    assert medicaltimes_next_url(html,BASE,{BASE}).endswith('PageNum=2')

def test_next_url_does_not_go_back_to_first_page():
    html=_pagination(range(1,11),'https://www.medicaltimes.com/Main/News/List.html?PageNum={n}')
    html+='<a href="https://www.medicaltimes.com/Main/News/List.html?PageNum=11">&gt;</a>'
    current=BASE+'?PageNum=10'
    assert medicaltimes_next_url(html,current,{BASE,current}).endswith('PageNum=11')

def test_next_url_rebuilds_javascript_pagination_from_form():
    html='<form><input type="hidden" name="MainCate" value="">'
    html+='<input type="hidden" name="PageNum" value="1"></form>'
    html+=''.join(f'<a href="javascript:void(0)" onclick="goPage({n})">{n}</a>' for n in range(1,11))
    assert medicaltimes_next_url(html,BASE,{BASE}).endswith('PageNum=2')


FULL='https://www.medicaltimes.com/Main/News/List.html?page={n}&MainCate=&SubCate=&News_Level=&SectionTop=&ReporterID=&TargetDate=&keyword='

def test_next_url_preserves_list_parameters():
    # href carries only page=N; the current URL's other parameters stay.
    html=_pagination(range(1,11),'https://www.medicaltimes.com/Main/News/List.html?page={n}')
    current=FULL.format(n=3)
    assert medicaltimes_next_url(html,current,{current})==FULL.format(n=4)

def test_next_url_js_pagination_without_form_page_field():
    # JS pagination with no page field in any form: page rises on the
    # current URL, keeping MainCate/.../keyword parameters.
    html='<form><input type="text" name="keyword" value=""></form>'
    html+=''.join(f'<a href="javascript:void(0)" onclick="goPage({n})">{n}</a>' for n in range(1,11))
    current=FULL.format(n=3)
    assert medicaltimes_next_url(html,current,{current})==FULL.format(n=4)

def test_list_date_formats():
    assert norm_date('2026-12-20 13:32:43 진단')=='2026-12-20'
    assert norm_date('2026.12.20')=='2026-12-20'
    assert norm_date('2026년 12월 20일')=='2026-12-20'

def test_start_url_medicaltimes_starts_at_page_zero():
    # 메디칼타임즈는 page=0이 1페이지, page=1이 2페이지다.
    from meditip.collect.strategies.pagination import normalize_start_url
    url='https://www.medicaltimes.com/Main/News/List.html?page=1&MainCate=&keyword='
    assert normalize_start_url(url,'medicaltimes')==url.replace('page=1','page=0')
    assert normalize_start_url(url.replace('page=1','page=0'),'medicaltimes')==url.replace('page=1','page=0')
    assert normalize_start_url(url)==url  # 다른 수집원은 그대로

def test_next_url_zero_based_pagination():
    # 표시 라벨 1..10이 page=0..9에 대응한다. 현재 page=0 다음은 page=1.
    html=''.join(
        f'<a href="https://www.medicaltimes.com/Main/News/List.html?page={n-1}">{n}</a>'
        for n in range(1,11))
    current=FULL.format(n=0)
    assert medicaltimes_next_url(html,current,{current})==FULL.format(n=1)
    current=FULL.format(n=1)
    assert medicaltimes_next_url(html,current,{current})==FULL.format(n=2)

def test_first_page_read_timeout_is_longer():
    # 오랜만에 접속하면 첫 응답이 느려 첫 페이지만 40초, 이후와
    # 다른 수집원은 15초를 유지한다.
    from meditip.collect.http_client import read_timeout_for
    assert read_timeout_for('medicaltimes',1)==40
    assert read_timeout_for('medicaltimes',2)==15
    assert read_timeout_for('dailypharm',1)==15
