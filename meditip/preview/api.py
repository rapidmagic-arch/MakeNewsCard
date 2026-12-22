"""Preview screen HTTP endpoints (transport handled by core.http)."""

import json
from datetime import date

from meditip.core.db import connect, edition_rows, get_edition
from meditip.core.edition_state import require_draft
from meditip.core.managed_files import safe_stem
from meditip.core.messages import (
    CONFIRM_AFTER_JOB,
    CONFIRM_CHECK_REQUIRED,
    CONFIRMED_NOT_FOUND,
)
from meditip.edit.workflow import (
    confirm,
    confirmed_html,
    issue_number_in_use,
    normalize_issue_number,
)
from meditip.preview.mail_templates import (
    TEMPLATES,
    render_directsend,
    validate_template_id,
)
from meditip.preview.preview import render


def route_get_api_templates(self, ctx, p):
    self._json(
        {"templates": [{"id": key, "label": label} for key, label in TEMPLATES.items()]}
    )
    return


def route_get_export_html(self, ctx, p):
    db_path = ctx.db_path
    template_path = ctx.template_path
    managed = ctx.managed
    active = ctx.active
    eid = active["edition"]
    with connect(db_path) as con:
        html = confirmed_html(con, eid)
        frozen = html is not None
        if not frozen:
            html = render(con, eid, template_path, preview=(p == "/preview/html"))
    if p == "/export/html":
        managed.export_file(
            eid, "confirmed" if frozen else "draft", "newsletter", html, ".html"
        )
    self._respond(
        200,
        html,
        "text/html; charset=utf-8",
        download=f"newsletter_{safe_stem(eid)}.html" if p == "/export/html" else None,
    )
    return


def route_get_export_directsend(self, ctx, p):
    db_path = ctx.db_path
    managed = ctx.managed
    active = ctx.active
    eid = active["edition"]
    with connect(db_path) as con:
        frozen = confirmed_html(con, eid) is not None
        html = render_directsend(con, eid, final=frozen)
    managed.export_file(
        eid, "confirmed" if frozen else "draft", "directsend", html, ".html"
    )
    self._respond(
        200,
        html,
        "text/html; charset=utf-8",
        download=f"directsend_{safe_stem(eid)}.html",
    )
    return


def route_get_export_snapshot(self, ctx, p):
    db_path = ctx.db_path
    managed = ctx.managed
    active = ctx.active
    eid = active["edition"]
    with connect(db_path) as con:
        row = con.execute(
            "SELECT raw_json FROM edition_confirmations WHERE edition_id=?", (eid,)
        ).fetchone()
    if not row:
        self._json({"error": CONFIRMED_NOT_FOUND}, 404)
    else:
        managed.export_file(eid, "confirmed", "snapshot", row["raw_json"], ".json")
        self._respond(
            200,
            row["raw_json"],
            "application/json; charset=utf-8",
            download=f"confirmed_{safe_stem(eid)}.json",
        )
    return


def route_get_export_json(self, ctx, p):
    db_path = ctx.db_path
    managed = ctx.managed
    active = ctx.active
    eid = active["edition"]
    with connect(db_path) as con:
        obj = {"edition": get_edition(con, eid), "items": edition_rows(con, eid)}
        frozen = con.execute(
            "SELECT raw_json FROM edition_confirmations WHERE edition_id=?", (eid,)
        ).fetchone()
    if frozen:
        snapshot = json.loads(frozen["raw_json"])
        obj = {"edition": snapshot["edition"], "items": snapshot["items"]}
    body = json.dumps(obj, ensure_ascii=False, indent=2)
    managed.export_file(eid, "confirmed" if frozen else "draft", "data", body, ".json")
    self._respond(
        200,
        body,
        "application/json; charset=utf-8",
        download=f"newsletter_{safe_stem(eid)}.json",
    )
    return


def route_post_api_edition_template(self, ctx, p, obj):
    db_path = ctx.db_path
    active = ctx.active
    chosen = validate_template_id(obj.get("template_id"))
    with connect(db_path) as con:
        require_draft(con, active["edition"])
        con.execute(
            "UPDATE editions SET template_id=? WHERE id=?", (chosen, active["edition"])
        )
        con.commit()
    self._json({"ok": True, "template_id": chosen})
    return


def route_post_api_confirm(self, ctx, p, obj):
    db_path = ctx.db_path
    template_path = ctx.template_path
    active = ctx.active
    lock = ctx.jobs.lock
    if obj.get("acknowledged") is not True:
        raise ValueError(CONFIRM_CHECK_REQUIRED)
    with lock:
        if ctx.jobs.busy_locked():
            self._json({"error": CONFIRM_AFTER_JOB}, 409)
            return
        with connect(db_path) as con:
            result = confirm(
                con,
                active["edition"],
                template_path,
                obj.get("confirmed_by"),
                obj.get("issue_number") or None,
                obj.get("publication_date"),
            )
    self._json({"ok": True, **result})
    return


def route_post_api_edition_publication(self, ctx, p, obj):
    db_path = ctx.db_path
    active = ctx.active
    lock = ctx.jobs.lock
    with lock, connect(db_path) as con:
        require_draft(con, active["edition"])
        number = obj.get("issue_number") or None
        published = obj.get("publication_date") or None
        if number is not None:
            number = normalize_issue_number(number)
        if number and issue_number_in_use(con, number, active["edition"]):
            raise ValueError("Issue number already in use")
        if published is not None:
            if (
                not isinstance(published, str)
                or date.fromisoformat(published).isoformat() != published
            ):
                raise ValueError("Invalid publication date")
        con.execute(
            "UPDATE editions SET issue_number=?,publication_date=? WHERE id=?",
            (number, published, active["edition"]),
        )
        con.commit()
        self._json({"ok": True})
        return


GET_ROUTES = {
    "/api/templates": route_get_api_templates,
    "/export/html": route_get_export_html,
    "/preview/html": route_get_export_html,
    "/export/directsend": route_get_export_directsend,
    "/export/snapshot": route_get_export_snapshot,
    "/export/json": route_get_export_json,
}


POST_ROUTES = {
    "/api/edition/template": route_post_api_edition_template,
    "/api/confirm": route_post_api_confirm,
    "/api/edition/publication": route_post_api_edition_publication,
}
