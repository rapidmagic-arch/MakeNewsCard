/* ui-friendly-flow: 검토 진행 영역 고정 토글 (기본 켜짐, 브라우저 저장) */
(function(){
 const box=$('reviewProcessSticky'),section=$('reviewProcessSection');if(!box||!section)return;
 let on=true;try{on=localStorage.getItem('meditip.review-process-sticky.v1')!=='0'}catch(e){}
 box.checked=on;section.classList.toggle('is-sticky',on);
 box.addEventListener('change',()=>{section.classList.toggle('is-sticky',box.checked);try{localStorage.setItem('meditip.review-process-sticky.v1',box.checked?'1':'0')}catch(e){}});
})();

/* ui-friendly-flow: 검토 진행 과정 표시 (기존 건수 재사용) */
function renderReviewProcess(counts,top,analysed,media){
 const el=$('reviewProcess');if(!el)return;
 const included=counts.included, confirmed=db.edition.status==='confirmed';
 const steps=[
  [uiText("UI_REVIEW_033"),counts.recommended+uiText("UI_COLLECT_035"),counts.recommended?'done':'wait','recommended'],
  [uiText("UI_REVIEW_034"),top.length+uiText("UI_REVIEW_035")+db.edition.top_target+uiText("UI_COLLECT_035"),top.length?'done':'current','included'],
  [uiText("UI_REVIEW_036"),included+uiText("UI_COLLECT_035"),included?'done':'wait','included'],
  [uiText("UI_REVIEW_037"),confirmed?uiText("UI_REVIEW_038"):uiText("UI_REVIEW_039"),confirmed?'done':(top.length&&included?'current':'wait'),'preview']];
 const next=confirmed?uiText("UI_REVIEW_040")
  :!counts.recommended&&!media.length?uiText("UI_REVIEW_041")
  :!top.length?uiText("UI_REVIEW_042")
  :!included?uiText("UI_REVIEW_043")
  :uiText("UI_REVIEW_044");
 const stateLabel={done:uiText("UI_REVIEW_045"),current:uiText("UI_REVIEW_046"),wait:uiText("UI_COLLECT_063")};
 el.innerHTML='<div class="process-steps">'+steps.map(([label,count,state,go],i)=>
  '<button type="button" class="process-step is-'+state+'" data-process-go="'+go+'"><span class="process-num">'+(i+1)+'</span><span class="process-label">'+label+'</span><span class="process-count">'+count+'</span><span class="process-state">'+stateLabel[state]+'</span></button>'+(i<steps.length-1?'<span class="process-arrow">→</span>':'')).join('')
  +("</div>"+"<p class=\"process-next\">"+uiText("UI_REVIEW_047"))+esc(next)+'</p>';
}
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-process-go]');if(!b)return;
 const go=b.dataset.processGo;
 if(go==='preview'){openView('preview');return}
 queueKind=go;selectedIds.clear();pageIndex=0;cardIndex=0;render();
 document.getElementById('queueTabs')?.scrollIntoView({block:'nearest'});
});
