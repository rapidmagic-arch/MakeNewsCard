async function loadSources(){
 const r=await fetch('/api/sources');if(!r.ok)throw Error('수집 사이트 설정 오류');
 const {sources}=await r.json();
 let saved=null;try{saved=JSON.parse(localStorage.getItem('meditip.source-selection.v1')||'null')}catch(e){};const remember=saved?.remember!==false;$('rememberSources').checked=remember;const remembered=remember&&Array.isArray(saved?.keys)?new Set(saved.keys):null;
 sourceCatalog=new Map(sources.map(x=>[x.key,x]));
 $('sourceList').innerHTML=sources.map(x=>'<label><input type="checkbox" data-source="'+esc(x.key)+'" '+((remembered?remembered.has(x.key):x.key==='press')?'checked':'')+'> '+esc((x.group==='mfds'?'식약처 · ':'언론 · ')+(x.label||sourceLabel[x.key]||x.key))+'</label>').join('')
  +[['clinical','임상시험 승인'],['treatment','치료목적 사용승인'],['drug','의약품 허가']].map(([k,label])=>'<label><input type="checkbox" data-approval="'+k+'" '+((!remember||!Array.isArray(saved?.approvalKeys)||saved.approvalKeys.includes(k))?'checked':'')+'> 승인·허가 · '+label+'</label>').join('');
 updateSourceToggles();
}
function approvalSelected(){return [...document.querySelectorAll('[data-approval]:checked')].map(x=>x.dataset.approval)}
function rememberSourceSelection(){try{localStorage.setItem('meditip.source-selection.v1',JSON.stringify({remember:$('rememberSources').checked,keys:$('rememberSources').checked?collectSelected():[],approvalKeys:$('rememberSources').checked?approvalSelected():[]}))}catch(e){}}
$('rememberSources').addEventListener('change',rememberSourceSelection);
function collectSelected(){return [...document.querySelectorAll('[data-source]:checked')].map(x=>x.dataset.source)}
function sourceBoxes(group){if(group==='approval')return [...document.querySelectorAll('#sourceList [data-approval]')];return [...document.querySelectorAll('#sourceList [data-source]')].filter(x=>sourceCatalog.get(x.dataset.source)?.group===group)}
function updateSourceToggles(){
 for(const [group,id,label] of [['mfds','toggleMFDS','식약처'],['industry','toggleMedia','언론'],['approval','toggleApproval','승인·허가']]){
  const boxes=sourceBoxes(group),selected=boxes.filter(x=>x.checked).length,all=boxes.length>0&&selected===boxes.length;
  const b=$(id);b.textContent=label+(all?' 선택 해제':' 전체 선택')+' ('+selected+'/'+boxes.length+')';
  b.setAttribute('aria-pressed',String(all));b.disabled=boxes.length===0||collectionRunning;
 }
}
function toggleSourceGroup(group){const boxes=sourceBoxes(group),all=boxes.length>0&&boxes.every(x=>x.checked);
 boxes.forEach(x=>x.checked=!all);updateSourceToggles();rememberSourceSelection();}
