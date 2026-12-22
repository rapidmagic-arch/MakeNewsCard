const titles={library:uiText("UI_SHARED_017"),collect:uiText("UI_SHARED_018"),edit:uiText("UI_SHARED_042"),preview:uiText("UI_REVIEW_037"),settings:uiText("UI_SHARED_020")};
function openView(name){if(!titles[name])return;
 if(name!=='edit'&&detailDirty&&!confirm(uiText("UI_SHARED_043")))return;
 if(name!=='edit'){detailDirty=false;detailItemId=null;document.body.classList.remove('drawer-open');$('detailBackdrop').hidden=true;$('detailPanel').classList.remove('is-open');}
 document.querySelectorAll('.view-panel').forEach(x=>x.hidden=x.id!=='view-'+name);
 document.querySelectorAll('.nav-item').forEach(x=>x.setAttribute('aria-current',x.dataset.view===name?'page':'false'));
 $('pageHeading').textContent=titles[name];
 $('headerEdition').hidden=!(db&&['collect','edit','preview'].includes(name));$('openEditionDialog').hidden=!(name==='edit'||name==='preview');$('openDraftSetup').hidden=!(db?.edition?.status==='confirmed'&&['edit','preview'].includes(name));if(name==='library')loadLibrary();
 if(name==='edit'&&db)render();if(name==='preview')refreshPreview();if(name==='settings')loadSettings().catch(e=>{$('settingAi').textContent=e.message});}
document.querySelectorAll('[data-view],[data-go]').forEach(x=>x.addEventListener('click',()=>openView(x.dataset.view||x.dataset.go)));

function updateEditionState(){if(!db)return;const ed=db.edition;
 const activeView=document.querySelector('.nav-item[aria-current="page"]')?.dataset.view;
 const locked=ed.status==='confirmed';const idLabel=ed.issue_number?uiText("UI_LIBRARY_001")+ed.issue_number+uiText("UI_LIBRARY_015"):ed.title;
 $('headerEdition').textContent=idLabel+' · '+(locked?uiText("UI_SHARED_044"):uiText("UI_SHARED_045"));$('headerEdition').classList.toggle('locked-edition',locked);$('headerEdition').hidden=!['collect','edit','preview'].includes(activeView);$('openDraftSetup').hidden=!(locked&&['edit','preview'].includes(activeView));
 $('finalState').textContent=ed.status==='confirmed'?uiText("UI_SHARED_046")+(ed.confirmed_at||''):uiText("UI_LIBRARY_004");
 syncSnapshotDownload(locked);
 $('templateChoice').value=ed.template_id||'classic';
 $('templateChoice').disabled=ed.status==='confirmed';
 $('templateMessage').textContent=ed.status==='confirmed'?uiText("UI_SHARED_047"):'';
 $('newsletterSend').disabled=!locked;
 $('confirmIssue').disabled=ed.status==='confirmed';$('runAi').disabled=ed.status==='confirmed'||!aiReady||lastAi==='running';$('issueNumber').disabled=ed.status==='confirmed';
 $('startCollection').disabled=ed.status==='confirmed'||collectionRunning;updateSourceToggles();
 $('newEdition').disabled=collectionRunning;
 $('confirmedBy').disabled=locked;$('finalAck').disabled=locked;if(locked)$('confirmedBy').value=ed.confirmed_by||'';
}
$('openDraftSetup').addEventListener('click',()=>{if(!db)return;openView('collect');$('colStart').value=db.edition.period_start;$('colEnd').value=db.edition.period_end;$('newEditionId').value='draft-'+Date.now();$('newEditionTitle').value='';$('newEditionId').focus()});
