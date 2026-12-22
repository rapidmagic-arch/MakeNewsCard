/* ui-friendly-flow: 분야 탭·기관 유형 탭 (기존 분류값 재사용, 표시·필터만) */
let institutionalKind='all';
const industryTabDefs=[['all',uiText("UI_REVIEW_048")],['industry.policy',uiText("UI_REVIEW_049")],['industry.market',uiText("UI_REVIEW_050")],['industry.global',uiText("UI_REVIEW_051")],['industry.rnd',uiText("UI_REVIEW_052")],['industry.unclassified',uiText("UI_REVIEW_053")]];
const institutionalTabDefs=[['all',uiText("UI_LIBRARY_012")],['mfds.regulations',uiText("UI_REVIEW_054")],['mfds.guides',uiText("UI_REVIEW_055")],['mfds.press',uiText("UI_REVIEW_056")],['mfds.notices',uiText("UI_REVIEW_057")]];
function renderFriendlyTabs(all){
 const it=$('industryTabs');
 if(it){it.hidden=!['recommended','review'].includes(queueKind);
  if(!it.hidden)it.innerHTML=industryTabDefs.map(([v,label])=>{const n=v==='all'?industryRows().length:industryRows().filter(x=>industrySectionOf(x)===v).length;
   return '<button type="button" class="chip-tab" role="tab" data-industry-tab="'+v+'" aria-selected="'+String(industryKind===v)+'">'+label+' '+n+'</button>'}).join('');}
 const inst=$('institutionalTabs');
 if(inst){inst.hidden=queueKind!=='institutional';
  if(!inst.hidden){const rows=all.filter(x=>reviewStatus(x)==='institutional');
   inst.innerHTML=institutionalTabDefs.map(([v,label])=>{const n=v==='all'?rows.length:rows.filter(x=>x.section===v).length;
    return '<button type="button" class="chip-tab" role="tab" data-institutional-tab="'+v+'" aria-selected="'+String(institutionalKind===v)+'">'+label+' '+n+'</button>'}).join('');}}
}
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-industry-tab]');
 if(b){industryKind=b.dataset.industryTab;selectedIds.clear();pageIndex=0;cardIndex=0;render();return}
 const c=e.target.closest('[data-institutional-tab]');
 if(c){institutionalKind=c.dataset.institutionalTab;pageIndex=0;render()}
});
