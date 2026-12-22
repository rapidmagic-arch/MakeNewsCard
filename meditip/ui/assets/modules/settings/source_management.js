/* ui-friendly-flow: 수집원 주소 수정·저장 (config/sources.yaml 반영, 수집 화면 동기화) */
document.addEventListener('click',async e=>{
 const del=e.target.closest('[data-source-delete]');
 if(del){if(!confirm('이 수집원을 삭제할까요? 수집 화면 목록에서도 사라집니다.'))return;del.disabled=true;
  try{await api('/api/settings/sources/delete',{key:del.dataset.sourceDelete});await loadSettings();await loadSources();const st=$('sourceUrlStatus');if(st)st.textContent='';}
  catch(err){const st=$('sourceUrlStatus');if(st)st.textContent=err.message;del.disabled=false;}return;}
 if(e.target.id==='addSource'){if(!confirm('새로 추가한 사이트는 범용 목록 수집만 적용됩니다. 사이트 전용 로직(전용 파서, 기간 파라미터, 분류 기준)은 자동으로 만들어지지 않으며, 자바스크립트로 목록이 그려지거나 날짜 형식이 특이한 사이트는 수집이 제한될 수 있습니다. 수집이 안 되면 개발자에게 연락해 확인해 주세요.\n\n이대로 추가할까요?'))return;const b=$('addSource'),st=$('sourceUrlStatus');b.disabled=true;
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
