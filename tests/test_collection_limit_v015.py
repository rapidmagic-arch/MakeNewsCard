"""Period paging with a per-source record cap (default 60, adjustable)."""
from urllib.parse import parse_qs, urlparse

from meditip.collect import collect_source, list_next_url
from meditip.db import connect, setup


class FakeResponse:
    def __init__(self, url, data):
        self.url = url
        self.content = data.encode('utf-8')

    def raise_for_status(self):
        pass


def _media_page(items, page, last=3):
    rows = ''.join(
        f'<li><span class="date">{date}</span>'
        f'<a href="/user/news/{n}">테스트 기사 제목 {n}번입니다</a></li>'
        for n, date in items)
    links = ''.join(
        f'<a href="/user/news?page={n}">{n}</a>' for n in range(1, last + 1))
    return f'<ul>{rows}</ul><nav>{links}</nav>'


class MediaSession:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def get(self, url, **_):
        self.calls.append(url)
        page = int(parse_qs(urlparse(url).query).get('page', ['1'])[0])
        return FakeResponse(url, self.pages[page])


SPEC = {'key': 'dailypharm', 'group': 'industry',
        'url': 'https://www.dailypharm.com/user/news',
        'html_section': 'industry.unclassified'}


def test_industry_pages_until_period_start(tmp_path):
    session = MediaSession({
        1: _media_page([(11, '2026-12-22'), (12, '2026-12-21')], 1),
        2: _media_page([(13, '2026-12-18'), (14, '2026-12-15')], 2),
        3: _media_page([(15, '2026-12-10')], 3),
    })
    with connect(tmp_path / 'news.db') as c:
        setup(c)
        report = collect_source(c, SPEC, '2026-12-14', '2026-12-20',
                                delay=0, session=session)
    assert report['pages'] == 3
    assert report['records'] == 2  # only 12-18 and 12-15 are in period
    assert report['truncated'] is False


def test_cap_keeps_newest_and_reports_truncation(tmp_path):
    session = MediaSession({
        1: _media_page([(n, '2026-12-18') for n in range(21, 26)], 1),
        2: _media_page([(26, '2026-12-17')], 2),
    })
    with connect(tmp_path / 'news.db') as c:
        setup(c)
        report = collect_source(c, SPEC, '2026-12-14', '2026-12-20',
                                max_records=3, delay=0, session=session)
        titles = [r[0] for r in c.execute(
            'SELECT title FROM items ORDER BY url')]
    assert report['records'] == 3 and report['truncated'] is True
    assert any('최신 3건까지만 가져왔습니다' in x for x in report['issues'])
    assert len(titles) == 3


def test_cap_exactly_at_period_end_is_not_truncation(tmp_path):
    session = MediaSession({
        1: _media_page([(31, '2026-12-18'), (32, '2026-12-15'),
                        (33, '2026-12-10')], 1),
    })
    with connect(tmp_path / 'news.db') as c:
        setup(c)
        report = collect_source(c, SPEC, '2026-12-14', '2026-12-20',
                                max_records=2, delay=0, session=session)
    assert report['records'] == 2 and report['truncated'] is False
    assert not any('까지만 가져왔습니다' in x for x in report['issues'])


def test_list_next_url_generic_host_and_path():
    html = ''.join(f'<a href="/news/index.html?page={n}">{n}</a>'
                   for n in range(1, 6))
    base = 'https://www.yakup.com/news/index.html'
    assert list_next_url(html, base, {base}).endswith('page=2')


def test_list_next_url_load_more_button():
    # kpanews: "더보기" button, no numeric pagination links.
    html = ('<ul><li><a href="/news/articleView.html?idxno=1">기사 제목입니다</a></li></ul>'
            '<button type="button" onclick="moreList()">더보기</button>')
    base = 'https://www.kpanews.co.kr/news/articleList.html?view_type=sm'
    nxt = list_next_url(html, base, {base})
    assert nxt == base + '&page=2'
    nxt2 = list_next_url(html, nxt, {base, nxt})
    assert nxt2.endswith('page=3')


def test_list_next_url_load_more_data_page():
    # kpanews 더보기 버튼: data-page가 다음 페이지 번호다(실제 마크업 확인).
    html = ('<ul><li><a href="/news/articleView.html?idxno=1">기사 제목입니다</a></li></ul>'
            '<button type="button" class="button expanded nd-white list-btn-more" '
            'data-page="5">더보기</button>')
    base = 'https://www.kpanews.co.kr/news/articleList.html?view_type=sm'
    # 현재 페이지+1이 아니라 data-page 값(5)을 그대로 요청한다.
    assert list_next_url(html, base, {base}).endswith('page=5')
    # data-page가 없거나 쓸 수 없으면 기존 page 증가 방식으로 대체한다.
    page4 = base + '&page=4'
    for button in ('<button type="button" class="list-btn-more">더보기</button>',
                   '<button type="button" class="list-btn-more" data-page="">더보기</button>',
                   '<button type="button" class="list-btn-more" data-page="4">더보기</button>'):
        assert list_next_url(button, page4, {page4}).endswith('page=5')


def test_list_next_url_offset_param():
    # yakup: num_start offset pagination with numeric labels.
    html = ''.join(
        f'<a href="/news/index.html?num_start={start}&cat=all">{n}</a>'
        for n, start in ((1, 1), (2, 16), (3, 31)))
    base = 'https://www.yakup.com/news/index.html'
    nxt = list_next_url(html, base, {base})
    assert 'num_start=16' in nxt
    nxt2 = list_next_url(html, nxt, {base, nxt})
    assert 'num_start=31' in nxt2
