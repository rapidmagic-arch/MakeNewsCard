function render(){
 if(!db)return;
 renderCompany();
 const locked=db.edition.status==='confirmed';if(locked)selectedIds.clear();
 const all=db.items, top=ordered(), q=$('search').value.trim().toLowerCase(),g=$('group').value,sf=industryKind,rg=$('reviewGroup').value,quality=$('qualityFilter').value;
 for(const id of [...selectedIds])if(!all.some(x=>x.id===id&&x.source_group==='industry'))selectedIds.delete(id);
 $('stats').innerHTML='<div class="stat"><b>'+all.length+'</b><small>전체 자료</small></div><div class="stat"><b>'+all.filter(x=>x.include_detail).length+'</b><small>수록 자료</small></div><div class="stat"><b>'+top.length+'</b><small>TOP 후보</small></div>';
 $('editionScope').textContent='날짜 미확인 '+(db.undated_count||0)+'건 · 기간 밖 '+(db.out_of_period_count||0)+'건';$('editionScope').hidden=!(db.undated_count||db.out_of_period_count);
 $('target').value=db.edition.top_target;
 const outputIds=new Set(db.top_output_ids||[]), outputKnown=Array.isArray(db.top_output_ids);
 const media=all.filter(x=>x.source_group==='industry'), analysed=media.filter(hasAi);
 $('previewTopState').innerHTML=outputKnown
  ?'<div class="stat preview-top-card is-output"><b>'+outputIds.size+'건</b><small>주요 뉴스 출력</small></div>'
   +'<div class="stat preview-top-card"><b>'+top.length+'건</b><small>TOP 후보</small></div>'
   +'<div class="stat preview-top-card is-cap"><b>'+db.edition.top_target+'건</b><small>출력 상한</small></div>'
  :'<div class="stat preview-top-card"><b>미확인</b><small>이전 확정본 · TOP 건수</small></div>';
 const emptyNotes=[];
 if(media.length&&!media.some(x=>x.include_detail))emptyNotes.push('언론기사 후보 '+media.length+'건이 있지만 상세 수록으로 선택된 기사가 없습니다. 편집 화면에서 수록 여부와 섹션을 확인해 주세요.');
 if(outputKnown&&outputIds.size===0)emptyNotes.push('아직 주요 뉴스로 출력될 기사가 없습니다. TOP 후보를 선정해 주세요.');
 if(!all.some(x=>x.include_detail))emptyNotes.push('확인된 수록 자료가 없습니다. 수집 완료 여부를 별도로 확인해 주세요.');
 if(!all.some(x=>['clinical','treatment','drug'].includes(x.source_group)&&x.include_detail))emptyNotes.push('등록된 승인·허가 자료가 없습니다. 필요하면 자료 수집 화면에서 수집해 주세요.');
 $('previewEmptyState').hidden=!emptyNotes.length;
 $('previewEmptyState').innerHTML=emptyNotes.length?'<strong>확인해 주세요</strong><ul>'+emptyNotes.map(note=>'<li>'+esc(note)+'</li>').join('')+'</ul>':'';
 const counts={recommended:all.filter(x=>reviewStatus(x)==='recommended').length,review:all.filter(x=>reviewStatus(x)==='review').length,institutional:all.filter(x=>reviewStatus(x)==='institutional').length,company:all.filter(x=>reviewStatus(x)==='company').length,included:all.filter(x=>x.include_detail).length};
 for(const button of document.querySelectorAll('[data-queue]')){
   const key=button.dataset.queue;button.setAttribute('aria-selected',String(queueKind===key));
   button.textContent={recommended:'1 추천 후보',review:'2 추가 검토',institutional:'3 기관 자료',company:'4 회사 소식',included:'5 수록 목록'}[key]+' '+counts[key];
 }
 $('queueTabGuide').textContent={recommended:'추천 후보: 추천으로 지정된 언론기사입니다. 카드 하단에서 수록·TOP 후보를 지정해 주세요.',review:'추가 검토: 추천 후보에 들지 않은 나머지 언론기사입니다. 필요한 기사가 있는지 살펴봐 주세요.',institutional:'기관 자료: 식약처 게시판과 승인·허가 등 기관에서 가져온 자료입니다.',company:'회사 소식: 회사에서 제공한 자료와 메디팁 주요 소식으로 지정한 기사입니다.',included:'수록 목록: 수록으로 선정한 기사 모음입니다. TOP 선정 기사는 TOP 배지로 구분됩니다.'}[queueKind];
 renderReviewProcess(counts,top,analysed,media);
 const labels={medicaltimes:'메디칼타임즈 확인 필요',title:'제목 확인',date:'날짜 미확인',period:'기간 밖',proposal:'추천 미분류',publication:'발행 미분류'};
 for(const opt of $('qualityFilter').options)if(labels[opt.value])opt.textContent=labels[opt.value]+' '+all.filter(x=>qualityMatch(x,opt.value)).length+'건';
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
 $('pageInfo').textContent=view.length+'건 중 '+(currentPageRows.length?((pageIndex*PAGE_SIZE)+1):0)+'~'+Math.min((pageIndex+1)*PAGE_SIZE,view.length)+'건';
 $('queueTotal').textContent='현재 조건 '+view.length+'건';
 $('prevItems').disabled=pageIndex===0;$('nextItems').disabled=pageIndex>=pages-1;
 $('items').innerHTML=currentPageRows.map(x=>{
   const proposal=x.source_group==='industry'?proposedSection(x):x.section;
   const actual=x.section_override||x.section;
   const proposalLabel=sectionLabel[proposal]||proposal;
   const summary=x.summary_source||'';
   return '<article class="queue-row'+(detailItemId===x.id?' active':'')+'" data-id="'+esc(x.id)+'">'+
    '<label class="queue-select" title="'+(locked?'확정 회차 · 읽기 전용':x.source_group!=='industry'?'일괄 편집은 언론기사만 지원':'일괄 작업에 포함')+'"><input type="checkbox" data-queue-check="1" '+(selectedIds.has(x.id)?'checked':'')+(locked||x.source_group!=='industry'?' disabled':'')+' aria-label="기사 선택"></label>'+
    '<button class="queue-open" data-open-id="'+esc(x.id)+'" type="button" title="'+esc(displayTitle(x))+'"><strong class="queue-headline">'+esc(displayTitle(x))+'</strong><small>'+esc(x.published_at||'날짜 확인 필요')+' · '+esc(sourceDisplay(x))+' · 제안 '+esc(proposalLabel)+' / 발행 '+esc(sectionLabel[actual]||actual)+'</small><span class="queue-reason">'+esc(((hasAi(x)?x.ai_reason:x.rule_reason)||'').slice(0,150))+'</span></button>'+
    '<div class="queue-chips">'+articleTags(x)+'</div>'+cardChecks(x)+'</article>'
 }).join('')||'<p class="empty-results">조건에 맞는 기사가 없습니다. 다른 탭이나 필터를 확인해 주세요.</p>';
 renderCardGallery(view);
 const pageSelectable=currentPageRows.filter(x=>x.source_group==='industry');
 $('selectVisible').checked=pageSelectable.length>0&&pageSelectable.every(x=>selectedIds.has(x.id));
 $('selectVisible').indeterminate=!$('selectVisible').checked&&pageSelectable.some(x=>selectedIds.has(x.id));
 $('selectVisible').disabled=db.edition.status==='confirmed'||!currentPageRows.some(x=>x.source_group==='industry');
 $('selectedCount').textContent='선택 '+selectedIds.size+'건';
 for(const id of ['importAi','aiJsonFile','bulkIncludeSelected','bulkExcludeSelected','saveTarget'])$(id).disabled=locked;$('aiJsonFile').closest('[data-drop-input]')?.classList.toggle('disabled',locked);
 $('runAi').disabled=locked||!aiReady||lastAi==='running';
 $('target').disabled=locked;
 $('bulkIncludeSelected').disabled=locked||!selectedIds.size;
 $('bulkExcludeSelected').disabled=locked||!selectedIds.size;
 const chosen=all.filter(x=>selectedIds.has(x.id));
 $('bulkIncludeSelected').setAttribute('aria-pressed',String(chosen.length>0&&chosen.every(x=>x.include_detail)));
 $('bulkExcludeSelected').setAttribute('aria-pressed',String(chosen.length>0&&chosen.every(x=>!x.include_detail)));
 $('top').innerHTML=top.map((x,i)=>'<div class="rankrow"><span>'+esc(displayTitle(x))+' <small>'+ (!outputKnown?'확정 당시 후보':outputIds.has(x.id)?'출력':'예비')+'</small></span><button data-move="-1" data-id="'+esc(x.id)+'" '+(i===0||locked?'disabled':'')+' aria-label="위로 이동">↑</button><button data-move="1" data-id="'+esc(x.id)+'" '+(i===top.length-1||locked?'disabled':'')+' aria-label="아래로 이동">↓</button><button data-remove-top="1" data-id="'+esc(x.id)+'" '+(locked?'disabled':'')+' aria-label="TOP 후보 해제">×</button></div>').join('')||'<p class="status">아직 TOP 후보로 선정된 기사가 없습니다. 기사 카드 하단에서 ‘TOP 후보’를 체크해 주요 기사를 골라 주세요.</p>';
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
 if(!x){target.innerHTML='<div class="detail-empty"><h3>3. 기사 상세 편집</h3><p>기사를 선택하세요.</p></div>';return;}
 const confirmed=db.edition.status==='confirmed',locked=confirmed?'disabled':'';
 const proposed=proposedSection(x),actual=x.section_override||x.section;
 const attrs=sectionSelectOptions(x).map(key=>'<option value="'+esc(key)+'" '+(key===actual?'selected':'')+'>'+esc(sectionLabel[key]||key)+'</option>').join('');
 const suggestedSummary=hasAi(x)?x.ai_summary||'':null;
 const detailUrl=originalUrl(x);
 target.innerHTML='<div class="detail-content"><div class="detail-title"><h3>3. 기사 상세 편집</h3><div class="detail-title-actions"><button id="closeDetail" type="button" aria-label="상세 편집 닫기">닫기</button></div></div>'+
  '<div class="detail-form">'+(confirmed?'<p class="readonly-note">확정된 회차 · 읽기 전용</p>':x.mandatory?'<p class="readonly-note">필수 수록 자료 · 본문 제외 불가</p>':'')+
  '<label class="field" for="detailTitle">발행 제목</label><input id="detailTitle" '+locked+' value="'+esc(displayTitle(x))+'" maxlength="2000">'+
  '<p class="detail-meta muted">'+esc(x.published_at||'날짜 미확인')+' · '+esc(sourceDisplay(x))+(detailUrl?' · <a class="original-link" href="'+esc(detailUrl)+'" target="_blank" rel="noopener noreferrer">원문 보기 ↗</a>':' · 원문 링크 없음')+'</p>'+
  '<label class="field" for="detailSummary">요약</label><textarea id="detailSummary" '+locked+' maxlength="2000">'+esc(x.summary_override??x.summary_source??'')+'</textarea>'+
  '<div id="detailSummaryLength" class="small-label"></div>'+(suggestedSummary&&!confirmed?'<div class="actions"><button id="applyAiSummary">GPT 요약을 편집란으로 복사</button></div>':'')+
  '<label class="field" for="detailSection">발행 분야</label><select id="detailSection" '+locked+'>'+attrs+'</select>'+
  '<div class="actions"><button id="saveDetailText" class="primary" '+locked+'>저장</button><button id="cancelDetailEdit" type="button">취소</button></div><p class="muted" id="detailStatus" role="status"></p></div>'+
  '<div class="proposal-box"><p class="small-label">분석 제안 (승인 전)</p><p><strong>추천 그룹:</strong> '+esc(groupLabel(x.rule_group_id))+' · <strong>발행 분야:</strong> '+esc(sectionLabel[proposed]||proposed)+' · <strong>수록 추천:</strong> '+(isSuggested(x)?'추천':'미추천')+'</p><p>'+esc(hasAi(x)?x.ai_reason||'':x.rule_reason||'규칙 추천 없음')+'</p>'+(suggestedSummary?'<p><strong>요약 제안:</strong> '+esc(suggestedSummary)+'</p>':'')+'</div>' +
  '<section class="original-article"><div class="original-heading"><h4>원본 기사</h4>'+safeOriginalLink(x)+'</div>'+(titleNeedsReview(x)?'<p class="notice">제목 추출 확인 필요</p>':'')+(qualityMatch(x,'period')?'<p class="notice">발행일이 회차 수집 기간 밖입니다.</p>':'')+'<p class="source-title">'+esc(displayTitle(x))+'</p><p class="muted">'+esc(x.published_at||'날짜 미확인')+' · '+esc(sourceDisplay(x))+'</p>'+(!confirmed&&x.source_key==='medicaltimes'?'<button id="recheckMetadata" type="button">원문 제목·발행일 재확인</button><p id="recheckStatus" class="status" role="status"></p>':'') + '</section></div>';
 if(draft){$('detailTitle').value=draft.title;$('detailSummary').value=draft.summary;
  if(draft.section)$('detailSection').value=draft.section;}
 $('detailTitle').addEventListener('input',()=>{detailDirty=true});
 const counter=()=>{const n=$('detailSummary').value.length;$('detailSummaryLength').textContent=n+'/220자'+(n>220?' (권장 초과)':'')};counter();$('detailSummary').addEventListener('input',()=>{detailDirty=true;counter()});
 $('closeDetail').addEventListener('click',()=>{if(detailDirty&&!confirm('저장하지 않은 편집 내용을 닫을까?'))return;const oldId=detailItemId;detailDirty=false;detailItemId=null;render();[...document.querySelectorAll('[data-open-id]')].find(el=>el.dataset.openId===oldId)?.focus()});
 $('detailSection').addEventListener('change',()=>{detailDirty=true});
 $('cancelDetailEdit').addEventListener('click',()=>{detailDirty=false;renderDetail();$('detailStatus').textContent=''});
 $('saveDetailText').addEventListener('click',async()=>{
  const changes={title_override:$('detailTitle').value,summary_override:$('detailSummary').value};
  if($('detailSection').value!==actual||x.section_override)changes.section_override=$('detailSection').value;
  const saved=await act(async()=>{await api('/api/decision',{item_id:x.id,changes})});
  if(saved){detailDirty=false;renderDetail();refreshPreview();
   $('detailStatus').textContent=''}});
 if(confirmed)return;
 if($('recheckMetadata'))$('recheckMetadata').addEventListener('click',async()=>{const button=$('recheckMetadata');button.disabled=true;$('recheckStatus').textContent='원문 확인 중';try{const result=await api('/api/article/recheck',{item_id:x.id});await load();if(detailItemId===x.id&&$('recheckStatus'))$('recheckStatus').textContent=(result.changed?'GPT 제안 재분석 필요':'')+(result.out_of_period?' · 수집 기간 밖':'')}catch(e){if(detailItemId===x.id&&$('recheckStatus'))$('recheckStatus').textContent=e.message}finally{if(detailItemId===x.id&&$('recheckMetadata'))$('recheckMetadata').disabled=false}});
 if(suggestedSummary)$('applyAiSummary').addEventListener('click',()=>{$('detailSummary').value=suggestedSummary;detailDirty=true;counter();$('detailStatus').textContent='확인 후 저장을 눌러야 반영돼.'});
}
async function act(fn){try{await fn();await load();$('feedback').textContent='';return true;}catch(e){$('feedback').textContent=e.message;return false}}
function selectedIndustryIds(){return [...selectedIds].filter(id=>db.items.some(x=>x.id===id&&x.source_group==='industry'))}
async function bulkSelected(mode,value){
 const ids=selectedIndustryIds();if(!ids.length){$('industryFeedback').textContent='먼저 언론기사를 선택해.';return}
 const label=mode==='apply_sections'?'추천 분야 적용':value?'본문 수록':'본문 제외';
 if(!confirm('선택한 '+ids.length+'건에 '+label+'을(를) 적용할까? 기존 개별 수정을 바꾸는 명시적인 선택이야.'))return;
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
$('importAi').addEventListener('click',async()=>{const file=$('aiJsonFile').files[0];if(!file||fileError($('aiJsonFile'),file)){$('industryFeedback').textContent='GPT 분석 결과 JSON을 먼저 선택해.';return}
 try{const result=JSON.parse(await file.text());if(!Array.isArray(result.items))throw Error('items 배열 필요');
  const r=await api('/api/ai/import',{filename:file.name,content:await fileBase64(file)});$('industryFeedback').textContent='사용자가 수록 버튼을 눌러야 적용돼';await load();clearDrop('aiJsonFile');}
 catch(e){$('industryFeedback').textContent='GPT JSON 오류: '+e.message}
});
