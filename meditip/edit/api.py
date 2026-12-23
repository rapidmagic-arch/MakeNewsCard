"""Edit screen HTTP endpoints (transport handled by core.http)."""

import json
import re

import yaml

from meditip.collect.source_links import (
    SEARCH,
    approval_search_url,
    resolve_source_link,
)
from meditip.core.db import connect, edition_rows, ensure_edition, get_edition
from meditip.core.edition_state import require_draft
from meditip.core.messages import (
    MessageError,
    error_payload,
)
from meditip.core.request_validation import validate_dates as _dates
from meditip.edit.decisions import (
    register_company,
    set_company_order,
    set_top_order,
    update_decision,
)
from meditip.edit.edition_confirmation import confirm_details, week_label
from meditip.preview.content_blocks import top_output_rows
from meditip.review.review_groups import with_groups
from meditip.review.editorial_review import prepare


def route_get_api_edition(self, ctx, p):
    db_path = ctx.db_path
    active = ctx.active
    with connect(db_path) as con:
        edition = get_edition(con, active["edition"])
        items = edition_rows(con, active["edition"])
        top_output_ids = [
            x["id"] for x in top_output_rows(items, edition["top_target"])
        ]
        if edition["status"] == "confirmed":
            frozen = con.execute(
                "SELECT raw_json FROM edition_confirmations WHERE edition_id=?",
                (active["edition"],),
            ).fetchone()
            snapshot = json.loads(frozen["raw_json"]) if frozen else {}
            top_output_ids = snapshot.get("top_output_ids")
            if isinstance(snapshot.get("items"), list):
                items = snapshot["items"]
        # Never mix historic global runs or other editions into current counters.
        runs = [
            dict(r)
            for r in con.execute(
                "SELECT r.*,sc.label AS source_label FROM runs r LEFT JOIN source_catalog sc ON sc.source_key=r.source_key WHERE r.edition_id=? ORDER BY r.id DESC LIMIT 200",
                (active["edition"],),
            )
        ]
        total_runs = con.execute(
            "SELECT COUNT(*) FROM runs WHERE edition_id=?", (active["edition"],)
        ).fetchone()[0]
        undated = sum(
            not item.get("published_at") and item.get("source_group") != "company"
            for item in items
        )
        out_of_period = sum(
            bool(item.get("published_at"))
            and item.get("source_group") != "company"
            and not edition["period_start"]
            <= item["published_at"]
            <= edition["period_end"]
            for item in items
        )
        confirmation = confirm_details(con, active["edition"])
        for item in items:
            item["original_url"], item["original_link_kind"] = resolve_source_link(item)
        approval_links = {
            kind: approval_search_url(
                kind, edition["period_start"], edition["period_end"]
            )
            for kind in SEARCH
        }
    self._json(
        {
            "edition": edition,
            "items": items,
            "runs": runs,
            "confirmation": confirmation,
            "top_output_ids": top_output_ids,
            "approval_links": approval_links,
            "week_label": week_label(edition["period_start"], edition["period_end"]),
            "run_total": total_runs,
            "undated_count": undated,
            "out_of_period_count": out_of_period,
        }
    )
    return


def route_get_api_editions(self, ctx, p):
    db_path = ctx.db_path
    active = ctx.active
    with connect(db_path) as con:
        editions = [
            dict(row)
            for row in con.execute(
                "SELECT id,title,period_start,period_end,status,issue_number,confirmed_at FROM editions ORDER BY created_at DESC,id DESC"
            )
        ]
    self._json({"active": active["edition"], "editions": editions})
    return


def route_post_api_edition_select(self, ctx, p, obj):
    db_path = ctx.db_path
    active = ctx.active
    lock = ctx.jobs.lock
    target = obj.get("edition_id")
    if not isinstance(target, str):
        raise MessageError('EDITION_SELECTION_REQUIRED')
    with lock:
        if ctx.jobs.busy_locked():
            self._json(error_payload('EDITION_SWITCH_WHILE_WORKING'), 409)
            return
        with connect(db_path) as con:
            get_edition(con, target)
        active["edition"] = target
    self._json({"ok": True, "edition_id": target})
    return


