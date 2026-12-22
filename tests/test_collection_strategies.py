"""Independent collection strategies can be reused by a previously unknown source."""

from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
import yaml

from meditip.collect.article_list import resolve_article_parser
from meditip.collect.collection_service import collect_source
from meditip.collect.pagination import resolve_pagination
from meditip.collect.source_profiles import source_profile, source_specs
from meditip.core.db import connect, setup
from meditip.core.messages import MessageError

ROOT = Path(__file__).resolve().parents[1]


class Response:
    def __init__(self, url, text):
        self.url = url
        self.content = text.encode("utf-8")

    def raise_for_status(self):
        pass


class OffsetSession:
    def __init__(self):
        self.offsets = []

    def get(self, url, **kwargs):
        offset = int(parse_qs(urlsplit(url).query)["num_start"][0])
        self.offsets.append(offset)
        date = {0: "2026-12-18", 16: "2026-12-10"}[offset]
        return Response(
            url,
            f'<li><a href="/user/news/{offset + 1}">2026-12-22 예정 기사 제목 테스트</a>'
            f"<span>{date} 12:00:00</span></li>",
        )


def test_all_bundled_board_sources_declare_date_strategy():
    config = yaml.safe_load((ROOT / "config/sources.yaml").read_text(encoding="utf8"))
    specs = list(source_specs(config))
    assert len(specs) == 13
    entries = (
        config["sources"]["mfds"]["boards"] + config["sources"]["industry"]["media"]
    )
    assert all("date_strategy" in spec for spec in entries)
    assert all(spec["date_strategy"] for spec in specs)
    assert {spec["date_strategy"] for spec in specs} >= {
        "mfds_row_date",
        "trailing_datetime",
        "structured_or_context",
        "dedicated_list_date",
    }


def test_custom_source_composes_offset_and_trailing_date_without_name_branch(tmp_path):
    spec = {
        "key": "custom_new_site",
        "group": "industry",
        "url": "https://example.org/user/news",
        "html_section": "industry.unclassified",
        "parse": "generic_article_link",
        "pagination": "offset_num_start",
        "date_strategy": "trailing_datetime",
    }
    session = OffsetSession()
    with connect(tmp_path / "news.db") as con:
        setup(con)
        report = collect_source(
            con, spec, "2026-12-14", "2026-12-20", delay=0, session=session
        )
        published = [r[0] for r in con.execute("SELECT published_at FROM items")]
    assert session.offsets == [0, 16]
    assert report["records"] == 1
    assert published == ["2026-12-18"]
    assert report["undated"] == 0


def test_dedicated_date_selector_does_not_guess_from_headline():
    spec = {
        "key": "custom_dedicated",
        "group": "industry",
        "url": "https://example.org/user/news",
        "parse": "generic_article_link",
        "pagination": "page_param",
        "date_strategy": "dedicated_list_date",
        "date_selector": ".published",
    }
    parse = resolve_article_parser(spec, source_profile(spec))
    rows = parse(
        '<ul><li><a href="/user/news/1">2026-12-22 관련 테스트 기사</a>'
        '<span class="published">2026-12-18</span></li>'
        '<li><a href="/user/news/2">2026-12-20 다른 기사 테스트</a></li></ul>',
        spec["url"],
    )
    assert [row["published_at"] for row in rows] == ["2026-12-18", None]


def test_paging_start_is_independent_of_article_strategy():
    spec = {
        "key": "custom_zero_based",
        "group": "industry",
        "url": "https://example.org/user/news?page=9",
        "page_start": 0,
    }
    pager = resolve_pagination(spec, source_profile(spec))
    assert pager.initial_url.endswith("page=0")
    assert pager.next_url(
        '<a href="?page=1">2</a>', pager.initial_url, {pager.initial_url}
    ).endswith("page=1")


def test_unknown_strategy_fails_closed():
    with pytest.raises(MessageError) as exc:
        source_profile(
            {"key": "custom_bad", "group": "industry", "date_strategy": "not_supported"}
        )
    assert exc.value.code == "SOURCE_STRATEGY_INVALID"
