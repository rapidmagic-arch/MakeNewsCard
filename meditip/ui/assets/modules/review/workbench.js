function render(){
 if(!db)return;
 renderCompany();
 const locked=db.edition.status==='confirmed';if(locked)selectedIds.clear();
 const all=db.items, top=ordered(), q=$('search').value.trim().toLowerCase(),g=$('group').value,sf=industryKind,rg=$('reviewGroup').value,quality=$('qualityFilter').value;
 for(const id of [...selectedIds])if(!all.some(x=>x.id===id&&x.source_group==='industry'))selectedIds.delete(id);
 $('stats').innerHTML='<div class="stat"><b>'+all.length+("</b>"+"<small>"+uiText("UI_REVIEW_058")+"</small>"+"</div>"+"<div class=\"stat\">"+"<b>")+all.filter(x=>x.include_detail).length+("</b>"+"<small>"+uiText("UI_REVIEW_059")+"</small>"+"</div>"+"<div class=\"stat\">"+"<b>")+top.length+("</b>"+"<small>"+uiText("UI_REVIEW_060")+"</small>"+"</div>");
 $('editionScope').textContent=uiText("UI_REVIEW_061")+(db.undated_count||0)+uiText("UI_REVIEW_062")+(db.out_of_period_count||0)+uiText("UI_COLLECT_035");$('editionScope').hidden=!(db.undated_count||db.out_of_period_count);
 $('target').value=db.edition.top_target;
 const outputIds=new Set(db.top_output_ids||[]), outputKnown=Array.isArray(db.top_output_ids);
 const media=all.filter(x=>x.source_group==='industry'), analysed=media.filter(hasAi);
 $('previewTopState').innerHTML=outputKnown
  ?'<div class="stat preview-top-card is-output"><b>'+outputIds.size+(uiText("UI_COLLECT_035")+"</b>"+"<small>"+uiText("UI_REVIEW_063")+"</small>"+"</div>")
   +'<div class="stat preview-top-card"><b>'+top.length+(uiText("UI_COLLECT_035")+"</b>"+"<small>"+uiText("UI_REVIEW_060")+"</small>"+"</div>")
   +'<div class="stat preview-top-card is-cap"><b>'+db.edition.top_target+(uiText("UI_COLLECT_035")+"</b>"+"<small>"+uiText("UI_REVIEW_064")+"</small>"+"</div>")
  :("<div class=\"stat preview-top-card\">"+"<b>"+uiText("UI_REVIEW_065")+"</b>"+"<small>"+uiText("UI_REVIEW_066")+"</small>"+"</div>");
 const emptyNotes=[];
 if(media.length&&!media.some(x=>x.include_detail))emptyNotes.push(uiText("UI_REVIEW_067")+media.length+uiText("UI_REVIEW_068"));
 if(outputKnown&&outputIds.size===0)emptyNotes.push(uiText("UI_REVIEW_069"));
 if(!all.some(x=>x.include_detail))emptyNotes.push(uiText("UI_REVIEW_070"));
 if(!all.some(x=>['clinical','treatment','drug'].includes(x.source_group)&&x.include_detail))emptyNotes.push(uiText("UI_REVIEW_071"));
 $('previewEmptyState').hidden=!emptyNotes.length;
 $('previewEmptyState').innerHTML=emptyNotes.length?("<strong>"+uiText("UI_REVIEW_072")+"</strong>"+"<ul>")+emptyNotes.map(note=>'<li>'+esc(note)+'</li>').join('')+'</ul>':'';
 const counts={recommended:all.filter(x=>reviewStatus(x)==='recommended').length,review:all.filter(x=>reviewStatus(x)==='review').length,institutional:all.filter(x=>reviewStatus(x)==='institutional').length,company:all.filter(x=>reviewStatus(x)==='company').length,included:all.filter(x=>x.include_detail).length};
 for(const button of document.querySelectorAll('[data-queue]')){
   const key=button.dataset.queue;button.setAttribute('aria-selected',String(queueKind===key));
   button.textContent={recommended:uiText("UI_REVIEW_073"),review:uiText("UI_REVIEW_074"),institutional:uiText("UI_REVIEW_075"),company:uiText("UI_REVIEW_076"),included:uiText("UI_REVIEW_077")}[key]+' '+counts[key];
 }
 $('queueTabGuide').textContent={recommended:uiText("UI_REVIEW_078"),review:uiText("UI_REVIEW_079"),institutional:uiText("UI_REVIEW_080"),company:uiText("UI_REVIEW_081"),included:uiText("UI_REVIEW_082")}[queueKind];
 renderReviewProcess(counts,top,analysed,media);
 const labels={medicaltimes:uiText("UI_REVIEW_083"),title:uiText("UI_REVIEW_021"),date:uiText("UI_REVIEW_084"),period:uiText("UI_REVIEW_022"),proposal:uiText("UI_REVIEW_085"),publication:uiText("UI_REVIEW_086")};
 for(const opt of $('qualityFilter').options)if(labels[opt.value])opt.textContent=labels[opt.value]+' '+all.filter(x=>qualityMatch(x,opt.value)).length+uiText("UI_COLLECT_035");
 renderFriendlyTabs(all);
 let view=all.filter(x=>queueMatch(x)&&(queueKind!=='institutional'||institutionalKind==='all'||x.section===institutionalKind)&&qualityMatch(x,quality)&&(g==='all'||x.source_group===g)
   &&(!['recommended','review'].includes(queueKind)||sf==='all'||(x.source_group==='industry'&&industrySectionOf(x)===sf))
    &&(rg==='all'||(x.source_group==='industry'&&x.rule_group_id===rg))
   &&(!q||(x.title+' '+(x.summary_source||'')+' '+x.source_key).toLowerCase().includes(q)));
 if(queueKind==='company'){const ranks=new Map(companyRows().map((x,i)=>[x.id,i]));view.sort((a,b)=>(ranks.get(a.id)??999999)-(ranks.get(b.id)??999999));}
 if(queueKind==='included'){const ranks=new Map(top.map((x,i)=>[x.id,i]));view.sort((a,b)=>(ranks.get(a.id)??999999)-(ranks.get(b.id)??999999));}
 const pages=Math.max(1,Math.ceil(view.length/PAGE_SIZE));pageIndex=Math.max(0,Math.min(pageIndex,pages-1));
 if(cardMode){cardIndex=Math.max(0,Math.min(cardIndex,view.length-1));const cardPage=Math.floor(cardIndex/PAGE_SIZE);if(cardPage!==pageIndex){selectedIds.clear();pageIndex=cardPage;}}
 currentPageRows=view.slice(pageIndex*PAGE_SIZE,(pageIndex+1)*PAGE_SIZE);
 $('pageInfo').textContent=view.length+uiText("UI_REVIEW_087")+(currentPageRows.length?((pageIndex*PAGE_SIZE)+1):0)+'~'+Math.min((pageIndex+1)*PAGE_SIZE,view.length)+uiText("UI_COLLECT_035");
 $('queueTotal').textContent=uiText("UI_REVIEW_088")+view.length+uiText("UI_COLLECT_035");
 $('prevItems').disabled=pageIndex===0;$('nextItems').disabled=pageIndex>=pages-1;
 $('items').innerHTML=currentPageRows.map(x=>{
   const proposal=x.source_group==='industry'?proposedSection(x):x.section;
   const actual=x.section_override||x.section;
   const proposalLabel=sectionLabel[proposal]||proposal;
   const summary=x.summary_source||'';
   return '<article class="queue-row'+(detailItemId===x.id?' active':'')+'" data-id="'+esc(x.id)+'">'+
    '<label class="queue-select" title="'+(locked?uiText("UI_REVIEW_089"):x.source_group!=='industry'?uiText("UI_REVIEW_090"):uiText("UI_REVIEW_091"))+'"><input type="checkbox" data-queue-check="1" '+(selectedIds.has(x.id)?'checked':'')+(locked||x.source_group!=='industry'?' disabled':'')+(" aria-label=\""+uiText("UI_LABEL_EXTRA_013")+"\"></label>")+
    '<button class="queue-open" data-open-id="'+esc(x.id)+'" type="button" title="'+esc(displayTitle(x))+'"><strong class="queue-headline">'+esc(displayTitle(x))+'</strong><small>'+esc(x.published_at||uiText("UI_REVIEW_092"))+' · '+esc(sourceDisplay(x))+uiText("UI_REVIEW_093")+esc(proposalLabel)+uiText("UI_REVIEW_094")+esc(sectionLabel[actual]||actual)+'</small><span class="queue-reason">'+esc(((hasAi(x)?x.ai_reason:x.rule_reason)||'').slice(0,150))+'</span></button>'+
    '<div class="queue-chips">'+articleTags(x)+'</div>'+cardChecks(x)+'</article>'
 }).join('')||("<p class=\"empty-results\">"+uiText("UI_REVIEW_095")+"</p>");
 renderCardGallery(view);
 const pageSelectable=currentPageRows.filter(x=>x.source_group==='industry');
 $('selectVisible').checked=pageSelectable.length>0&&pageSelectable.every(x=>selectedIds.has(x.id));
 $('selectVisible').indeterminate=!$('selectVisible').checked&&pageSelectable.some(x=>selectedIds.has(x.id));
 $('selectVisible').disabled=db.edition.status==='confirmed'||!currentPageRows.some(x=>x.source_group==='industry');
 $('selectedCount').textContent=uiText("UI_REVIEW_096")+selectedIds.size+uiText("UI_COLLECT_035");
 for(const id of ['importAi','aiJsonFile','bulkIncludeSelected','bulkExcludeSelected','saveTarget'])$(id).disabled=locked;$('aiJsonFile').closest('[data-drop-input]')?.classList.toggle('disabled',locked);
 $('runAi').disabled=locked||!aiReady||lastAi==='running';
 $('target').disabled=locked;
 $('bulkIncludeSelected').disabled=locked||!selectedIds.size;
 $('bulkExcludeSelected').disabled=locked||!selectedIds.size;
 const chosen=all.filter(x=>selectedIds.has(x.id));
 $('bulkIncludeSelected').setAttribute('aria-pressed',String(chosen.length>0&&chosen.every(x=>x.include_detail)));
 $('bulkExcludeSelected').setAttribute('aria-pressed',String(chosen.length>0&&chosen.every(x=>!x.include_detail)));
 $('top').innerHTML=top.map((x,i)=>'<div class="rankrow"><span>'+esc(displayTitle(x))+' <small>'+ (!outputKnown?uiText("UI_REVIEW_097"):outputIds.has(x.id)?uiText("UI_REVIEW_098"):uiText("UI_REVIEW_099"))+'</small></span><button data-move="-1" data-id="'+esc(x.id)+'" '+(i===0||locked?'disabled':'')+(" aria-label=\""+uiText("UI_LABEL_EXTRA_014")+"\">↑</button><button data-move=\"1\" data-id=\"")+esc(x.id)+'" '+(i===top.length-1||locked?'disabled':'')+(" aria-label=\""+uiText("UI_LABEL_EXTRA_015")+"\">↓</button><button data-remove-top=\"1\" data-id=\"")+esc(x.id)+'" '+(locked?'disabled':'')+(" aria-label=\"TOP "+uiText("UI_LABEL_EXTRA_016")+"\">×</button></div>")).join('')||("<p class=\"status\">"+uiText("UI_REVIEW_100")+"</p>");
 renderFinalCollection();
 renderDetail();updateEditionState();
}
function renderDetail(){
 const x=db?.items.find(x=>x.id===detailItemId),target=$('detailPanel');
  target.classList.toggle('is-open',Boolean(x));$('detailBackdrop').hidden=!x;
  const asDrawer=Boolean(x)&&window.matchMedia('(max-width: 1060px)').matches;
  target.setAttribute('role',asDrawer?'dialog':'complementary');
  if(asDrawer)target.setAttribute('aria-modal','true');else target.removeAttribute('aria-modal');
  document.body.classList.toggle('drawer-open',asDrawer);
 const draft=detailDirty&&target.dataset.itemId===detailItemId&&$('detailTitle')&&$('detailSummary')?
       {title:$('detailTitle').value,summary:$('detailSummary').value,section:$('detailSection')?.value}:null;
 target.dataset.itemId=x?.id||'';
 if(!x){target.innerHTML=("<div class=\"detail-empty\">"+"<h3>"+uiText("UI_REVIEW_101")+"</h3>"+"<p>"+uiText("UI_REVIEW_102")+"</p>"+"</div>");return;}
 const confirmed=db.edition.status==='confirmed',locked=confirmed?'disabled':'';
 const proposed=proposedSection(x),actual=x.section_override||x.section;
 const attrs=sectionSelectOptions(x).map(key=>'<option value="'+esc(key)+'" '+(key===actual?'selected':'')+'>'+esc(sectionLabel[key]||key)+'</option>').join('');
 const suggestedSummary=hasAi(x)?x.ai_summary||'':null;
 const detailUrl=originalUrl(x);
 target.innerHTML=("<div class=\"detail-content\">"+"<div class=\"detail-title\">"+"<h3>"+uiText("UI_REVIEW_101")+"</h3>"+"<div class=\"detail-title-actions\">"+"<button id=\"closeDetail\" type=\"button\" aria-label=\""+uiText("UI_REVIEW_103")+"\">"+uiText("UI_REVIEW_104")+"</button>"+"</div>"+"</div>")+
  '<div class="detail-form">'+(confirmed?("<p class=\"readonly-note\">"+uiText("UI_REVIEW_105")+"</p>"):x.mandatory?("<p class=\"readonly-note\">"+uiText("UI_REVIEW_106")+"</p>"):'')+
  ("<label class=\"field\" for=\"detailTitle\">"+uiText("UI_REVIEW_107")+"</label>"+"<input id=\"detailTitle\" ")+locked+' value="'+esc(displayTitle(x))+'" maxlength="2000">'+
  '<p class="detail-meta muted">'+esc(x.published_at||uiText("UI_REVIEW_084"))+' · '+esc(sourceDisplay(x))+(detailUrl?' · <a class="original-link" href="'+esc(detailUrl)+("\" target=\"_blank\" rel=\"noopener noreferrer\">"+uiText("UI_LABEL_EXTRA_017")+" ↗</a>"):uiText("UI_REVIEW_108"))+'</p>'+
  ("<label class=\"field\" for=\"detailSummary\">"+uiText("UI_REVIEW_109")+"</label>"+"<textarea id=\"detailSummary\" ")+locked+' maxlength="2000">'+esc(x.summary_override??x.summary_source??'')+'</textarea>'+
  '<div id="detailSummaryLength" class="small-label"></div>'+(suggestedSummary&&!confirmed?("<div class=\"actions\">"+"<button id=\"applyAiSummary\">"+uiText("UI_REVIEW_110")+"</button>"+"</div>"):'')+
  ("<label class=\"field\" for=\"detailSection\">"+uiText("UI_REVIEW_111")+"</label>"+"<select id=\"detailSection\" ")+locked+'>'+attrs+'</select>'+
  '<div class="actions"><button id="saveDetailText" class="primary" '+locked+((">"+uiText("UI_LABEL_EXTRA_018"))+"</button>"+"<button id=\"cancelDetailEdit\" type=\"button\">"+uiText("UI_REVIEW_024")+"</button>"+"</div>"+"<p class=\"muted\" id=\"detailStatus\" role=\"status\">"+"</p>"+"</div>")+
  ("<div class=\"proposal-box\">"+"<p class=\"small-label\">"+uiText("UI_REVIEW_112")+"</p>"+"<p>"+"<strong>"+uiText("UI_REVIEW_113")+"</strong>"+" ")+esc(groupLabel(x.rule_group_id))+(" · "+"<strong>"+uiText("UI_REVIEW_114")+"</strong>"+" ")+esc(sectionLabel[proposed]||proposed)+(" · "+"<strong>"+uiText("UI_REVIEW_115")+"</strong>"+" ")+(isSuggested(x)?uiText("UI_REVIEW_116"):uiText("UI_REVIEW_117"))+'</p><p>'+esc(hasAi(x)?x.ai_reason||'':x.rule_reason||uiText("UI_REVIEW_118"))+'</p>'+(suggestedSummary?("<p>"+"<strong>"+uiText("UI_REVIEW_119")+"</strong>"+" ")+esc(suggestedSummary)+'</p>':'')+'</div>' +
  ("<section class=\"original-article\">"+"<div class=\"original-heading\">"+"<h4>"+uiText("UI_REVIEW_120")+"</h4>")+safeOriginalLink(x)+'</div>'+(titleNeedsReview(x)?("<p class=\"notice\">"+uiText("UI_REVIEW_121")+"</p>"):'')+(qualityMatch(x,'period')?("<p class=\"notice\">"+uiText("UI_REVIEW_122")+"</p>"):'')+'<p class="source-title">'+esc(displayTitle(x))+'</p><p class="muted">'+esc(x.published_at||uiText("UI_REVIEW_084"))+' · '+esc(sourceDisplay(x))+'</p>'+(!confirmed&&x.source_key==='medicaltimes'?("<button id=\"recheckMetadata\" type=\"button\">"+uiText("UI_REVIEW_123")+"</button>"+"<p id=\"recheckStatus\" class=\"status\" role=\"status\">"+"</p>"):'') + '</section></div>';
 if(draft){$('detailTitle').value=draft.title;$('detailSummary').value=draft.summary;
  if(draft.section)$('detailSection').value=draft.section;}
 $('detailTitle').addEventListener('input',()=>{detailDirty=true});
 const counter=()=>{const n=$('detailSummary').value.length;$('detailSummaryLength').textContent=n+uiText("UI_REVIEW_124")+(n>220?uiText("UI_REVIEW_125"):'')};counter();$('detailSummary').addEventListener('input',()=>{detailDirty=true;counter()});
 $('closeDetail').addEventListener('click',()=>{if(detailDirty&&!confirm(uiText("UI_REVIEW_126")))return;const oldId=detailItemId;detailDirty=false;detailItemId=null;render();[...document.querySelectorAll('[data-open-id]')].find(el=>el.dataset.openId===oldId)?.focus()});
 $('detailSection').addEventListener('change',()=>{detailDirty=true});
 $('cancelDetailEdit').addEventListener('click',()=>{detailDirty=false;renderDetail();$('detailStatus').textContent=''});
 $('saveDetailText').addEventListener('click',async()=>{
  const changes={title_override:$('detailTitle').value,summary_override:$('detailSummary').value};
  if($('detailSection').value!==actual||x.section_override)changes.section_override=$('detailSection').value;
  const saved=await act(async()=>{await api('/api/decision',{item_id:x.id,changes})});
  if(saved){detailDirty=false;renderDetail();refreshPreview();
   $('detailStatus').textContent=''}});
 if(confirmed)return;
 if($('recheckMetadata'))$('recheckMetadata').addEventListener('click',async()=>{const button=$('recheckMetadata');button.disabled=true;$('recheckStatus').textContent=uiText("UI_REVIEW_127");try{const result=await api('/api/article/recheck',{item_id:x.id});await load();if(detailItemId===x.id&&$('recheckStatus'))$('recheckStatus').textContent=(result.changed?uiText("UI_REVIEW_128"):'')+(result.out_of_period?uiText("UI_REVIEW_129"):'')}catch(e){if(detailItemId===x.id&&$('recheckStatus'))$('recheckStatus').textContent=e.message}finally{if(detailItemId===x.id&&$('recheckMetadata'))$('recheckMetadata').disabled=false}});
 if(suggestedSummary)$('applyAiSummary').addEventListener('click',()=>{$('detailSummary').value=suggestedSummary;detailDirty=true;counter();$('detailStatus').textContent=uiText("UI_REVIEW_130")});
}
async function act(fn){try{await fn();await load();$('feedback').textContent='';return true;}catch(e){$('feedback').textContent=e.message;return false}}
function selectedIndustryIds(){return [...selectedIds].filter(id=>db.items.some(x=>x.id===id&&x.source_group==='industry'))}
async function bulkSelected(mode,value){
 const ids=selectedIndustryIds();if(!ids.length){$('industryFeedback').textContent=uiText("UI_REVIEW_131");return}
 const label=mode==='apply_sections'?uiText("UI_REVIEW_132"):value?uiText("UI_REVIEW_133"):uiText("UI_REVIEW_134");
 if(!confirm(uiText("UI_REVIEW_135")+ids.length+uiText("UI_REVIEW_136")+label+uiText("UI_REVIEW_137")))return;
 try{const out=await api('/api/industry/bulk',{mode,ids,...(mode==='set_inclusion'?{value}: {})});
  $('industryFeedback').textContent='';selectedIds.clear();await load();}
 catch(e){$('industryFeedback').textContent=e.message}
}
$('bulkIncludeSelected').addEventListener('click',()=>bulkSelected('set_inclusion',true));
$('bulkExcludeSelected').addEventListener('click',()=>bulkSelected('set_inclusion',false));
$('selectVisible').addEventListener('change',e=>{for(const x of currentPageRows.filter(x=>x.source_group==='industry')){if(e.target.checked)selectedIds.add(x.id);else selectedIds.delete(x.id)}render()});
$('items').addEventListener('change',e=>{if(onCardCheck(e))return;if(!e.target.matches('[data-queue-check]')||e.target.disabled||db?.edition?.status==='confirmed')return;const id=e.target.closest('[data-id]').dataset.id;if(e.target.checked)selectedIds.add(id);else selectedIds.delete(id);render()});
$('items').addEventListener('click',e=>{if(e.target.closest('[data-card-save],[data-card-cancel]')){onCardAction(e);return}const btn=e.target.closest('[data-open-id]');if(btn)openCandidate(btn.dataset.openId)});
$('detailBackdrop').addEventListener('click',()=>$('closeDetail')?.click());
document.addEventListener('keydown',e=>{
 if($('detailBackdrop').hidden||!window.matchMedia('(max-width: 1060px)').matches)return;
 if(e.key==='Escape'){$('closeDetail')?.click();return}
 if(e.key==='Tab'){
  const nodes=[...$('detailPanel').querySelectorAll('a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled])')];
  if(!nodes.length)return;
  const first=nodes[0],last=nodes[nodes.length-1];
  if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus()}
  else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus()}
 }
});
$('queueTabs').addEventListener('click',e=>{const btn=e.target.closest('[data-queue]');if(!btn)return;queueKind=btn.dataset.queue;selectedIds.clear();pageIndex=0;cardIndex=0;render()});
$('top').addEventListener('click',e=>{const btn=e.target.closest('[data-move],[data-remove-top]');if(!btn)return;const ids=ordered().map(x=>x.id),i=ids.indexOf(btn.dataset.id);if(i<0)return;if(btn.hasAttribute('data-remove-top')){ids.splice(i,1);act(()=>api('/api/top-order',{ids}));return;}const j=i+Number(btn.dataset.move);if(j<0||j>=ids.length)return;[ids[i],ids[j]]=[ids[j],ids[i]];act(async()=>{await api('/api/top-order',{ids});showRankQueue('included')})});
$('saveTarget').addEventListener('click',()=>act(()=>api('/api/target',{count:Number($('target').value)})));
[['search','input'],['group','change'],['reviewGroup','change']].forEach(([id,ev])=>$(id).addEventListener(ev,()=>{selectedIds.clear();pageIndex=0;cardIndex=0;render()}));
$('qualityFilter').addEventListener('change',()=>{selectedIds.clear();pageIndex=0;cardIndex=0;render()});
$('prevItems').addEventListener('click',()=>{selectedIds.clear();pageIndex=Math.max(0,pageIndex-1);render()});
$('nextItems').addEventListener('click',()=>{selectedIds.clear();pageIndex++;render()});
$('importAi').addEventListener('click',async()=>{const file=$('aiJsonFile').files[0];if(!file||fileError($('aiJsonFile'),file)){$('industryFeedback').textContent=uiText("UI_REVIEW_138");return}
 try{const result=JSON.parse(await file.text());if(!Array.isArray(result.items))throw Error(uiText("UI_REVIEW_139"));
  const r=await api('/api/ai/import',{filename:file.name,content:await fileBase64(file)});$('industryFeedback').textContent=uiText("UI_REVIEW_140");await load();clearDrop('aiJsonFile');}
 catch(e){$('industryFeedback').textContent=uiText("UI_REVIEW_141")+e.message}
});