def route_post_api_edition_new(self, ctx, p, obj):
    db_path = ctx.db_path
    editorial_path = ctx.editorial_path
    active = ctx.active
    lock = ctx.jobs.lock
    start, end = obj.get("start"), obj.get("end")
    _dates(start, end)
    count = obj.get("target", 4)
    if isinstance(count, bool) or not isinstance(count, int) or not 0 <= count <= 100:
        raise MessageError('TOP_TARGET_INVALID')
    title = obj.get("title") or f"{start}~{end}"
    if not isinstance(title, str) or len(title) > 120:
        raise MessageError('EDITION_TITLE_INVALID')
    with lock:
        if ctx.jobs.busy_locked():
            self._json(
                error_payload('EDITION_SWITCH_WHILE_WORKING'), 409
            )
            return
        eid = obj.get("edition_id") or f"edition-{start}-{end}"
        if not isinstance(eid, str) or not re.fullmatch(r"[0-9A-Za-z_-]{4,72}", eid):
            raise MessageError('EDITION_ID_FORMAT')
        with connect(db_path) as con:
            ensure_edition(con, eid, start, end, title, count)
            actual = get_edition(con, eid)
            if (actual["period_start"], actual["period_end"]) != (start, end):
                raise MessageError('EDITION_ID_PERIOD_LINKED')
            if actual["status"] == "draft":
                rules = yaml.safe_load(editorial_path.read_text(encoding="utf8"))
                prepare(con, eid, with_groups(con, rules))
        active["edition"] = eid
    self._json({"ok": True, "edition_id": eid})
    return


def route_post_api_company_register(self, ctx, p, obj):
    db_path = ctx.db_path
    editorial_path = ctx.editorial_path
    active = ctx.active
    lock = ctx.jobs.lock
    with lock, connect(db_path) as con:
        rules = yaml.safe_load(editorial_path.read_text(encoding="utf8"))
        iid = register_company(con, active["edition"], obj, with_groups(con, rules))
        self._json({"ok": True, "item_id": iid})
        return


def route_post_api_company_order(self, ctx, p, obj):
    db_path = ctx.db_path
    active = ctx.active
    lock = ctx.jobs.lock
    with lock, connect(db_path) as con:
        set_company_order(con, active["edition"], obj.get("ids"))
        self._json({"ok": True})
        return


def route_post_api_decision(self, ctx, p, obj):
    db_path = ctx.db_path
    active = ctx.active
    lock = ctx.jobs.lock
    with lock, connect(db_path) as con:
        update_decision(con, active["edition"], obj["item_id"], obj["changes"])
    self._json({"ok": True})


def route_post_api_top_order(self, ctx, p, obj):
    db_path = ctx.db_path
    active = ctx.active
    lock = ctx.jobs.lock
    with lock, connect(db_path) as con:
        set_top_order(con, active["edition"], obj["ids"])
    self._json({"ok": True})


def route_post_api_target(self, ctx, p, obj):
    db_path = ctx.db_path
    active = ctx.active
    lock = ctx.jobs.lock
    with lock, connect(db_path) as con:
        require_draft(con, active["edition"])
        num = obj["count"]
        if isinstance(num, bool) or not isinstance(num, int) or not 0 <= num <= 100:
            raise MessageError('TOP_TARGET_INVALID')
        con.execute(
            "UPDATE editions SET top_target=? WHERE id=?", (num, active["edition"])
        )
        con.commit()
    self._json({"ok": True})


GET_ROUTES = {
    "/api/edition": route_get_api_edition,
    "/api/editions": route_get_api_editions,
}


POST_ROUTES = {
    "/api/edition/select": route_post_api_edition_select,
    "/api/edition/new": route_post_api_edition_new,
    "/api/company/register": route_post_api_company_register,
    "/api/company/order": route_post_api_company_order,
    "/api/decision": route_post_api_decision,
    "/api/top-order": route_post_api_top_order,
    "/api/target": route_post_api_target,
}
