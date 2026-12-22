"""Regression fixtures reflecting site structure observed during count validation."""

from urllib.parse import parse_qs, urlsplit

from meditip.collect.strategies.article_list import resolve_article_parser
from meditip.collect.strategies.date_parsing import norm_date
from meditip.collect.strategies.pagination import resolve_pagination
from meditip.collect.source_profiles import source_profile


def test_scoped_link_extraction_ignores_duplicate_sidebar_without_date():
    spec = {
        "key": "medisobizanews",
        "group": "industry",
        "url": "https://www.medisobizanews.com/news/articleList.html",
        "parse": "generic_article_link",
        "list_selector": "#section-list li",
        "link_selector": "h4.titles a",
        "date_strategy": "dedicated_list_date",
        "date_selector": "em.info.dated",
    }
    html = """<ul id="section-list"><li><h4 class="titles"><a href="/news/articleView.html?idxno=145885">기사 제목 확인용 테스트</a></h4><em class="info dated">2026-12-18 16:17</em></li></ul>
    <aside><li><a href="/news/articleView.html?idxno=145885">기사 제목 확인용 테스트</a></li><li><a href="/news/articleView.html?idxno=55555">사이드바 기사는 수집하지 않음</a></li></aside>"""
    parse = resolve_article_parser(
        spec, source_profile(spec), ("2026-12-14", "2026-12-20")
    )
    rows = parse(html, spec["url"])
    assert len(rows) == 1 and rows[0]["published_at"] == "2026-12-18"


def test_dedicated_short_date_uses_period_year():
    spec = {
        "key": "kpanews",
        "group": "industry",
        "url": "https://www.kpanews.co.kr/news/articleList.html",
        "list_selector": "li.altlist-webzine-item",
        "link_selector": "h2.altlist-subject a",
        "date_strategy": "dedicated_list_date",
        "date_selector": ".altlist-info .altlist-info-item:last-child",
    }
    html = """<li class="altlist-webzine-item"><h2 class="altlist-subject"><a href="/news/articleView.html?idxno=12345">테스트 약사공론 기사 제목</a></h2><div class="altlist-info"><span class="altlist-info-item">기자</span><span class="altlist-info-item">12-30 19:29</span></div></li>"""
    rows = resolve_article_parser(
        spec, source_profile(spec), ("2026-12-28", "2027-01-03")
    )(html, spec["url"])
    assert rows[0]["published_at"] == "2026-12-30"


def test_offset_only_uses_explicit_forward_offsets_not_generic_page_links():
    spec = {
        "key": "yakup",
        "group": "industry",
        "url": "https://www.yakup.com/news/index.html?num_start=16&cat=all",
        "pagination": "offset_num_start",
        "offset_step": 16,
    }
    pager = resolve_pagination(spec, source_profile(spec))
    assert parse_qs(urlsplit(pager.initial_url).query)["num_start"] == ["0"]
    current = "https://www.yakup.com/news/index.html?num_start=16&cat=all"
    html = '<a href="javascript:goPage(2)">2</a><a href="?num_start=32&cat=all"><span></span></a>'
    next_url = pager.next_url(html, current, {pager.initial_url, current})
    assert parse_qs(urlsplit(next_url).query)["num_start"] == ["32"]
    assert "page" not in parse_qs(urlsplit(next_url).query)


def test_rss_gmt_midnight_converted_to_korean_publication_date():
    assert norm_date("Sun, 20 Dec 2026 23:17:00 GMT") == "2026-12-21"
    assert norm_date("2026-12-20T23:17:00Z") == "2026-12-21"
    assert norm_date("2026-12-20 23:17:00") == "2026-12-20"


def test_kpanews_more_public_json_metadata_and_page_url():
    from meditip.collect.adapters.kpanews import KpanewsMore, parse_kpanews_json
    from urllib.parse import parse_qs, urlsplit

    html = """<button class="list-btn-more" data-page="1">더보기</button><script>var params = {}; params['view_type']="sm"; params['total']="258057"; params['list_per_page']="20"; params['page_per_page']="10"; params['page']="1"; params['box_idxno']="0"; params['list_page_limit']="200";</script>"""
    base = "https://www.kpanews.co.kr/news/articleList.html?view_type=sm"
    pager = KpanewsMore.from_page(html, base)
    url = pager.page_url(2)
    assert urlsplit(url).path == "/news/ajaxArticlePaging.php"
    assert parse_qs(urlsplit(url).query)["page"] == ["2"]
    assert parse_qs(urlsplit(url).query)["total"] == ["258057"]
    assert pager.page_url(201) is None
    data = '{"result":"success","msg":"ok","data":[{"idxno":"551261","pub_date":"2026-12-11","title":"개인정보 &apos;식약처&apos; 관련 기사"}]}'
    rows = parse_kpanews_json(data, base, "kpanews", "industry.unclassified")
    assert rows[0]["published_at"] == "2026-12-11"
    assert rows[0]["title"] == "개인정보 '식약처' 관련 기사"
    assert rows[0]["url"].endswith("idxno=551261")


