/* ui-friendly-flow: 환경설정 탭 전환 (입력값은 DOM에 그대로 남아 저장 안 된 입력이 지워지지 않음) */
document.addEventListener('click',e=>{
 const tab=e.target.closest('[data-settings-tab]');if(!tab)return;
 const key=tab.dataset.settingsTab;
 document.querySelectorAll('[data-settings-tab]').forEach(t=>t.setAttribute('aria-selected',String(t===tab)));
 document.querySelectorAll('[data-settings-panel]').forEach(p=>{p.hidden=p.dataset.settingsPanel!==key;});
 if(key==='recipients')loadMailRecipients();
 if(key==='directsend')loadMailHistory();
});
