/* ui-friendly-flow: 도움말 말풍선 토글 (hover·포커스는 CSS, 모든 ? 버튼 공통) */
document.addEventListener('click',e=>{
 const btn=e.target.closest('.help-btn');
 document.querySelectorAll('.help-wrap.open').forEach(wrap=>{
  if(!btn||wrap!==btn.closest('.help-wrap')){wrap.classList.remove('open');const b=wrap.querySelector('.help-btn');if(b)b.setAttribute('aria-expanded','false');}
 });
 if(!btn)return;
 const wrap=btn.closest('.help-wrap');if(!wrap)return;
 const open=!wrap.classList.contains('open');
 wrap.classList.toggle('open',open);btn.setAttribute('aria-expanded',String(open));
});
document.addEventListener('keydown',e=>{
 if(e.key!=='Escape')return;
 document.querySelectorAll('.help-wrap.open').forEach(wrap=>{
  wrap.classList.remove('open');const b=wrap.querySelector('.help-btn');
  if(b){b.setAttribute('aria-expanded','false');b.focus();}
 });
});
