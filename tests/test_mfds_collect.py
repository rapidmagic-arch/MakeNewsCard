"""No-network MFDS source adapter tests: date filters, identity, partial audit."""
from urllib.parse import parse_qs, urlparse

from meditip.collect.collection_service import collect_source
from meditip.collect.adapters.mfds_board import mfds_canonical_link, mfds_post_key
from meditip.core.db import connect, setup


class FakeResponse:
    def __init__(self, url, data):
        self.url = url
        self.content = data.encode('utf-8') if isinstance(data, str) else data

    def raise_for_status(self):
        pass


class FakeSession:
    def __init__(self, rss_fail=False):
        self.calls = []
        self.rss_fail = rss_fail

    def get(self, url, **_):
        self.calls.append(url)
        if 'rss/brd.do' in url:
            if self.rss_fail:
                raise ConnectionError('RSS unavailable')
            return FakeResponse(url, '''<rss version="2.0"><channel>
            <item><title>Official first item</title><link>https://www.mfds.go.kr/brd/m_99/view.do?seq=101</link><pubDate>Tue, 17 Nov 2026 08:00:00 +0900</pubDate></item>
            <item><title>Missing board item</title><link>https://www.mfds.go.kr/brd/m_99/view.do?seq=999</link><pubDate>Wed, 18 Nov 2026 08:00:00 +0900</pubDate></item>
            </channel></rss>''')
        page = parse_qs(urlparse(url).query)['page'][0]
        if page == '1':
            return FakeResponse(url, '''<table>
                <tr><td>2026-11-17</td><td><a href="/brd/m_99/view.do?seq=101&amp;page=1">Official first item</a></td></tr>
                <tr><td>2026-11-17</td><td><a href="/brd/m_99/view.do?page=2&amp;seq=101">Official first item</a></td></tr>
                <tr><td>2026-11-01</td><td><a href="/brd/m_99/view.do?seq=88">Older item ignored</a></td></tr>
            </table>''')
        return FakeResponse(url, '''<table>
            <tr><td>2026-11-18</td><td><a href="/brd/m_99/view.do?seq=102">Second official item</a></td></tr>
            <tr><td>2026-11-17</td><td><a href="/brd/m_99/view.do?seq=101">Official first item</a></td></tr>
        </table>''')


def test_mfds_identity_removes_search_query_only_for_known_board():
    u = 'https://www.mfds.go.kr/brd/m_99/view.do?seq=101&page=4&srchFr=2026-11-16'
    assert mfds_post_key(u) == ('99', '101')
    assert mfds_canonical_link(u) == 'https://www.mfds.go.kr/brd/m_99/view.do?seq=101'
    other = 'https://www.mfds.go.kr/brd/m_99/view.do?foo=4'
    assert mfds_post_key(other) is None and mfds_canonical_link(other) == other


def test_date_pagination_dedup_and_rss_audit(tmp_path,monkeypatch):
    from meditip.collect.adapters import rss_parser
    monkeypatch.setattr(rss_parser,"RSS_ENABLED",True)
    session = FakeSession()
    spec = {'key':'press', 'group':'mfds', 'url':'https://www.mfds.go.kr/brd/m_99/list.do',
            'html_section':'mfds.press', 'rss_id':'ntc0021'}
    with connect(tmp_path/'news.db') as c:
        setup(c)
        report=collect_source(c,spec,'2026-11-16','2026-11-22','board',delay=0,session=session)
        assert report['status']=='partial'
        assert report['records']==2 and report['duplicate_rows']==2
        assert report['rss_crosscheck']['rss_not_on_board_count']==1
        rows=c.execute('SELECT url, source_id FROM items ORDER BY url').fetchall()
        assert [r['source_id'] for r in rows]==['101','102']
        assert all('page=' not in r['url'] for r in rows)
        assert report['pages']==3  # page 3 repeats page 2 and stops the scan
        for page in session.calls[:2]:
            q=parse_qs(urlparse(page).query)
            assert q['srchFr']==['2026-11-16'] and q['srchTo']==['2026-11-22']
        # Repeat scan must not insert new rows despite URL pagination differences.
        collect_source(c,spec,'2026-11-16','2026-11-22','board',delay=0,session=FakeSession())
        assert c.execute('SELECT COUNT(*) FROM items').fetchone()[0] == 2


def test_rss_failure_does_not_discard_board_records(tmp_path,monkeypatch):
    from meditip.collect.adapters import rss_parser
    monkeypatch.setattr(rss_parser,"RSS_ENABLED",True)
    spec = {'key':'press', 'group':'mfds', 'url':'https://www.mfds.go.kr/brd/m_99/list.do',
            'html_section':'mfds.press', 'rss_id':'ntc0021'}
    with connect(tmp_path/'news.db') as c:
        setup(c)
        report=collect_source(c,spec,'2026-11-16','2026-11-22',delay=0,session=FakeSession(rss_fail=True))
        assert report['records']==2
        assert report['rss_crosscheck']['status']=='failed'
        assert c.execute('SELECT COUNT(*) FROM items').fetchone()[0] == 2
        assert report['status']=='partial'


def test_absent_rss_mapping_is_explicit(tmp_path):
    spec = {'key':'enacted_notices','group':'mfds', 'url':'https://www.mfds.go.kr/brd/m_99/list.do',
            'html_section':'mfds.regulations'}
    with connect(tmp_path/'news.db') as c:
        setup(c)
        report=collect_source(c,spec,'2026-11-16','2026-11-22',delay=0,session=FakeSession())
        assert report['rss_crosscheck']['status']=='disabled'
        assert report['records']==2


