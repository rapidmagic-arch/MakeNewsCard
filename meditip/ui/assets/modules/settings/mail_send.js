/* Explicit test/newsletter preview, send confirmation and local submission history. */
let submittedMail = [];
let mailHistoryPage = null;
let historySeq = 0;
let targetPage = null;
let targetSeq = 0;
let mailSelectedIds = new Set();
let mailSelectionVersion = 0;
let mailDraft = null;
let mailPreview = null;
let mailBusy = false;
let mailOutcome = null;
const mailStatusLabels = {accepted: "MAIL_ACCEPTED", accepted_with_warning: "MAIL_WARNING", rejected: "MAIL_REJECTED", unknown: "MAIL_UNKNOWN"};
const mailOutcomeLabels = {accepted: "MAIL_SEND_ACCEPTED", accepted_with_warning: "MAIL_SEND_WARNING", rejected: "MAIL_SEND_REJECTED", unknown: "MAIL_SEND_UNKNOWN"};

function syncMailSettings(config) {
  $('dsTestSend').disabled = !(config.enabled && config.key_configured && config.username && config.sender);
}

function mailLocalTime(value) {
  if (!value) return '-';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-CA', {timeZone: 'Asia/Seoul', year: 'numeric',
    month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23'}).formatToParts(date)
    .map(part => [part.type, part.value]));
  return parts.year + '-' + parts.month + '-' + parts.day + ' ' + parts.hour + ':' + parts.minute;
}

function renderMailHistory() {
  if (!mailHistoryPage) return;
  const rows = submittedMail;
  renderMailPager($('mailHistoryPager'), mailHistoryPage, loadMailHistory);
  $('mailHistoryRows').innerHTML = rows.map(row => {
    const classification = row.status === 'accepted' ? 'ok' : row.status === 'unknown' || row.status === 'accepted_with_warning' ? 'warn' : 'muted';
    const editionLabel = row.issue_number ? uiText("UI_LIBRARY_001") + row.issue_number + uiText("UI_LIBRARY_015") :
      (row.edition_title || row.edition_id || '-');
    return '<tr><td>' + esc(mailLocalTime(row.created_at)) + '<small>' + uiText("MAIL_LOCAL_ID") + ' #' + row.id + '</small></td><td>' + esc(editionLabel) +
      '</td><td>' + esc(row.subject) + '</td><td>' + uiText(row.mode === 'test' ? "MAIL_TEST" : "MAIL_NEWSLETTER") +
      '</td><td class="mail-number">' + row.recipient_count + '</td><td><span class="mail-badge ' + classification + '">' +
      uiText(mailStatusLabels[row.status] || "MAIL_UNKNOWN") + '</span><small>' + uiText("MAIL_DELIVERY_UNCHECKED") +
      '</small></td><td>' + esc(row.mail_id || uiText("MAIL_ID_NOT_RETURNED")) + '</td><td><details data-mail-request="' + row.id + '"><summary>' + uiText("MAIL_DETAILS") +
      '</summary><small>' + uiText("MAIL_HISTORY_PROVIDER_CODE") + ': ' + esc(row.provider_status || '-') + '</small><small>' +
      uiText("MAIL_HISTORY_SENDER") + ': ' + esc(row.sender) + '</small><ul class="mail-target-list"></ul><div class="mail-pager mail-detail-pager"></div></details></td></tr>';
  }).join('') || '<tr><td colspan="8" class="mail-empty">' + uiText("MAIL_HISTORY_EMPTY") + '</td></tr>';
  $('mailHistoryStatus').textContent = '';
}

async function loadMailHistory(page=1, size=mailHistoryPage?.page_size || MAIL_PAGE_SIZE) {
  if (typeof page !== 'number') page = mailHistoryPage?.page || 1;
  const seq = ++historySeq;
  try {
    const result = await api('/api/mail/history', {page, page_size:size,
      search:$('mailHistorySearch').value, status:$('mailHistoryFilter').value});
    if (seq !== historySeq) return;
    mailHistoryPage = result;
    submittedMail = result.history || [];
    renderMailHistory();
  } catch (err) {
    if (seq === historySeq) $('mailHistoryStatus').textContent = err.message;
  }
}
$('mailHistoryRefresh').addEventListener('click', loadMailHistory);
$('mailHistorySearch').addEventListener('input', mailQueryDebounce(() => loadMailHistory(1)));
$('mailHistoryFilter').addEventListener('change', () => loadMailHistory(1));
async function loadMailHistoryTargets(detail, page=1, size=MAIL_PAGE_SIZE) {
  const list = detail.querySelector('.mail-target-list');
  list.textContent = uiText("MAIL_FETCHING");
  try {
    const result = await api('/api/mail/history', {request_id:Number(detail.dataset.mailRequest),page,page_size:size});
    if (!detail.isConnected || !detail.open) return;
    list.innerHTML = result.recipients.map(target => '<li>' + esc(target.email) +
      (target.name ? ' · ' + esc(target.name) : '') + (target.company ? ' · ' + esc(target.company) : '') + '</li>').join('');
    renderMailPager(detail.querySelector('.mail-detail-pager'), result, (p,s) => loadMailHistoryTargets(detail,p,s));
    detail.dataset.loaded = 'true';
  } catch (err) { list.textContent = err.message; }
}
$('mailHistoryRows').addEventListener('toggle', event => {
  const detail=event.target;
  if (detail.matches('details[data-mail-request]') && detail.open && !detail.dataset.loaded) loadMailHistoryTargets(detail);
}, true);

