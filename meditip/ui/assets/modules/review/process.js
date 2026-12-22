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
  ['추천 후보 확인',counts.recommended+'건',counts.recommended?'done':'wait','recommended'],
  ['TOP 후보 선정',top.length+'건 / 상한 '+db.edition.top_target+'건',top.length?'done':'current','included'],
  ['수록 목록 확인',included+'건',included?'done':'wait','included'],
  ['미리보기·확정',confirmed?'확정 완료':'확정 전',confirmed?'done':(top.length&&included?'current':'wait'),'preview']];
 const next=confirmed?'확정된 회차입니다. 미리보기에서 결과를 확인하세요.'
  :!counts.recommended&&!media.length?'먼저 자료 수집 화면에서 기사를 수집해 주세요.'
  :!top.length?'추천 후보를 살펴보고 주요 기사를 TOP 후보로 선정해 주세요.'
  :!included?'수록 목록에서 본문에 실을 자료를 확인해 주세요.'
  :'미리보기에서 확인한 뒤 최종 확정해 주세요.';
 const stateLabel={done:'완료',current:'진행 중',wait:'대기'};
 el.innerHTML='<div class="process-steps">'+steps.map(([label,count,state,go],i)=>
  '<button type="button" class="process-step is-'+state+'" data-process-go="'+go+'"><span class="process-num">'+(i+1)+'</span><span class="process-label">'+label+'</span><span class="process-count">'+count+'</span><span class="process-state">'+stateLabel[state]+'</span></button>'+(i<steps.length-1?'<span class="process-arrow">→</span>':'')).join('')
  +'</div><p class="process-next">다음 할 일: '+esc(next)+'</p>';
}
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-process-go]');if(!b)return;
 const go=b.dataset.processGo;
 if(go==='preview'){openView('preview');return}
 queueKind=go;selectedIds.clear();pageIndex=0;cardIndex=0;render();
 document.getElementById('queueTabs')?.scrollIntoView({block:'nearest'});
});