class LawsSession:
    """Law board list HTML carries no article links; RSS data0003 does."""
    def __init__(self):
        self.calls = []

    def get(self, url, **_):
        self.calls.append(url)
        if 'rss/brd.do' in url:
            assert 'brdId=data0003' in url
            return FakeResponse(url, '''<rss version="2.0"><channel>
            <item><title>「의약품 부작용 피해구제에 관한 규정 시행규칙」 일부개정령 공포 알림</title><link>https://www.mfds.go.kr/brd/m_203/view.do?seq=3426</link><pubDate>Mon, 21 Dec 2026 04:31:19 GMT</pubDate></item>
            <item><title>기간 밖 법령 알림</title><link>https://www.mfds.go.kr/brd/m_203/view.do?seq=3400</link><pubDate>Thu, 04 Jun 2026 00:56:45 GMT</pubDate></item>
            </channel></rss>''')
        return FakeResponse(url, '<html><body><p>법령정보 안내</p></body></html>')


def test_laws_board_without_article_links_falls_back_to_rss(tmp_path,monkeypatch):
    from meditip.collect.adapters import rss_parser
    monkeypatch.setattr(rss_parser,"RSS_ENABLED",True)
    spec = {'key':'laws','group':'mfds','url':'https://www.mfds.go.kr/brd/m_203/list.do',
            'html_section':'mfds.regulations','rss_id':'data0003'}
    with connect(tmp_path/'laws.db') as c:
        setup(c)
        report=collect_source(c,spec,'2026-12-14','2026-12-22','board',delay=0,session=LawsSession())
        assert report['records']==1
        assert not any('기사 목록을 읽지 못했습니다' in x for x in report['issues'])
        assert any('공식 RSS로 수집' in x for x in report['issues'])
        row=c.execute('SELECT url, published_at FROM items').fetchone()
        assert row['url']=='https://www.mfds.go.kr/brd/m_203/view.do?seq=3426'
        assert row['published_at']=='2026-12-21'


class LawsOnclickSession:
    """Law board rows navigate via onclick; detail form is view.do?seq=."""
    def __init__(self):
        self.calls = []

    def get(self, url, **_):
        self.calls.append(url)
        if 'rss/brd.do' in url:
            return FakeResponse(url, '<rss version="2.0"><channel></channel></rss>')
        page = parse_qs(urlparse(url).query)['page'][0]
        if page != '1':
            return FakeResponse(url, '<html><body></body></html>')
        return FakeResponse(url, '''<ul>
        <li><span class="num">718</span>
          <a href="#none" onclick="fn_view('3426')"><span class="tit">「의약품 부작용 피해구제에 관한 규정 시행규칙」 일부개정령 공포 알림</span></a>
          <span>담당부서 | 의약품안전평가과</span><span class="date">2026-12-15</span></li>
        <li><span class="num">717</span>
          <a href="javascript:void(0);" onclick="goView(3420)"><span class="tit">「의료기기법 시행규칙」 일부개정령 공포 알림</span></a>
          <span>담당부서 | 의료기기정책과</span><span class="date">2026-12-09</span></li>
        </ul>''')  # noqa: E501


def test_laws_board_onclick_rows_collect_directly(tmp_path):
    from meditip.collect.adapters.mfds_board import mfds_list_url
    q = parse_qs(urlparse(mfds_list_url(
        'https://www.mfds.go.kr/brd/m_203/list.do', 1, '2026-12-14', '2026-12-20')).query)
    assert q['itm_seq_1'] == ['0'] and q['multi_itm_seq'] == ['0']
    assert q['srchFr'] == ['2026-12-14'] and q['page'] == ['1']
    spec = {'key':'laws','group':'mfds','url':'https://www.mfds.go.kr/brd/m_203/list.do',
            'html_section':'mfds.regulations','rss_id':'data0003'}
    session = LawsOnclickSession()
    with connect(tmp_path/'laws2.db') as c:
        setup(c)
        report = collect_source(c, spec, '2026-12-14', '2026-12-20', 'board',
                                delay=0, session=session)
        assert report['records'] == 1  # 12-09 row is outside the period
        assert not any('공식 RSS로 수집' in x for x in report['issues'])
        row = c.execute('SELECT url, published_at, title FROM items').fetchone()
        assert row['url'] == 'https://www.mfds.go.kr/brd/m_203/view.do?seq=3426'
        assert row['published_at'] == '2026-12-15'
        assert '담당부서' not in row['title']


def test_mfds_row_date_column_wins_over_title_date_and_long_row():
    """Posting date is the row's last column; title dates must not win."""
    from meditip.collect.strategies.article_list import parse_public_list
    filler = '첨부파일 설명 ' * 80  # pushes the date column past 500 chars
    html = f'''<ul><li>
      <a href="/brd/m_207/view.do?seq=15223">「의약품 등의 안전에 관한 규칙」 일부개정고시(2026-12-01) 알림</a>
      <span>담당부서 | 의약품정책과</span><span>조회수 | 123</span>
      <span>{filler}</span><span>2026-12-18</span></li></ul>'''
    rows = parse_public_list(html.encode(), 'https://www.mfds.go.kr/brd/m_207/list.do',
                             'enacted_notices', 'mfds', 'mfds.regulations')
    assert len(rows) == 1
    assert rows[0]['published_at'] == '2026-12-18'
