/* Read-only by default; all settings mutations pass the server-side administrator gate. */
const sourceOptions = {
 parse: [
  ['generic_article_link','UI_SOURCE_ARTICLE_LINK','UI_SOURCE_ARTICLE_LINK_HELP'],
  ['mfds_board_link_or_onclick','UI_SOURCE_BOARD_LINK','UI_SOURCE_BOARD_LINK_HELP'],
  ['medicaltimes_card','UI_SOURCE_CARD','UI_SOURCE_CARD_HELP']
 ],
 pagination: [
  ['page_param','UI_SOURCE_PAGE','UI_SOURCE_PAGE_HELP'],
  ['offset_num_start','UI_SOURCE_OFFSET','UI_SOURCE_OFFSET_HELP'],
  ['load_more_page','UI_SOURCE_MORE','UI_SOURCE_MORE_HELP'],
  ['server_period_page','UI_SOURCE_PERIOD','UI_SOURCE_PERIOD_HELP']
 ],
 date_strategy: [
  ['structured_or_context','UI_SOURCE_DATE_LIST','UI_SOURCE_DATE_LIST_HELP'],
  ['mfds_row_date','UI_SOURCE_DATE_LAST','UI_SOURCE_DATE_LAST_HELP'],
  ['trailing_datetime','UI_SOURCE_DATE_TRAILING','UI_SOURCE_DATE_TRAILING_HELP'],
  ['dedicated_list_date','UI_SOURCE_DATE_SELECTOR','UI_SOURCE_DATE_SELECTOR_HELP']
 ]
};
const sourceFieldLabels = {parse:'UI_SOURCE_ARTICLE',pagination:'UI_SOURCE_PAGING',date_strategy:'UI_SOURCE_DATE'};
let sourceRows = [], sourceLock = {configured:false, enabled:false}, sourceConfigPath = '';
let sourceDrafts = new Map(), sourceOpened = new Set(), sourceAdvanced = new Set(), sourceNotice = '';
let sourceSaving = false;
const NEW_SOURCE = '__new__';
function initialSource(group='industry'){
 return {key:NEW_SOURCE,group,label:'',url:'',
  parse:group==='mfds'?'mfds_board_link_or_onclick':'generic_article_link',
  pagination:group==='mfds'?'server_period_page':'page_param',
  date_strategy:group==='mfds'?'mfds_row_date':'structured_or_context',
  page_start:1,offset_step:'',date_selector:'',list_selector:'',link_selector:'',
  read_timeout:15,first_page_timeout:15,page_delay:0.3};
}
function sourceValue(key){
 if(sourceDrafts.has(key))return sourceDrafts.get(key);
 if(key===NEW_SOURCE)return initialSource();
 return sourceRows.find(s=>s.key===key);
}
function sourceOptionLabel(field,value){
 const found=sourceOptions[field].find(option=>option[0]===value);
 return found?uiText(found[1]):uiText("UI_SOURCE_UNCONFIGURED");
}
function sourceDisabled(){return sourceLock.enabled&&!sourceSaving?'':' disabled'}
function sourceInput(key,field,label,value,attrs=''){
 const id='source-'+key+'-'+field;
 return '<div class="source-field"><label for="'+esc(id)+'">'+esc(uiText(label))+'</label>'+
  '<input id="'+esc(id)+'" data-source-key="'+esc(key)+'" data-source-field="'+esc(field)+'" value="'+esc(value??'')+'" '+attrs+sourceDisabled()+'></div>';
}
function sourceSelect(key,field,value){
 const id='source-'+key+'-'+field;
 return '<div class="source-field"><label for="'+esc(id)+'">'+esc(uiText(sourceFieldLabels[field]))+'</label><div class="source-select-row">'+
 '<select id="'+esc(id)+'" data-source-key="'+esc(key)+'" data-source-field="'+esc(field)+'"'+sourceDisabled()+'>'+
 sourceOptions[field].map(([v,label])=>'<option value="'+esc(v)+'"'+(v===value?' selected':'')+'>'+esc(uiText(label))+'</option>').join('')+'</select>'+
 '<button type="button" class="help-btn" data-source-help="'+esc(field)+'" data-source-key="'+esc(key)+'" aria-label="'+esc(uiText(sourceFieldLabels[field])+' '+uiText("UI_SOURCE_HELP"))+'" aria-haspopup="dialog" aria-controls="sourceStrategyHelp">?</button></div></div>';
}
function sourceExtra(s){
 const key=s.key;let html='';
 if(s.pagination==='page_param'){
  const start=String(s.page_start??1);
  html+='<div class="source-extra"><div class="source-field"><label for="source-'+esc(key)+'-page_start">'+esc(uiText("UI_SOURCE_FIRST_PAGE"))+'</label>'+
   '<select id="source-'+esc(key)+'-page_start" data-source-key="'+esc(key)+'" data-source-field="page_start"'+sourceDisabled()+'><option value="0"'+(start==='0'?' selected':'')+'>0</option><option value="1"'+(start==='1'?' selected':'')+'>1</option></select></div></div>';
 }
 if(s.pagination==='offset_num_start'){
  html+='<div class="source-extra"><div class="source-extra-grid"><div class="source-field"><label>'+esc(uiText("UI_SOURCE_FIRST_PAGE"))+'</label><input value="0" readonly aria-label="'+esc(uiText("UI_SOURCE_FIRST_PAGE"))+'"></div>'+
   sourceInput(key,'offset_step','UI_SOURCE_OFFSET_STEP',s.offset_step??'','type="number" min="1" max="10000" step="1" placeholder="'+esc(uiText("UI_SOURCE_SAMPLE_STEP"))+'"')+'</div><div class="source-sequence" data-source-sequence="'+esc(key)+'"></div></div>';
 }
 if(s.date_strategy==='dedicated_list_date'){
  html+='<div class="source-extra">'+sourceInput(key,'date_selector','UI_SOURCE_CSS_DATE',s.date_selector??'','type="text" maxlength="200" placeholder=".published-at"')+'</div>';
 }
 return html;
}
function sourceAdvancedFields(s){
 const key=s.key;
 return '<details class="source-advanced" data-source-advanced="'+esc(key)+'"'+(sourceAdvanced.has(key)?' open':'')+'><summary>'+esc(uiText("UI_SOURCE_ADVANCED"))+'</summary><div class="source-extra">'+
  '<div class="source-extra-grid">'+
  sourceInput(key,'list_selector','UI_SOURCE_LIST_SELECTOR',s.list_selector??'','type="text" maxlength="200" placeholder=".news-list li"')+
  sourceInput(key,'link_selector','UI_SOURCE_LINK_SELECTOR',s.link_selector??'','type="text" maxlength="200" placeholder="h2 a"')+
  '</div><div class="source-extra-grid source-timing-grid">'+
  sourceInput(key,'read_timeout','UI_SOURCE_READ_TIMEOUT',s.read_timeout??15,'type="number" min="5" max="120" step="1" placeholder="15"')+
  sourceInput(key,'first_page_timeout','UI_SOURCE_FIRST_TIMEOUT',s.first_page_timeout??15,'type="number" min="5" max="120" step="1" placeholder="40"')+
  sourceInput(key,'page_delay','UI_SOURCE_DELAY',s.page_delay??0.3,'type="number" min="0.3" max="30" step="0.1" placeholder="0.3"')+
  '</div><p class="hint">'+esc(uiText("UI_SOURCE_ADVANCED_HINT"))+'</p></div></details>';
}
function sourceStrategies(s){
 return '<div class="source-strategy-grid source-strategy-options">'+Object.keys(sourceOptions).map(k=>sourceSelect(s.key,k,s[k])).join('')+'</div>'+sourceExtra(s)+sourceAdvancedFields(s);
}
function sourceCard(row){
 const s=sourceValue(row.key);const key=s.key, label=esc(row.label||row.key);
 const summary=Object.keys(sourceOptions).map(k=>'<span>'+esc(sourceOptionLabel(k,s[k]))+'</span>').join('');
 return '<details class="source-card" data-source-card="'+esc(key)+'"'+(sourceOpened.has(key)?' open':'')+'><summary><span class="source-name">'+label+'</span><span class="source-group">'+esc(uiText(row.group==='mfds'?'UI_COLLECT_011':'UI_COLLECT_012'))+'</span><span class="source-strategy-summary">'+summary+'</span></summary>'+
 '<div class="source-detail"><div class="source-url-field">'+sourceInput(key,'url','UI_SOURCE_URL',s.url,'type="url" data-source-url="'+esc(key)+'"')+'</div>'+sourceStrategies(s)+
 '<div class="source-row-actions"><button type="button" data-source-delete="'+esc(key)+'"'+sourceDisabled()+'>'+esc(uiText("UI_LABEL_EXTRA_020"))+'</button><button class="primary" type="button" data-source-save="'+esc(key)+'"'+sourceDisabled()+'>'+esc(uiText("UI_LABEL_EXTRA_018"))+'</button></div></div></details>';
}
function sourceNewCard(){
 const s=sourceValue(NEW_SOURCE);
 return '<details class="source-card source-new" data-source-card="'+NEW_SOURCE+'"'+(sourceOpened.has(NEW_SOURCE)?' open':'')+'><summary><span class="source-name">＋ '+esc(uiText("UI_SOURCE_ADD"))+'</span></summary><div class="source-detail"><div class="source-strategy-grid">'+
 '<div class="source-field"><label for="newSourceGroup">'+esc(uiText("UI_SETTINGS_045"))+'</label><select id="newSourceGroup" data-source-key="'+NEW_SOURCE+'" data-source-field="group"'+sourceDisabled()+'><option value="industry"'+(s.group==='industry'?' selected':'')+'>'+esc(uiText("UI_COLLECT_012"))+'</option><option value="mfds"'+(s.group==='mfds'?' selected':'')+'>'+esc(uiText("UI_COLLECT_011"))+'</option></select></div>'+
 sourceInput(NEW_SOURCE,'label','UI_SOURCE_SITE_NAME',s.label,'type="text" maxlength="60" placeholder="'+esc(uiText("UI_SOURCE_SAMPLE_NAME"))+'"')+
 sourceInput(NEW_SOURCE,'url','UI_SOURCE_URL',s.url,'type="url" placeholder="https://example.org/news?page=1"')+'</div>'+
 sourceStrategies(s)+'<div class="source-row-actions"><button type="button" class="primary" id="addSource"'+sourceDisabled()+'>'+esc(uiText("UI_SETTINGS_047"))+'</button></div></div></details>';
}
function rememberSourceOpen(){
 const root=$('settingSources');if(!root)return;
 sourceOpened=new Set([...root.querySelectorAll('[data-source-card][open]')].map(e=>e.dataset.sourceCard));
 sourceAdvanced=new Set([...root.querySelectorAll('[data-source-advanced][open]')].map(e=>e.dataset.sourceAdvanced));
}
function updateSourceSequences(){
 document.querySelectorAll('[data-source-sequence]').forEach(el=>{
  const s=sourceValue(el.dataset.sourceSequence);const n=Number(s?.offset_step);
  el.textContent=Number.isSafeInteger(n)&&n>0?uiText("UI_SOURCE_PAGE_EXAMPLE")+' 0 → '+n+' → '+(2*n)+' → '+(3*n):uiText("UI_SOURCE_SAMPLE_STEP");
 });
}
function renderSourceCards(preserve=true){
 if(preserve)rememberSourceOpen();
 const unlocked=sourceLock.enabled;
 const icon='<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="'+(unlocked?'M8 11V7a4 4 0 018 0':'M8 11V7a4 4 0 018 0v4')+'"/></svg>';
 const status=uiText(unlocked?"UI_SOURCE_UNLOCKED":(sourceLock.configured?"UI_SOURCE_LOCKED":"UI_SOURCE_INITIAL_LOCKED"));
 $('settingSources').innerHTML='<div class="source-lock-bar"><span>'+esc(uiText("UI_SOURCE_MANAGEMENT"))+'</span><div class="source-lock-control"><span class="status">'+esc(status)+'</span><button class="source-lock-btn" type="button" id="sourceEditLock" title="'+esc(uiText("UI_SOURCE_LOCK_ACTION"))+'" aria-label="'+esc(uiText("UI_SOURCE_LOCK_ACTION"))+'"'+(sourceSaving?' disabled':'')+'>'+icon+'</button></div></div>'+
 sourceRows.map(sourceCard).join('')+sourceNewCard()+
 '<p class="hint">'+esc(uiText("UI_SETTINGS_048"))+'</p><p class="hint">'+esc(uiText("UI_SOURCE_SAVE_PATH"))+' '+esc(sourceConfigPath||'config/sources.yaml')+'</p><p class="status" id="sourceUrlStatus" role="status">'+esc(sourceNotice)+'</p>';
 updateSourceSequences();
}
function renderSourceSettings(j){
 rememberSourceOpen();
 sourceRows=j.sources||[];
 sourceConfigPath=j.source_config_path||'config/sources.yaml';
 sourceLock=j.source_lock||{configured:false,enabled:false};
 if(!sourceLock.enabled)sourceDrafts.clear();
 renderSourceCards(false);
}
function sourcePayload(key){
 const s=sourceValue(key);
 const p={key:s.key,group:s.group,name:s.label?.trim(),url:s.url?.trim(),parse:s.parse,pagination:s.pagination,date_strategy:s.date_strategy,list_selector:s.list_selector||'',link_selector:s.link_selector||'',
 read_timeout:Number(s.read_timeout??15),first_page_timeout:Number(s.first_page_timeout??15),page_delay:Number(s.page_delay??0.3)};
 if(s.pagination==='page_param')p.page_start=Number(s.page_start??1);
 if(s.pagination==='offset_num_start')p.offset_step=Number(s.offset_step);
 if(s.date_strategy==='dedicated_list_date')p.date_selector=s.date_selector||'';
 return p;
}
function updateSourceField(e){
 const input=e.target.closest('[data-source-field]');if(!input||!sourceLock.enabled)return;
 const key=input.dataset.sourceKey, field=input.dataset.sourceField;const s={...sourceValue(key)};
 s[field]=input.value;
 if(field==='group'&&key===NEW_SOURCE){
  const defaults=initialSource(input.value);
  s.parse=defaults.parse;s.pagination=defaults.pagination;s.date_strategy=defaults.date_strategy;
 }
 sourceDrafts.set(key,s);
 if(input.tagName==='SELECT'&&e.type==='change')renderSourceCards();
 else if(field==='offset_step')updateSourceSequences();
}
$('settingSources').addEventListener('input',updateSourceField);
$('settingSources').addEventListener('change',updateSourceField);
function openSourceHelp(key,field){
 const s=sourceValue(key);
 $('sourceStrategyHelpTitle').textContent=uiText(sourceFieldLabels[field])+' '+uiText("UI_SOURCE_HELP");
 $('sourceStrategyHelpList').innerHTML=sourceOptions[field].map(([v,label,help])=>'<div class="source-help-item'+(v===s[field]?' selected':'')+'"><strong>'+esc(uiText(label))+(v===s[field]?' <span class="source-current">'+esc(uiText("UI_SOURCE_CURRENT"))+'</span>':'')+'</strong><p>'+esc(uiText(help))+'</p></div>').join('');
 $('sourceStrategyHelp').showModal();
}
function openSourcePin(){
 $('sourcePinTitle').textContent=uiText(sourceLock.configured?(sourceLock.enabled?"UI_SOURCE_PIN_LOCK":"UI_SOURCE_PIN_UNLOCK"):"UI_SOURCE_PIN_CREATE");
 $('sourcePinNotice').textContent=uiText(sourceLock.configured?"UI_SOURCE_PIN_ENTER":"UI_SOURCE_PIN_FIRST");
 $('sourcePin').value='';$('sourcePinConfirm').value='';$('sourcePinError').textContent='';
 $('sourcePinConfirmRow').hidden=sourceLock.configured;
 $('sourcePinConfirm').required=!sourceLock.configured;
 $('sourcePin').autocomplete=sourceLock.configured?'current-password':'new-password';
 $('sourcePinDialog').showModal();$('sourcePin').focus();
}
$('sourcePinDialog').addEventListener('close',()=>{$('sourcePin').value='';$('sourcePinConfirm').value='';$('sourcePinError').textContent='';});
$('sourcePinForm').addEventListener('submit',async e=>{
 e.preventDefault();
 const action=sourceLock.configured?'toggle':'setup';
 const pin=$('sourcePin').value, confirmPin=$('sourcePinConfirm').value;
 const btn=$('sourcePinSubmit');btn.disabled=true;
 try{
  const r=await api('/api/settings/sources/lock',{action,pin,confirm_pin:confirmPin});
  sourceLock=r.source_lock;
  if(!sourceLock.enabled){sourceDrafts.clear();}
  $('sourcePinDialog').close();
  sourceNotice=uiText(sourceLock.enabled?"UI_SOURCE_UNLOCKED":"UI_SOURCE_LOCKED");
  renderSourceCards();
 }catch(err){$('sourcePinError').textContent=err.message;}
 finally{btn.disabled=false;}
});
$('settingSources').addEventListener('click',async e=>{
 const help=e.target.closest('[data-source-help]');
 if(help){openSourceHelp(help.dataset.sourceKey,help.dataset.sourceHelp);return;}
 if(e.target.closest('#sourceEditLock')){openSourcePin();return;}
 if(!sourceLock.enabled||sourceSaving)return;
 const del=e.target.closest('[data-source-delete]'), save=e.target.closest('[data-source-save]'), add=e.target.closest('#addSource');
 if(!del&&!save&&!add)return;
 const key=del?.dataset.sourceDelete||save?.dataset.sourceSave||NEW_SOURCE;
 if(del&&!confirm(uiText("UI_SETTINGS_054")))return;
 if(add&&!confirm(uiText("UI_SETTINGS_055")))return;
 try{
  sourceSaving=true;
  sourceNotice=uiText("UI_SOURCE_SAVING");
  renderSourceCards();
  const r=await api('/api/settings/sources/'+(del?'delete':add?'add':'save'),del?{key}:sourcePayload(key));
  const previous=new Set(sourceRows.map(s=>s.key));
  sourceDrafts.delete(key);
  sourceRows=r.sources||sourceRows;
  rememberSourceOpen();
  if(add){
   const created=sourceRows.find(s=>!previous.has(s.key));
   sourceOpened.delete(NEW_SOURCE);if(created)sourceOpened.add(created.key);
  }
  if(del)sourceOpened.delete(key);
  sourceNotice=uiText("UI_SOURCE_SAVED");
  await loadSources();
 }catch(err){sourceNotice=err.message;}
 finally{sourceSaving=false;renderSourceCards(false);}
});
$('sourcePinCancel').addEventListener('click',()=>$('sourcePinDialog').close());