function selectedMailTargets() {
  return Array.from(mailSelectedIds);
}
function updateMailSelected() {
  const count = selectedMailTargets().length;
  $('mailSelectedCount').textContent = uiText("MAIL_SELECT") + ' ' + count + uiText("MAIL_COUNT_SUFFIX");
  $('mailPreviewButton').disabled = !count;
}
function setMailView(compose, review) {
  $('mailCompose').hidden = !compose;
  $('mailReview').hidden = !review;
  $('mailAck').checked = false;
  $('mailSubmit').disabled = true;
}
function resetMailDialog() {
  mailDraft = null;
  mailPreview = null;
  mailOutcome = null;
  $('mailDialogTitle').textContent = uiText("MAIL_SEND_DIALOG");
  $('mailDialogStatus').textContent = '';
  $('mailReviewBody').srcdoc = '';
  $('mailReviewTargets').textContent = '';
  $('mailTargetRows').innerHTML = '';
  $('mailTargetPager').replaceChildren();
  $('mailReviewPager').replaceChildren();
  $('mailTargetSearch').value = '';
  mailSelectedIds.clear();
  mailSelectionVersion++;
  targetPage = null;
  targetSeq++;
  $('mailSubject').value = '';
  $('mailBack').hidden = false;
  setMailView(false, false);
}
function closeMailDialog() {
  if (mailBusy) return;
  $('mailSendDialog').close();
}
$('mailClose').addEventListener('click', closeMailDialog);
$('mailSendDialog').addEventListener('cancel', event => {
  if (mailBusy) event.preventDefault();
});
$('mailSendDialog').addEventListener('close', () => {
  if (!mailBusy) resetMailDialog();
});
function setMailBusy(value) {
  mailBusy = value;
  $('mailClose').disabled = value;
  $('mailBack').disabled = value;
  $('mailAck').disabled = value;
  $('mailSubmit').disabled = value || !$('mailAck').checked || !!mailOutcome;
}

async function openNewsletterMail() {
  if (!db || db.edition.status !== 'confirmed' || mailBusy || $('mailSendDialog').open) return;
  resetMailDialog();
  $('mailSendDialog').showModal();
  setMailBusy(true);
  try {
    const edition = db.edition;
    mailDraft = {mode: 'newsletter', edition_id: edition.id};
    $('mailSubject').value = uiText("MAIL_SUBJECT_PREFIX") + ' ' + (edition.issue_number ? uiText("UI_LIBRARY_001") +
      edition.issue_number + uiText("UI_LIBRARY_015") : edition.title);
    setMailView(true, false);
    await loadMailTargetPage(1);
  } catch (err) {
    $('mailDialogStatus').textContent = err.message;
  } finally {
    setMailBusy(false);
  }
}
$('newsletterSend').addEventListener('click', openNewsletterMail);
function renderMailTargetPage() {
  if (!targetPage) return;
  $('mailTargetRows').innerHTML = targetPage.recipients.map(row => '<tr><td><input type="checkbox" value="' + Number(row.id) +
    '"' + (mailSelectedIds.has(row.id) ? ' checked' : '') + ' aria-label="' + esc(row.email) + '"></td><td>' + esc(row.email) +
    '</td><td>' + esc(row.name) + '</td><td>' + esc(row.company) + '</td></tr>').join('') ||
    '<tr><td colspan="4" class="mail-empty">' + uiText("MAIL_NO_TARGETS") + '</td></tr>';
  renderMailPager($('mailTargetPager'), targetPage, loadMailTargetPage);
  updateMailSelected();
}
async function loadMailTargetPage(page=1, size=targetPage?.page_size || MAIL_PAGE_SIZE) {
  const seq = ++targetSeq;
  try {
    const result = await api('/api/mail/recipients', {page,page_size:size,status:'active',search:$('mailTargetSearch').value});
    if (seq !== targetSeq || !$('mailSendDialog').open) return;
    targetPage = result; renderMailTargetPage();
  } catch(err) { $('mailDialogStatus').textContent = err.message; }
}
$('mailTargetSearch').addEventListener('input', mailQueryDebounce(() => loadMailTargetPage(1)));
$('mailTargetRows').addEventListener('change', event => {
  const input = event.target;
  if (!input.matches('input[type=checkbox]')) return;
  const id = Number(input.value);
  if (input.checked) {
    if (mailSelectedIds.size >= MAIL_SELECTION_MAX) {
      input.checked = false; $('mailDialogStatus').textContent = uiText("MAIL_SELECTION_LIMIT"); return;
    }
    mailSelectedIds.add(id);
  } else mailSelectedIds.delete(id);
  updateMailSelected();
});
$('mailSelectAll').addEventListener('click', async () => {
  if (mailBusy) return;
  const term = $('mailTargetSearch').value;
  const version = mailSelectionVersion;
  $('mailSelectAll').disabled = true;
  try {
    const result = await api('/api/mail/recipients', {status:'active',search:term,ids_only:true});
    if (!$('mailSendDialog').open || version !== mailSelectionVersion || term !== $('mailTargetSearch').value) return;
    const next = new Set([...mailSelectedIds, ...result.ids]);
    if (next.size > MAIL_SELECTION_MAX) throw Error(uiText("MAIL_SELECTION_LIMIT"));
    mailSelectedIds = next;
    renderMailTargetPage();
  } catch(err) { $('mailDialogStatus').textContent = err.message; }
  finally { $('mailSelectAll').disabled = false; }
});
$('mailClearSelection').addEventListener('click', () => {
  mailSelectionVersion++; mailSelectedIds.clear(); renderMailTargetPage();
});