$('sourceList').addEventListener('change',e=>{if(e.target.matches('[data-source],[data-approval]')){updateSourceToggles();rememberSourceSelection()}});
$('toggleMFDS').addEventListener('click',()=>toggleSourceGroup('mfds'));
$('toggleMedia').addEventListener('click',()=>toggleSourceGroup('industry'));
$('toggleApproval').addEventListener('click',()=>toggleSourceGroup('approval'));
function collectError(message){
 recordFailure('/api/collect',message,null);
 collectionError=message;
 $('collectionState').textContent='수집 요청 확인 필요';
 $('collectionResults').hidden=false;
 $('collectionResults').innerHTML='<p class="error" role="alert">'+esc(message)+'</p>';
}
function collectInputError(keys,start,end,mode,maxRecords){
 if(!keys.length&&!approvalSelected().length)return '수집할 사이트를 하나 이상 선택해.';
 if(!db?.edition)return '회차 정보를 읽지 못했어. 화면을 새로고침해.';
 if(!start||!end||start>end)return '시작일과 종료일을 올바르게 지정해.';
 if(start!==db.edition.period_start||end!==db.edition.period_end)
  return '선택한 수집 기간('+start+' ~ '+end+')이 현재 회차 기간('+db.edition.period_start+' ~ '+db.edition.period_end+')과 달라. 먼저 [이 기간으로 회차 생성·전환]을 눌러줘.';
 if(mode==='rss'){
  const unsupported=keys.filter(k=>!sourceCatalog.get(k)?.rss_available||sourceCatalog.get(k)?.group!=='mfds');
  if(unsupported.length)return 'RSS가 설정되지 않은 사이트: '+unsupported.join(', ')+'. [공개 목록] 방식으로 변경하거나 RSS 가능한 식약처 사이트만 선택해.';
 }
 if(!Number.isInteger(maxRecords)||maxRecords<1||maxRecords>500)return '수집원당 최대 건수는 1~500 사이의 정수로 지정해.';
 if(keys.some(k=>sourceCatalog.get(k)?.group==='industry')&&!$('mediaRights').checked)
  return '언론사 수집 전에 사이트 이용 조건 확인 체크박스를 선택해.';
 return '';
}
function syncApprovalButtons(){const locked=db?.edition?.status==='confirmed',busy=collectionRunning||collectionSubmitting||lastAi==='running';for(const id of ['importApproval','approvalFile'])$(id).disabled=!db||locked||busy;const zone=$('approvalFile').closest('[data-drop-input]');zone?.classList.toggle('disabled',!!$('approvalFile').disabled)}
function approvalJobMarker(j){return [j.edition_id,j.started_at,j.state,j.approval_kind].join('|')}
function approvalSummary(outs,kindCount){const ok=outs.filter(x=>x.status==='success');const sum=f=>ok.reduce((s,x)=>s+Number(f(x)||0),0);let t='공식 수집 '+kindCount+'개 유형 · 성공 '+ok.length+' · 실패 '+(outs.length-ok.length);if(ok.length)t+=' · 공식 조회 '+sum(x=>x.official_total)+'건 · 등록 '+sum(x=>x.records)+'건 · 신규 '+sum(x=>x.save_counts?.new)+'건 · 기존 '+sum(x=>x.save_counts?.unchanged)+'건 · 변경 '+sum(x=>x.save_counts?.changed)+'건';const skipped=sum(x=>x.skipped);if(skipped)t+=' · 날짜·제목 누락 '+skipped+'건 건너뜀';return t}

