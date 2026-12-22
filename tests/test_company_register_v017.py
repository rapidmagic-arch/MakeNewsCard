import pytest
from meditip.core.db import connect, setup, ensure_edition, edition_rows
from meditip.edit.decisions import register_company


@pytest.fixture
def testdb(tmp_path):
    with connect(tmp_path / 'news.db') as c:
        setup(c)
        ensure_edition(c, 'test', '2026-12-14', '2026-12-20', 'test edition')
        yield c


def test_title_and_url_only(testdb):
    iid = register_company(testdb, 'test', {
        'title': '직접 등록 소식', 'url': 'https://example.org/news/1'})
    rows = edition_rows(testdb, 'test')
    assert [r['id'] for r in rows] == [iid]
    assert rows[0]['include_detail']


def test_date_outside_period_is_allowed(testdb):
    iid = register_company(testdb, 'test', {
        'title': '기간 밖 소식', 'url': 'https://example.org/news/2',
        'published_at': '2026-11-01'})
    rows = edition_rows(testdb, 'test')
    assert [r['id'] for r in rows] == [iid]
    assert rows[0]['published_at'] == '2026-11-01'


def test_missing_title_or_bad_url_rejected(testdb):
    with pytest.raises(ValueError):
        register_company(testdb, 'test', {'url': 'https://example.org/news/3'})
    with pytest.raises(ValueError):
        register_company(testdb, 'test', {'title': '제목', 'url': 'not-a-url'})
    with pytest.raises(ValueError):
        register_company(testdb, 'test', {
            'title': '제목', 'url': 'https://example.org/news/4',
            'published_at': '2026-13-40'})
