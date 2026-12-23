/* ui-friendly-flow: 확정 원본 JSON은 최종 확정 후에만 다운로드 가능 */
function syncSnapshotDownload(confirmed){
 const link=$('snapshotDownload');if(!link)return;
 link.classList.toggle('is-disabled',!confirmed);
 link.setAttribute('aria-disabled',String(!confirmed));
 if(confirmed)link.removeAttribute('tabindex');else link.setAttribute('tabindex','-1');
}
document.addEventListener('click',e=>{
 const link=e.target.closest('#snapshotDownload');
 if(link&&db?.edition?.status!=='confirmed')e.preventDefault();
});
