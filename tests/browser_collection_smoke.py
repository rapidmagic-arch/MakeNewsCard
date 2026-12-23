"""Offline Chromium visual smoke test.  Fake fetch only for front-end wiring;
backend collection API is checked separately in test_collection_ui.py.
"""
import json
import tempfile
from pathlib import Path
from meditip.core.ui_assets import read_editor
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import yaml
from playwright.sync_api import sync_playwright

from meditip.collect.collection_service import import_snapshot
from meditip.collect.source_profiles import source_specs
from meditip.core.db import connect, edition_rows, ensure_edition, get_edition, setup
from meditip.review.editorial_review import prepare

ROOT = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    with connect(Path(tmp)/'smoke.db') as con:
        setup(con)
        fixture = json.loads((ROOT/'fixtures'/'mfds_2026-11-16_22_partial.json').read_text())
        import_snapshot(con, fixture, 'browser_offline_fixture')
        ensure_edition(con, 'smoke', '2026-11-16', '2026-11-22')
        prepare(con, 'smoke')
        data = {'edition': get_edition(con, 'smoke'), 'items': edition_rows(con, 'smoke'), 'runs': []}

specs = list(source_specs(yaml.safe_load((ROOT/'config'/'sources.yaml').read_text())))
sources = [{'key': s['key'], 'group': s['group'], 'rss_available': bool(s.get('rss_id'))} for s in specs]
html = read_editor(ROOT/'meditip'/'ui'/'editor.html',inline_script=True)
html = html.replace('<link rel="stylesheet" href="/assets/editor.css">','<style>'+(ROOT/'meditip/ui/assets/editor.css').read_text()+'</style>')
mock = '''<script>
window.__seed = SEED;
window.__sources = SOURCES;
window.__job = {state:'idle',results:[],processed:0,total:0};
window.__collectCalls=0;
window.fetch = async function(path, opts){
 let data={};
 if (!opts) {
   if (path==='/api/edition') data=window.__seed;
   else if(path==='/api/sources') data={sources:window.__sources};
   else if(path==='/api/collection') {
     // 실제 서버처럼 실행 중 → 완료를 거쳐야 완료 시점의 최종 결과 갱신이 일어난다.
     if(window.__pendingFinished){window.__job=window.__pendingFinished;window.__pendingFinished=null;}
     data=window.__job;
   }
   else if(path==='/api/editions') data={active:'smoke',editions:[window.__seed.edition]};
   else if(path==='/api/ai/job') data={state:'idle'};
   else if(path==='/api/settings') data={sources:[],industry_section_keywords:{},ai_api_available:false};
 } else {
   const body=JSON.parse(opts.body);
   if(path==='/api/top-order'){
     window.__seed.items.forEach(x=>{let i=body.ids.indexOf(x.id);x.top_selected=i>=0?1:0;x.top_rank=i>=0?i+1:null});
   } else if(path==='/api/decision') {
     Object.assign(window.__seed.items.find(x=>x.id===body.item_id),body.changes);
   } else if(path==='/api/target')window.__seed.edition.top_target=body.count;
   else if(path==='/api/collect') {
     window.__collectCalls++;
     window.__pendingFinished={state:'finished',processed:body.sources.length,total:body.sources.length,
       results:body.sources.map(k=>({source:k,status:'partial',records:2,pages:1,issues:['offline mock']}))};
     window.__job={state:'running',processed:0,total:body.sources.length,results:[]};
     window.__seed.runs=body.sources.map(k=>({source_key:k,status:'partial',records_seen:2,
       finished_at:'2026-11-22T00:00:00+00:00',
       detail:JSON.stringify({save_counts:{new:2,unchanged:0,changed:0},issues:[]})}));
     data=window.__job;
   } else if(path==='/api/edition/new') {
     window.__seed.edition={...window.__seed.edition,id:'mock-new',period_start:body.start,period_end:body.end};
     data={ok:true,edition_id:'mock-new'};
   }
 }
 return {ok:true,json:async()=>JSON.parse(JSON.stringify(data))};
};
</script>'''
mock=mock.replace('SEED',json.dumps(data,ensure_ascii=False).replace('<','\\u003c')).replace('SOURCES',json.dumps(sources,ensure_ascii=False))
html=html.replace("<script>\n'use strict';",mock+"<script>\n'use strict';")
with sync_playwright() as pl:
    b=pl.chromium.launch(headless=True,args=['--no-sandbox'])
    page=b.new_page(viewport={'width':1250,'height':870})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_content(html,wait_until='load')
    page.locator('[data-view=edit]').click()
    page.locator('[data-queue=institutional]').click()
    page.wait_for_selector('.queue-row',timeout=6000)
    page.locator('[data-view=collect]').click()
    page.wait_for_selector('#sourceList input',timeout=6000)
    assert page.locator('.queue-row').count()==7
    assert page.locator('#sourceList input').count()>=8
    assert page.locator('#openEditionDialog').is_hidden()
    assert page.locator('.issue-setup #colStart').count()==1
    assert page.locator('.issue-setup #colEnd').count()==1
    assert page.locator('.issue-setup #newEditionId').count()==1
    assert page.locator('.issue-setup #newEditionTitle').count()==1
    assert page.locator('.issue-setup #newEdition').count()==1
    page.locator('#toggleMFDS').click()
    assert page.locator('#sourceList [data-source]:checked').count()==8
    assert page.locator('#toggleMFDS').get_attribute('aria-pressed')=='true'
    page.locator('#toggleMFDS').click()
    assert page.locator('#sourceList [data-source]:checked').count()==0
    page.locator('#toggleMedia').click()
    assert page.locator('#sourceList [data-source]:checked').count()==5
    page.locator('#toggleMedia').click()
    assert page.locator('#sourceList [data-source]:checked').count()==0
    page.locator('#toggleMFDS').click()
    assert page.locator('#sourceList [data-source]:checked').count()==8
    # ui-friendly-flow: 승인·허가 3종도 수집 사이트 체크 항목이며 기본 선택 상태다.
    assert page.locator('#sourceList [data-approval]:checked').count()==3
    page.locator('#toggleApproval').click()
    assert page.locator('#sourceList [data-approval]:checked').count()==0
    # Prevent confusing HTTP 400 when the date picker does not match the active edition.
    page.locator('#colStart').fill('2026-11-23')
    page.locator('#colEnd').fill('2026-11-29')
    page.locator('#startCollection').click()
    assert '회차 기간' in page.locator('#collectionResults').inner_text()
    assert page.evaluate('window.__collectCalls')==0
    page.wait_for_timeout(2000)  # collection-status polling must not erase a validation error
    assert '회차 기간' in page.locator('#collectionResults').inner_text()
    page.locator('#colStart').fill('2026-11-16')
    page.locator('#colEnd').fill('2026-11-22')
    assert page.locator('.collect-advanced').evaluate('el=>el.open')  # 수집 방식 옵션은 펼쳐져 있다
    assert page.locator('#colMethod option[value="rss"]').is_disabled()
    assert page.evaluate('window.__collectCalls')==0
    page.locator('#colMethod').select_option('board')
    page.locator('#startCollection').click()
    page.wait_for_timeout(150)
    assert '수집 작업 종료' in page.locator('#collectionState').inner_text()
    assert page.locator('#collectionResults').is_hidden()  # 2 records/source, partial is not an error log
    assert '발견 16건' in page.locator('#collectionState').inner_text()
    # 최종 수집 결과: 실행한 모든 수집원의 건수가 남는다.
    page.wait_for_function("document.querySelectorAll('#finalCollectionResults .collection-result-row').length===8")
    final=page.locator('#finalCollectionResults')
    assert '최종 수집 결과' in page.locator('.final-collection').inner_text()
    assert '공무원지침서' in final.inner_text() and '공고' in final.inner_text()
    assert '발견 2건' in final.inner_text() and '신규 2건' in final.inner_text()
    assert '기존 동일 0건' in final.inner_text() and '변경 0건' in final.inner_text()
    assert '실패 0건' in final.inner_text()
    assert '귀속' not in page.locator('.final-collection').inner_text()
    page.evaluate("""() => showCollection({state:'finished',processed:3,total:3,results:[
      {source:'press',status:'partial',records:6,pages:2,issues:['Page coverage unverified']},
      {source:'guides_staff',status:'partial',records:0,pages:1,issues:['No article links parsed']},
      {source:'dailypharm',status:'failed',records:0,pages:0,issues:['HTTPError: 500']}
    ]})""")
    problem=page.locator('#collectionResults')
    assert problem.is_visible()
    assert '기사 목록을 읽지 못했습니다' in problem.inner_text()
    assert 'No article links parsed' not in problem.inner_text()
    assert '자료 수집에 실패했습니다' in problem.inner_text()
    assert 'HTTPError: 500' not in problem.inner_text()
    assert 'Page coverage unverified' not in problem.inner_text()
    page.evaluate("""() => showCollection({state:'finished',processed:2,total:2,results:[
      {source:'press',status:'partial',records:6,pages:2,save_counts:{new:6},issue_details:[
        {code:'COLLECTION_COVERAGE_UNVERIFIED',severity:'info',message:'전체 범위 안내'},
        {code:'COLLECTION_LIMIT_REACHED',severity:'warning',message:'최신 6건까지만 가져왔습니다.'}]},
      {source:'guides_staff',status:'partial',records:0,pages:1,issue_details:[
        {code:'COLLECTION_EMPTY_FIRST_PAGE',severity:'warning',message:'기사 목록을 읽지 못했습니다.'}]}
    ]})""")
    assert '최신 6건까지만 가져왔습니다.' in problem.inner_text()
    assert '기사 목록을 읽지 못했습니다.' in problem.inner_text()
    assert '전체 범위 안내' not in problem.inner_text()
    assert page.evaluate("getComputedStyle(document.querySelector('#collectionResults')).overflowY")=='auto'
    page.evaluate("""() => showCollection({state:'finished',processed:3,total:3,results:[
      {source:'official_live_clinical',status:'success',records:34,official_total:34,save_counts:{new:34,unchanged:0,changed:0}},
      {source:'official_live_treatment',status:'success',records:4,official_total:4,save_counts:{new:4,unchanged:0,changed:0}},
      {source:'official_live_drug',status:'success',records:15,official_total:23,cancelled_only:8,save_counts:{new:15,unchanged:0,changed:0}}
    ]})""")
    assert problem.locator('.collection-result-row').count()==3
    assert problem.locator('.collection-result-row').last.locator('.collection-result-heading').inner_text().count('품목허가')==1
    assert '공식 조회 23건' in problem.inner_text() and '등록 15건' in problem.inner_text()
    assert '취소/취하 제외 8건' in problem.inner_text()
    assert page.locator('section[aria-label="통합 수집 결과"]').evaluate("el=>parseFloat(getComputedStyle(el).paddingLeft)")>=14
    assert page.locator('#collectionProgress').evaluate("el=>el.getBoundingClientRect().height")==8
    page.locator('[data-view=edit]').click()
    assert page.locator('.selection-panels .top-review>summary').inner_text()=='주요 뉴스카드'
    page.locator('[data-view=collect]').click()
    page.evaluate("() => showCollection({state:'finished',edition_id:'previous-week',processed:1,total:1,results:[{source:'guides_staff',status:'failed',records:0}]})")
    assert page.locator('#collectionResults').is_hidden()
    assert '대기' in page.locator('#collectionState').inner_text()
    page.locator('[data-view=edit]').click()
    assert page.locator('#openEditionDialog').is_visible()
    page.locator('[data-view=collect]').click()
    assert page.evaluate('window.__collectCalls')==1
    page.screenshot(path=str(ROOT/'output'/'editor_collection_desktop.png'),full_page=True)
    mobile=b.new_page(viewport={'width':390,'height':844})
    mobile.set_content(html,wait_until='load')
    mobile.locator('[data-view=collect]').click()
    mobile.wait_for_selector('#sourceList input')
    mobile.screenshot(path=str(ROOT/'output'/'editor_collection_mobile.png'),full_page=True)
    assert not errors,errors
    # Use a real origin so localStorage survives navigation, rather than about:blank.
    remembered = b.new_page(viewport={'width':1250,'height':870})
    remembered.route('http://collection.test/', lambda route: route.fulfill(
        status=200, content_type='text/html', body=html))
    remembered.goto('http://collection.test/')
    remembered.locator('[data-view=collect]').click()
    limit = remembered.locator('#colLimit')
    remember = remembered.locator('#rememberCollectLimit')
    assert limit.input_value() == '500'
    assert not remember.is_checked()
    # Legacy automatically saved values must not override the requested new default.
    remembered.evaluate("localStorage.setItem('meditip.collect-limit.v1', '60')")
    limit.fill('125')
    limit.press('Tab')
    remembered.reload()
    remembered.locator('[data-view=collect]').click()
    assert limit.input_value() == '500' and not remember.is_checked()
    limit.fill('125')
    remember.check()
    remembered.reload()
    remembered.locator('[data-view=collect]').click()
    assert limit.input_value() == '125' and remember.is_checked()
    limit.fill('250')
    limit.press('Tab')
    remembered.reload()
    remembered.locator('[data-view=collect]').click()
    assert limit.input_value() == '250' and remember.is_checked()
    limit.fill('501')
    limit.press('Tab')
    remembered.reload()
    remembered.locator('[data-view=collect]').click()
    assert limit.input_value() == '250' and remember.is_checked()
    remember.uncheck()
    limit.fill('200')
    limit.press('Tab')
    remembered.reload()
    remembered.locator('[data-view=collect]').click()
    assert limit.input_value() == '500' and not remember.is_checked()
    remembered.close()
    b.close()
print('UI smoke PASS: sources, collection button, mock progress, desktop/mobile rendering')
