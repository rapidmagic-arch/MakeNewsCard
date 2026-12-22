"""Settings screen HTTP endpoints (transport handled by core.http)."""

import re
from urllib.parse import urlsplit

import yaml

from meditip.collect.source_profiles import source_profile
from meditip.core.db import connect, get_edition
from meditip.core.messages import MessageError
from meditip.review.ai_review import configured as ai_configured
from meditip.review.review_groups import list_groups
from meditip.settings.publication_settings import (
    _directsend_settings,
    _save_directsend_settings,
    public_branding,
    save_branding,
    save_default_contact,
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
    editorial = yaml.safe_load(editorial_path.read_text(encoding="utf8"))
    self._json(
        {
            "sources": [
                {
                    "key": v["key"],
                    "group": v["group"],
                    "url": v["url"],
                    "label": v.get("label", ""),
                    "pagination": v.get("pagination", ""),
                    "parse": v.get("parse", ""),
                    "date_strategy": v.get("date_strategy", ""),
                }
                for v in configured.values()
            ],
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


def route_post_api_settings_sources_save(self, ctx, p, obj):
    db_path = ctx.db_path
    sources_path = ctx.sources_path
    configured = ctx.configured
    lock = ctx.jobs.lock
    with lock, connect(db_path) as con:
        key, url = obj.get("key"), obj.get("url")
        if key not in configured or not isinstance(url, str):
            raise MessageError("SOURCE_UNKNOWN")
        parsed = urlsplit(url.strip())
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username
            or parsed.password
        ):
            raise MessageError("SOURCE_URL_INVALID")
        url = url.strip()
        text = sources_path.read_text(encoding="utf8")
        pattern = re.compile(
            r'(key:\s*"' + re.escape(key) + r'"[^}]*?url:\s*")[^"]*(")'
        )
        text2, count = pattern.subn(
            lambda m: m.group(1) + url + m.group(2), text, count=1
        )
        if count != 1:
            raise MessageError("SOURCE_CONFIG_MISSING")
        sources_path.write_text(text2, encoding="utf8")
        configured[key]["url"] = url
        self._json(
            {
                "ok": True,
                "key": key,
                "url": url,
                "sources": [
                    {
                        "key": v["key"],
                        "group": v["group"],
                        "url": v["url"],
                        "label": v.get("label", ""),
                        "pagination": v.get("pagination", ""),
                        "parse": v.get("parse", ""),
                        "date_strategy": v.get("date_strategy", ""),
                    }
                    for v in configured.values()
                ],
            }
        )
        return


def route_post_api_settings_sources_add(self, ctx, p, obj):
    db_path = ctx.db_path
    sources_path = ctx.sources_path
    configured = ctx.configured
    lock = ctx.jobs.lock
    with lock, connect(db_path) as con:
        text = sources_path.read_text(encoding="utf8")
        if p.endswith("/add"):
            name, url, group = obj.get("name"), obj.get("url"), obj.get("group")
            if (
                group not in ("mfds", "industry")
                or not isinstance(name, str)
                or not name.strip()
                or len(name.strip()) > 60
                or not isinstance(url, str)
            ):
                raise MessageError("SOURCE_FIELDS_INVALID")
            name, url = name.strip(), url.strip()
            parsed = urlsplit(url)
            if (
                parsed.scheme not in ("http", "https")
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or '"' in url
                or '"' in name
            ):
                raise MessageError("SOURCE_URL_INVALID")
            if any(v["url"] == url for v in configured.values()):
                raise MessageError("SOURCE_DUPLICATED")
            base = "custom_" + re.sub(
                r"[^a-z0-9]+", "_", parsed.hostname.lower()
            ).strip("_")
            key = base
            seq = 2
            while key in configured:
                key = f"{base}_{seq}"
                seq += 1
            extra = (
                ', html_section: "mfds.notices"'
                if group == "mfds"
                else ", rights_check_required: true"
            )
            line = f'      - {{key: "{key}", label: "{name}", url: "{url}"{extra}}}\n'
            marker = "  industry:\n" if group == "mfds" else "    html_sections:"
            if marker not in text:
                raise MessageError("SOURCE_CONFIG_INVALID")
            text = text.replace(marker, line + marker, 1)
            spec = {
                "key": key,
                "label": name,
                "url": url,
                "group": group,
                "pagination": "server_period_page" if group == "mfds" else "page_param",
                "parse": "mfds_board_link_or_onclick"
                if group == "mfds"
                else "generic_article_link",
                "method": "mfds_board" if group == "mfds" else "public_list",
                "html_section": "mfds.notices"
                if group == "mfds"
                else "industry.unclassified",
            }
            if group == "industry":
                spec["rights_check_required"] = True
            sources_path.write_text(text, encoding="utf8")
            configured[key] = {**spec, **source_profile(spec)}
        else:
            key = obj.get("key")
            if key not in configured:
                raise MessageError("SOURCE_DELETE_MISSING")
            pattern = re.compile(
                r'^[^\n]*key:\s*"' + re.escape(key) + r'"[^\n]*\n', re.M
            )
            text2, count = pattern.subn("", text, count=1)
            if count != 1:
                raise MessageError("SOURCE_CONFIG_MISSING")
            sources_path.write_text(text2, encoding="utf8")
            configured.pop(key)
        self._json(
            {
                "ok": True,
                "sources": [
                    {
                        "key": v["key"],
                        "group": v["group"],
                        "url": v["url"],
                        "label": v.get("label", ""),
                        "pagination": v.get("pagination", ""),
                        "parse": v.get("parse", ""),
                        "date_strategy": v.get("date_strategy", ""),
                    }
                    for v in configured.values()
                ],
            }
        )
        return


def route_post_api_settings_directsend_save(self, ctx, p, obj):
    db_path = ctx.db_path
    workspace = ctx.workspace
    lock = ctx.jobs.lock
    with lock, connect(db_path) as con:
        self._json(
            {"ok": True, "directsend": _save_directsend_settings(workspace, obj)}
        )
        return


GET_ROUTES = {
    "/api/settings": route_get_api_settings,
}


POST_ROUTES = {
    "/api/files/open": route_post_api_files_open,
    "/api/branding/default-contact": route_post_api_branding_default_contact,
    "/api/branding/save": route_post_api_branding_save,
    "/api/settings/sources/save": route_post_api_settings_sources_save,
    "/api/settings/sources/add": route_post_api_settings_sources_add,
    "/api/settings/sources/delete": route_post_api_settings_sources_add,
    "/api/settings/directsend/save": route_post_api_settings_directsend_save,
}
