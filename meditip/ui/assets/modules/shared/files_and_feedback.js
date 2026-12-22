async function fileBase64(file){const bytes=new Uint8Array(await file.arrayBuffer());let raw='';for(let i=0;i<bytes.length;i+=16384)raw+=String.fromCharCode(...bytes.subarray(i,i+16384));return btoa(raw)}
function fileDropStatus(input,message,error=false){const zone=input.closest('[data-drop-input]');if(!zone)return;const status=zone.querySelector('.drop-filename');status.textContent=message;zone.classList.toggle('file-error',error);zone.classList.toggle('has-file',!!input.files.length&&!error);}
function fileError(input,file){if(!file)return uiText("UI_SHARED_001");const name=file.name.toLowerCase();const isCsv=input.id==='approvalFile',isJson=input.id==='aiJsonFile';const valid=isCsv?name.endsWith('.csv'):isJson?name.endsWith('.json'):['image/png','image/jpeg'].includes(file.type)||/\.(png|jpe?g)$/.test(name);const limit=isCsv?2500000:1000000;return !valid?uiText("UI_SHARED_002"):file.size<1||file.size>limit?uiText("UI_SHARED_003"):''}
function clearDrop(id){const input=$(id);input.value='';const zone=input.closest('[data-drop-input]');fileDropStatus(input,zone?.dataset.emptyLabel||uiText("UI_SHARED_004"))}
for(const zone of document.querySelectorAll('[data-drop-input]')){
 const input=$(zone.dataset.dropInput);zone.dataset.emptyLabel=zone.querySelector('.drop-filename').textContent;
 input.addEventListener('change',()=>{const file=input.files[0];if(!file){clearDrop(input.id);return}const err=fileError(input,file);if(err){input.value='';fileDropStatus(input,err,true);return}fileDropStatus(input,file.name+' · '+Math.max(1,Math.round(file.size/1024))+'KB')});
 zone.addEventListener('dragover',e=>{e.preventDefault();if(!input.disabled)zone.classList.add('is-dragover');e.dataTransfer.dropEffect=input.disabled?'none':'copy'});
 zone.addEventListener('dragleave',()=>zone.classList.remove('is-dragover'));
 zone.addEventListener('drop',e=>{e.preventDefault();zone.classList.remove('is-dragover');if(input.disabled)return;const files=e.dataTransfer.files;if(files.length!==1){fileDropStatus(input,uiText("UI_SHARED_005"),true);return}const err=fileError(input,files[0]);if(err){fileDropStatus(input,err,true);return}const transfer=new DataTransfer();transfer.items.add(files[0]);input.files=transfer.files;input.dispatchEvent(new Event('change',{bubbles:true}))});
}
for(const id of ['issueNumber','publicationDate'])$(id).addEventListener('input',()=>{publicationDirty=true});
/* ui-friendly-flow: 로그 캡처 (기본 꺼짐, 브라우저 localStorage 저장, 개인정보·키·토큰 제외) */
const FAILURE_LOG_KEY='meditip.failure-log.v1';
const failureTaskNames={'/api/collect':uiText("UI_SHARED_006"),'/api/approval/collect':uiText("UI_SHARED_007"),'/api/approval/import':uiText("UI_SHARED_008"),'/api/ai/review':uiText("UI_SHARED_009"),'/api/ai/import':uiText("UI_SHARED_010"),'/api/confirm':uiText("UI_SHARED_011"),'/api/edition/new':uiText("UI_SHARED_012"),'/api/settings/sources/save':uiText("UI_SHARED_013"),'/api/review-groups/save':uiText("UI_SHARED_014"),'/api/branding/save':uiText("UI_SHARED_015"),'/api/settings/directsend/save':uiText("UI_SHARED_016")};
function failureLogState(){try{return JSON.parse(localStorage.getItem(FAILURE_LOG_KEY)||'null')||{enabled:false,entries:[]}}catch(e){return{enabled:false,entries:[]}}}
function saveFailureLogState(st){try{localStorage.setItem(FAILURE_LOG_KEY,JSON.stringify(st))}catch(e){}}
function currentScreenName(){const nav=document.querySelector('.nav-item[aria-current="page"]');return {library:uiText("UI_SHARED_017"),collect:uiText("UI_SHARED_018"),edit:uiText("UI_SHARED_019"),preview:uiText("UI_REVIEW_037"),settings:uiText("UI_SHARED_020")}[nav?.dataset.view]||uiText("UI_SHARED_021")}
function safeDiagnostic(value){return String(value||'').replace(/(authorization\s*[:=]\s*bearer\s+)\S+/gi,'$1[redacted]').replace(/(api[_-]?key|authorization|token|secret|password)(\s*[:=]\s*)[^\s,;]+/gi,'$1$2[redacted]').replace(/sk-[A-Za-z0-9_-]{8,}/g,'[redacted]');}
function recordFailure(path,message,httpStatus){
 const st=failureLogState();if(!st.enabled)return;
 const ed=db?.edition||{};
 const entry={
  occurred_at:new Date().toISOString(),
  screen:currentScreenName(),
  task:failureTaskNames[path]||path,
  edition:{id:ed.id||null,period:(ed.period_start&&ed.period_end)?ed.period_start+' ~ '+ed.period_end:null,status:ed.status||null},
  context:{selected_sources:typeof collectSelected==='function'?collectSelected():[],selected_approvals:typeof approvalSelected==='function'?approvalSelected():[],queue_tab:typeof queueKind!=='undefined'?queueKind:null,item_count:db?.items?.length??null},
  failure:{message:safeDiagnostic(message).slice(0,500),http_status:httpStatus||null,path:path},
  environment:{app:'MakeNewsCard ui-friendly-flow',browser:navigator.userAgent}
 };
 st.entries=[...(st.entries||[]),entry].slice(-50);
 saveFailureLogState(st);syncFailureLogUi();
}
function failureLogText(){
 const st=failureLogState();
 if(!st.entries?.length)return uiText("UI_SHARED_022");
 return st.entries.map((e,i)=>['['+(i+1)+'] '+e.occurred_at,uiText("UI_SHARED_023")+e.screen+uiText("UI_SHARED_024")+e.task,
  uiText("UI_SHARED_025")+(e.edition.id||'-')+' ('+(e.edition.period||'-')+', '+(e.edition.status||'-')+')',
  uiText("UI_SHARED_026")+(e.context.selected_sources.join(', ')||'-')+uiText("UI_SHARED_027")+(e.context.selected_approvals.join(', ')||'-')+uiText("UI_SHARED_028")+(e.context.queue_tab||'-')+uiText("UI_SHARED_029")+(e.context.item_count??'-')+uiText("UI_COLLECT_035"),
  uiText("UI_SHARED_030")+e.failure.message+(e.failure.http_status?' (HTTP '+e.failure.http_status+')':'')+' ['+e.failure.path+']',
  uiText("UI_SHARED_031")+e.environment.app+' / '+e.environment.browser].join('\n')).join('\n\n');
}
function syncFailureLogUi(){
 const st=failureLogState();
 const toggle=$('failureLogToggle');if(toggle)toggle.checked=Boolean(st.enabled);
 const status=$('failureLogStatus');if(status)status.textContent=uiText("UI_SHARED_032")+(st.enabled?uiText("UI_SHARED_033"):uiText("UI_SHARED_034"))+uiText("UI_SHARED_035")+(st.entries?.length||0)+uiText("UI_COLLECT_035");
}
document.addEventListener('change',e=>{
 if(e.target.id!=='failureLogToggle')return;
 const st=failureLogState();st.enabled=e.target.checked;saveFailureLogState(st);syncFailureLogUi();
});
document.addEventListener('click',e=>{
 if(e.target.id==='failureLogView'){const pre=$('failureLogPreview');pre.hidden=!pre.hidden;pre.textContent=failureLogText();}
 if(e.target.id==='failureLogClear'){const st=failureLogState();st.entries=[];saveFailureLogState(st);syncFailureLogUi();const pre=$('failureLogPreview');if(pre)pre.textContent=failureLogText();}
 if(e.target.id==='failureLogDownload'){
  const blob=new Blob([JSON.stringify({exported_at:new Date().toISOString(),entries:failureLogState().entries||[]},null,2)],{type:'application/json'});
  const a=document.createElement('a');a.href=URL.createObjectURL(blob);
  a.download=uiText("UI_SHARED_036")+new Date().toISOString().slice(0,10)+'.json';a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
 }
});
window.addEventListener('error',e=>recordFailure('window',e.message||uiText("UI_SHARED_037"),null));
window.addEventListener('unhandledrejection',e=>recordFailure('window',String(e.reason?.message||e.reason||uiText("UI_SHARED_038")),null));
syncFailureLogUi();
async function api(path,payload){let r;try{r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Local-Token':TOKEN},body:JSON.stringify(payload)})}catch(e){recordFailure(path,uiText("UI_SHARED_039")+e.message,null);throw Object.assign(Error(uiText("NETWORK_ERROR")),{code:"NETWORK_ERROR"})}const j=await r.json().catch(()=>({}));if(!r.ok){recordFailure(path,j.error||uiText("UI_SHARED_040"),r.status);throw Object.assign(Error(j.error||uiText("UI_SHARED_040")),{code:j.error_code||"INVALID_REQUEST"})}return j}
async function load(){const r=await fetch('/api/edition');if(!r.ok)throw Error(uiText("UI_SHARED_041"));db=await r.json();render();setEditionFields();await loadEditionPicker()}