function renderMailReviewPage(page=1, size=MAIL_PAGE_SIZE) {
  const data = mailLocalPage(mailPreview?.recipients || [], page,size);
  $('mailReviewTargets').innerHTML = data.rows.map(row => '<p>' + esc(row.email) +
    (row.name ? ' · ' + esc(row.name) : '') + '</p>').join('');
  renderMailPager($('mailReviewPager'),data,renderMailReviewPage);
}
async function showMailPreview(payload) {
  setMailBusy(true);
  $('mailDialogStatus').textContent = '';
  try {
    mailPreview = await api('/api/mail/preview', payload);
    mailDraft = payload;
    $('mailReviewSender').textContent = [mailPreview.sender_name, mailPreview.sender].filter(Boolean).join(' · ');
    $('mailReviewSubject').textContent = mailPreview.subject;
    $('mailReviewCount').textContent = mailPreview.recipients.length + uiText("MAIL_COUNT_SUFFIX");
    renderMailReviewPage(1);
    $('mailReviewBody').srcdoc = mailPreview.body;
    $('mailReviewFooter').hidden = !mailPreview.deny_text;
    $('mailReviewFooter').textContent = mailPreview.deny_text ? uiText("MAIL_DENY_PREVIEW") : '';
    $('mailBack').hidden = payload.mode === 'test';
    setMailView(false, true);
  } catch (err) {
    mailPreview = null;
    $('mailDialogStatus').textContent = err.message;
  } finally {
    setMailBusy(false);
  }
}
$('mailPreviewButton').addEventListener('click', async () => {
  if (mailBusy || !mailDraft) return;
  $('mailPreviewButton').disabled = true;
  await showMailPreview({...mailDraft, subject: $('mailSubject').value.trim(), recipient_ids: selectedMailTargets()});
  updateMailSelected();
});
$('dsTestSend').addEventListener('click', async () => {
  if (mailBusy || $('mailSendDialog').open) return;
  if (!$('dsTestReceiver').reportValidity() || !$('dsTestReceiver').value.trim()) {
    $('dsStatus').textContent = uiText("MAIL_EMAIL_INVALID");
    return;
  }
  resetMailDialog();
  $('mailSendDialog').showModal();
  await showMailPreview({mode: 'test', email: $('dsTestReceiver').value.trim()});
});
$('mailBack').addEventListener('click', () => {
  if (!mailBusy && !mailOutcome && mailDraft?.mode === 'newsletter') {
    mailPreview = null;
    $('mailDialogStatus').textContent = '';
    setMailView(true, false);
  }
});
$('mailAck').addEventListener('change', () => {
  $('mailSubmit').disabled = !$('mailAck').checked || mailBusy || !!mailOutcome || !mailPreview;
});
$('mailSubmit').addEventListener('click', async () => {
  if (mailBusy || !mailPreview || !$('mailAck').checked || mailOutcome) return;
  setMailBusy(true);
  $('mailDialogStatus').textContent = uiText("MAIL_SENDING");
  try {
    const result = await api('/api/mail/send', {...mailDraft, preview_token: mailPreview.preview_token, acknowledged: true});
    mailOutcome = result.status;
    $('mailDialogStatus').textContent = uiText(mailOutcomeLabels[result.status] || "MAIL_SEND_UNKNOWN") +
      (result.mail_id ? ' · mail_id: ' + result.mail_id : '') +
      (result.provider_status && result.status === 'rejected' ? ' · ' + uiText("MAIL_HISTORY_PROVIDER_CODE") + ': ' + result.provider_status : '') +
      ' ' + uiText("MAIL_SEND_RESULT_GUIDE");
  } catch (err) {
    // A lost HTTP response is not approval to send again. Require fresh review.
    mailOutcome = 'error';
    $('mailDialogStatus').textContent = err.message + ' ' + uiText("MAIL_SEND_ERROR");
  } finally {
    $('mailBack').hidden = true;
    setMailBusy(false);
    await loadMailHistory();
  }
});
