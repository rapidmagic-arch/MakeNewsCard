"""Compose and start the localhost newsletter editor."""

import base64
import re
import secrets
from http.server import ThreadingHTTPServer
from pathlib import Path

import yaml

from meditip.collect.api import GET_ROUTES as COLLECT_GET
from meditip.collect.api import POST_ROUTES as COLLECT_POST
from meditip.collect.adapters.approval_records import fetch_approval
from meditip.collect.source_profiles import source_specs
from meditip.collect.adapters.medicaltimes import fetch_medicaltimes_detail
from meditip.collect.collection_service import collect_source
from meditip.core.app_config import load_project_env
from meditip.core.db import connect, get_edition, sync_source_labels
from meditip.core.http import LocalHandler
from meditip.core.jobs import BackgroundJobs
from meditip.core.managed_files import ManagedFiles, workspace_for_db
from meditip.core.messages import message
from meditip.core.server_context import ServerContext
from meditip.core.ui_assets import read_editor, read_editor_script
from meditip.edit.api import GET_ROUTES as EDIT_GET
from meditip.edit.api import POST_ROUTES as EDIT_POST
from meditip.library.api import GET_ROUTES as LIBRARY_GET
from meditip.library.api import POST_ROUTES as LIBRARY_POST
from meditip.preview.api import GET_ROUTES as PREVIEW_GET
from meditip.preview.api import POST_ROUTES as PREVIEW_POST
from meditip.review.ai_review import analyze
from meditip.review.api import GET_ROUTES as REVIEW_GET
from meditip.review.api import POST_ROUTES as REVIEW_POST
from meditip.review.review_groups import init_groups, with_groups
from meditip.review.editorial_review import prepare
from meditip.settings.api import GET_ROUTES as SETTINGS_GET
from meditip.settings.api import POST_ROUTES as SETTINGS_POST
from meditip.settings.publication_settings import IMAGES, get_branding

GET_ROUTES = {
    **EDIT_GET,
    **LIBRARY_GET,
    **PREVIEW_GET,
    **SETTINGS_GET,
    **REVIEW_GET,
    **COLLECT_GET,
}
POST_ROUTES = {
    **EDIT_POST,
    **LIBRARY_POST,
    **PREVIEW_POST,
    **SETTINGS_POST,
    **REVIEW_POST,
    **COLLECT_POST,
}


def serve(
    db_path,
    template_path,
    editor_path,
    edition_id,
    port=8765,
    sources_path=None,
    editorial_path=None,
    workspace=None,
):
    token = secrets.token_urlsafe(32)
    root = Path(editor_path).resolve().parent
    workspace = (
        Path(workspace).resolve()
        if workspace is not None
        else workspace_for_db(db_path)
    )
    load_project_env(workspace)
    managed = ManagedFiles(workspace)
    for name in (
        "meditip-banner-hd.jpg",
        "meditip-footer-hd.jpg",
        "meditip-mvp-banner.jpg",
    ):
        asset = root / "assets" / "newsletter" / name
        if asset.is_file():
            managed.save("branding/defaults", name, asset.read_bytes(), ".jpg")
        else:
            svg = root / "assets" / "newsletter" / (name + ".svg")
            if svg.is_file():
                m = re.search(
                    r"base64,([A-Za-z0-9+/=]+)", svg.read_text(encoding="utf8")
                )
                if m:
                    managed.save(
                        "branding/defaults", name, base64.b64decode(m.group(1)), ".jpg"
                    )
    editor = read_editor(editor_path)
    editor_js = read_editor_script(root / "assets")
    editor_css = (root / "assets" / "editor.css").read_text(encoding="utf8")
    sources_path = Path(sources_path or root.parent.parent / "config" / "sources.yaml")
    editorial_path = Path(
        editorial_path or root.parent.parent / "config" / "editorial.yaml"
    )
    configured = {
        s["key"]: s
        for s in source_specs(yaml.safe_load(sources_path.read_text(encoding="utf8")))
    }
    # Recompute only machine proposals for existing edition items on upgrade.
    # prepare() deliberately does not replace human choices or manually edited text.
    with connect(db_path) as con:
        sync_source_labels(con, configured.values())
        editorial_defaults = (
            yaml.safe_load(editorial_path.read_text(encoding="utf8")) or {}
        )
        init_groups(con, editorial_defaults.get("industry_section_keywords"))
        branding = get_branding(con)
        for role in IMAGES:
            if branding.get(role):
                managed.brand_image(role, branding[role])
        if get_edition(con, edition_id)["status"] == "draft":
            prepare(con, edition_id, with_groups(con, editorial_defaults))
    template_path = str(template_path)
    active = {"edition": edition_id}
    jobs = BackgroundJobs(
        db_path,
        editorial_path,
        configured,
        edition_id,
        collect_source,
        fetch_approval,
        analyze,
    )
    ctx = ServerContext(
        db_path=db_path,
        template_path=template_path,
        root=root,
        workspace=workspace,
        managed=managed,
        sources_path=sources_path,
        editorial_path=editorial_path,
        configured=configured,
        active=active,
        jobs=jobs,
        token=token,
        port=port,
        editor=editor,
        editor_js=editor_js,
        editor_css=editor_css,
        fetch_medicaltimes_detail=fetch_medicaltimes_detail,
    )

    class Handler(LocalHandler):
        context = ctx
        get_routes = GET_ROUTES
        post_routes = POST_ROUTES

    server = ThreadingHTTPServer(("127.0.0.1", int(port)), Handler)
    print(message("CLI_EDITOR_STARTED", port=port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
