"""Review screen HTTP endpoints (transport handled by core.http)."""

import base64
import binascii
import json

import yaml

from meditip.core.db import connect, edition_rows
from meditip.core.edition_state import require_draft
from meditip.core.managed_files import safe_stem
from meditip.core.messages import AI_KEY_MISSING, AI_NO_ARTICLES
from meditip.review.ai_review import ask, review_payload
from meditip.review.ai_review import configured as ai_configured
from meditip.review.groups import delete_group, list_groups, save_group, with_groups
from meditip.review.review import (
    bulk_industry,
    import_ai,
    prepare,
    repair_medicaltimes_metadata,
)


def route_get_api_review_groups(self, ctx, p):
    db_path = ctx.db_path
    with connect(db_path) as con:
        self._json({"groups": list_groups(con)})
    return


def route_get_api_ai_job(self, ctx, p):
    self._json(ctx.jobs.ai_snapshot())
    return


def route_get_export_ai(self, ctx, p):
    db_path = ctx.db_path
    managed = ctx.managed
    active = ctx.active
    eid = active["edition"]
    with connect(db_path) as con:
        payload = review_payload(con, eid)
    body = json.dumps(payload, ensure_ascii=False, indent=2)
    managed.export_file(eid, "ai", "candidates", body, ".json")
    self._respond(
        200,
        body,
        "application/json; charset=utf-8",
        download=f"ai_candidates_{safe_stem(eid)}.json",
    )
    return


def route_post_api_article_recheck(self, ctx, p, obj):
    db_path = ctx.db_path
    editorial_path = ctx.editorial_path
    active = ctx.active
    lock = ctx.jobs.lock
    fetch_medicaltimes_detail = ctx.fetch_medicaltimes_detail
    item_id = obj.get("item_id")
    if not isinstance(item_id, str):
        raise ValueError("Select an article")
    with lock, connect(db_path) as con:
        if ctx.jobs.busy_locked():
            raise ValueError("수집 또는 분석 작업 종료 후 재확인하세요.")
        ed = require_draft(con, active["edition"])
        row = next((x for x in edition_rows(con, ed["id"]) if x["id"] == item_id), None)
        if row is None or row["source_key"] != "medicaltimes":
            raise ValueError("현재 초안의 메디칼타임즈 기사만 지원합니다.")
    # Network request outside the write lock; verify state again before writing.
    metadata = fetch_medicaltimes_detail(row["url"])
    with lock, connect(db_path) as con:
        if active["edition"] != ed["id"] or ctx.jobs.busy_locked():
            raise ValueError(
                "작업 회차 또는 수집 상태가 변경되었습니다. 다시 확인하세요."
            )
        rules = yaml.safe_load(editorial_path.read_text(encoding="utf8"))
        result = repair_medicaltimes_metadata(
            con,
            ed["id"],
            item_id,
            row["content_sha"],
            metadata,
            with_groups(con, rules),
        )
    self._json({"ok": True, **result})
    return


def route_post_api_ai_review(self, ctx, p, obj):
    db_path = ctx.db_path
    active = ctx.active
    lock = ctx.jobs.lock
    with lock:
        if ctx.jobs.busy_locked():
            self._json({"error": "수집 또는 AI 분석이 이미 진행 중입니다."}, 409)
            return
        with connect(db_path) as con:
            require_draft(con, active["edition"])
            payload = review_payload(con, active["edition"], obj.get("ids"))
        if not payload["items"]:
            raise ValueError(AI_NO_ARTICLES)
        if not ai_configured():
            raise ValueError(AI_KEY_MISSING)
        ctx.jobs.start_ai_locked(payload, active["edition"])
    self._json({"ok": True, "total": len(payload["items"])}, 202)
    return


def route_post_api_ai_ask(self, ctx, p, obj):
    db_path = ctx.db_path
    active = ctx.active
    with connect(db_path) as con:
        result = ask(con, active["edition"], obj.get("question"), obj.get("ids"))
    self._json(result)
    return


def route_post_api_review_groups_save(self, ctx, p, obj):
    db_path = ctx.db_path
    lock = ctx.jobs.lock
    with lock, connect(db_path) as con:
        group_id = save_group(con, obj)
        self._json({"ok": True, "id": group_id, "groups": list_groups(con)})
        return


def route_post_api_review_groups_delete(self, ctx, p, obj):
    db_path = ctx.db_path
    lock = ctx.jobs.lock
    with lock, connect(db_path) as con:
        delete_group(con, obj.get("id"))
        self._json({"ok": True, "groups": list_groups(con)})
        return


def route_post_api_review_groups_recalculate(self, ctx, p, obj):
    db_path = ctx.db_path
    editorial_path = ctx.editorial_path
    active = ctx.active
    lock = ctx.jobs.lock
    with lock, connect(db_path) as con:
        require_draft(con, active["edition"])
        rules = yaml.safe_load(editorial_path.read_text(encoding="utf8"))
        current_undated = [
            r["id"]
            for r in edition_rows(con, active["edition"])
            if not r["published_at"]
        ]
        count = prepare(
            con, active["edition"], with_groups(con, rules), extra_ids=current_undated
        )
        self._json({"ok": True, "candidates": count})
        return


def route_post_api_industry_bulk(self, ctx, p, obj):
    db_path = ctx.db_path
    active = ctx.active
    lock = ctx.jobs.lock
    with lock, connect(db_path) as con:
        result = bulk_industry(
            con, active["edition"], obj.get("mode"), obj.get("ids"), obj.get("value")
        )
        self._json({"ok": True, **result})
        return


def route_post_api_ai_import(self, ctx, p, obj):
    db_path = ctx.db_path
    managed = ctx.managed
    active = ctx.active
    lock = ctx.jobs.lock
    with lock, connect(db_path) as con:
        eid = active["edition"]
        require_draft(con, eid)
        if "content" in obj:
            try:
                raw = base64.b64decode(obj["content"], validate=True)
            except (ValueError, TypeError, binascii.Error):
                raise ValueError("Invalid JSON file")
            if not raw or len(raw) > 1_000_000:
                raise ValueError("JSON size must be 1..1000000 bytes")
            payload = json.loads(raw.decode("utf-8-sig"))
        else:
            payload = obj
            raw = json.dumps(obj, ensure_ascii=False, indent=2).encode("utf8")
        if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
            raise ValueError("items array required")
        saved = managed.import_file(
            eid, "ai", obj.get("filename") or "ai_result", raw, ".json"
        )
        touched = import_ai(con, eid, payload)
        self._json({"ok": True, "analysed": touched, "managed_file": saved})
        return


GET_ROUTES = {
    "/api/review-groups": route_get_api_review_groups,
    "/api/ai/job": route_get_api_ai_job,
    "/export/ai": route_get_export_ai,
}


POST_ROUTES = {
    "/api/article/recheck": route_post_api_article_recheck,
    "/api/ai/review": route_post_api_ai_review,
    "/api/ai/ask": route_post_api_ai_ask,
    "/api/review-groups/save": route_post_api_review_groups_save,
    "/api/review-groups/delete": route_post_api_review_groups_delete,
    "/api/review-groups/recalculate": route_post_api_review_groups_recalculate,
    "/api/industry/bulk": route_post_api_industry_bulk,
    "/api/ai/import": route_post_api_ai_import,
}
