"""Assemble the no-build editor script from ordered screen modules.

Runtime and inline browser tests use the same manifest and classic-script scope.
The entry point runs only after all feature files have loaded.
"""

import json
import re
from html import escape
from pathlib import Path

from meditip.collect.source_labels import fallback_source_labels
from meditip.collect.source_profiles import MAX_RECORDS_LIMIT, MAX_RECORDS_PER_SOURCE
from meditip.collect.source_links import SEARCH, approval_search_url
from meditip.core.messages import USER_MESSAGES, MessageError

SCRIPT_TAG = '<script src="/assets/editor.js"></script>'
SCRIPT_FILES = (
    "modules/shared/state.js",
    "modules/review/state.js",
    "modules/library/state.js",
    "modules/preview/state.js",
    "modules/collect/state.js",
    "modules/shared/files_and_feedback.js",
    "modules/library/archive_browser.js",
    "modules/preview/edition_fields.js",
    "modules/collect/collection_flow.js",
    "modules/review/articles.js",
    "modules/collect/approval_import.js",
    "modules/preview/publication.js",
    "modules/review/workbench.js",
    "modules/shared/navigation.js",
    "modules/preview/confirmation.js",
    "modules/settings/settings_forms.js",
    "modules/review/ai_review.js",
    "modules/review/tabs.js",
    "modules/preview/snapshot.js",
    "modules/shared/help.js",
    "modules/review/review_flow.js",
    "modules/settings/source_management.js",
    "modules/settings/mail_paging.js",
    "modules/settings/recipients.js",
    "modules/settings/mail_send.js",
    "modules/settings/directsend.js",
    "modules/settings/tabs.js",
    "editor.js",
)


def read_editor_script(assets_path):
    root = Path(assets_path)
    script = "\n".join(
        (root / name).read_text(encoding="utf8") for name in SCRIPT_FILES
    )
    payload = json.dumps(USER_MESSAGES, ensure_ascii=False).replace("<", r"\u003c")
    source_labels = json.dumps(fallback_source_labels(), ensure_ascii=False).replace("<", r"\u003c")
    # The same trusted catalog supplies Python and browser scripts.
    setup = (
        "const UI_TEXT = Object.freeze("
        + payload
        + ");\nconst SOURCE_LABEL_DEFAULTS = Object.freeze(" + source_labels + ");\nfunction uiText(code){if(!(code in UI_TEXT))throw new Error('Unknown message key: '+code);return UI_TEXT[code];}\n"
    )
    return script.replace("'use strict';", "'use strict';\n" + setup, 1)


def read_editor(path, inline_script=False):
    path = Path(path)
    html = path.read_text(encoding="utf8")
    html = re.sub(
        r"__MSG_([A-Z0-9_]+)__",
        lambda match: escape(USER_MESSAGES[match.group(1)], quote=True),
        html,
    )
    html = html.replace("__COLLECT_DEFAULT_LIMIT__", str(MAX_RECORDS_PER_SOURCE))
    html = html.replace("__COLLECT_MAX_LIMIT__", str(MAX_RECORDS_LIMIT))
    for kind in SEARCH:
        html = html.replace(
            f"__APPROVAL_LANDING_{kind.upper()}__",
            escape(approval_search_url(kind, None, None), quote=True),
        )
    if not inline_script:
        return html
    if html.count(SCRIPT_TAG) != 1:
        raise MessageError("EDITOR_SCRIPT_INVALID")
    script = read_editor_script(path.parent / "assets")
    return html.replace(SCRIPT_TAG, "<script>" + script + "</script>")
