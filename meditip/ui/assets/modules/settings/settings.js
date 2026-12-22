function renderReviewGroups(){
 $('reviewGroupList').innerHTML=reviewGroups.map(g=>'<div class="review-group-row"><div><strong>'+esc(g.label)+'</strong><small>발행 분야 '+esc(sectionLabel[g.target_section]||g.target_section)+' · '+(g.recommend?'추천 후보':'추가 검토')+'</small><p>'+esc(g.keywords.join(', '))+'</p></div><div class="actions"><button data-group-edit="'+esc(g.id)+'">수정</button><button data-group-delete="'+esc(g.id)+'">삭제</button></div></div>').join('')||'';
 const chosen=$('reviewGroup').value;
 $('reviewGroup').innerHTML='<option value="all">전체 그룹</option>'+reviewGroups.map(g=>'<option value="'+esc(g.id)+'">'+esc(g.label)+'</option>').join('');
 $('reviewGroup').value=reviewGroups.some(g=>g.id===chosen)?chosen:'all';
 if(db)render();
}
function clearReviewGroupForm(){editingReviewGroupId=null;$('reviewGroupFormHeading').textContent='추천 그룹 추가';$('reviewGroupName').value='';$('reviewGroupTerms').value='';$('reviewGroupSection').value='industry.policy';$('reviewGroupRecommend').checked=true}
$('cancelReviewGroup').addEventListener('click',clearReviewGroupForm);
$('reviewGroupList').addEventListener('click',async e=>{
 const edit=e.target.closest('[data-group-edit]'),del=e.target.closest('[data-group-delete]');if(!edit&&!del)return;
 const id=(edit||del).dataset[edit?'groupEdit':'groupDelete'],group=reviewGroups.find(g=>g.id===id);if(!group)return;
 if(edit){editingReviewGroupId=id;$('reviewGroupFormHeading').textContent='추천 그룹 수정';$('reviewGroupName').value=group.label;$('reviewGroupTerms').value=group.keywords.join(', ');$('reviewGroupSection').value=group.target_section;$('reviewGroupRecommend').checked=group.recommend;$('reviewGroupName').focus();return}
 if(!confirm('추천 그룹 '+group.label+'을 삭제할까? 저장된 원본·사용자 선택은 유지되며, 재분류 후 새 규칙이 적용돼.'))return;
 try{const r=await api('/api/review-groups/delete',{id});reviewGroups=r.groups;renderReviewGroups();clearReviewGroupForm();$('reviewGroupStatus').textContent='현재 회차 반영은 재분류 후';}catch(err){$('reviewGroupStatus').textContent=err.message}
});
$('saveReviewGroup').addEventListener('click',async()=>{
 const terms=$('reviewGroupTerms').value.split(/[,\n]+/).map(x=>x.trim()).filter(Boolean);
 try{const r=await api('/api/review-groups/save',{...(editingReviewGroupId?{id:editingReviewGroupId}:{}),label:$('reviewGroupName').value.trim(),target_section:$('reviewGroupSection').value,keywords:terms,recommend:$('reviewGroupRecommend').checked});reviewGroups=r.groups;renderReviewGroups();clearReviewGroupForm();$('reviewGroupStatus').textContent='현재 회차 반영은 재분류 후';}catch(err){$('reviewGroupStatus').textContent=err.message}
});
$('refreshReviewGroups').addEventListener('click',async()=>{
 if(!db||db.edition.status==='confirmed'){$('reviewGroupStatus').textContent='확정된 회차는 재분류할 수 없어.';return}
 try{const r=await api('/api/review-groups/recalculate',{});$('reviewGroupStatus').textContent='';await load();}catch(err){$('reviewGroupStatus').textContent=err.message}
});
const brandFields={contact_name:'brandContact',phone:'brandPhone',email:'brandEmail',address:'brandAddress',website:'brandWebsite'};
let brandingDirty=false,defaultContact=null;
for(const id of Object.values(brandFields))$(id).addEventListener('input',()=>{brandingDirty=true});
function showBranding(data){if(data.default_contact||data.sample_contact)defaultContact=data.default_contact||data.sample_contact;$('restoreSampleContact').disabled=!defaultContact;if(!brandingDirty)for(const [key,id] of Object.entries(brandFields))$(id).value=data[key]||'';$('brandingImages').textContent='로고: '+(data.logo_custom?'사용자 이미지':'기본 텍스트')+' · 상단 배너: '+(data.banner_custom?'사용자 이미지':'MVP 이미지')+' · 하단 배너: '+(data.footer_custom?'사용자 이미지':'MVP 이미지')}
$('restoreSampleContact').addEventListener('click',()=>{if(!defaultContact)return;for(const [key,id] of Object.entries(brandFields))$(id).value=defaultContact[key]||'';brandingDirty=true;$('brandingStatus').textContent='발행 환경 저장 시 적용'});
$('saveDefaultContact').addEventListener('click',async()=>{const button=$('saveDefaultContact');button.disabled=true;try{const payload=Object.fromEntries(Object.entries(brandFields).map(([k,id])=>[k,$(id).value.trim()]));const r=await api('/api/branding/default-contact',payload);defaultContact=r.default_contact;$('brandingStatus').textContent='발행 설정은 별도 저장'}catch(e){$('brandingStatus').textContent=e.message}finally{button.disabled=false}});
function readBrandImage(file){return new Promise((resolve,reject)=>{if(!file||file.size>1000000){reject(Error('1MB 이하 PNG/JPEG 이미지를 선택하세요.'));return}const mime=/\.png$/i.test(file.name)?'image/png':/\.jpe?g$/i.test(file.name)?'image/jpeg':file.type;if(!['image/jpeg','image/png'].includes(mime)){reject(Error('PNG/JPEG만 등록할 수 있습니다.'));return}const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=()=>reject(Error('이미지 읽기 실패'));reader.readAsDataURL(new Blob([file],{type:mime}))})}
$('saveBranding').addEventListener('click',async()=>{$('saveBranding').disabled=true;$('brandingStatus').textContent='저장 중';try{const payload=Object.fromEntries(Object.entries(brandFields).map(([k,id])=>[k,$(id).value.trim()]));for(const [key,fileId,resetId] of [['logo','brandLogo','resetLogo'],['banner','brandBanner','resetBanner'],['footer','brandFooter','resetFooter']]){if($(resetId).checked&&$(fileId).files.length)throw Error('이미지 선택과 기본 복원을 동시에 지정할 수 없습니다.');if($(resetId).checked)payload[key]='';else if($(fileId).files.length)payload[key]=await readBrandImage($(fileId).files[0])}const res=await api('/api/branding/save',payload);brandingDirty=false;showBranding(res.branding);for(const id of ['brandLogo','brandBanner','brandFooter'])clearDrop(id);for(const id of ['resetLogo','resetBanner','resetFooter'])$(id).checked=false;$('brandingStatus').textContent=''}catch(err){$('brandingStatus').textContent=err.message}finally{$('saveBranding').disabled=false}});
$('openManagedFiles').addEventListener('click',async()=>{try{await api('/api/files/open',{});$('managedFilesStatus').textContent='창이 보이지 않으면 경로를 복사해 직접 열어 주세요.'}catch(e){$('managedFilesStatus').textContent=e.message}});
$('copyManagedPath').addEventListener('click',async()=>{const path=$('managedFilesPath').textContent;try{await navigator.clipboard.writeText(path);$('managedFilesStatus').textContent='탐색기 주소창에 붙여넣으세요.'}catch(e){const range=document.createRange();range.selectNodeContents($('managedFilesPath'));window.getSelection().removeAllRanges();window.getSelection().addRange(range);$('managedFilesStatus').textContent='Ctrl+C로 복사하세요.'}});
async function loadSettings(){const r=await fetch('/api/settings');if(!r.ok)throw Error('설정 조회 실패');const j=await r.json();
 const paginationLabel={'server_period_page':'서버 기간 조건 + page','page_param':'page 파라미터','load_more_page':'더보기 data-page','offset_num_start':'num_start 오프셋','official_total_page':'공식 총건수 기준 page'};const parseLabel={'mfds_board_link_or_onclick':'게시판 목록 링크·onclick 행','generic_article_link':'범용 기사 링크 목록','medicaltimes_card':'메디칼타임즈 전용 카드','approval_table':'공식 조회 표'};
 $('settingSources').innerHTML=j.sources.map(s=>{const desc=[paginationLabel[s.pagination],parseLabel[s.parse]].filter(Boolean).join(' · ');const name=esc(s.group==='mfds'?'식약처':'언론')+' · '+esc(s.label||sourceLabel[s.key]||s.key);return '<div class="source-url-row"><span class="source-url-name">'+name+'</span>'+(desc?'<span class="help-wrap"><button type="button" class="help-btn" aria-label="'+name+' 수집 방식 도움말" aria-expanded="false">?</button><span class="help-tip" role="tooltip">'+esc(desc)+'</span></span>':'')+'<input type="url" data-source-url="'+esc(s.key)+'" value="'+esc(s.url)+'" aria-label="'+esc(s.key)+' 주소"><button type="button" data-source-save="'+esc(s.key)+'">저장</button><button type="button" data-source-delete="'+esc(s.key)+'">삭제</button></div>'}).join('')
  +'<div class="source-url-row"><select id="newSourceGroup" aria-label="새 수집원 구분"><option value="industry">언론</option><option value="mfds">식약처</option></select><input type="text" id="newSourceName" placeholder="새 수집원 이름" maxlength="60"><input type="url" id="newSourceUrl" placeholder="https://..."><button type="button" id="addSource">수집원 추가</button></div>'
   +'<p class="hint">새로 추가한 사이트는 범용 목록 수집만 적용됩니다. 사이트 전용 로직(전용 파서, 기간 파라미터, 분류 기준)은 자동으로 만들어지지 않으며, 자바스크립트로 목록이 그려지거나 날짜 형식이 특이한 사이트는 수집이 제한될 수 있습니다. 수집이 안 되면 개발자에게 연락해 확인해 주세요.</p>'
  +'<p class="status" id="sourceUrlStatus" role="status"></p>';
 reviewGroups=j.review_groups||[];renderReviewGroups();showBranding(j.branding||{});
 $('managedFilesPath').textContent=j.managed_files?.root||'관리 경로 미확인';$('openManagedFiles').disabled=!j.managed_files?.can_open;$('copyManagedPath').disabled=!j.managed_files?.root;
 const ds=j.directsend||{};$('dsEnabled').checked=Boolean(ds.enabled);$('dsUsername').value=ds.username||'';$('dsSenderName').value=ds.sender_name||'';$('dsSender').value=ds.sender||'';$('dsApiKey').value='';$('dsApiKey').placeholder=ds.key_configured?('저장됨 '+ds.key_masked+' · 바꾸려면 새 키 입력'):'발급받은 API 키 입력';$('dsStatus').textContent=(ds.enabled?'사용 중':'미사용')+' · '+(ds.key_configured?'API 키 저장됨':'API 키 미설정');
 aiReady=Boolean(j.ai_api_available);
 $('runAi').disabled=!aiReady||db?.edition?.status==='confirmed'||lastAi==='running';
 $('settingAi').textContent=aiReady?'OPENAI_API_KEY 연결됨 · 유료 API 분석 가능':'OPENAI_API_KEY 미설정';
 if(!aiReady)$('aiJobStatus').textContent='API 미연결';}
