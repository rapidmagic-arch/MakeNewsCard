"""Period paging with a per-source record cap (default 60, adjustable)."""
from urllib.parse import parse_qs, urlparse

from meditip.collect.collection_service import collect_source
from meditip.collect.strategies.article_list import parse_public_list
from meditip.collect.strategies.pagination import list_next_url
from meditip.collect.source_profiles import source_specs
from meditip.core.db import connect, setup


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
        for n, start in ((1, 0), (2, 16), (3, 32)))
    base = 'https://www.yakup.com/news/index.html?num_start=0'
    nxt = list_next_url(html, base, {base})
    assert 'num_start=16' in nxt
    nxt2 = list_next_url(html, nxt, {base, nxt})
    assert 'num_start=32' in nxt2


def test_list_next_url_page_fallback_keeps_total():
    # 메디소비자뉴스 articleList: 숫자 페이지 링크가 없어도 page를 올려
    # 직접 요청하고, 페이지네이션 링크의 total/box_idxno를 유지한다.
    html = ('<ul><li><span class="date">2026-12-20</span>'
            '<a href="/news/articleView.html?idxno=1">기사 제목입니다</a></li></ul>'
            '<a href="/news/articleList.html?page=1&total=92963&box_idxno=&view_type=sm">1</a>')
    base = 'https://www.medisobizanews.com/news/articleList.html?box_idxno=&view_type=sm'
    nxt = list_next_url(html, base, {base}, page_fallback=True)
    assert 'page=2' in nxt and 'total=92963' in nxt and 'view_type=sm' in nxt
    # fallback 없이는 기존대로 None (오프셋 방식 수집원 보호)
    assert list_next_url(html, base, {base}) is None


def test_medisobiza_homepage_url_normalized_to_list():
    config = {'sources': {'mfds': {'boards': []}, 'industry': {'media': [
        {'key': 'medisobizanews', 'label': '메디소비자뉴스',
         'url': 'https://www.medisobizanews.com/'}]}}}
    spec = list(source_specs(config))[0]
    assert spec['url'].endswith('/news/articleList.html?box_idxno=&view_type=sm')


def test_medisobiza_pages_until_period_start_without_pagination_links(tmp_path):
    # 페이지네이션 링크가 없는 목록에서도 기간 시작일까지 페이지를 넘긴다.
    def page(items):
        rows = ''.join(
            f'<li><span class="date">{date}</span>'
            f'<a href="/news/articleView.html?idxno={n}">메디소비자뉴스 기사 {n}번 제목</a></li>'
            for n, date in items)
        return f'<ul>{rows}</ul>'
    session = MediaSession({
        1: page([(n, '2026-12-22') for n in range(1, 21)]),
        2: page([(n, '2026-12-20') for n in range(21, 41)]),
        3: page([(n, '2026-12-14') for n in range(41, 61)]),
        4: page([(61, '2026-12-10')]),
    })
    spec = {'key': 'medisobizanews', 'group': 'industry',
            'url': 'https://www.medisobizanews.com/news/articleList.html?box_idxno=&view_type=sm',
            'html_section': 'industry.unclassified'}
    with connect(tmp_path / 'news.db') as c:
        setup(c)
        report = collect_source(c, spec, '2026-12-14', '2026-12-20',
                                delay=0, session=session)
    assert report['pages'] == 4
    assert report['records'] == 40  # 12-20 20건 + 12-14 20건


def test_dailypharm_trailing_datetime_wins_over_excerpt_dates():
    # 데일리팜 목록 항목: 제목+긴 요약 뒤에 발행 일시가 붙는다. 요약 속
    # 날짜가 아니라 말미 일시를 발행일로 읽어야 기간 판정이 맞는다.
    excerpt = '2026년 11월 9일 발표된 자료를 인용한 긴 요약 문장입니다. ' * 30
    html = ('<ul><li><a href="/user/news/12345">데일리팜 테스트 기사 제목'
            f'{excerpt} 2026-12-18 10:29:57 김지은 기자</a></li>'
            '<li><a href="/user/news/12346">기간 밖 데일리팜 기사 제목'
            f'{excerpt} 2026-12-10 08:56:17 이혜경 기자</a></li></ul>')
    rows = parse_public_list(html, 'https://www.dailypharm.com/user/news',
                             'dailypharm', 'industry', 'industry.unclassified')
    by_url = {r['url']: r['published_at'] for r in rows}
    assert by_url['https://www.dailypharm.com/user/news/12345'] == '2026-12-18'
    assert by_url['https://www.dailypharm.com/user/news/12346'] == '2026-12-10'


def test_list_next_url_ignores_rank_number_article_links():
    # 데일리팜 사이드바 순위 숫자(기사 링크)를 페이지 번호로 읽으면 안 된다.
    html = ''.join(f'<a href="/user/news/{900 + n}">{n}</a>' for n in range(1, 11))
    base = 'https://www.dailypharm.com/user/news'
    assert list_next_url(html, base, {base}) is None


