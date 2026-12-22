/* ui-friendly-flow: 분야 탭·기관 유형 탭 (기존 분류값 재사용, 표시·필터만) */
let institutionalKind='all';
const industryTabDefs=[['all','전체 언론기사'],['industry.policy','정책'],['industry.market','시장'],['industry.global','글로벌'],['industry.rnd','연구개발'],['industry.unclassified','미분류']];
const institutionalTabDefs=[['all','전체'],['mfds.regulations','입법·고시'],['mfds.guides','지침서·안내서'],['mfds.press','보도자료'],['mfds.notices','공지·공고']];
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
