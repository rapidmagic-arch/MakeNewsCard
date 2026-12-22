async function fileBase64(file){const bytes=new Uint8Array(await file.arrayBuffer());let raw='';for(let i=0;i<bytes.length;i+=16384)raw+=String.fromCharCode(...bytes.subarray(i,i+16384));return btoa(raw)}
function fileDropStatus(input,message,error=false){const zone=input.closest('[data-drop-input]');if(!zone)return;const status=zone.querySelector('.drop-filename');status.textContent=message;zone.classList.toggle('file-error',error);zone.classList.toggle('has-file',!!input.files.length&&!error);}
function fileError(input,file){if(!file)return '파일을 선택하세요.';const name=file.name.toLowerCase();const isCsv=input.id==='approvalFile',isJson=input.id==='aiJsonFile';const valid=isCsv?name.endsWith('.csv'):isJson?name.endsWith('.json'):['image/png','image/jpeg'].includes(file.type)||/\.(png|jpe?g)$/.test(name);const limit=isCsv?2500000:1000000;return !valid?'지원하지 않는 파일 형식입니다.':file.size<1||file.size>limit?'허용 파일 크기를 확인하세요.':''}
function clearDrop(id){const input=$(id);input.value='';const zone=input.closest('[data-drop-input]');fileDropStatus(input,zone?.dataset.emptyLabel||'파일 미선택')}
for(const zone of document.querySelectorAll('[data-drop-input]')){
 const input=$(zone.dataset.dropInput);zone.dataset.emptyLabel=zone.querySelector('.drop-filename').textContent;
 input.addEventListener('change',()=>{const file=input.files[0];if(!file){clearDrop(input.id);return}const err=fileError(input,file);if(err){input.value='';fileDropStatus(input,err,true);return}fileDropStatus(input,file.name+' · '+Math.max(1,Math.round(file.size/1024))+'KB')});
 zone.addEventListener('dragover',e=>{e.preventDefault();if(!input.disabled)zone.classList.add('is-dragover');e.dataTransfer.dropEffect=input.disabled?'none':'copy'});
 zone.addEventListener('dragleave',()=>zone.classList.remove('is-dragover'));
 zone.addEventListener('drop',e=>{e.preventDefault();zone.classList.remove('is-dragover');if(input.disabled)return;const files=e.dataTransfer.files;if(files.length!==1){fileDropStatus(input,'한 개의 파일만 등록하세요.',true);return}const err=fileError(input,files[0]);if(err){fileDropStatus(input,err,true);return}const transfer=new DataTransfer();transfer.items.add(files[0]);input.files=transfer.files;input.dispatchEvent(new Event('change',{bubbles:true}))});
}
for(const id of ['issueNumber','publicationDate'])$(id).addEventListener('input',()=>{publicationDirty=true});
/* ui-friendly-flow: 로그 캡처 (기본 꺼짐, 브라우저 localStorage 저장, 개인정보·키·토큰 제외) */
const FAILURE_LOG_KEY='meditip.failure-log.v1';
const failureTaskNames={'/api/collect':'수집 시작','/api/approval/collect':'승인·허가 수집','/api/approval/import':'승인·허가 CSV 등록','/api/ai/review':'GPT 분석','/api/ai/import':'GPT 분석 결과 등록','/api/confirm':'최종 확정','/api/edition/new':'회차 생성·전환','/api/settings/sources/save':'수집원 주소 저장','/api/review-groups/save':'추천 그룹 저장','/api/branding/save':'발행 환경 저장','/api/settings/directsend/save':'다이렉트센드 설정 저장'};
function failureLogState(){try{return JSON.parse(localStorage.getItem(FAILURE_LOG_KEY)||'null')||{enabled:false,entries:[]}}catch(e){return{enabled:false,entries:[]}}}
function saveFailureLogState(st){try{localStorage.setItem(FAILURE_LOG_KEY,JSON.stringify(st))}catch(e){}}
function currentScreenName(){const nav=document.querySelector('.nav-item[aria-current="page"]');return {library:'뉴스레터 보관함',collect:'자료 수집',edit:'기사 검토',preview:'미리보기·확정',settings:'환경설정'}[nav?.dataset.view]||'알 수 없음'}
function recordFailure(path,message,httpStatus){
 const st=failureLogState();if(!st.enabled)return;
 const ed=db?.edition||{};
 const entry={
  occurred_at:new Date().toISOString(),
  screen:currentScreenName(),
  task:failureTaskNames[path]||path,
  edition:{id:ed.id||null,period:(ed.period_start&&ed.period_end)?ed.period_start+' ~ '+ed.period_end:null,status:ed.status||null},
  context:{selected_sources:typeof collectSelected==='function'?collectSelected():[],selected_approvals:typeof approvalSelected==='function'?approvalSelected():[],queue_tab:typeof queueKind!=='undefined'?queueKind:null,item_count:db?.items?.length??null},
  failure:{message:String(message||'').slice(0,500),http_status:httpStatus||null,path:path},
  environment:{app:'MakeNewsCard ui-friendly-flow',browser:navigator.userAgent}
 };
 st.entries=[...(st.entries||[]),entry].slice(-50);
 saveFailureLogState(st);syncFailureLogUi();
}
function failureLogText(){
 const st=failureLogState();
 if(!st.entries?.length)return '기록된 로그가 없습니다.';
 return st.entries.map((e,i)=>['['+(i+1)+'] '+e.occurred_at,'화면: '+e.screen+' / 작업: '+e.task,
  '회차: '+(e.edition.id||'-')+' ('+(e.edition.period||'-')+', '+(e.edition.status||'-')+')',
  '선택 상태: 사이트 '+(e.context.selected_sources.join(', ')||'-')+' / 승인·허가 '+(e.context.selected_approvals.join(', ')||'-')+' / 탭 '+(e.context.queue_tab||'-')+' / 자료 '+(e.context.item_count??'-')+'건',
  '실패: '+e.failure.message+(e.failure.http_status?' (HTTP '+e.failure.http_status+')':'')+' ['+e.failure.path+']',
  '환경: '+e.environment.app+' / '+e.environment.browser].join('\n')).join('\n\n');
}
function syncFailureLogUi(){
 const st=failureLogState();
 const toggle=$('failureLogToggle');if(toggle)toggle.checked=Boolean(st.enabled);
 const status=$('failureLogStatus');if(status)status.textContent='캡처 '+(st.enabled?'켜짐':'꺼짐')+' · 기록 '+(st.entries?.length||0)+'건';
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
  a.download='MakeNewsCard_로그기록_'+new Date().toISOString().slice(0,10)+'.json';a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
 }
});
window.addEventListener('error',e=>recordFailure('window',e.message||'화면 오류',null));
window.addEventListener('unhandledrejection',e=>recordFailure('window',String(e.reason?.message||e.reason||'처리되지 않은 오류'),null));
syncFailureLogUi();
async function api(path,payload){let r;try{r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Local-Token':TOKEN},body:JSON.stringify(payload)})}catch(e){recordFailure(path,'네트워크 오류: '+e.message,null);throw e}const j=await r.json().catch(()=>({}));if(!r.ok){recordFailure(path,j.error||'저장 실패',r.status);throw Error(j.error||'저장 실패')}return j}
async function load(){const r=await fetch('/api/edition');if(!r.ok)throw Error('회차 정보를 읽을 수 없어');db=await r.json();render();setEditionFields();await loadEditionPicker()}
