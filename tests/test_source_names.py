"""Configured source names are rendered without duplicate display dictionaries."""

from pathlib import Path

from meditip.core.db import connect, edition_rows, ensure_edition, save_item, setup
from meditip.edit.decisions import set_top_order
from meditip.edit.edition_confirmation import confirm, confirmed_html
from meditip.preview.content_blocks import source_name
from meditip.preview.rendering import render
from meditip.review.editorial_review import prepare

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "meditip/preview/templates/892_slots_original.html"


def test_configured_source_name_is_shared_by_review_and_both_templates(tmp_path):
    from meditip.core.db import sync_source_labels

    with connect(tmp_path / "labels.db") as con:
        setup(con)
        ensure_edition(con, "w", "2026-12-14", "2026-12-20")
        iid = save_item(
            con,
            {
                "source_key": "custom_example",
                "source_group": "industry",
                "section": "industry.market",
                "url": "https://example.org/user/news/7",
                "title": "샘플 뉴스 기사 제목입니다",
                "published_at": "2026-12-18",
            },
        )
        sync_source_labels(con, [{"key": "custom_example", "label": "신규 언론 이름"}])
        con.commit()
        prepare(con, "w")
        set_top_order(con, "w", [iid])
        row = edition_rows(con, "w")[0]
        assert row["source_label"] == "신규 언론 이름"
        assert source_name(row) == "신규 언론 이름"
        for template_id in ("classic", "outlook_cards"):
            assert "신규 언론 이름" in render(
                con, "w", TEMPLATE, preview=True, template_id=template_id
            )
        con.execute("UPDATE editions SET template_id='outlook_cards' WHERE id='w'")
        con.commit()
        confirm(con, "w", TEMPLATE, "tester", "999")
        original = confirmed_html(con, "w")
        sync_source_labels(con, [{"key": "custom_example", "label": "변경 이름"}])
        assert confirmed_html(con, "w") == original and "신규 언론 이름" in original


def test_historical_and_company_names_have_single_fallback():
    from meditip.collect.source_labels import fallback_source_labels

    assert (
        source_name({"source_key": "dailypharm", "source_group": "industry"})
        == fallback_source_labels()["dailypharm"]
    )
    assert (
        source_name(
            {
                "source_key": "company_manual",
                "source_group": "company",
                "original_metadata": '{"publisher":"사용자 지정 이름"}',
            }
        )
        == "사용자 지정 이름"
    )
