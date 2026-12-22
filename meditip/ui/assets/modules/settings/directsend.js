document.addEventListener('click',e=>{if(e.target.id!=='dsApiKeyToggle')return;const input=$('dsApiKey'),show=input.type==='password';input.type=show?'text':'password';e.target.textContent=show?'숨기기':'보기';e.target.setAttribute('aria-pressed',String(show));});
/* ui-friendly-flow: 다이렉트센드 API 설정 저장 (키는 화면에 다시 표시하지 않음, 발송은 매뉴얼 확인 후 활성화) */
document.addEventListener('click',async e=>{
 if(e.target.id!=='dsSave')return;
 const btn=$('dsSave'),status=$('dsStatus');btn.disabled=true;
 try{
  const r=await api('/api/settings/directsend/save',{enabled:$('dsEnabled').checked,username:$('dsUsername').value.trim(),api_key:$('dsApiKey').value.trim(),sender_name:$('dsSenderName').value.trim(),sender:$('dsSender').value.trim()});
  $('dsApiKey').value='';
  $('dsApiKey').placeholder=r.directsend.key_configured?('저장됨 '+r.directsend.key_masked+' · 바꾸려면 새 키 입력'):'발급받은 API 키 입력';
  status.textContent=(r.directsend.enabled?'사용 중':'미사용')+(r.directsend.key_configured?' · API 키 설정됨':' · API 키 미설정');
 }catch(err){status.textContent=err.message;}
 finally{btn.disabled=false;}
});
