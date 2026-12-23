function renderReviewGroups(){
 $('reviewGroupList').innerHTML=reviewGroups.map(g=>'<div class="review-group-row"><div><strong>'+esc(g.label)+("</strong>"+"<small>"+uiText("UI_SETTINGS_010"))+esc(sectionLabel[g.target_section]||g.target_section)+' · '+(g.recommend?uiText("UI_SETTINGS_011"):uiText("UI_REVIEW_018"))+'</small><p>'+esc(g.keywords.join(', '))+'</p></div><div class="actions"><button data-group-edit="'+esc(g.id)+("\">"+uiText("UI_LABEL_EXTRA_019")+"</button><button data-group-delete=\"")+esc(g.id)+("\">"+uiText("UI_LABEL_EXTRA_020")+"</button></div></div>")).join('')||'';
 const chosen=$('reviewGroup').value;
 $('reviewGroup').innerHTML=("<option value=\"all\">"+uiText("UI_SETTINGS_012")+"</option>")+reviewGroups.map(g=>'<option value="'+esc(g.id)+'">'+esc(g.label)+'</option>').join('');
 $('reviewGroup').value=reviewGroups.some(g=>g.id===chosen)?chosen:'all';
 if(db)render();
}
function clearReviewGroupForm(){editingReviewGroupId=null;$('reviewGroupFormHeading').textContent=uiText("UI_SETTINGS_013");$('reviewGroupName').value='';$('reviewGroupTerms').value='';$('reviewGroupSection').value='industry.policy';$('reviewGroupRecommend').checked=true}
$('cancelReviewGroup').addEventListener('click',clearReviewGroupForm);
$('reviewGroupList').addEventListener('click',async e=>{
 const edit=e.target.closest('[data-group-edit]'),del=e.target.closest('[data-group-delete]');if(!edit&&!del)return;
 const id=(edit||del).dataset[edit?'groupEdit':'groupDelete'],group=reviewGroups.find(g=>g.id===id);if(!group)return;
 if(edit){editingReviewGroupId=id;$('reviewGroupFormHeading').textContent=uiText("UI_SETTINGS_014");$('reviewGroupName').value=group.label;$('reviewGroupTerms').value=group.keywords.join(', ');$('reviewGroupSection').value=group.target_section;$('reviewGroupRecommend').checked=group.recommend;$('reviewGroupName').focus();return}
 if(!confirm(uiText("UI_SETTINGS_015")+group.label+uiText("UI_SETTINGS_016")))return;
 try{const r=await api('/api/review-groups/delete',{id});reviewGroups=r.groups;renderReviewGroups();clearReviewGroupForm();$('reviewGroupStatus').textContent=uiText("UI_SETTINGS_017");}catch(err){$('reviewGroupStatus').textContent=err.message}
});
$('saveReviewGroup').addEventListener('click',async()=>{
 const terms=$('reviewGroupTerms').value.split(/[,\n]+/).map(x=>x.trim()).filter(Boolean);
 try{const r=await api('/api/review-groups/save',{...(editingReviewGroupId?{id:editingReviewGroupId}:{}),label:$('reviewGroupName').value.trim(),target_section:$('reviewGroupSection').value,keywords:terms,recommend:$('reviewGroupRecommend').checked});reviewGroups=r.groups;renderReviewGroups();clearReviewGroupForm();$('reviewGroupStatus').textContent=uiText("UI_SETTINGS_017");}catch(err){$('reviewGroupStatus').textContent=err.message}
});
$('refreshReviewGroups').addEventListener('click',async()=>{
 if(!db||db.edition.status==='confirmed'){$('reviewGroupStatus').textContent=uiText("UI_SETTINGS_018");return}
 try{const r=await api('/api/review-groups/recalculate',{});$('reviewGroupStatus').textContent='';await load();}catch(err){$('reviewGroupStatus').textContent=err.message}
});
const brandFields={contact_name:'brandContact',phone:'brandPhone',email:'brandEmail',address:'brandAddress',website:'brandWebsite'};
let brandingDirty=false,defaultContact=null;
for(const id of Object.values(brandFields))$(id).addEventListener('input',()=>{brandingDirty=true});
function showBranding(data){if(data.default_contact||data.sample_contact)defaultContact=data.default_contact||data.sample_contact;$('restoreSampleContact').disabled=!defaultContact;if(!brandingDirty)for(const [key,id] of Object.entries(brandFields))$(id).value=data[key]||'';$('brandingImages').textContent=uiText("UI_SETTINGS_019")+(data.logo_custom?uiText("UI_SETTINGS_020"):uiText("UI_SETTINGS_021"))+uiText("UI_SETTINGS_022")+(data.banner_custom?uiText("UI_SETTINGS_020"):uiText("UI_SETTINGS_023"))+uiText("UI_SETTINGS_024")+(data.footer_custom?uiText("UI_SETTINGS_020"):uiText("UI_SETTINGS_023"))}
$('restoreSampleContact').addEventListener('click',()=>{if(!defaultContact)return;for(const [key,id] of Object.entries(brandFields))$(id).value=defaultContact[key]||'';brandingDirty=true;$('brandingStatus').textContent=uiText("UI_SETTINGS_025")});
$('saveDefaultContact').addEventListener('click',async()=>{const button=$('saveDefaultContact');button.disabled=true;try{const payload=Object.fromEntries(Object.entries(brandFields).map(([k,id])=>[k,$(id).value.trim()]));const r=await api('/api/branding/default-contact',payload);defaultContact=r.default_contact;$('brandingStatus').textContent=uiText("UI_SETTINGS_026")}catch(e){$('brandingStatus').textContent=e.message}finally{button.disabled=false}});
function readBrandImage(file){return new Promise((resolve,reject)=>{if(!file||file.size>1000000){reject(Error(uiText("UI_SETTINGS_027")));return}const mime=/\.png$/i.test(file.name)?'image/png':/\.jpe?g$/i.test(file.name)?'image/jpeg':file.type;if(!['image/jpeg','image/png'].includes(mime)){reject(Error(uiText("UI_SETTINGS_028")));return}const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=()=>reject(Error(uiText("UI_SETTINGS_029")));reader.readAsDataURL(new Blob([file],{type:mime}))})}
$('saveBranding').addEventListener('click',async()=>{$('saveBranding').disabled=true;$('brandingStatus').textContent=uiText("UI_SETTINGS_030");try{const payload=Object.fromEntries(Object.entries(brandFields).map(([k,id])=>[k,$(id).value.trim()]));for(const [key,fileId,resetId] of [['logo','brandLogo','resetLogo'],['banner','brandBanner','resetBanner'],['footer','brandFooter','resetFooter']]){if($(resetId).checked&&$(fileId).files.length)throw Error(uiText("UI_SETTINGS_031"));if($(resetId).checked)payload[key]='';else if($(fileId).files.length)payload[key]=await readBrandImage($(fileId).files[0])}const res=await api('/api/branding/save',payload);brandingDirty=false;showBranding(res.branding);for(const id of ['brandLogo','brandBanner','brandFooter'])clearDrop(id);for(const id of ['resetLogo','resetBanner','resetFooter'])$(id).checked=false;$('brandingStatus').textContent=''}catch(err){$('brandingStatus').textContent=err.message}finally{$('saveBranding').disabled=false}});
$('openManagedFiles').addEventListener('click',async()=>{try{await api('/api/files/open',{});$('managedFilesStatus').textContent=uiText("UI_SETTINGS_032")}catch(e){$('managedFilesStatus').textContent=e.message}});
$('copyManagedPath').addEventListener('click',async()=>{const path=$('managedFilesPath').textContent;try{await navigator.clipboard.writeText(path);$('managedFilesStatus').textContent=uiText("UI_SETTINGS_033")}catch(e){const range=document.createRange();range.selectNodeContents($('managedFilesPath'));window.getSelection().removeAllRanges();window.getSelection().addRange(range);$('managedFilesStatus').textContent=uiText("UI_SETTINGS_034")}});
async function loadSettings(){const r=await fetch('/api/settings');if(!r.ok)throw Error(uiText("UI_SETTINGS_035"));const j=await r.json();
 renderSourceSettings(j);
 reviewGroups=j.review_groups||[];renderReviewGroups();showBranding(j.branding||{});
 $('managedFilesPath').textContent=j.managed_files?.root||uiText("UI_SETTINGS_049");$('openManagedFiles').disabled=!j.managed_files?.can_open;$('copyManagedPath').disabled=!j.managed_files?.root;
 const ds=j.directsend||{};$('dsEnabled').checked=Boolean(ds.enabled);$('dsUsername').value=ds.username||'';$('dsSenderName').value=ds.sender_name||'';$('dsSender').value=ds.sender||'';$('dsApiKey').value='';$('dsApiKey').placeholder=ds.key_configured?(uiText("UI_SETTINGS_003")+ds.key_masked+uiText("UI_SETTINGS_004")):uiText("UI_SETTINGS_005");$('dsStatus').textContent=(ds.enabled?uiText("UI_SETTINGS_006"):uiText("UI_SETTINGS_007"))+' · '+(ds.key_configured?uiText("UI_SETTINGS_050"):uiText("UI_SETTINGS_051"));
 syncMailSettings(ds);
 aiReady=Boolean(j.ai_api_available);
 $('runAi').disabled=!aiReady||db?.edition?.status==='confirmed'||lastAi==='running';
 $('settingAi').textContent=aiReady?uiText("UI_SETTINGS_052"):uiText("UI_SETTINGS_053");
 if(!aiReady)$('aiJobStatus').textContent=uiText("UI_REVIEW_006");}