def test_mfds_law_external_official_link_has_revision_identity():
    spec = {
        "key": "laws",
        "group": "mfds",
        "url": "https://www.mfds.go.kr/brd/m_203/list.do",
        "parse": "mfds_board_link_or_onclick",
        "date_strategy": "mfds_row_date",
    }
    parse = resolve_article_parser(
        spec, source_profile(spec), ("2026-12-14", "2026-12-20")
    )
    html = """<div class="bbs_list01"><ul><li><div class="num">1</div><div class="center_column"><a class="title" href="https://www.law.go.kr/법령/의약품부작용피해구제에관한규정">의약품 부작용 피해구제 관련 일부개정령 알림</a></div><div class="right_column">2026-12-15</div></li></ul></div>"""
    rows = parse(html, spec["url"])
    assert len(rows) == 1 and rows[0]["published_at"] == "2026-12-15"
    assert rows[0]["url"].startswith("https://www.law.go.kr/")
    new = parse(html.replace("2026-12-15", "2026-12-16"), spec["url"])
    assert rows[0]["id"] != new[0]["id"]


def test_kpanews_official_list_fetches_two_older_pages(tmp_path):
    import json
    from meditip.collect.collection_service import collect_source
    from meditip.core.db import connect, setup

    class Response:
        def __init__(self, url, body):
            self.url = url
            self.content = body.encode("utf8")

        def raise_for_status(self):
            pass

    class Session:
        def __init__(self):
            self.calls = []

        def get(self, url, **kwargs):
            self.calls.append(url)
            if urlsplit(url).path.endswith("articleList.html"):
                return Response(
                    url,
                    """<li class="altlist-webzine-item"><h2 class="altlist-subject"><a href="/news/articleView.html?idxno=1">테스트 기사 제목입니다</a></h2><div class="altlist-info"><span class="altlist-info-item">12-18 12:00</span></div></li><button class="list-btn-more" data-page="1">더보기</button><script>var params = {};params['view_type']="sm";params['total']="4";params['list_per_page']="1";params['page_per_page']="10";params['page']="1";params['box_idxno']="0";params['list_page_limit']="200";</script>""",
                )
            page = int(parse_qs(urlsplit(url).query)["page"][0])
            assert kwargs["headers"]["X-Requested-With"] == "XMLHttpRequest"
            date = {2: "2026-12-15", 3: "2026-12-13", 4: "2026-12-12"}[page]
            return Response(
                url,
                json.dumps(
                    {
                        "result": "success",
                        "data": [
                            {
                                "idxno": str(page),
                                "title": "테스트 추가 기사 제목",
                                "pub_date": date,
                            }
                        ],
                    }
                ),
            )

    spec = {
        "key": "kpanews",
        "group": "industry",
        "url": "https://www.kpanews.co.kr/news/articleList.html?view_type=sm",
        "pagination": "load_more_page",
        "list_selector": "li.altlist-webzine-item",
        "link_selector": "h2.altlist-subject a",
        "date_strategy": "dedicated_list_date",
        "date_selector": ".altlist-info .altlist-info-item:last-child",
    }
    session = Session()
    with connect(tmp_path / "news.db") as con:
        setup(con)
        result = collect_source(
            con,
            spec,
            "2026-12-14",
            "2026-12-20",
            delay=0,
            session=session,
            max_records=500,
        )
    assert (
        result["pages"] == 4
        and result["in_period_records"] == 2
        and result["undated"] == 0
    )
    assert len(session.calls) == 4


def test_medisobi_requests_html_and_follows_dynamic_total(tmp_path):
    from meditip.collect.collection_service import collect_source
    from meditip.core.db import connect, setup

    class Response:
        def __init__(self, url, body):
            self.url = url
            self.content = body.encode("utf8")

        def raise_for_status(self):
            pass

    class Session:
        def __init__(self):
            self.pages = []

        def get(self, url, **kwargs):
            query = parse_qs(urlsplit(url).query)
            page = int(query.get("page", ["1"])[0])
            self.pages.append(page)
            assert kwargs["headers"].get("Accept") == "text/html,application/xhtml+xml"
            if page > 1:
                assert query["total"] == ["123456"]
                assert query["sc_order_by"] == ["E"]
            date = {1: "2026-12-20", 2: "2026-12-14", 3: "2026-12-13"}[page]
            return Response(
                url,
                f'<ul id="section-list"><li><h4 class="titles"><a href="/news/articleView.html?idxno={145885 + page}">테스트 뉴스 기사 제목</a></h4><em class="info dated">{date} 12:00</em></li></ul><a href="?page={page + 1}&total=123456&sc_order_by=E">{page + 1}</a>',
            )

    spec = {
        "key": "medisobizanews",
        "group": "industry",
        "url": "https://www.medisobizanews.com/news/articleList.html?page=1&sc_order_by=E",
        "pagination": "page_param",
        "parse": "generic_article_link",
        "list_selector": "#section-list li",
        "link_selector": "h4.titles a",
        "date_strategy": "dedicated_list_date",
        "date_selector": "em.info.dated",
    }
    session = Session()
    with connect(tmp_path / "news.db") as con:
        setup(con)
        result = collect_source(
            con,
            spec,
            "2026-12-14",
            "2026-12-20",
            session=session,
            delay=0,
            max_records=500,
        )
    assert session.pages == [1, 2, 3]
    assert result["in_period_records"] == 2 and result["undated"] == 0
