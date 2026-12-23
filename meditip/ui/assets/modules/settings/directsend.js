document.addEventListener('click',e=>{if(e.target.id!=='dsApiKeyToggle')return;const input=$('dsApiKey'),show=input.type==='password';input.type=show?'text':'password';e.target.textContent=show?uiText("UI_SETTINGS_001"):uiText("UI_SETTINGS_002");e.target.setAttribute('aria-pressed',String(show));});
/* ui-friendly-flow: 다이렉트센드 API 설정 저장 (키는 화면에 다시 표시하지 않음, 발송은 매뉴얼 확인 후 활성화) */
document.addEventListener('click',async e=>{
 if(e.target.id!=='dsSave')return;
 const btn=$('dsSave'),status=$('dsStatus');btn.disabled=true;
 try{
  const r=await api('/api/settings/directsend/save',{enabled:$('dsEnabled').checked,username:$('dsUsername').value.trim(),api_key:$('dsApiKey').value.trim(),sender_name:$('dsSenderName').value.trim(),sender:$('dsSender').value.trim()});
  $('dsApiKey').value='';
  $('dsApiKey').placeholder=r.directsend.key_configured?(uiText("UI_SETTINGS_003")+r.directsend.key_masked+uiText("UI_SETTINGS_004")):uiText("UI_SETTINGS_005");
  syncMailSettings(r.directsend);
  status.textContent=(r.directsend.enabled?uiText("UI_SETTINGS_006"):uiText("UI_SETTINGS_007"))+(r.directsend.key_configured?uiText("UI_SETTINGS_008"):uiText("UI_SETTINGS_009"));
 }catch(err){status.textContent=err.message;}
 finally{btn.disabled=false;}
});
