$('runAi').addEventListener('click',async()=>{const ids=industryRows().map(x=>x.id);
 if(!ids.length){$('aiJobStatus').textContent='후보가 없어.';return}
 if(!confirm(ids.length+'건을 OpenAI API에 보내 분류 제안을 받을까? API 비용이 발생할 수 있어.'))return;
 try{await api('/api/ai/review',{ids});lastAi='running';$('runAi').disabled=true;$('aiJobStatus').textContent='GPT 분석 중 · '+ids.length+'건'}
 catch(e){$('aiJobStatus').textContent=e.message}});
let lastAi='idle';async function pollAiJob(){try{const r=await fetch('/api/ai/job');if(!r.ok)return;let j=await r.json();
 if(db?.edition&&j.edition_id&&j.edition_id!==db.edition.id)j={state:'idle'};
 $('aiJobStatus').textContent=j.state==='running'?'GPT 분석 진행 중 · '+j.total+'건':j.state==='failed'?'GPT 분석 실패 · '+j.error:j.state==='finished'?'':(!aiReady?'API 미연결':'');
 if(lastAi!==j.state&&j.state==='finished')await load();lastAi=j.state;$('runAi').disabled=!aiReady||db?.edition?.status==='confirmed'||j.state==='running';syncApprovalButtons();}catch(e){}}
