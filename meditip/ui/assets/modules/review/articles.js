function sourceDisplay(x){let meta={};try{meta=JSON.parse(x.original_metadata||'{}')||{}}catch(e){};if(x.source_group==='company'&&meta.publisher)return meta.publisher;return x.source_label||meta.source_label||sourceLabel[x.source_key]||x.source_key}
function displayTitle(x){const t=String((x&&x.title)||'');if(x&&x.title_override!=null)return x.title_override;const m=t.match(/^(\d{1,2})\s+(\S.*)$/);if(!m)return t;const rest=m[2].trim();if(Number(m[1])>30||rest.length<8||/^\d/.test(rest)||/^(년|월|일|개|명|건|차|위|배|억|만|원|가지|개월|주|시간|분|초|품목|종|곳|대|호|%)/.test(rest))return t;return rest}
function titleNeedsReview(x){return x.verification==='needs_title_review'||!String(x.title||'').trim()||(x.title||'').length>190||(x.source_key==='medicaltimes'&&/\[\s*메디칼타임즈\s*=|\[제목 확인 필요\]|20\d{2}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}/.test(x.title||''))}
function proposedSection(x){return x.source_group==='industry'&&titleNeedsReview(x)?'industry.unclassified':x.ai_section||x.rule_section||x.section}
function qualityMatch(x,key){if(key==='all')return true;if(key==='title')return titleNeedsReview(x);if(key==='date')return !x.published_at;if(key==='period')return x.source_group!=='company'&&Boolean(x.published_at&&(x.published_at<db.edition.period_start||x.published_at>db.edition.period_end));if(key==='proposal')return x.source_group==='industry'&&industrySectionOf(x)==='industry.unclassified';if(key==='publication')return x.source_group==='industry'&&(x.section_override||x.section)==='industry.unclassified';if(key==='medicaltimes')return x.source_key==='medicaltimes'&&['title','date','period','proposal','publication'].some(k=>qualityMatch(x,k));return false}
function originalUrl(x){const url=x.original_url??x.url;return /^https?:\/\//i.test(url||'')?url:null}
function originalLinkLabel(x){return x.original_link_kind==='search'?uiText("UI_REVIEW_007"):x.original_link_kind==='source'?uiText("UI_REVIEW_008"):uiText("UI_REVIEW_009")}
function safeOriginalLink(x){const url=originalUrl(x);return url?'<a class="button original-link" href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+originalLinkLabel(x)+' ↗</a>':''}
function candidateSection(x){return x.section_override||proposedSection(x)}
function hasAi(x){return x.ai_score!=null||x.ai_reason!=null||x.ai_section!=null||Boolean(x.ai_summary)}
function isSuggested(x){if(titleNeedsReview(x))return false;return hasAi(x)?Boolean(x.ai_recommended):Boolean(x.rule_recommended)}
function industryRows(){return db.items.filter(x=>x.source_group==='industry')}
function groupLabel(id){return reviewGroups.find(g=>g.id===id)?.label||uiText("UI_REVIEW_010")}
let industryKind='all';
function industrySectionOf(x){const s=proposedSection(x);return ['industry.policy','industry.market','industry.global','industry.rnd','industry.unclassified'].includes(s)?s:'industry.unclassified'}
function ordered(){return db.items.filter(x=>x.top_selected).sort((a,b)=>(a.top_rank??9999)-(b.top_rank??9999)|| (a.id<b.id?-1:a.id>b.id?1:0))}
/* 탭 분리 우선순위: 회사 소식 > 기관 자료 > 추천 후보 > 추가 검토 (한 기사는 앞 네 탭 중 하나에만) */
function isCompanyNews(x){return x.source_group==='company'||Boolean(x.company_selected)}
function reviewStatus(x){
 if(isCompanyNews(x))return 'company';
 if(x.source_group!=='industry')return 'institutional';
 if(isSuggested(x))return 'recommended';
 return 'review';
}
function queueMatch(x){return queueKind==='included'?Boolean(x.include_detail):reviewStatus(x)===queueKind}
function sectionSelectOptions(x){return sec.filter(y=>x.source_group==='mfds'?y.startsWith('mfds.'):x.source_group==='industry'?y.startsWith('industry.'):x.source_group==='company'?y.startsWith('company.'):x.source_group==='clinical'?y==='clinical.approval':x.source_group==='treatment'?y==='clinical.treatment':x.source_group==='drug'?y==='drug.approvals':false)}
let currentPageRows=[];
function articleTags(x){const ai=hasAi(x),suggested=isSuggested(x),rank=ordered().findIndex(y=>y.id===x.id)+1;const top=Array.isArray(db.top_output_ids)?(db.top_output_ids.includes(x.id)?uiText("UI_REVIEW_011"):uiText("UI_REVIEW_012")):'';return '<span class="tag '+(x.include_detail?'selected':'tag-neutral')+'">'+(x.include_detail?uiText("UI_REVIEW_013"):uiText("UI_REVIEW_014"))+'</span><span class="tag '+(ai?'tag-ai':suggested?'tag-rule':x.source_group==='industry'?'tag-review':'tag-neutral')+'">'+(ai?(suggested?uiText("UI_REVIEW_015"):uiText("UI_REVIEW_016")):suggested?uiText("UI_REVIEW_017"):x.source_group==='industry'?uiText("UI_REVIEW_018"):uiText("UI_REVIEW_019"))+'</span>'+(x.top_selected?'<span class="tag tag-top">TOP '+rank+esc(top)+'</span>':'')+(x.company_selected||x.source_group==='company'?("<span class=\"tag tag-rule\">"+uiText("UI_REVIEW_020"))+(companyRows().findIndex(y=>y.id===x.id)+1)+'</span>':'')+(titleNeedsReview(x)?("<span class=\"tag warn\">"+uiText("UI_REVIEW_021")+"</span>"):'')+(qualityMatch(x,'period')?("<span class=\"tag warn\">"+uiText("UI_REVIEW_022")+"</span>"):'');}

function cardState(x){return cardDrafts.get(x.id)||{include:Boolean(x.include_detail),top:Boolean(x.top_selected),exclude:!x.include_detail&&Boolean(x.detail_reviewed)&&!x.top_selected&&!x.company_selected,company:Boolean(x.company_selected)}}
function cardChecks(x){const locked=db.edition.status==='confirmed',st=cardState(x),dis=locked?' disabled':'',mand=(x.mandatory||locked)?' disabled':'';
 return '<div class="queue-checks" data-card-checks="'+esc(x.id)+'">'
 +'<label class="checkline"><input type="checkbox" data-card-check="include" '+(st.include?'checked ':'')+mand+("> "+uiText("UI_LABEL_EXTRA_005")+"</label>")
 +'<label class="checkline"><input type="checkbox" data-card-check="top" '+(st.top?'checked ':'')+dis+("> TOP "+uiText("UI_LABEL_EXTRA_006")+"</label>")
 +'<label class="checkline"><input type="checkbox" data-card-check="exclude" '+(st.exclude?'checked ':'')+mand+("> "+uiText("UI_LABEL_EXTRA_007")+"</label>")
 +(x.source_group==='industry'?'<label class="checkline"><input type="checkbox" data-card-check="company" '+(st.company?'checked ':'')+dis+("> "+uiText("UI_LABEL_EXTRA_008")+"</label>"):'')
 +'<span class="queue-check-actions" '+(cardDrafts.has(x.id)?'':'hidden')+(">"+"<button type=\"button\" class=\"primary\" data-card-save=\"1\">"+uiText("UI_REVIEW_023")+"</button>"+"<button type=\"button\" data-card-cancel=\"1\">"+uiText("UI_REVIEW_024")+"</button>"+"</span>"+"</div>")}
function onCardCheck(e){const box=e.target.closest('[data-card-check]');if(!box)return false;
 const wrap=box.closest('[data-card-checks]'),id=wrap.dataset.cardChecks,x=db.items.find(y=>y.id===id);if(!x)return true;
 const st={...cardState(x)};st[box.dataset.cardCheck]=box.checked;
 if(box.dataset.cardCheck==='exclude'&&box.checked){st.include=false;st.top=false;st.company=false}
 else if(box.checked)st.exclude=false;
 const orig={include:Boolean(x.include_detail),top:Boolean(x.top_selected),exclude:!x.include_detail&&Boolean(x.detail_reviewed)&&!x.top_selected&&!x.company_selected,company:Boolean(x.company_selected)};
 if(['include','top','exclude','company'].every(k=>st[k]===orig[k]))cardDrafts.delete(id);else cardDrafts.set(id,st);
 for(const b of wrap.querySelectorAll('[data-card-check]'))b.checked=Boolean(st[b.dataset.cardCheck]);
 wrap.querySelector('.queue-check-actions').hidden=!cardDrafts.has(id);return true}
async function onCardAction(e){const btn=e.target.closest('[data-card-save],[data-card-cancel]');if(!btn)return false;
 const id=btn.closest('[data-card-checks]').dataset.cardChecks,x=db.items.find(y=>y.id===id);if(!x)return true;
 if(btn.hasAttribute('data-card-cancel')){cardDrafts.delete(id);render();return true}
 const st=cardDrafts.get(id);if(!st)return true;
 const changes={},wantInclude=!st.exclude&&st.include;
 if(st.exclude||wantInclude!==Boolean(x.include_detail))changes.include_detail=wantInclude;
 if(x.source_group==='industry'){const wantCompany=!st.exclude&&st.company;
  if(wantCompany!==Boolean(x.company_selected))changes.company_selected=wantCompany}
 const wantTop=!st.exclude&&st.top;
 const saved=await act(async()=>{await api('/api/decision',{item_id:x.id,changes});
  if(wantTop!==Boolean(x.top_selected)){const ids=ordered().map(y=>y.id).filter(y=>y!==x.id);if(wantTop)ids.push(x.id);
   await api('/api/top-order',{ids})}});
 if(saved){cardDrafts.delete(id);render();refreshPreview()}return true}
function renderCardGallery(view){
 const gallery=$('cardGallery'),locked=db.edition.status==='confirmed';gallery.hidden=!cardMode;$('items').hidden=cardMode;
 $('viewModeToggle').textContent=cardMode?uiText("UI_REVIEW_025"):uiText("UI_REVIEW_026");$('viewModeToggle').setAttribute('aria-pressed',String(cardMode));
 $('prevItems').hidden=cardMode;$('nextItems').hidden=cardMode;$('pageInfo').hidden=cardMode;
 if(!cardMode)return;
 cardIndex=Math.max(0,Math.min(cardIndex,view.length-1));const x=view[cardIndex];
 $('cardPrev').disabled=cardIndex===0;$('cardNext').disabled=cardIndex>=view.length-1;
 $('cardStatus').textContent=view.length?(cardIndex+1)+' / '+view.length:'0 / 0';
 if(!x){$('featuredArticle').innerHTML=("<p class=\"empty-results\">"+uiText("UI_REVIEW_027")+"</p>");return}
 const safeLink=originalUrl(x);
 const flag=titleNeedsReview(x);
 const info=flag?uiText("UI_REVIEW_028"):(!x.published_at?uiText("UI_REVIEW_029"):'');
 $('featuredArticle').innerHTML='<article class="candidate-card" data-id="'+esc(x.id)+'">'+
  '<div class="candidate-card-top"><span class="pill">'+esc(sourceDisplay(x))+'</span><span class="card-status-tags">'+articleTags(x)+'</span></div>'+
  '<h4>'+esc(displayTitle(x))+'</h4>'+
  '<p class="candidate-card-reason">'+esc(hasAi(x)?x.ai_reason||uiText("UI_REVIEW_030"):x.rule_reason||uiText("UI_REVIEW_031"))+'</p>'+
  '<div class="actions">'+(x.source_group==='industry'?'<label><input type="checkbox" data-card-select="'+esc(x.id)+'" '+(selectedIds.has(x.id)?'checked':'')+(locked?' disabled':'')+("> "+uiText("UI_LABEL_EXTRA_009")+"</label>"):'')+
  '<button type="button" class="primary" data-open-id="'+esc(x.id)+("\">"+uiText("UI_LABEL_EXTRA_010")+"</button>")+
  (safeLink?'<a class="button" href="'+esc(safeLink)+'" rel="noopener noreferrer" target="_blank">'+originalLinkLabel(x)+'</a>':'')+'</div>'+cardChecks(x)+'</article>';
}
function openCandidate(id){if(detailItemId!==id&&detailDirty&&!confirm(uiText("UI_REVIEW_032")))return;
 detailDirty=false;detailItemId=id;render();$('detailPanel').scrollTop=0;if(window.matchMedia('(max-width: 1060px)').matches)$('closeDetail')?.focus()}
$('viewModeToggle').addEventListener('click',()=>{cardMode=!cardMode;if(cardMode)cardIndex=pageIndex*PAGE_SIZE;render()});
$('cardPrev').addEventListener('click',()=>{cardIndex=Math.max(0,cardIndex-1);render()});
$('cardNext').addEventListener('click',()=>{cardIndex++;render()});
$('cardGallery').addEventListener('click',e=>{if(e.target.closest('[data-card-save],[data-card-cancel]')){onCardAction(e);return}const btn=e.target.closest('[data-open-id]');if(btn)openCandidate(btn.dataset.openId)});
$('cardGallery').addEventListener('change',e=>{if(onCardCheck(e))return;const box=e.target.closest('[data-card-select]');if(!box||box.disabled||db?.edition?.status==='confirmed')return;
 if(box.checked)selectedIds.add(box.dataset.cardSelect);else selectedIds.delete(box.dataset.cardSelect);render()});
function showRankQueue(kind){queueKind=kind;selectedIds.clear();pageIndex=0;cardIndex=0;cardMode=false;industryKind='all';institutionalKind='all';for(const id of ['group','reviewGroup','qualityFilter'])$(id).value='all';$('search').value='';}
function companyRows(){return (db?.items||[]).filter(x=>x.source_group==='company'||x.company_selected).sort((a,b)=>(a.company_rank??999999)-(b.company_rank??999999)||a.id.localeCompare(b.id))}
function renderCompany(){
 const rows=companyRows(),locked=db.edition.status==='confirmed';
 $('companyList').innerHTML=rows.map((x,i)=>'<div class="rankrow"><button class="company-open" data-company-open="'+esc(x.id)+'">'+esc(displayTitle(x))+'</button><span class="tag '+((x.source_group==='company'?x.include_detail:x.company_selected)?'selected':'tag-neutral')+'">'+((x.source_group==='company'?x.include_detail:x.company_selected)?uiText("UI_REVIEW_013"):uiText("UI_REVIEW_014"))+'</span><button data-company-move="-1" data-id="'+esc(x.id)+'" '+(locked||i===0?'disabled':'')+(" aria-label=\""+uiText("UI_LABEL_EXTRA_011")+"\">↑</button><button data-company-move=\"1\" data-id=\"")+esc(x.id)+'" '+(locked||i===rows.length-1?'disabled':'')+(" aria-label=\""+uiText("UI_LABEL_EXTRA_012")+"\">↓</button></div>")).join('');
 $('saveCompany').disabled=locked;syncApprovalButtons();
 for(const id of ['companyTitle','companyPublisher','companyUrl','companyDate','companySummary'])$(id).disabled=locked;
 $('savePublication').disabled=locked;$('publicationDate').disabled=locked;
}
$('companyList').addEventListener('click',async e=>{const open=e.target.closest('[data-company-open]');if(open){openCandidate(open.dataset.companyOpen);$('detailPanel').scrollIntoView({block:'nearest'});return}const btn=e.target.closest('[data-company-move]');if(!btn)return;const ids=companyRows().map(x=>x.id),i=ids.indexOf(btn.dataset.id),j=i+Number(btn.dataset.companyMove);if(i<0||j<0||j>=ids.length)return;[ids[i],ids[j]]=[ids[j],ids[i]];try{await api('/api/company/order',{ids});showRankQueue('company');await load()}catch(err){$('companyStatus').textContent=err.message}});
$('saveCompany').addEventListener('click',async()=>{try{const result=await api('/api/company/register',{title:$('companyTitle').value,publisher:$('companyPublisher').value,url:$('companyUrl').value,published_at:$('companyDate').value,summary:$('companySummary').value});for(const id of ['companyTitle','companyPublisher','companyUrl','companyDate','companySummary'])$(id).value='';await load();$('companyStatus').textContent='';}catch(err){$('companyStatus').textContent=err.message}});
