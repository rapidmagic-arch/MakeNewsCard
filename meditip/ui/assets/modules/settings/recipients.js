/* Local recipient list, CSV review and explicit exclusion/restore. */
let mailRecipients = [];
let editedRecipientId = null;
let recipientImport = null;
const mailRecipientStatus = {new: "MAIL_NEW", duplicate: "MAIL_DUPLICATE", invalid: "MAIL_INVALID", archived: "MAIL_ARCHIVED"};

function renderMailRecipients() {
  const term = $('recipientSearch').value.trim().toLowerCase();
  const status = $('recipientFilter').value;
  const active = mailRecipients.filter(row => row.active).length;
  $('recipientSummary').textContent = uiText("MAIL_ACTIVE_COUNT") + ' ' + active + uiText("MAIL_COUNT_SUFFIX") + ' · ' +
    uiText("MAIL_ARCHIVED_COUNT") + ' ' + (mailRecipients.length - active) + uiText("MAIL_COUNT_SUFFIX");
  const rows = mailRecipients.filter(row => (status === 'all' || (status === 'active') === Boolean(row.active)) &&
    [row.email, row.name, row.company].join(' ').toLowerCase().includes(term));
  $('recipientRows').innerHTML = rows.map(row => '<tr><td>' + esc(row.email) + '</td><td>' + esc(row.name) +
    '</td><td>' + esc(row.company) + '</td><td><span class="mail-badge ' + (row.active ? 'ok' : 'muted') + '">' +
    uiText(row.active ? "MAIL_ACTIVE" : "MAIL_ARCHIVED") + '</span></td><td class="mail-row-actions">' +
    (row.active ? '<button type="button" data-mail-recipient-edit="' + row.id + '">' + uiText("MAIL_EDIT") + '</button>' +
      '<button type="button" data-mail-recipient-archive="' + row.id + '">' + uiText("MAIL_ARCHIVE") + '</button>' :
      '<button type="button" data-mail-recipient-restore="' + row.id + '">' + uiText("MAIL_RESTORE") + '</button>') + '</td></tr>').join('') ||
    '<tr><td colspan="5" class="mail-empty">' + uiText("MAIL_EMPTY_RECIPIENTS") + '</td></tr>';
}

async function loadMailRecipients() {
  try {
    const result = await api('/api/mail/recipients', {});
    mailRecipients = result.recipients || [];
    renderMailRecipients();
  } catch (err) {
    $('recipientStatus').textContent = err.message;
  }
}

function resetRecipientForm() {
  editedRecipientId = null;
  $('recipientForm').reset();
  $('recipientFormTitle').textContent = uiText("MAIL_ADD_RECIPIENT");
}

$('recipientForm').addEventListener('submit', async event => {
  event.preventDefault();
  $('recipientSave').disabled = true;
  try {
    const result = await api('/api/mail/recipients/save', {
      ...(editedRecipientId === null ? {} : {id: editedRecipientId}),
      email: $('recipientEmail').value.trim(),
      name: $('recipientName').value.trim(),
      company: $('recipientCompany').value.trim(),
    });
    mailRecipients = result.recipients;
    resetRecipientForm();
    renderMailRecipients();
    $('recipientStatus').textContent = uiText("MAIL_SAVED");
  } catch (err) {
    $('recipientStatus').textContent = err.message;
  } finally {
    $('recipientSave').disabled = false;
  }
});

$('recipientCancel').addEventListener('click', resetRecipientForm);
$('recipientSearch').addEventListener('input', renderMailRecipients);
$('recipientFilter').addEventListener('change', renderMailRecipients);
$('recipientRefresh').addEventListener('click', loadMailRecipients);
$('recipientRows').addEventListener('click', async event => {
  const edit = event.target.closest('[data-mail-recipient-edit]');
  const archive = event.target.closest('[data-mail-recipient-archive]');
  const restore = event.target.closest('[data-mail-recipient-restore]');
  if (edit) {
    const row = mailRecipients.find(r => r.id === Number(edit.dataset.mailRecipientEdit));
    if (!row) return;
    editedRecipientId = row.id;
    $('recipientEmail').value = row.email;
    $('recipientName').value = row.name;
    $('recipientCompany').value = row.company;
    $('recipientFormTitle').textContent = uiText("MAIL_EDIT_RECIPIENT");
    $('recipientEmail').focus();
    return;
  }
  if (!archive && !restore) return;
  const button = archive || restore;
  const action = archive ? 'archive' : 'restore';
  const id = Number(archive ? archive.dataset.mailRecipientArchive : restore.dataset.mailRecipientRestore);
  if (!confirm(uiText(archive ? "MAIL_ARCHIVE_CONFIRM" : "MAIL_RESTORE_CONFIRM"))) return;
  button.disabled = true;
  try {
    const result = await api('/api/mail/recipients/' + action, {id});
    mailRecipients = result.recipients;
    if (editedRecipientId === id) resetRecipientForm();
    renderMailRecipients();
    $('recipientStatus').textContent = uiText(archive ? "MAIL_REMOVED" : "MAIL_RESTORED");
  } catch (err) {
    $('recipientStatus').textContent = err.message;
  } finally {
    button.disabled = false;
  }
});

