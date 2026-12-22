/* Explicit test/newsletter preview, send confirmation and local submission history. */
let submittedMail = [];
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
  const term = $('mailHistorySearch').value.trim().toLowerCase();
  const filter = $('mailHistoryFilter').value;
  const rows = submittedMail.filter(row => (filter === 'all' || row.status === filter) &&
    [row.id, row.subject, row.edition_id, row.issue_number, row.edition_title, row.mail_id, row.provider_status].join(' ').toLowerCase().includes(term));
  $('mailHistoryRows').innerHTML = rows.map(row => {
    const classification = row.status === 'accepted' ? 'ok' : row.status === 'unknown' || row.status === 'accepted_with_warning' ? 'warn' : 'muted';
    const targets = row.recipients.map(target => '<li>' + esc(target.email) + (target.name ? ' · ' + esc(target.name) : '') +
      (target.company ? ' · ' + esc(target.company) : '') + '</li>').join('');
    const editionLabel = row.issue_number ? uiText("UI_LIBRARY_001") + row.issue_number + uiText("UI_LIBRARY_015") :
      (row.edition_title || row.edition_id || '-');
    return '<tr><td>' + esc(mailLocalTime(row.created_at)) + '<small>' + uiText("MAIL_LOCAL_ID") + ' #' + row.id + '</small></td><td>' + esc(editionLabel) +
      '</td><td>' + esc(row.subject) + '</td><td>' + uiText(row.mode === 'test' ? "MAIL_TEST" : "MAIL_NEWSLETTER") +
      '</td><td class="mail-number">' + row.recipients.length + '</td><td><span class="mail-badge ' + classification + '">' +
      uiText(mailStatusLabels[row.status] || "MAIL_UNKNOWN") + '</span><small>' + uiText("MAIL_DELIVERY_UNCHECKED") +
      '</small></td><td>' + esc(row.mail_id || uiText("MAIL_ID_NOT_RETURNED")) + '</td><td><details><summary>' + uiText("MAIL_DETAILS") +
      '</summary><small>' + uiText("MAIL_HISTORY_PROVIDER_CODE") + ': ' + esc(row.provider_status || '-') + '</small><small>' +
      uiText("MAIL_HISTORY_SENDER") + ': ' + esc(row.sender) + '</small><ul class="mail-target-list">' + targets +
      '</ul></details></td></tr>';
  }).join('') || '<tr><td colspan="8" class="mail-empty">' + uiText("MAIL_HISTORY_EMPTY") + '</td></tr>';
  $('mailHistoryStatus').textContent = rows.length + ' / ' + submittedMail.length;
}

async function loadMailHistory() {
  try {
    const result = await api('/api/mail/history', {});
    submittedMail = result.history || [];
    renderMailHistory();
  } catch (err) {
    $('mailHistoryStatus').textContent = err.message;
  }
}
$('mailHistoryRefresh').addEventListener('click', loadMailHistory);
$('mailHistorySearch').addEventListener('input', renderMailHistory);
$('mailHistoryFilter').addEventListener('change', renderMailHistory);

function selectedMailTargets() {
  return Array.from($('mailTargetRows').querySelectorAll('input[type=checkbox]:checked')).map(input => Number(input.value));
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
    const result = await api('/api/mail/recipients', {});
    if (!result.recipients) throw Error(uiText("MAIL_NO_TARGETS"));
    mailDraft = {mode: 'newsletter', edition_id: edition.id};
    $('mailSubject').value = uiText("MAIL_SUBJECT_PREFIX") + ' ' + (edition.issue_number ? uiText("UI_LIBRARY_001") +
      edition.issue_number + uiText("UI_LIBRARY_015") : edition.title);
    const active = result.recipients.filter(row => row.active);
    $('mailTargetRows').innerHTML = active.map(row => '<tr><td><input type="checkbox" value="' + Number(row.id) +
      '" aria-label="' + esc(row.email) + '"></td><td>' + esc(row.email) + '</td><td>' + esc(row.name) +
      '</td><td>' + esc(row.company) + '</td></tr>').join('') ||
      '<tr><td colspan="4" class="mail-empty">' + uiText("MAIL_NO_TARGETS") + '</td></tr>';
    setMailView(true, false);
    updateMailSelected();
  } catch (err) {
    $('mailDialogStatus').textContent = err.message;
  } finally {
    setMailBusy(false);
  }
}
$('newsletterSend').addEventListener('click', openNewsletterMail);
$('mailTargetRows').addEventListener('change', updateMailSelected);
$('mailSelectAll').addEventListener('click', () => {
  $('mailTargetRows').querySelectorAll('input[type=checkbox]').forEach(input => input.checked = true);
  updateMailSelected();
});
$('mailClearSelection').addEventListener('click', () => {
  $('mailTargetRows').querySelectorAll('input[type=checkbox]').forEach(input => input.checked = false);
  updateMailSelected();
});

async function showMailPreview(payload) {
  setMailBusy(true);
  $('mailDialogStatus').textContent = '';
  try {
    mailPreview = await api('/api/mail/preview', payload);
    mailDraft = payload;
    $('mailReviewSender').textContent = [mailPreview.sender_name, mailPreview.sender].filter(Boolean).join(' · ');
    $('mailReviewSubject').textContent = mailPreview.subject;
    $('mailReviewCount').textContent = mailPreview.recipients.length + uiText("MAIL_COUNT_SUFFIX");
    $('mailReviewTargets').innerHTML = mailPreview.recipients.map(row => '<p>' + esc(row.email) +
      (row.name ? ' · ' + esc(row.name) : '') + '</p>').join('');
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
