// 13번 회차 번호 자동 제안: 수집 시작일이 속한 달의 주차(월요일 시작 주 기준).
// 그 달 1일이 속한 월~일 주를 1주차로 세며, 예: 2026-12-14 시작이면 12월 3주차.
// 제안값은 담당자가 자유롭게 수정할 수 있다.
function suggestIssueNumber(periodStart){
 const d=new Date(periodStart+'T00:00:00');if(isNaN(d))return '';
 const first=new Date(d.getFullYear(),d.getMonth(),1);
 const firstMonday=new Date(first);firstMonday.setDate(first.getDate()-((first.getDay()+6)%7));
 const week=Math.floor((d-firstMonday)/(7*86400000))+1;
 return (d.getMonth()+1)+uiText("UI_LIBRARY_006")+week+uiText("UI_PREVIEW_005");
}
let issueSuggestionFor=null;
function checkIssueNumberDuplicate(){
 const hint=$('issueNumberHint');if(!hint||!db)return;
 const value=$('issueNumber').value.trim();
 if(!value){hint.textContent='';return}
 const key=value.replace(/\s+/g,'');
 const dup=editionCatalog.find(e=>e.id!==db.edition.id&&(e.issue_number||'').replace(/\s+/g,'')===key);
 hint.textContent=dup?(uiText("UI_PREVIEW_006")+(dup.status==='confirmed'?uiText("UI_PREVIEW_007"):uiText("UI_PREVIEW_008"))+uiText("UI_PREVIEW_009")):'';
}
$('issueNumber').addEventListener('input',checkIssueNumberDuplicate);
function editionDisplayTitle(ed){
 if(!ed)return '';
 const period=(ed.period_start&&ed.period_end)?ed.period_start+' ~ '+ed.period_end:'';
 const title=String(ed.title||'').trim();
 const issue=String(ed.issue_number||'').trim();
 // 제목이 기간 자동 생성값이면 제목 없는 것으로 보고 호수, 그다음 기간 한 번만 표시한다.
 if(title&&title.replace(/\s*~\s*/g,' ~ ')!==period)return title;
 if(issue)return issue;
 return period;
}
function setEditionFields(){
 if(!publicationDirty){$('publicationDate').value=db.edition.publication_date||'';$('issueNumber').value=db.edition.issue_number||'';
  // 기존 호수가 없는 초안 회차에만 자동 제안값을 채운다(회차당 한 번, 수정·삭제 가능).
  if(!db.edition.issue_number&&db.edition.status!=='confirmed'&&issueSuggestionFor!==db.edition.id){issueSuggestionFor=db.edition.id;$('issueNumber').value=suggestIssueNumber(db.edition.period_start);}}
 checkIssueNumberDuplicate();
 for(const [kind,id] of [['clinical','approvalClinicalLink'],['treatment','approvalTreatmentLink'],['drug','approvalDrugLink']]){const url=db.approval_links?.[kind];if(url)$(id).href=url;}
 $('activeEdition').textContent=editionDisplayTitle(db.edition);
 updateEditionState();
 // Preserve dates entered by the operator except on first load or edition switch.
 if(!$('colStart').value)$('colStart').value=db.edition.period_start;
 if(!$('colEnd').value)$('colEnd').value=db.edition.period_end;
}
