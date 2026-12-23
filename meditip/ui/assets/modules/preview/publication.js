async function savePublication(){await api('/api/edition/publication',{issue_number:$('issueNumber').value.trim(),publication_date:$('publicationDate').value});publicationDirty=false;await load();refreshPreview()}
$('savePublication').addEventListener('click',async()=>{try{await savePublication();$('confirmMessage').textContent=''}catch(err){$('confirmMessage').textContent=err.message}});