def test_kpanews_short_date_gets_period_year():
    # 약사공론 목록 날짜는 연도 없이 "12-22 19:29" 형태다. 기간 기준
    # 연도를 붙여야 기간 판정과 멈춤 조건이 동작한다.
    html = ('<ul>'
            '<li><a href="/news/articleView.html?idxno=1">약사공론 기사 제목 하나</a>'
            '<span>임태균 기자</span><span>12-22 19:29</span></li>'
            '<li><a href="/news/articleView.html?idxno=2">약사공론 기사 제목 둘</a>'
            '<span>김정주 기자</span><span>12-18 17:06</span></li></ul>')
    base = 'https://www.kpanews.co.kr/news/articleList.html?view_type=sm'
    rows = parse_public_list(html, base, 'kpanews', 'industry',
                             'industry.unclassified',
                             period=('2026-12-14', '2026-12-20'))
    by_url = {r['url']: r['published_at'] for r in rows}
    assert by_url['https://www.kpanews.co.kr/news/articleView.html?idxno=1'] == '2026-12-22'
    assert by_url['https://www.kpanews.co.kr/news/articleView.html?idxno=2'] == '2026-12-18'
    # 연말연시 기간: 12월 기사는 전년도, 1월 기사는 다음 해로 붙는다.
    rows = parse_public_list(html.replace('12-22', '01-02').replace('12-18', '12-30'),
                             base, 'kpanews', 'industry',
                             'industry.unclassified',
                             period=('2026-12-28', '2027-01-03'))
    by_url = {r['url']: r['published_at'] for r in rows}
    assert by_url['https://www.kpanews.co.kr/news/articleView.html?idxno=1'] == '2027-01-02'
    assert by_url['https://www.kpanews.co.kr/news/articleView.html?idxno=2'] == '2026-12-30'


def test_generic_load_more_pages_stop_at_period_start(tmp_path):
    # 연도 없는 날짜도 기간 판정에 들어가, 기간 시작일보다 오래된
    # 페이지에서 멈추고 기간 밖 기사는 수집되지 않는다.
    def page(items, next_page=None):
        rows = ''.join(
            f'<li><a href="/news/articleView.html?idxno={n}">약사공론 기사 {n}번 제목</a>'
            f'<span>기자</span><span>{date} 12:00</span></li>'
            for n, date in items)
        button = (f'<button type="button" class="list-btn-more" '
                  f'data-page="{next_page}">더보기</button>') if next_page else ''
        return f'<ul>{rows}</ul>{button}'
    session = MediaSession({
        1: page([(1, '12-22'), (2, '12-21')], next_page=2),
        2: page([(3, '12-18'), (4, '12-15')], next_page=3),
        3: page([(5, '12-10')]),
    })
    spec = {'key': 'custom_load_more', 'group': 'industry', 'pagination':'load_more_page',
            'url': 'https://www.kpanews.co.kr/news/articleList.html?view_type=sm',
            'html_section': 'industry.unclassified'}
    with connect(tmp_path / 'news.db') as c:
        setup(c)
        report = collect_source(c, spec, '2026-12-14', '2026-12-20',
                                delay=0, session=session)
    assert report['pages'] == 3
    assert report['records'] == 2  # 12-18, 12-15만 기간 안
    assert report['undated'] == 0


def test_yakup_num_start_offset_sequence():
    # 약업신문 num_start: 1페이지 0, 2페이지 16, 3페이지 32 (16씩 증가).
    from meditip.collect.strategies.pagination import normalize_start_url
    base = 'https://www.yakup.com/news/index.html'
    start = normalize_start_url(base, 'yakup')
    assert 'num_start=0' in start
    # 등록 주소에 이전 오프셋이 있어도 항상 첫 페이지부터 수집한다.
    assert normalize_start_url(base + '?num_start=16', 'yakup').endswith('num_start=0')
    html = ''.join(
        f'<a href="/news/index.html?num_start={offset}&cat=all">{n}</a>'
        for n, offset in ((1, 0), (2, 16), (3, 32)))
    nxt = list_next_url(html, start, {start})
    assert 'num_start=16' in nxt
    nxt2 = list_next_url(html, nxt, {start, nxt})
    assert 'num_start=32' in nxt2
    # 숫자 링크가 없어도 오프셋을 16씩 올려 직접 요청한다.
    plain = '<ul><li><a href="/news/index.html?mode=view&nid=1">약업신문 기사 제목</a></li></ul>'
    assert 'num_start=16' in list_next_url(plain, start, {start})
    assert 'num_start=32' in list_next_url(plain, nxt, {start, nxt})
