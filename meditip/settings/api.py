"""Settings screen HTTP endpoints (transport handled by core.http)."""

import yaml

from meditip.core.db import connect, get_edition, sync_source_labels
from meditip.core.messages import MessageError, error_payload
from meditip.review.ai_review import configured as ai_configured
from meditip.review.review_groups import list_groups
from meditip.settings.mail_delivery import history_page, preview_mail, send_mail
from meditip.settings.recipients import (
    archive_recipient, import_csv, recipient_page, preview_csv, restore_recipient, save_recipient,
)
from meditip.settings.publication_settings import (
    _directsend_settings,
    _save_directsend_settings,
    public_branding,
    save_branding,
    save_default_contact,
)
from meditip.settings.source_config import (
    add_source,
    delete_source,
    public_sources,
    save_source,
)


def route_get_api_settings(self, ctx, p):
    db_path = ctx.db_path
    managed = ctx.managed
    workspace = ctx.workspace
    editorial_path = ctx.editorial_path
    configured = ctx.configured
    active = ctx.active
    with connect(db_path) as con:
        ed = get_edition(con, active["edition"])
        groups = list_groups(con)
        branding = public_branding(con)
        source_lock = ctx.source_lock.status(con)
    editorial = yaml.safe_load(editorial_path.read_text(encoding="utf8"))
    self._json(
        {
            "sources": public_sources(configured),
            "source_lock": source_lock,
            "source_config_path": str(ctx.sources_path),
            "interest_terms": editorial.get("interest_terms", []),
            "industry_section_keywords": editorial.get("industry_section_keywords", {}),
            "review_groups": groups,
            "branding": branding,
            "managed_files": managed.info(),
            "top_target": ed["top_target"],
            "ai_api_available": ai_configured(),
            "config_files": ["config/sources.yaml", "config/editorial.yaml"],
            "directsend": _directsend_settings(workspace),
        }
    )
    return


def route_post_api_files_open(self, ctx, p, obj):
    managed = ctx.managed
    try:
        managed.open_folder()
    except OSError as exc:
        raise MessageError("FILE_EXPLORER_FAILED") from exc
    self._json({"ok": True, "path": str(managed.root)})
    return


def route_post_api_branding_default_contact(self, ctx, p, obj):
    db_path = ctx.db_path
    lock = ctx.jobs.lock
    with lock, connect(db_path) as con:
        self._json({"ok": True, "default_contact": save_default_contact(con, obj)})
        return


def route_post_api_branding_save(self, ctx, p, obj):
    db_path = ctx.db_path
    managed = ctx.managed
    lock = ctx.jobs.lock
    with lock, connect(db_path) as con:
        self._json({"ok": True, "branding": save_branding(con, obj, managed)})
        return


def _source_mutation(self, ctx, obj, operation):
    with ctx.jobs.lock:
        if not ctx.source_lock.enabled:
            self._json(error_payload("SOURCE_EDIT_LOCKED"), 403)
            return
        if ctx.jobs.busy_locked():
            self._json(error_payload("COLLECTION_BUSY"), 409)
            return
        sources = operation(ctx.sources_path, ctx.configured, obj)
        with connect(ctx.db_path) as con:
            sync_source_labels(con, ctx.configured.values())
        self._json({"ok": True, "sources": sources})


def route_post_api_settings_sources_save(self, ctx, p, obj):
    _source_mutation(self, ctx, obj, save_source)


def route_post_api_settings_sources_add(self, ctx, p, obj):
    _source_mutation(
        self, ctx, obj, add_source if p.endswith("/add") else delete_source
    )


def route_post_api_settings_sources_lock(self, ctx, p, obj):
    with ctx.jobs.lock, connect(ctx.db_path) as con:
        try:
            state = ctx.source_lock.set_state(con, obj)
        except MessageError as exc:
            if exc.code in ("SOURCE_PIN_INCORRECT", "SOURCE_PIN_COOLDOWN"):
                self._json(error_payload(exc.code), 403)
                return
            raise
        self._json({"ok": True, "source_lock": state})


def route_post_api_settings_directsend_save(self, ctx, p, obj):
    db_path = ctx.db_path
    workspace = ctx.workspace
    lock = ctx.jobs.lock
    with lock, connect(db_path) as con:
        self._json(
            {"ok": True, "directsend": _save_directsend_settings(workspace, obj)}
        )
        return


def route_post_mail_recipients(self, ctx, p, obj):
    with connect(ctx.db_path) as con:
        result = recipient_page(con, obj)
    self._json(result)


def route_post_mail_recipient_change(self, ctx, p, obj):
    with connect(ctx.db_path) as con:
        con.execute("BEGIN IMMEDIATE")
        if p.endswith("/save"):
            save_recipient(con, obj)
        elif p.endswith("/archive"):
            archive_recipient(con, obj.get("id"))
        else:
            restore_recipient(con, obj.get("id"))
        result = recipient_page(con, {})
    self._json({"ok": True, **result})


def route_post_mail_csv(self, ctx, p, obj):
    with connect(ctx.db_path) as con:
        if p.endswith("csv-preview"):
            result = preview_csv(con, obj.get("file_base64"))
        else:
            result = import_csv(con, obj.get("file_base64"), obj.get("fingerprint"))
            result.update(recipient_page(con, {}))
    self._json(result)


def _require_active_edition(ctx, obj):
    if obj.get("mode") == "newsletter" and obj.get("edition_id") != ctx.active["edition"]:
        raise MessageError("MAIL_PREVIEW_CHANGED")


def route_post_mail_preview(self, ctx, p, obj):
    _require_active_edition(ctx, obj)
    with connect(ctx.db_path) as con:
        result = preview_mail(con, ctx.workspace, ctx.token, obj)
    self._json(result)


def route_post_mail_send(self, ctx, p, obj):
    _require_active_edition(ctx, obj)
    self._json(send_mail(ctx.db_path, ctx.workspace, ctx.token, obj))


def route_post_mail_history(self, ctx, p, obj):
    with connect(ctx.db_path) as con:
        result = history_page(con, obj)
    self._json(result)


GET_ROUTES = {
    "/api/settings": route_get_api_settings,
}


POST_ROUTES = {
    "/api/files/open": route_post_api_files_open,
    "/api/branding/default-contact": route_post_api_branding_default_contact,
    "/api/branding/save": route_post_api_branding_save,
    "/api/settings/sources/lock": route_post_api_settings_sources_lock,
    "/api/settings/sources/save": route_post_api_settings_sources_save,
    "/api/settings/sources/add": route_post_api_settings_sources_add,
    "/api/settings/sources/delete": route_post_api_settings_sources_add,
    "/api/settings/directsend/save": route_post_api_settings_directsend_save,
    "/api/mail/recipients": route_post_mail_recipients,
    "/api/mail/recipients/save": route_post_mail_recipient_change,
    "/api/mail/recipients/archive": route_post_mail_recipient_change,
    "/api/mail/recipients/restore": route_post_mail_recipient_change,
    "/api/mail/recipients/csv-preview": route_post_mail_csv,
    "/api/mail/recipients/csv-import": route_post_mail_csv,
    "/api/mail/preview": route_post_mail_preview,
    "/api/mail/send": route_post_mail_send,
    "/api/mail/history": route_post_mail_history,
}