function renderFinalCollection(){
 const el=$('finalCollectionResults');if(!el||!db)return;
 const latest=new Map();
 for(const r of db.runs||[])if(!latest.has(r.source_key))latest.set(r.source_key,r);
 const order=Object.keys(sourceLabel);
 const rows=[...latest.values()].sort((a,b)=>{
  const ia=order.indexOf(a.source_key),ib=order.indexOf(b.source_key);
  return (ia<0?order.length:ia)-(ib<0?order.length:ib)||String(a.source_key).localeCompare(String(b.source_key));});
 const detailOf=r=>{try{return JSON.parse(r.detail||'{}')}catch(e){return{}}};
 const failedCount=rows.filter(r=>r.status==='failed').length;
 const foundTotal=rows.reduce((s,r)=>s+Number(r.records_seen||0),0);
 const newTotal=rows.reduce((s,r)=>s+Number(detailOf(r).save_counts?.new||0),0);
 $('collectionSummary').textContent=rows.length
  ?'수집원 '+rows.length+'곳 · 발견 합계 '+foundTotal+'건 · 신규 합계 '+newTotal+'건 · 실패 '+failedCount+'곳'
  :'아직 수집한 결과가 없습니다. 위에서 사이트를 선택해 수집을 시작해 주세요.';
 el.innerHTML=rows.map(r=>{
  const d=detailOf(r),failed=r.status==='failed',records=Number(r.records_seen||0),sc=d.save_counts||{};
  const stats=[];
  if(d.official_total!=null)stats.push('공식 조회 '+Number(d.official_total)+'건','등록 '+records+'건');
  else stats.push('발견 '+records+'건');
  stats.push('신규 '+Number(sc.new||0)+'건','기존 동일 '+Number(sc.unchanged||0)+'건','변경 '+Number(sc.changed||0)+'건','실패 '+(failed?1:0)+'건');
  if(d.cancelled_only)stats.push('취소/취하 제외 '+Number(d.cancelled_only)+'건');
  const skipped=Array.isArray(d.skipped)?d.skipped.length:Number(d.skipped||0);
  if(skipped)stats.push((Array.isArray(d.skipped)?'제외 ':'날짜·제목 누락 ')+skipped+'건'+(Array.isArray(d.skipped)?'':' 건너뜀'));
  const when=r.finished_at?new Date(r.finished_at):null;
  if(when&&!isNaN(when))stats.push('수집 '+when.toLocaleString('ko-KR',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}));
  const issues=[...(d.error?[d.error]:[]),...(d.issues||[])].filter(y=>failed||/확인 필요|까지만 가져왔습니다|error|exception|timeout|denied|forbidden|http\s*\d{3}|failed|blocked/i.test(String(y)));
  return '<div class="collection-result-row'+(failed?' has-warning':'')+'"><div class="collection-result-heading"><strong>'+esc(sourceLabel[r.source_key]||r.source_key)+'</strong>'
   +(failed?'<span class="tag warn">오류</span>':records===0?'<span class="tag tag-review">0건</span>':'')
   +'</div><div class="collection-result-stats">'+stats.map(v=>'<span>'+esc(v)+'</span>').join('')+'</div>'
   +(issues.length?'<ul class="collection-result-issues">'+issues.map(y=>'<li>'+esc(String(y))+'</li>').join('')+'</ul>':'')+'</div>';
 }).join('');
}
function showCollection(j){
 // Never present results from a different edition after creating/switching weeks.
 if(db?.edition && j.edition_id && j.edition_id!==db.edition.id){collectionWasActive=false;j={state:'idle',processed:0,total:0,results:[]}}
 const isRunning=j.state==='running';collectionRunning=isRunning;syncApprovalButtons();
 if(j.approval_kind){const marker=approvalJobMarker(j);if(marker!==lastApprovalMarker){lastApprovalMarker=marker;const outs=j.results||[],out=outs[0];$('approvalStatus').textContent=approvalSummaryText&&marker===approvalSummaryMarker?approvalSummaryText:j.state==='running'?'공식 목록 조회 중':j.state==='failed'?'자동 수집 실패: '+(j.error||'조회 실패'):j.approval_kind==='all'?approvalSummary(outs,outs.length):out?'공식 조회 '+out.official_total+'건 · 등록 '+out.records+'건 · 신규 '+(out.save_counts?.new??0)+'건 · 기존 '+(out.save_counts?.unchanged??0)+'건 · 변경 '+(out.save_counts?.changed??0)+'건'+(out.cancelled_only?' · 취소/취하 제외 '+out.cancelled_only+'건':'')+(out.skipped?' · 날짜·제목 누락 '+out.skipped+'건 건너뜀':''):'';}}
 $('startCollection').disabled=isRunning||collectionSubmitting||db?.edition?.status==='confirmed';
 $('newEdition').disabled=isRunning||collectionSubmitting;
 updateSourceToggles();
 const totalRecords=(j.results||[]).reduce((sum,x)=>sum+Number(x.records||0),0);
 const summary=j.state==='finished'?' · 발견 '+totalRecords+'건'+(j.new_edition_links==null?'':' · 회차 신규 연결 '+j.new_edition_links+'건'):'';
 $('collectionState').textContent=collectionError?'수집 요청 확인 필요':({idle:'대기',running:'수집 중',finished:'수집 작업 종료',failed:'수집 작업 오류'}[j.state]||j.state)+' ('+(j.processed||0)+'/'+(j.total||0)+')'+summary;
 $('collectionProgress').max=Math.max(1,j.total||1);$('collectionProgress').value=j.processed||0;
 let html=collectionError?'<p class="error" role="alert">'+esc(collectionError)+'</p>':'';
 let sourceFailure=Boolean(collectionError||j.error);
 if(j.error)html+='<p class="error" role="alert">'+esc(j.error)+'</p>';
 for(const x of j.results||[]){
  const records=Number(x.records||0),official=x.official_total!=null,failed=x.status==='failed';
  const critical=failed?(x.issues||[]):(x.issues||[]).filter(y=>/error|exception|timeout|denied|forbidden|http\s*\d{3}|no article links parsed|selector needs validation|invalid|failed|refused|connection|not found|blocked|확인 필요|까지만 가져왔습니다/i.test(String(y)));
  const warning=failed||critical.length>0||(!official&&records===0&&x.status!=='success');
  if(!x.save_counts&&!official&&!warning)continue;
  const stats=[];
  if(official){stats.push('공식 조회 '+Number(x.official_total)+'건','등록 '+records+'건');}
  else stats.push('발견 '+records+'건');
  if(x.save_counts)stats.push('신규 '+Number(x.save_counts.new||0)+'건','기존 동일 '+Number(x.save_counts.unchanged||0)+'건','변경 '+Number(x.save_counts.changed||0)+'건');
  if(x.cancelled_only)stats.push('취소/취하 제외 '+Number(x.cancelled_only)+'건');if(x.skipped)stats.push('날짜·제목 누락 '+Number(x.skipped)+'건 건너뜀');
  html+='<div class="collection-result-row'+(warning?' has-warning':'')+'"><div class="collection-result-heading"><strong>'+esc(sourceLabel[x.source]||x.source)+'</strong>'+(warning?'<span class="tag '+(failed?'warn':'tag-review')+'">'+(failed?'오류':records===0?'0건 · 확인 필요':'확인 필요')+'</span>':'')+'</div><div class="collection-result-stats">'+stats.map(v=>'<span>'+esc(v)+'</span>').join('')+'</div>';
  if(failed||critical.some(y=>!/까지만 가져왔습니다/.test(String(y))))sourceFailure=true;
  if(critical.length)html+='<ul class="collection-result-issues">'+critical.map(y=>'<li>'+esc(String(y).replace(/No article links parsed on page (\d+); selector needs validation/i,'$1페이지: 기사 링크 미확인 · 마지막 페이지인지 구조 변경인지 확인 필요'))+'</li>').join('')+'</ul>';
  html+='</div>';
 }
 if(sourceFailure&&html)html+='<p class="hint">수집이 안 되면 개발자에게 연락해 확인해 주세요. 새로 추가한 사이트는 범용 목록 수집만 적용되며, 사이트 전용 로직(전용 파서, 기간 파라미터, 분류 기준)은 자동으로 만들어지지 않습니다.</p>';
 $('collectionResults').hidden=!html;
 $('collectionResults').innerHTML=html;
 if(isRunning)collectionWasActive=true;
 if(!isRunning&&collectionWasActive){collectionWasActive=false;load().catch(e=>{$('feedback').textContent=e.message})}
}
async function pollCollection(){
 if(pollBusy||collectionSubmitting)return;
 pollBusy=true;
 const generation=collectionGeneration;
 try{
  const response=await fetch('/api/collection');
  if(!response.ok)return;
  const job=await response.json();
  if(collectionSubmitting||generation!==collectionGeneration)return;
  const marker=approvalJobMarker(job);
  if(completedCollectionMarker&&completedCollectionMarker===marker&&job.edition_id===db?.edition?.id)return;
  completedCollectionMarker=null;
  showCollection(job);
 }catch(err){
  if(!collectionSubmitting&&generation===collectionGeneration)$('collectionState').textContent='상태 조회 오류: '+err.message;
 }finally{pollBusy=false}
}
async function waitCollectionDone(){for(let i=0;i<600;i++){const r=await fetch('/api/collection');if(!r.ok)return null;const j=await r.json();showCollection(j);if(j.state!=='running')return j;await new Promise(res=>setTimeout(res,1500));}return null}
try{const savedLimit=Number(localStorage.getItem('meditip.collect-limit.v1'));if(Number.isInteger(savedLimit)&&savedLimit>=1&&savedLimit<=500)$('colLimit').value=savedLimit}catch(e){}
$('colLimit').addEventListener('change',()=>{const v=Number($('colLimit').value);if(Number.isInteger(v)&&v>=1&&v<=500)try{localStorage.setItem('meditip.collect-limit.v1',String(v))}catch(e){}});
$('startCollection').addEventListener('click',async()=>{
 if(collectionSubmitting||collectionRunning)return;
 const keys=collectSelected(),start=$('colStart').value,end=$('colEnd').value;
 const method=$('colMethod').value,maxRecords=Number($('colLimit').value);
 const invalid=collectInputError(keys,start,end,method,maxRecords);
 if(invalid){collectError(invalid);if(db?.edition&&(start!==db.edition.period_start||end!==db.edition.period_end))$('newEdition').focus();return}
 collectionError='';collectionSubmitting=true;approvalSummaryText='';approvalSummaryMarker='';completedCollectionMarker=null;collectionGeneration++;
 $('startCollection').disabled=true;$('newEdition').disabled=true;
 $('collectionResults').textContent='';$('collectionResults').hidden=true;$('collectionState').textContent='수집 요청 전송 중';
 try{
  const generalOutcomes=[];
  if(keys.length){const result=await api('/api/collect',{sources:keys,start,end,method,max_records:maxRecords,rights_acknowledged:$('mediaRights').checked});showCollection(result);const doneGeneral=await waitCollectionDone();if(doneGeneral?.results)generalOutcomes.push(...doneGeneral.results);}
  const approvalKinds=approvalSelected(),approvalOutcomes=[];let lastApprovalJob=null;
  for(const kind of approvalKinds){try{const r=await api('/api/approval/collect',{kind});showCollection(r);const done=await waitCollectionDone();if(done){lastApprovalJob=done;if(done.results)approvalOutcomes.push(...done.results);}}catch(err){approvalOutcomes.push({source:'official_live_'+kind,status:'failed',records:0,issues:[err.message]});}}
  if(approvalOutcomes.length){const allOutcomes=[...generalOutcomes,...approvalOutcomes];const ok=allOutcomes.filter(x=>x.status!=='failed').length;showCollection({state:ok?'finished':'failed',processed:allOutcomes.length,total:allOutcomes.length,results:allOutcomes,error:ok?null:'모든 수집 조회 실패'});approvalSummaryText=approvalSummary(approvalOutcomes,approvalKinds.length);approvalSummaryMarker=lastApprovalJob?approvalJobMarker(lastApprovalJob):lastApprovalMarker;if(lastApprovalJob){lastApprovalMarker=approvalSummaryMarker;completedCollectionMarker=approvalSummaryMarker;}$('approvalStatus').textContent=approvalSummaryText;}
 }
 catch(err){collectError('실행 오류: '+err.message)}
 finally{collectionSubmitting=false;$('startCollection').disabled=collectionRunning;$('newEdition').disabled=collectionRunning}
});
$('newEdition').addEventListener('click',async()=>{
 const status=$('editionSetupStatus'),start=$('colStart').value,end=$('colEnd').value,id=$('newEditionId').value.trim();
 status.textContent='';if(!start||!end||end<start){status.textContent='시작일과 종료일을 올바르게 지정하세요.';return}if(id&&!/^[0-9A-Za-z_-]{4,72}$/.test(id)){status.textContent='회차 ID는 영문·숫자·-·_ 4~72자만 가능합니다. 회차 제목에는 한글을 사용할 수 있습니다.';return}
 try{const r=await api('/api/edition/new',{start:$('colStart').value,end:$('colEnd').value,target:4,edition_id:$('newEditionId').value.trim()||undefined,title:$('newEditionTitle').value.trim()||undefined});
 detailDirty=false;detailItemId=null;cardDrafts.clear();selectedIds.clear();pageIndex=0;cardIndex=0;publicationDirty=false;lastApprovalMarker='';approvalSummaryText='';approvalSummaryMarker='';completedCollectionMarker=null;collectionGeneration++;clearDrop('approvalFile');clearDrop('aiJsonFile');$('approvalStatus').textContent='';
 $('colStart').value='';$('colEnd').value='';collectionError='';await load();await pollCollection();$('editionSetupStatus').textContent=''}
 catch(err){$('editionSetupStatus').textContent='회차 오류: '+err.message}
});
