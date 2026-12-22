let editionCatalog=[];
async function loadEditionPicker(){const r=await fetch('/api/editions');if(!r.ok)return;const x=await r.json();editionCatalog=x.editions||[];checkIssueNumberDuplicate();
 $('editionPicker').innerHTML=x.editions.map(e=>'<option value="'+esc(e.id)+'" '+(e.id===x.active?'selected':'')+'>'+esc((e.issue_number?uiText("UI_LIBRARY_001")+e.issue_number+uiText("UI_LIBRARY_002"):'')+e.title+' · '+(e.status==='confirmed'?uiText("UI_LIBRARY_003"):uiText("UI_LIBRARY_004")))+'</option>').join('')}

function coverForEdition(e){const raw=String((e&& (e.period_start||e.publication_date||e.confirmed_at||e.created_at))||'');const m=raw.match(/^(\d{4})-(\d{2})-(\d{2})/);if(!m)return{month:'01',week:'01',src:'assets/covers/month-01-week-01.svg',alt:uiText("UI_LIBRARY_005")};const y=+m[1],mo=+m[2],d=+m[3];const offset=(new Date(Date.UTC(y,mo-1,1)).getUTCDay()+6)%7;const week=(Math.floor((offset+d-1)/7)%4)+1;const mm=String(mo).padStart(2,'0'),ww=String(week).padStart(2,'0');return{month:mm,week:ww,src:'assets/covers/month-'+mm+'-week-'+ww+'.svg',alt:mo+uiText("UI_LIBRARY_006")+week+uiText("UI_LIBRARY_007")}}
async function loadLibrary(){
 const q=$('librarySearch').value.trim(),status=$('libraryStatus').value;
 $('libraryMessage').textContent=uiText("UI_LIBRARY_008");
 try{
  const params=new URLSearchParams({status,q,page:String(libraryPageNumber)});
  const res=await fetch('/api/library?'+params.toString());const data=await res.json();
  if(!res.ok)throw Error(data.error||uiText("UI_LIBRARY_009"));
  $('libraryMessage').textContent=data.total+uiText("UI_LIBRARY_010")+(status==='confirmed'?uiText("UI_LIBRARY_011"):status==='draft'?uiText("UI_LIBRARY_004"):uiText("UI_LIBRARY_012"));
  $('libraryPageInfo').textContent=data.page+' / '+data.pages+uiText("UI_LIBRARY_013");
  $('libraryPrev').disabled=data.page<=1;$('libraryNext').disabled=data.page>=data.pages;
  $('libraryGrid').innerHTML=data.items.map(e=>{
   const badge=e.status==='confirmed'?uiText("UI_LIBRARY_011"):uiText("UI_LIBRARY_014");
   const issue=e.issue_number?uiText("UI_LIBRARY_001")+esc(e.issue_number)+uiText("UI_LIBRARY_015"):uiText("UI_LIBRARY_016");
   const dateText=e.period_start&&e.period_end?esc(e.period_start)+' ~ '+esc(e.period_end):esc((e.confirmed_at||e.created_at||'').slice(0,10));
   const cover=coverForEdition(e);
   const htmlUrl='/api/library/html?edition_id='+encodeURIComponent(e.id);
   const open=e.status==='confirmed'?'<a class="button primary" target="_blank" rel="noopener noreferrer" href="'+htmlUrl+("\">"+uiText("UI_LABEL_EXTRA_002")+"</a><a class=\"button\" href=\"")+htmlUrl+("&download=1\">HTML "+uiText("UI_LABEL_EXTRA_003")+"</a>"):
       '<button type="button" data-resume-edition="'+esc(e.id)+("\">"+uiText("UI_LABEL_EXTRA_004")+"</button>");
   return '<article class="library-card"><div class="library-cover-slot" data-cover-month="'+cover.month+'" data-cover-week="'+cover.week+'"><img src="'+cover.src+'" alt="'+esc(cover.alt)+'" loading="lazy"></div>'+
    '<div class="library-card-info"><p class="library-issue">'+issue+'</p><h4>'+esc(e.title)+'</h4>'+
    '<p class="library-date">'+dateText+'</p><p><span class="library-badge">'+esc(badge)+'</span></p>'+
    '<div class="actions">'+open+'</div></div></article>';
  }).join('')||("<p class=\"muted library-empty\">"+uiText("UI_LIBRARY_017")+"</p>");
 }catch(err){$('libraryMessage').textContent=uiText("UI_LIBRARY_018")+err.message;$('libraryGrid').innerHTML=''}
}
async function switchToEdition(id){
 if(!id||!db||id===db.edition.id)return true;
 if(detailDirty&&!confirm(uiText("UI_LIBRARY_019")))return false;
 await api('/api/edition/select',{edition_id:id});
 detailDirty=false;detailItemId=null;cardDrafts.clear();selectedIds.clear();pageIndex=0;cardIndex=0;publicationDirty=false;lastApprovalMarker='';approvalSummaryText='';approvalSummaryMarker='';completedCollectionMarker=null;collectionGeneration++;clearDrop('approvalFile');clearDrop('aiJsonFile');$('approvalStatus').textContent='';
 $('colStart').value='';$('colEnd').value='';await load();refreshPreview();return true;
}
$('librarySearchButton').addEventListener('click',()=>{libraryPageNumber=1;loadLibrary()});
$('librarySearch').addEventListener('keydown',e=>{if(e.key==='Enter'){libraryPageNumber=1;loadLibrary()}});
$('libraryStatus').addEventListener('change',()=>{libraryPageNumber=1;loadLibrary()});
$('libraryPrev').addEventListener('click',()=>{if(libraryPageNumber>1){libraryPageNumber--;loadLibrary()}});
$('libraryNext').addEventListener('click',()=>{libraryPageNumber++;loadLibrary()});
$('libraryGrid').addEventListener('click',async e=>{const btn=e.target.closest('[data-resume-edition]');if(!btn)return;
 try{if(await switchToEdition(btn.dataset.resumeEdition))openView('edit')}catch(err){$('libraryMessage').textContent=err.message}});
$('openEditionDialog').addEventListener('click',()=>{$('editionDialog').showModal()});
$('closeEditionDialog').addEventListener('click',()=>{$('editionDialog').close()});
$('applyEditionSwitch').addEventListener('click',async()=>{
 try{if(await switchToEdition($('editionPicker').value)){$('editionDialog').close();loadLibrary()}}catch(err){alert(err.message)}
});
