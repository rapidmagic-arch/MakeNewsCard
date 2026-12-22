"""Check the shared user message contract without a live network."""

import ast
import re
from pathlib import Path

from meditip.core.messages import (
    MessageError,
    USER_MESSAGES,
    exception_payload,
    message,
    redact_diagnostic,
)
from meditip.core.ui_assets import read_editor, read_editor_script

ROOT = Path(__file__).resolve().parents[1]


def test_catalog_references_resolve():
    paths = list((ROOT / "meditip").rglob("*.py")) + [ROOT / "main.py"]
    for path in paths:
        if path.name == "messages.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in {"message", "MessageError", "error_payload"}
                and node.args
                and isinstance(node.args[0], ast.Constant)
            ):
                assert node.args[0].value in USER_MESSAGES, (path, node.lineno)
    assets = ROOT / "meditip/ui/assets"
    for path in assets.rglob("*.js"):
        for key in re.findall(
            r'uiText\("([A-Z0-9_]+)"\)', path.read_text(encoding="utf8")
        ):
            assert key in USER_MESSAGES, (path, key)
    html = ROOT / "meditip/ui/editor.html"
    assert "__MSG_" not in read_editor(html)
    assert "const UI_TEXT = Object.freeze(" in read_editor_script(assets)


def test_user_error_and_technical_diagnostic_are_separate(caplog):
    secret = "sk-test-secret-123456789"
    exc = MessageError(
        "SOURCE_LOOKUP_FAILED", diagnostic=f"Authorization: Bearer {secret}"
    )
    result = exception_payload(exc, context="test")
    assert result == {
        "error_code": "SOURCE_LOOKUP_FAILED",
        "error": message("SOURCE_LOOKUP_FAILED"),
    }
    assert secret not in str(result)
    assert secret not in caplog.text
    assert "[redacted]" in caplog.text
    unknown = exception_payload(
        RuntimeError("internal traceback"), fallback="COLLECTION_FAILED"
    )
    assert unknown["error_code"] == "COLLECTION_FAILED"
    assert "internal traceback" not in unknown["error"]
    assert "internal traceback" in caplog.text
    assert "123456" not in redact_diagnostic("Authorization: Bearer 123456")


def test_formatting_retains_dynamic_values():
    assert "42" in message("COLLECTION_LIMIT_REACHED", limit=42)
    assert "2026-11-20" in message(
        "COLLECTION_PERIOD_MISMATCH",
        start="2026-11-20",
        end="2026-11-22",
        period_start="2026-11-16",
        period_end="2026-11-22",
    )
