/* Local recipient list, CSV review and explicit exclusion/restore. */
let mailRecipients = [];
let recipientPage = null;
let recipientRequestSeq = 0;
let recipientCsvRows = [];
let editedRecipientId = null;
let recipientImport = null;
const mailRecipientStatus = {new: "MAIL_NEW", duplicate: "MAIL_DUPLICATE", invalid: "MAIL_INVALID", archived: "MAIL_ARCHIVED"};

function renderMailRecipients() {
  if (!recipientPage) return;
  $('recipientSummary').textContent = uiText("MAIL_ACTIVE_COUNT") + ' ' + recipientPage.active_count + uiText("MAIL_COUNT_SUFFIX") + ' · ' +
    uiText("MAIL_ARCHIVED_COUNT") + ' ' + recipientPage.archived_count + uiText("MAIL_COUNT_SUFFIX");
  const rows = mailRecipients;
  renderMailPager($('recipientPager'), recipientPage, loadMailRecipients);
  $('recipientRows').innerHTML = rows.map(row => '<tr><td>' + esc(row.email) + '</td><td>' + esc(row.name) +
    '</td><td>' + esc(row.company) + '</td><td><span class="mail-badge ' + (row.active ? 'ok' : 'muted') + '">' +
    uiText(row.active ? "MAIL_ACTIVE" : "MAIL_ARCHIVED") + '</span></td><td class="mail-row-actions">' +
    (row.active ? '<button type="button" data-mail-recipient-edit="' + row.id + '">' + uiText("MAIL_EDIT") + '</button>' +
      '<button type="button" data-mail-recipient-archive="' + row.id + '">' + uiText("MAIL_ARCHIVE") + '</button>' :
      '<button type="button" data-mail-recipient-restore="' + row.id + '">' + uiText("MAIL_RESTORE") + '</button>') + '</td></tr>').join('') ||
    '<tr><td colspan="5" class="mail-empty">' + uiText("MAIL_EMPTY_RECIPIENTS") + '</td></tr>';
}

async function loadMailRecipients(page=1, size=recipientPage?.page_size || MAIL_PAGE_SIZE) {
  if (typeof page !== 'number') page = recipientPage?.page || 1;
  const seq = ++recipientRequestSeq;
  try {
    const result = await api('/api/mail/recipients', {page, page_size: size,
      search: $('recipientSearch').value, status: $('recipientFilter').value});
    if (seq !== recipientRequestSeq) return;
    recipientPage = result;
    mailRecipients = result.recipients || [];
    renderMailRecipients();
  } catch (err) {
    if (seq === recipientRequestSeq) $('recipientStatus').textContent = err.message;
  }
}

function resetRecipientForm() {
  editedRecipientId = null;
  $('recipientForm').reset();
  $('recipientFormTitle').textContent = uiText("MAIL_ADD_RECIPIENT");
  $('recipientEditorRow').hidden = true;
  $('recipientAddRow').disabled = false;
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
    resetRecipientForm();
    await loadMailRecipients(recipientPage?.page || 1);
    $('recipientStatus').textContent = uiText("MAIL_SAVED");
  } catch (err) {
    $('recipientStatus').textContent = err.message;
  } finally {
    $('recipientSave').disabled = false;
  }
});

$('recipientAddRow').addEventListener('click', () => {
  resetRecipientForm();
  $('recipientEditorRow').hidden = false;
  $('recipientAddRow').disabled = true;
  $('recipientEmail').focus();
});
$('recipientCancel').addEventListener('click', resetRecipientForm);
$('recipientSearch').addEventListener('input', mailQueryDebounce(() => loadMailRecipients(1)));
$('recipientFilter').addEventListener('change', () => loadMailRecipients(1));
$('recipientRefresh').addEventListener('click', loadMailRecipients);
$('recipientRows').addEventListener('click', async event => {
  const edit = event.target.closest('[data-mail-recipient-edit]');
  const archive = event.target.closest('[data-mail-recipient-archive]');
  const restore = event.target.closest('[data-mail-recipient-restore]');
  if (edit) {
    const row = mailRecipients.find(r => r.id === Number(edit.dataset.mailRecipientEdit));
    if (!row) return;
    editedRecipientId = row.id;
    $('recipientEditorRow').hidden = false;
    $('recipientAddRow').disabled = true;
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
    if (editedRecipientId === id) resetRecipientForm();
    await loadMailRecipients(recipientPage?.page || 1);
    $('recipientStatus').textContent = uiText(archive ? "MAIL_REMOVED" : "MAIL_RESTORED");
  } catch (err) {
    $('recipientStatus').textContent = err.message;
  } finally {
    button.disabled = false;
  }
});

function resetRecipientImport(clearFile = true) {
  recipientImport = null;
  recipientCsvRows = [];
  $('recipientCsvPager').replaceChildren();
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
function acceptRecipientCsv(file) {
  if (!file || !/\.csv$/i.test(file.name)) {
    resetRecipientImport();
    $('recipientStatus').textContent = uiText("MAIL_CSV_FILE_TYPE");
    return false;
  }
  if (file.size > 500000 || file.size < 1) {
    resetRecipientImport();
    $('recipientStatus').textContent = uiText("MAIL_CSV_SIZE");
    return false;
  }
  resetRecipientImport(false);
  $('recipientStatus').textContent = '';
  return true;
}
$('recipientCsvFile').addEventListener('change', () => acceptRecipientCsv($('recipientCsvFile').files[0]));
const recipientCsvDrop = $('recipientCsvDrop');
recipientCsvDrop.addEventListener('dragover', event => {
  event.preventDefault();
  if (!$('recipientCsvChoose').disabled) recipientCsvDrop.classList.add('is-dragover');
});
recipientCsvDrop.addEventListener('dragleave', event => {
  if (!recipientCsvDrop.contains(event.relatedTarget)) recipientCsvDrop.classList.remove('is-dragover');
});
recipientCsvDrop.addEventListener('drop', event => {
  event.preventDefault();
  recipientCsvDrop.classList.remove('is-dragover');
  if ($('recipientCsvChoose').disabled) return;
  if (event.dataTransfer.files.length !== 1) {
    $('recipientStatus').textContent = uiText("MAIL_CSV_FILE_TYPE"); return;
  }
  const transfer = new DataTransfer();
  transfer.items.add(event.dataTransfer.files[0]);
  $('recipientCsvFile').files = transfer.files;
  acceptRecipientCsv($('recipientCsvFile').files[0]);
});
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
    recipientCsvRows = result.rows;
    renderRecipientCsvPage(1);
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
    await loadMailRecipients(1);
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

function renderRecipientCsvPage(page=1, size=MAIL_PAGE_SIZE) {
  const data = mailLocalPage(recipientCsvRows, page, size);
  $('recipientCsvRows').innerHTML = data.rows.map(row => '<tr><td>' + row.row + '</td><td>' + esc(row.email) +
    '</td><td>' + esc(row.name) + '</td><td>' + esc(row.company) +
    '</td><td><span class="mail-badge ' + (row.status === 'new' ? 'ok' : row.status === 'invalid' ? 'warn' : 'muted') + '">' +
    uiText(mailRecipientStatus[row.status]) + '</span></td></tr>').join('');
  renderMailPager($('recipientCsvPager'), data, renderRecipientCsvPage);
}
