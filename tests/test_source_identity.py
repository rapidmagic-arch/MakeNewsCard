"""Stable per-source article identities across pagination URL changes."""

from meditip.core.db import connect, edition_rows, ensure_edition, save_item, setup
from meditip.edit.decisions import update_decision
from meditip.review.editorial_review import prepare


def test_same_site_article_id_is_reused_when_list_offset_changes(tmp_path):
    with connect(tmp_path / "news.db") as con:
        setup(con)
        ensure_edition(con, "w", "2026-12-14", "2026-12-20")
        item = {
            "source_key": "yakup",
            "source_group": "industry",
            "section": "industry.market",
            "source_id": "12345",
            "url": "https://www.yakup.com/news/index.html?mode=view&nid=12345&num_start=16",
            "title": "테스트 뉴스 제목입니다",
            "published_at": "2026-12-18",
        }
        first = save_item(con, item)
        con.commit()
        prepare(con, "w")
        update_decision(
            con, "w", first, {"title_override": "편집한 제목", "include_detail": True}
        )
        second = save_item(
            con,
            {
                **item,
                "url": "https://www.yakup.com/news/index.html?mode=view&nid=12345&num_start=32",
            },
        )
        con.commit()
        prepare(con, "w")
        assert first == second
        assert con.execute("SELECT count(*) FROM items").fetchone()[0] == 1
        rows = edition_rows(con, "w")
        assert len(rows) == 1 and rows[0]["title_override"] == "편집한 제목"
        independent = save_item(con, {**item, "source_key": "different_site"})
        assert independent != first
        assert con.execute("SELECT count(*) FROM items").fetchone()[0] == 2


def test_preexisting_url_keyed_row_keeps_its_legacy_id(tmp_path):
    from meditip.core.db import record_id

    with connect(tmp_path / "legacy.db") as con:
        setup(con)
        item = {
            "source_key": "yakup",
            "source_group": "industry",
            "section": "industry.market",
            "source_id": "12345",
            "url": "https://www.yakup.com/news/index.html?mode=view&nid=12345&num_start=0",
            "title": "테스트 뉴스 제목입니다",
            "published_at": "2026-12-18",
        }
        legacy = record_id(item["source_key"], item["url"])
        assert save_item(con, {**item, "id": legacy}) == legacy
        assert (
            save_item(
                con, {**item, "url": item["url"].replace("num_start=0", "num_start=16")}
            )
            == legacy
        )
        assert con.execute("SELECT count(*) FROM items").fetchone()[0] == 1
