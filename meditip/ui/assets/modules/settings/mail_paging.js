/* Shared controls for bounded mail grids. */
const MAIL_PAGE_SIZE = 50;
const MAIL_SELECTION_MAX = 2000;
function mailQueryDebounce(fn) {
  let timer;
  return () => { clearTimeout(timer); timer = setTimeout(fn, 180); };
}
function mailLocalPage(rows, page=1, size=MAIL_PAGE_SIZE) {
  const pages = Math.max(1, Math.ceil(rows.length / size));
  page = Math.min(Math.max(page, 1), pages);
  return {rows: rows.slice((page - 1) * size, page * size), total: rows.length, page, page_size: size, pages};
}
function renderMailPager(container, data, move) {
  container.replaceChildren();
  if (!data) return;
  const start = data.total ? (data.page - 1) * data.page_size + 1 : 0;
  const end = Math.min(data.total, data.page * data.page_size);
  const label = document.createElement('span');
  label.className = 'status';
  label.textContent = start.toLocaleString('ko-KR') + '–' + end.toLocaleString('ko-KR') + ' / ' + data.total.toLocaleString('ko-KR');
  container.append(label);
  function button(action, title, disabled, page) {
    const button = document.createElement('button');
    button.type = 'button'; button.dataset.mailPage = action;
    button.textContent = title; button.disabled = disabled;
    button.setAttribute('aria-label', uiText({first:'MAIL_PAGE_FIRST',previous:'MAIL_PAGE_PREV',next:'MAIL_PAGE_NEXT',last:'MAIL_PAGE_LAST'}[action]));
    button.addEventListener('click', () => move(page, data.page_size));
    container.append(button);
  }
  button('first', '«', data.page <= 1, 1);
  button('previous', '‹', data.page <= 1, data.page - 1);
  const current = document.createElement('input');
  current.type = 'number'; current.min = 1; current.max = data.pages; current.value = data.page;
  current.setAttribute('aria-label', uiText("MAIL_PAGE_NUMBER"));
  current.addEventListener('change', () => {
    const page = Math.min(data.pages, Math.max(1, Math.trunc(Number(current.value) || 1)));
    move(page, data.page_size);
  });
  container.append(current);
  const pageLabel = document.createElement('span');
  pageLabel.textContent = '/ ' + data.pages;
  container.append(pageLabel);
  button('next', '›', data.page >= data.pages, data.page + 1);
  button('last', '»', data.page >= data.pages, data.pages);
  const size = document.createElement('select');
  size.setAttribute('aria-label', uiText("MAIL_PAGE_SIZE"));
  for (const count of [25, 50, 100]) {
    const option = document.createElement('option');
    option.value = count; option.textContent = count + uiText("MAIL_PER_PAGE");
    option.selected = count === data.page_size; size.append(option);
  }
  size.addEventListener('change', () => move(1, Number(size.value)));
  container.append(size);
}