function resetRecipientImport(clearFile = true) {
  recipientImport = null;
  if (clearFile) $('recipientCsvFile').value = '';
  $('recipientCsvFilename').textContent = $('recipientCsvFile').files[0]?.name || uiText("MAIL_NO_FILE");
  $('recipientCsvReview').hidden = true;
  $('recipientCsvImport').disabled = true;
  $('recipientCsvPreview').disabled = !$('recipientCsvFile').files.length;
}

$('recipientCsvSample').addEventListener('click', () => {
  const blob = new Blob(['\ufeffemail,name,company\r\nname@example.com,홍길동,Example\r\n'], {type: 'text/csv;charset=utf-8'});
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = uiText("MAIL_CSV_SAMPLE_NAME");
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
$('recipientCsvChoose').addEventListener('click', () => $('recipientCsvFile').click());
$('recipientCsvFile').addEventListener('change', () => resetRecipientImport(false));
$('recipientCsvCancel').addEventListener('click', () => resetRecipientImport());
$('recipientCsvPreview').addEventListener('click', async () => {
  const file = $('recipientCsvFile').files[0];
  if (!file) return;
  $('recipientCsvPreview').disabled = true;
  $('recipientCsvChoose').disabled = true;
  $('recipientStatus').textContent = uiText("MAIL_PENDING_REVIEW");
  try {
    if (file.size > 500000) throw Error(uiText("MAIL_CSV_SIZE"));
    const file_base64 = await fileBase64(file);
    const result = await api('/api/mail/recipients/csv-preview', {file_base64});
    if ($('recipientCsvFile').files[0] !== file) return;
    recipientImport = {file_base64, fingerprint: result.fingerprint};
    $('recipientCsvRows').innerHTML = result.rows.map(row => '<tr><td>' + row.row + '</td><td>' + esc(row.email) +
      '</td><td>' + esc(row.name) + '</td><td>' + esc(row.company) +
      '</td><td><span class="mail-badge ' + (row.status === 'new' ? 'ok' : row.status === 'invalid' ? 'warn' : 'muted') + '">' +
      uiText(mailRecipientStatus[row.status]) + '</span></td></tr>').join('');
    $('recipientCsvSummary').textContent = uiText("MAIL_CSV_NEW_COUNT") + ' ' + result.counts.new + ' · ' +
      uiText("MAIL_CSV_DUP_COUNT") + ' ' + result.counts.duplicate + ' · ' + uiText("MAIL_CSV_INVALID_COUNT") + ' ' +
      result.counts.invalid + ' · ' + uiText("MAIL_CSV_ARCHIVED_COUNT") + ' ' + result.counts.archived;
    $('recipientCsvReview').hidden = false;
    $('recipientCsvImport').disabled = !result.counts.new;
    $('recipientStatus').textContent = '';
  } catch (err) {
    resetRecipientImport(false);
    $('recipientStatus').textContent = err.message;
  } finally {
    $('recipientCsvChoose').disabled = false;
    $('recipientCsvPreview').disabled = !$('recipientCsvFile').files.length;
  }
});

$('recipientCsvImport').addEventListener('click', async () => {
  if (!recipientImport) return;
  $('recipientCsvImport').disabled = true;
  $('recipientCsvChoose').disabled = true;
  $('recipientCsvCancel').disabled = true;
  try {
    const result = await api('/api/mail/recipients/csv-import', recipientImport);
    mailRecipients = result.recipients;
    renderMailRecipients();
    resetRecipientImport();
    $('recipientStatus').textContent = uiText("MAIL_CSV_ADDED") + ' ' + result.added + uiText("MAIL_COUNT_SUFFIX");
  } catch (err) {
    resetRecipientImport(false);
    $('recipientStatus').textContent = err.message;
  } finally {
    $('recipientCsvChoose').disabled = false;
    $('recipientCsvCancel').disabled = false;
  }
});
