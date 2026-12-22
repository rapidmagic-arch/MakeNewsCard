$('runAi').addEventListener('click',async()=>{const ids=industryRows().map(x=>x.id);
 if(!ids.length){$('aiJobStatus').textContent=uiText("UI_REVIEW_001");return}
 if(!confirm(ids.length+uiText("UI_REVIEW_002")))return;
 try{await api('/api/ai/review',{ids});lastAi='running';$('runAi').disabled=true;$('aiJobStatus').textContent=uiText("UI_REVIEW_003")+ids.length+uiText("UI_COLLECT_035")}
 catch(e){$('aiJobStatus').textContent=e.message}});
let lastAi='idle';async function pollAiJob(){try{const r=await fetch('/api/ai/job');if(!r.ok)return;let j=await r.json();
 if(db?.edition&&j.edition_id&&j.edition_id!==db.edition.id)j={state:'idle'};
 $('aiJobStatus').textContent=j.state==='running'?uiText("UI_REVIEW_004")+j.total+uiText("UI_COLLECT_035"):j.state==='failed'?uiText("UI_REVIEW_005")+j.error:j.state==='finished'?'':(!aiReady?uiText("UI_REVIEW_006"):'');
 if(lastAi!==j.state&&j.state==='finished')await load();lastAi=j.state;$('runAi').disabled=!aiReady||db?.edition?.status==='confirmed'||j.state==='running';syncApprovalButtons();}catch(e){}}
