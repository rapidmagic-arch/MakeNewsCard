function refreshPreview(){$('newsletterPreview').src='/preview/html?refresh='+Date.now()}
$('reloadPreview').addEventListener('click',refreshPreview);
$('templateChoice').addEventListener('change',async()=>{
 const chosen=$('templateChoice').value;
 if(!db||db.edition.status==='confirmed')return;
 try{await api('/api/edition/template',{template_id:chosen});
     db.edition.template_id=chosen;
     $('templateMessage').textContent='';
     refreshPreview();}
 catch(err){$('templateChoice').value=db.edition.template_id||'classic';
     $('templateMessage').textContent=uiText("UI_PREVIEW_001")+err.message;}
});
$('confirmIssue').addEventListener('click',async()=>{if(!db||db.edition.status==='confirmed')return;
 if(!$('finalAck').checked){$('confirmMessage').textContent=uiText("UI_PREVIEW_002");return}
 if(!confirm(uiText("UI_PREVIEW_003")))return;
 try{const result=await api('/api/confirm',{confirmed_by:$('confirmedBy').value.trim(),issue_number:$('issueNumber').value.trim(),publication_date:$('publicationDate').value,acknowledged:true});
 publicationDirty=false;$('confirmMessage').textContent='';await load();refreshPreview();}
 catch(e){$('confirmMessage').textContent=uiText("UI_PREVIEW_004")+e.message;}});
