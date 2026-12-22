const titles={library:'뉴스레터 보관함',collect:'자료 수집',edit:'기사 검토·편집',preview:'미리보기·확정',settings:'환경설정'};
function openView(name){if(!titles[name])return;
 if(name!=='edit'&&detailDirty&&!confirm('저장하지 않은 기사 편집 내용이 있어. 이동할까?'))return;
 if(name!=='edit'){detailDirty=false;detailItemId=null;document.body.classList.remove('drawer-open');$('detailBackdrop').hidden=true;$('detailPanel').classList.remove('is-open');}
 document.querySelectorAll('.view-panel').forEach(x=>x.hidden=x.id!=='view-'+name);
 document.querySelectorAll('.nav-item').forEach(x=>x.setAttribute('aria-current',x.dataset.view===name?'page':'false'));
 $('pageHeading').textContent=titles[name];
 $('headerEdition').hidden=!(db&&['collect','edit','preview'].includes(name));$('openEditionDialog').hidden=!(name==='edit'||name==='preview');$('openDraftSetup').hidden=!(db?.edition?.status==='confirmed'&&['edit','preview'].includes(name));if(name==='library')loadLibrary();
 if(name==='edit'&&db)render();if(name==='preview')refreshPreview();if(name==='settings')loadSettings().catch(e=>{$('settingAi').textContent=e.message});}
document.querySelectorAll('[data-view],[data-go]').forEach(x=>x.addEventListener('click',()=>openView(x.dataset.view||x.dataset.go)));

function updateEditionState(){if(!db)return;const ed=db.edition;
 const activeView=document.querySelector('.nav-item[aria-current="page"]')?.dataset.view;
 const locked=ed.status==='confirmed';const idLabel=ed.issue_number?'제'+ed.issue_number+'호':ed.title;
 $('headerEdition').textContent=idLabel+' · '+(locked?'확정 · 읽기 전용':'편집 가능 · 초안');$('headerEdition').classList.toggle('locked-edition',locked);$('headerEdition').hidden=!['collect','edit','preview'].includes(activeView);$('openDraftSetup').hidden=!(locked&&['edit','preview'].includes(activeView));
 $('finalState').textContent=ed.status==='confirmed'?'확정본 · '+(ed.confirmed_at||''):'초안';
 syncSnapshotDownload(locked);
 $('templateChoice').value=ed.template_id||'classic';
 $('templateChoice').disabled=ed.status==='confirmed';
 $('templateMessage').textContent=ed.status==='confirmed'?'확정된 템플릿 · 변경 불가':'';
 $('confirmIssue').disabled=ed.status==='confirmed';$('runAi').disabled=ed.status==='confirmed'||!aiReady||lastAi==='running';$('issueNumber').disabled=ed.status==='confirmed';
 $('startCollection').disabled=ed.status==='confirmed'||collectionRunning;updateSourceToggles();
 $('newEdition').disabled=collectionRunning;
 $('confirmedBy').disabled=locked;$('finalAck').disabled=locked;if(locked)$('confirmedBy').value=ed.confirmed_by||'';
}
$('openDraftSetup').addEventListener('click',()=>{if(!db)return;openView('collect');$('colStart').value=db.edition.period_start;$('colEnd').value=db.edition.period_end;$('newEditionId').value='draft-'+Date.now();$('newEditionTitle').value='';$('newEditionId').focus()});
