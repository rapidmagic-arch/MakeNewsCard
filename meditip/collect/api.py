"""Collect screen HTTP endpoints (transport handled by core.http)."""

import base64
import binascii

import yaml

from meditip.collect.adapters import rss_parser
from meditip.collect.source_profiles import MAX_RECORDS_LIMIT, MAX_RECORDS_PER_SOURCE
from meditip.collect.adapters.approval_records import SPECS as APPROVAL_SPECS
from meditip.collect.adapters.approval_records import (
    ensure_single_approval_mode,
    import_approval_bytes,
)
from meditip.core.db import connect
from meditip.core.edition_state import require_draft
from meditip.core.messages import MessageError, error_payload
from meditip.core.request_validation import validate_dates as _dates
from meditip.review.editorial_review import prepare
from meditip.review.review_groups import with_groups


def route_get_api_sources(self, ctx, p):
    configured = ctx.configured
    self._json(
        {
            "sources": [
                {
                    "key": x["key"],
                    "group": x["group"],
                    "method": x["method"],
                    "url": x["url"],
                    "label": x.get("label", ""),
                    "pagination": x.get("pagination", ""),
                    "parse": x.get("parse", ""),
                    "date_strategy": x.get("date_strategy", ""),
                    "rss_available": rss_parser.RSS_ENABLED and bool(x.get("rss_id") or x.get("rss_ids")),
                    "rights_check_required": bool(x.get("rights_check_required")),
                }
                for x in configured.values()
            ]
        }
    )
    return


def route_get_api_collection(self, ctx, p):
    job_snapshot = ctx.jobs.snapshot
    self._json(job_snapshot())
    return


def route_post_api_collect(self, ctx, p, obj):
    db_path = ctx.db_path
    configured = ctx.configured
    active = ctx.active
    lock = ctx.jobs.lock
    job_snapshot = ctx.jobs.snapshot
    keys = obj.get("sources")
    mode = obj.get("method", "board")
    start, end = obj.get("start"), obj.get("end")
    _dates(start, end)
    if not isinstance(keys, list) or not keys or len(keys) > len(configured):
        raise MessageError('SOURCE_SELECTION_REQUIRED')
    if any(not isinstance(k, str) or k not in configured for k in keys) or len(
        keys
    ) != len(set(keys)):
        raise MessageError('SOURCE_SELECTION_INVALID')
    if mode not in ("rss", "board"):
        raise MessageError('COLLECTION_METHOD_INVALID')
    if mode == "rss" and not rss_parser.RSS_ENABLED:
        raise MessageError("RSS_DISABLED")
    if mode == "rss" and any(
        not (configured[k].get("rss_id") or configured[k].get("rss_ids"))
        or configured[k]["group"] != "mfds"
        for k in keys
    ):
        raise MessageError('RSS_NOT_CONFIGURED')
    max_records = obj.get("max_records", MAX_RECORDS_PER_SOURCE)
    if (
        isinstance(max_records, bool)
        or not isinstance(max_records, int)
        or not 1 <= max_records <= MAX_RECORDS_LIMIT
    ):
        raise MessageError('SOURCE_RECORD_LIMIT_INVALID')
    if (
        any(configured[k]["group"] == "industry" for k in keys)
        and obj.get("rights_acknowledged") is not True
    ):
        raise MessageError('MEDIA_RIGHTS_REQUIRED')
    with lock:
        if ctx.jobs.busy_locked():
            self._json(error_payload('COLLECTION_BUSY'), 409)
            return
        with connect(db_path) as con:
            edition = require_draft(con, active["edition"])
        if (start, end) != (edition["period_start"], edition["period_end"]):
            raise MessageError('COLLECTION_PERIOD_MISMATCH', start=start, end=end, period_start=edition["period_start"], period_end=edition["period_end"])
        ctx.jobs.start_collection_locked(
            keys, mode, start, end, max_records, active["edition"]
        )
    self._json(job_snapshot(), 202)
    return


def route_post_api_approval_collect(self, ctx, p, obj):
    db_path = ctx.db_path
    active = ctx.active
    lock = ctx.jobs.lock
    job_snapshot = ctx.jobs.snapshot
    kind = obj.get("kind")
    if not isinstance(kind, str) or (kind != "all" and kind not in APPROVAL_SPECS):
        raise MessageError('APPROVAL_CATEGORY_INVALID')
    kinds = list(APPROVAL_SPECS) if kind == "all" else [kind]
    with lock:
        if ctx.jobs.busy_locked():
            self._json(error_payload('COLLECTION_BUSY'), 409)
            return
        with connect(db_path) as con:
            ed = require_draft(con, active["edition"])
            if kind != "all":
                ensure_single_approval_mode(con, kind, ed, "live")
        ctx.jobs.start_approval_locked(kind, kinds, ed["id"])
    self._json(job_snapshot(), 202)
    return


def route_post_api_approval_import(self, ctx, p, obj):
    db_path = ctx.db_path
    managed = ctx.managed
    editorial_path = ctx.editorial_path
    active = ctx.active
    lock = ctx.jobs.lock
    with lock, connect(db_path) as con:
        ed = require_draft(con, active["edition"])
        try:
            raw = base64.b64decode(obj.get("content", ""), validate=True)
        except (ValueError, TypeError, binascii.Error):
            raise MessageError('CSV_INVALID')
        if not raw or len(raw) > 2_500_000:
            raise MessageError('CSV_SIZE_INVALID')
        if ctx.jobs.busy_locked():
            raise MessageError('IMPORT_BUSY')
        kind = obj.get("kind")
        if not isinstance(kind, str) or kind not in APPROVAL_SPECS:
            raise MessageError('APPROVAL_CATEGORY_INVALID')
        ensure_single_approval_mode(con, kind, ed, "csv")
        saved = managed.import_file(
            ed["id"], "approval/" + kind, obj.get("filename") or kind, raw, ".csv"
        )
        result = import_approval_bytes(con, raw, kind, edition=ed)
        rules = yaml.safe_load(editorial_path.read_text(encoding="utf8"))
        prepare(con, ed["id"], with_groups(con, rules))
        self._json({"ok": True, **result, "managed_file": saved})
        return


GET_ROUTES = {
    "/api/sources": route_get_api_sources,
    "/api/collection": route_get_api_collection,
}


POST_ROUTES = {
    "/api/collect": route_post_api_collect,
    "/api/approval/collect": route_post_api_approval_collect,
    "/api/approval/import": route_post_api_approval_import,
}
