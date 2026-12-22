/* ui-friendly-flow: 수집원 주소 수정·저장 (config/sources.yaml 반영, 수집 화면 동기화) */
document.addEventListener('click',async e=>{
 const del=e.target.closest('[data-source-delete]');
 if(del){if(!confirm(uiText("UI_SETTINGS_054")))return;del.disabled=true;
  try{await api('/api/settings/sources/delete',{key:del.dataset.sourceDelete});await loadSettings();await loadSources();const st=$('sourceUrlStatus');if(st)st.textContent='';}
  catch(err){const st=$('sourceUrlStatus');if(st)st.textContent=err.message;del.disabled=false;}return;}
 if(e.target.id==='addSource'){if(!confirm(uiText("UI_SETTINGS_055")))return;const b=$('addSource'),st=$('sourceUrlStatus');b.disabled=true;
  try{await api('/api/settings/sources/add',{group:$('newSourceGroup').value,name:$('newSourceName').value.trim(),url:$('newSourceUrl').value.trim()});await loadSettings();await loadSources();const st2=$('sourceUrlStatus');if(st2)st2.textContent='';}
  catch(err){if(st)st.textContent=err.message;}finally{b.disabled=false;}return;}
 const btn=e.target.closest('[data-source-save]');if(!btn)return;
 const key=btn.dataset.sourceSave;
 const input=document.querySelector('[data-source-url="'+key+'"]');
 const status=$('sourceUrlStatus');
 btn.disabled=true;
 try{
  await api('/api/settings/sources/save',{key,url:input.value.trim()});
  await loadSources();
  if(status)status.textContent='';
 }catch(err){if(status)status.textContent=err.message;}
 finally{btn.disabled=false;}
});
