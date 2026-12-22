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
     $('templateMessage').textContent='변경 실패: '+err.message;}
});
$('confirmIssue').addEventListener('click',async()=>{if(!db||db.edition.status==='confirmed')return;
 if(!$('finalAck').checked){$('confirmMessage').textContent='수집·내용·미연결 항목 검토 확인을 선택해.';return}
 if(!confirm('이 회차를 확정하면 수정할 수 없어. 현재 HTML과 원본 스냅샷을 고정할까?'))return;
 try{const result=await api('/api/confirm',{confirmed_by:$('confirmedBy').value.trim(),issue_number:$('issueNumber').value.trim(),publication_date:$('publicationDate').value,acknowledged:true});
 publicationDirty=false;$('confirmMessage').textContent='';await load();refreshPreview();}
 catch(e){$('confirmMessage').textContent='확정 오류: '+e.message;}});
