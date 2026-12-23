async function loadSources(){
 const r=await fetch('/api/sources');if(!r.ok)throw Error(uiText("UI_COLLECT_005"));
 const {sources}=await r.json();
 let saved=null;try{saved=JSON.parse(localStorage.getItem('meditip.source-selection.v1')||'null')}catch(e){};const remember=saved?.remember!==false;$('rememberSources').checked=remember;const remembered=remember&&Array.isArray(saved?.keys)?new Set(saved.keys):null;
 sourceCatalog=new Map(sources.map(x=>[x.key,x]));
 for(const x of sources){if(x.label)sourceLabel[x.key]=x.label;}
 $('sourceList').innerHTML=sources.map(x=>'<label><input type="checkbox" data-source="'+esc(x.key)+'" '+((remembered?remembered.has(x.key):x.key==='press')?'checked':'')+'> '+esc((x.group==='mfds'?uiText("UI_COLLECT_006"):uiText("UI_COLLECT_007"))+(x.label||sourceLabel[x.key]||x.key))+'</label>').join('')
  +[['clinical',uiText("UI_COLLECT_008")],['treatment',uiText("UI_COLLECT_009")],['drug',uiText("UI_COLLECT_010")]].map(([k,label])=>'<label><input type="checkbox" data-approval="'+k+'" '+((!remember||!Array.isArray(saved?.approvalKeys)||saved.approvalKeys.includes(k))?'checked':'')+("> "+uiText("UI_LABEL_EXTRA_001")+" · ")+label+'</label>').join('');
 updateSourceToggles();
}
function approvalSelected(){return [...document.querySelectorAll('[data-approval]:checked')].map(x=>x.dataset.approval)}
function rememberSourceSelection(){try{localStorage.setItem('meditip.source-selection.v1',JSON.stringify({remember:$('rememberSources').checked,keys:$('rememberSources').checked?collectSelected():[],approvalKeys:$('rememberSources').checked?approvalSelected():[]}))}catch(e){}}
$('rememberSources').addEventListener('change',rememberSourceSelection);
function collectSelected(){return [...document.querySelectorAll('[data-source]:checked')].map(x=>x.dataset.source)}
function sourceBoxes(group){if(group==='approval')return [...document.querySelectorAll('#sourceList [data-approval]')];return [...document.querySelectorAll('#sourceList [data-source]')].filter(x=>sourceCatalog.get(x.dataset.source)?.group===group)}
function updateSourceToggles(){
 for(const [group,id,label] of [['mfds','toggleMFDS',uiText("UI_COLLECT_011")],['industry','toggleMedia',uiText("UI_COLLECT_012")],['approval','toggleApproval',uiText("UI_COLLECT_013")]]){
  const boxes=sourceBoxes(group),selected=boxes.filter(x=>x.checked).length,all=boxes.length>0&&selected===boxes.length;
  const b=$(id);b.textContent=label+(all?uiText("UI_COLLECT_014"):uiText("UI_COLLECT_015"))+' ('+selected+'/'+boxes.length+')';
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
 $('collectionState').textContent=uiText("UI_COLLECT_016");
 $('collectionResults').hidden=false;
 $('collectionResults').innerHTML='<p class="error" role="alert">'+esc(message)+'</p>';
}
function collectInputError(keys,start,end,mode,maxRecords){
 if(!keys.length&&!approvalSelected().length)return uiText("UI_COLLECT_017");
 if(!db?.edition)return uiText("UI_COLLECT_018");
 if(!start||!end||start>end)return uiText("UI_COLLECT_019");
 if(start!==db.edition.period_start||end!==db.edition.period_end)
  return uiText("UI_COLLECT_020")+start+' ~ '+end+uiText("UI_COLLECT_021")+db.edition.period_start+' ~ '+db.edition.period_end+uiText("UI_COLLECT_022");
 if(mode==='rss')return uiText("RSS_DISABLED");
 if(!validCollectionLimit(maxRecords))return uiText("UI_COLLECT_025");
 if(keys.some(k=>sourceCatalog.get(k)?.group==='industry')&&!$('mediaRights').checked)
  return uiText("UI_COLLECT_026");
 return '';
}
function syncApprovalButtons(){const locked=db?.edition?.status==='confirmed',busy=collectionRunning||collectionSubmitting||lastAi==='running';for(const id of ['importApproval','approvalFile'])$(id).disabled=!db||locked||busy;const zone=$('approvalFile').closest('[data-drop-input]');zone?.classList.toggle('disabled',!!$('approvalFile').disabled)}
function approvalJobMarker(j){return [j.edition_id,j.started_at,j.state,j.approval_kind].join('|')}
function approvalSummary(outs,kindCount){const ok=outs.filter(x=>x.status==='success');const sum=f=>ok.reduce((s,x)=>s+Number(f(x)||0),0);let t=uiText("UI_COLLECT_027")+kindCount+uiText("UI_COLLECT_028")+ok.length+uiText("UI_COLLECT_029")+(outs.length-ok.length);if(ok.length)t+=uiText("UI_COLLECT_030")+sum(x=>x.official_total)+uiText("UI_COLLECT_031")+sum(x=>x.records)+uiText("UI_COLLECT_032")+sum(x=>x.save_counts?.new)+uiText("UI_COLLECT_033")+sum(x=>x.save_counts?.unchanged)+uiText("UI_COLLECT_034")+sum(x=>x.save_counts?.changed)+uiText("UI_COLLECT_035");const skipped=sum(x=>x.skipped);if(skipped)t+=uiText("UI_COLLECT_036")+skipped+uiText("UI_COLLECT_037");return t}

// Existing stored runs may predate the structured message contract.
function collectionIssueText(value){
 const text=String(value||'');
 if(/No article links parsed on page (\d+); selector needs validation/i.test(text))return text.replace(/No article links parsed on page (\d+); selector needs validation/i,uiText("UI_COLLECT_069"));
 if(/No article links parsed|selector needs validation/i.test(text))return uiText("COLLECTION_LEGACY_LINKS_MISSING");
 if(/error|exception|timeout|denied|forbidden|http\s*\d{3}|failed|blocked|refused|connection|not found/i.test(text))return uiText("COLLECTION_FAILED");
 return text;
}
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
  ?uiText("UI_COLLECT_038")+rows.length+uiText("UI_COLLECT_039")+foundTotal+uiText("UI_COLLECT_040")+newTotal+uiText("UI_COLLECT_041")+failedCount+uiText("UI_COLLECT_042")
  :uiText("UI_COLLECT_043");
 el.innerHTML=rows.map(r=>{
  const d=detailOf(r),failed=r.status==='failed',records=Number(r.records_seen||0),sc=d.save_counts||{};
  const stats=[];
  if(d.official_total!=null)stats.push(uiText("UI_COLLECT_044")+Number(d.official_total)+uiText("UI_COLLECT_035"),uiText("UI_COLLECT_045")+records+uiText("UI_COLLECT_035"));
  else stats.push(uiText("UI_COLLECT_046")+records+uiText("UI_COLLECT_035"));
  if(d.in_period_records!=null)stats.push(uiText("UI_SOURCE_IN_PERIOD")+Number(d.in_period_records)+uiText("UI_COLLECT_035"),uiText("UI_SOURCE_UNDATED")+Number(d.undated||0)+uiText("UI_COLLECT_035"));
  stats.push(uiText("UI_COLLECT_047")+Number(sc.new||0)+uiText("UI_COLLECT_035"),uiText("UI_COLLECT_048")+Number(sc.unchanged||0)+uiText("UI_COLLECT_035"),uiText("UI_COLLECT_049")+Number(sc.changed||0)+uiText("UI_COLLECT_035"),uiText("UI_COLLECT_050")+(failed?1:0)+uiText("UI_COLLECT_035"));
  if(d.cancelled_only)stats.push(uiText("UI_COLLECT_051")+Number(d.cancelled_only)+uiText("UI_COLLECT_035"));
  const skipped=Array.isArray(d.skipped)?d.skipped.length:Number(d.skipped||0);
  if(skipped)stats.push((Array.isArray(d.skipped)?uiText("UI_COLLECT_002"):uiText("UI_COLLECT_052"))+skipped+uiText("UI_COLLECT_035")+(Array.isArray(d.skipped)?'':uiText("UI_COLLECT_053")));
  const when=r.finished_at?new Date(r.finished_at):null;
  if(when&&!isNaN(when))stats.push(uiText("UI_COLLECT_054")+when.toLocaleString('ko-KR',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}));
  const issues=Array.isArray(d.issue_details)?d.issue_details.filter(y=>y.severity==='warning').map(y=>y.message):[...(d.error?[d.error]:[]),...(d.issues||[])].filter(y=>failed||/확인 필요|까지만 가져왔습니다|error|exception|timeout|denied|forbidden|http\s*\d{3}|failed|blocked/i.test(String(y)));
  return '<div class="collection-result-row'+(failed?' has-warning':'')+'"><div class="collection-result-heading"><strong>'+esc(r.source_label||sourceLabel[r.source_key]||r.source_key)+'</strong>'
   +(failed?("<span class=\"tag warn\">"+uiText("UI_COLLECT_055")+"</span>"):records===0?("<span class=\"tag tag-review\">"+uiText("UI_COLLECT_056")+"</span>"):'')
   +'</div><div class="collection-result-stats">'+stats.map(v=>'<span>'+esc(v)+'</span>').join('')+'</div>'
   +(issues.length?'<ul class="collection-result-issues">'+issues.map(y=>'<li>'+esc(Array.isArray(d.issue_details)?y:collectionIssueText(y))+'</li>').join('')+'</ul>':'')+'</div>';
 }).join('');
}
function showCollection(j){
 // Never present results from a different edition after creating/switching weeks.
 if(db?.edition && j.edition_id && j.edition_id!==db.edition.id){collectionWasActive=false;j={state:'idle',processed:0,total:0,results:[]}}
 const isRunning=j.state==='running';collectionRunning=isRunning;syncApprovalButtons();
 if(j.approval_kind){const marker=approvalJobMarker(j);if(marker!==lastApprovalMarker){lastApprovalMarker=marker;const outs=j.results||[],out=outs[0];$('approvalStatus').textContent=approvalSummaryText&&marker===approvalSummaryMarker?approvalSummaryText:j.state==='running'?uiText("UI_COLLECT_057"):j.state==='failed'?uiText("UI_COLLECT_058")+(j.error||uiText("UI_COLLECT_059")):j.approval_kind==='all'?approvalSummary(outs,outs.length):out?uiText("UI_COLLECT_044")+out.official_total+uiText("UI_COLLECT_031")+out.records+uiText("UI_COLLECT_032")+(out.save_counts?.new??0)+uiText("UI_COLLECT_033")+(out.save_counts?.unchanged??0)+uiText("UI_COLLECT_034")+(out.save_counts?.changed??0)+uiText("UI_COLLECT_035")+(out.cancelled_only?uiText("UI_COLLECT_060")+out.cancelled_only+uiText("UI_COLLECT_035"):'')+(out.skipped?uiText("UI_COLLECT_036")+out.skipped+uiText("UI_COLLECT_037"):''):'';}}
 $('startCollection').disabled=isRunning||collectionSubmitting||db?.edition?.status==='confirmed';
 $('newEdition').disabled=isRunning||collectionSubmitting;
 updateSourceToggles();
 const totalRecords=(j.results||[]).reduce((sum,x)=>sum+Number(x.records||0),0);
 const summary=j.state==='finished'?uiText("UI_COLLECT_061")+totalRecords+uiText("UI_COLLECT_035")+(j.new_edition_links==null?'':uiText("UI_COLLECT_062")+j.new_edition_links+uiText("UI_COLLECT_035")):'';
 $('collectionState').textContent=collectionError?uiText("UI_COLLECT_016"):({idle:uiText("UI_COLLECT_063"),running:uiText("UI_COLLECT_064"),finished:uiText("UI_COLLECT_065"),failed:uiText("UI_COLLECT_066")}[j.state]||j.state)+' ('+(j.processed||0)+'/'+(j.total||0)+')'+summary;
 $('collectionProgress').max=Math.max(1,j.total||1);$('collectionProgress').value=j.processed||0;
 let html=collectionError?'<p class="error" role="alert">'+esc(collectionError)+'</p>':'';
 let sourceFailure=Boolean(collectionError||j.error);
 if(j.error)html+='<p class="error" role="alert">'+esc(j.error)+'</p>';
 for(const x of j.results||[]){
  const records=Number(x.records||0),official=x.official_total!=null,failed=x.status==='failed';
  const typed=Array.isArray(x.issue_details)?x.issue_details.filter(y=>failed||y.severity==='warning'):null;
  const critical=typed?typed.map(y=>y.message):failed?(x.issues||[]):(x.issues||[]).filter(y=>/error|exception|timeout|denied|forbidden|http\s*\d{3}|no article links parsed|selector needs validation|invalid|failed|refused|connection|not found|blocked|확인 필요|까지만 가져왔습니다/i.test(String(y)));
  const warning=failed||critical.length>0||(!official&&records===0&&x.status!=='success');
  if(!x.save_counts&&!official&&!warning)continue;
  const stats=[];
  if(official){stats.push(uiText("UI_COLLECT_044")+Number(x.official_total)+uiText("UI_COLLECT_035"),uiText("UI_COLLECT_045")+records+uiText("UI_COLLECT_035"));}
  else stats.push(uiText("UI_COLLECT_046")+records+uiText("UI_COLLECT_035"));
  if(x.in_period_records!=null)stats.push(uiText("UI_SOURCE_IN_PERIOD")+Number(x.in_period_records)+uiText("UI_COLLECT_035"),uiText("UI_SOURCE_UNDATED")+Number(x.undated||0)+uiText("UI_COLLECT_035"));
  if(x.save_counts)stats.push(uiText("UI_COLLECT_047")+Number(x.save_counts.new||0)+uiText("UI_COLLECT_035"),uiText("UI_COLLECT_048")+Number(x.save_counts.unchanged||0)+uiText("UI_COLLECT_035"),uiText("UI_COLLECT_049")+Number(x.save_counts.changed||0)+uiText("UI_COLLECT_035"));
  if(x.cancelled_only)stats.push(uiText("UI_COLLECT_051")+Number(x.cancelled_only)+uiText("UI_COLLECT_035"));if(x.skipped)stats.push(uiText("UI_COLLECT_052")+Number(x.skipped)+uiText("UI_COLLECT_037"));
  html+='<div class="collection-result-row'+(warning?' has-warning':'')+'"><div class="collection-result-heading"><strong>'+esc(sourceLabel[x.source]||x.source)+'</strong>'+(warning?'<span class="tag '+(failed?'warn':'tag-review')+'">'+(failed?uiText("UI_COLLECT_055"):records===0?uiText("UI_COLLECT_067"):uiText("UI_COLLECT_068"))+'</span>':'')+'</div><div class="collection-result-stats">'+stats.map(v=>'<span>'+esc(v)+'</span>').join('')+'</div>';
  if(failed||(typed?typed.some(y=>y.code!=='COLLECTION_LIMIT_REACHED'):critical.some(y=>!/까지만 가져왔습니다/.test(String(y)))))sourceFailure=true;
  if(critical.length)html+='<ul class="collection-result-issues">'+critical.map(y=>'<li>'+esc(typed?y:collectionIssueText(y))+'</li>').join('')+'</ul>';
  html+='</div>';
 }
 if(sourceFailure&&html)html+=("<p class=\"hint\">"+uiText("UI_COLLECT_070")+"</p>");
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
  if(!collectionSubmitting&&generation===collectionGeneration)$('collectionState').textContent=uiText("UI_COLLECT_071")+uiText("NETWORK_ERROR");
 }finally{pollBusy=false}
}
async function waitCollectionDone(){for(let i=0;i<600;i++){const r=await fetch('/api/collection');if(!r.ok)return null;const j=await r.json();showCollection(j);if(j.state!=='running')return j;await new Promise(res=>setTimeout(res,1500));}return null}
// The old v1 key was saved unconditionally; only an explicit opt-in belongs to v2.
const COLLECT_LIMIT_PREFERENCE = 'meditip.collect-limit.v2';
function validCollectionLimit(value){
 const field=$('colLimit');
 return Number.isInteger(value)&&value>=Number(field.min)&&value<=Number(field.max);
}
function restoreCollectionLimit(){
 try{
  const saved=Number(localStorage.getItem(COLLECT_LIMIT_PREFERENCE));
  if(validCollectionLimit(saved)){
   $('colLimit').value=String(saved);
   $('rememberCollectLimit').checked=true;
  }
 }catch(e){/* Storage can be unavailable; use the server-rendered default. */}
}
function rememberCollectionLimit(){
 try{
  if(!$('rememberCollectLimit').checked){
   localStorage.removeItem(COLLECT_LIMIT_PREFERENCE);
   return;
  }
  const value=Number($('colLimit').value);
  if(validCollectionLimit(value))localStorage.setItem(COLLECT_LIMIT_PREFERENCE,String(value));
 }catch(e){/* Collection remains usable even when the browser blocks storage. */}
}
restoreCollectionLimit();
$('colLimit').addEventListener('change',rememberCollectionLimit);
$('rememberCollectLimit').addEventListener('change',rememberCollectionLimit);
$('startCollection').addEventListener('click',async()=>{
 if(collectionSubmitting||collectionRunning)return;
 const keys=collectSelected(),start=$('colStart').value,end=$('colEnd').value;
 const method=$('colMethod').value,maxRecords=Number($('colLimit').value);
 const invalid=collectInputError(keys,start,end,method,maxRecords);
 if(invalid){collectError(invalid);if(db?.edition&&(start!==db.edition.period_start||end!==db.edition.period_end))$('newEdition').focus();return}
 collectionError='';collectionSubmitting=true;approvalSummaryText='';approvalSummaryMarker='';completedCollectionMarker=null;collectionGeneration++;
 $('startCollection').disabled=true;$('newEdition').disabled=true;
 $('collectionResults').textContent='';$('collectionResults').hidden=true;$('collectionState').textContent=uiText("UI_COLLECT_072");
 try{
  const generalOutcomes=[];
  if(keys.length){const result=await api('/api/collect',{sources:keys,start,end,method,max_records:maxRecords,rights_acknowledged:$('mediaRights').checked});showCollection(result);const doneGeneral=await waitCollectionDone();if(doneGeneral?.results)generalOutcomes.push(...doneGeneral.results);}
  const approvalKinds=approvalSelected(),approvalOutcomes=[];let lastApprovalJob=null;
  for(const kind of approvalKinds){try{const r=await api('/api/approval/collect',{kind});showCollection(r);const done=await waitCollectionDone();if(done){lastApprovalJob=done;if(done.results)approvalOutcomes.push(...done.results);}}catch(err){approvalOutcomes.push({source:'official_live_'+kind,status:'failed',records:0,issues:[err.message]});}}
  if(approvalOutcomes.length){const allOutcomes=[...generalOutcomes,...approvalOutcomes];const ok=allOutcomes.filter(x=>x.status!=='failed').length;showCollection({state:ok?'finished':'failed',processed:allOutcomes.length,total:allOutcomes.length,results:allOutcomes,error:ok?null:uiText("UI_COLLECT_073")});approvalSummaryText=approvalSummary(approvalOutcomes,approvalKinds.length);approvalSummaryMarker=lastApprovalJob?approvalJobMarker(lastApprovalJob):lastApprovalMarker;if(lastApprovalJob){lastApprovalMarker=approvalSummaryMarker;completedCollectionMarker=approvalSummaryMarker;}$('approvalStatus').textContent=approvalSummaryText;}
 }
 catch(err){collectError(uiText("UI_COLLECT_074")+err.message)}
 finally{collectionSubmitting=false;$('startCollection').disabled=collectionRunning;$('newEdition').disabled=collectionRunning}
});
$('newEdition').addEventListener('click',async()=>{
 const status=$('editionSetupStatus'),start=$('colStart').value,end=$('colEnd').value,id=$('newEditionId').value.trim();
 status.textContent='';if(!start||!end||end<start){status.textContent=uiText("UI_COLLECT_075");return}if(id&&!/^[0-9A-Za-z_-]{4,72}$/.test(id)){status.textContent=uiText("UI_COLLECT_076");return}
 try{const r=await api('/api/edition/new',{start:$('colStart').value,end:$('colEnd').value,target:4,edition_id:$('newEditionId').value.trim()||undefined,title:$('newEditionTitle').value.trim()||undefined});
 detailDirty=false;detailItemId=null;cardDrafts.clear();selectedIds.clear();pageIndex=0;cardIndex=0;publicationDirty=false;lastApprovalMarker='';approvalSummaryText='';approvalSummaryMarker='';completedCollectionMarker=null;collectionGeneration++;clearDrop('approvalFile');clearDrop('aiJsonFile');$('approvalStatus').textContent='';
 $('colStart').value='';$('colEnd').value='';collectionError='';await load();await pollCollection();$('editionSetupStatus').textContent=''}
 catch(err){$('editionSetupStatus').textContent=uiText("UI_COLLECT_077")+err.message}
});
