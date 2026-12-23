import ast
import time
from pathlib import Path

import pytest

from meditip.core.db import connect, ensure_edition, setup
from meditip.core.jobs import BackgroundJobs
from meditip.review.review_groups import init_groups
from meditip.core.server import GET_ROUTES, POST_ROUTES
from meditip.core.ui_assets import SCRIPT_FILES, read_editor, read_editor_script
from meditip.collect import api as collect_api
from meditip.edit import api as edit_api
from meditip.library import api as library_api
from meditip.preview import api as preview_api
from meditip.review import api as review_api
from meditip.settings import api as settings_api

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "meditip/ui/assets"


def test_route_registry_preserves_all_endpoints():
    domains = (
        collect_api,
        edit_api,
        library_api,
        preview_api,
        review_api,
        settings_api,
    )
    for name, registry, count in (
        ("GET_ROUTES", GET_ROUTES, 16),
        ("POST_ROUTES", POST_ROUTES, 38),
    ):
        paths = [path for domain in domains for path in getattr(domain, name)]
        assert len(paths) == len(set(paths)) == len(registry) == count
        assert set(paths) == set(registry)
        assert all(callable(route) for route in registry.values())
    assert {"/api/mail/" + suffix for suffix in (
        "recipients", "recipients/save", "recipients/archive", "recipients/restore",
        "recipients/csv-preview", "recipients/csv-import", "preview", "send", "history",
    )} <= set(POST_ROUTES)


def test_editor_manifest_contains_each_javascript_file_once():
    actual = {p.relative_to(ASSETS).as_posix() for p in ASSETS.rglob("*.js")}
    assert len(SCRIPT_FILES) == len(set(SCRIPT_FILES))
    assert set(SCRIPT_FILES) == actual
    assert SCRIPT_FILES[-1] == "editor.js"
    script = read_editor_script(ASSETS)
    assert script.lstrip().startswith("'use strict';")
    assert script.count("Promise.all([loadSources(),load(),loadSettings()") == 1
    assert "<script>" + script + "</script>" in read_editor(
        ASSETS.parent / "editor.html", inline_script=True
    )


def test_project_module_imports_are_explicit_and_acyclic():
    modules = {}
    for path in (ROOT / "meditip").rglob("*.py"):
        relative = path.relative_to(ROOT).with_suffix("")
        key = ".".join(
            relative.parts[:-1] if path.name == "__init__.py" else relative.parts
        )
        modules[key] = ast.parse(path.read_text(encoding="utf8"))
    dependencies = {name: set() for name in modules}
    for name, tree in modules.items():
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert all(alias.name != "*" for alias in node.names), name
                if node.module in modules:
                    dependencies[name].add(node.module)
            elif isinstance(node, ast.Import):
                dependencies[name].update(
                    alias.name for alias in node.names if alias.name in modules
                )
    visited = set()

    def visit(name, stack):
        assert name not in stack, " -> ".join([*stack, name])
        if name in visited:
            return
        for dependency in dependencies[name]:
            visit(dependency, [*stack, name])
        visited.add(name)

    for name in modules:
        visit(name, [])


def test_jobs_have_atomic_terminal_state(tmp_path):
    db = tmp_path / "jobs.db"
    with connect(db) as con:
        setup(con)
        ensure_edition(con, "week", "2026-11-16", "2026-11-22")
        init_groups(con, {})

    def collect(*args, **kwargs):
        return {"source": "sample", "status": "success", "records": 0, "item_ids": []}

    def fail(*args, **kwargs):
        raise ValueError("offline failure")

    jobs = BackgroundJobs(
        db, ROOT / "config/editorial.yaml", {"sample": {}}, "week", collect, fail, fail
    )
    with jobs.lock:
        jobs.start_collection_locked(
            ["sample"], "board", "2026-11-16", "2026-11-22", 60, "week"
        )
        assert jobs.busy_locked()
        with pytest.raises(ValueError):
            jobs.start_ai_locked({"items": [1]}, "week")
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        snapshot = jobs.snapshot()
        if snapshot["state"] != "running":
            break
        time.sleep(0.01)
    assert snapshot["state"] == "finished", snapshot.get("error")
    assert snapshot["processed"] == 1
    assert snapshot["current"] is None
    assert snapshot["finished_at"]
    with jobs.lock:
        jobs.start_ai_locked({"items": [1]}, "week")
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        snapshot = jobs.ai_snapshot()
        if snapshot["state"] != "running":
            break
        time.sleep(0.01)
    assert snapshot["state"] == "failed"
    assert snapshot["error_code"] == "AI_REVIEW_FAILED"
    assert "offline failure" not in snapshot["error"]
    assert snapshot["finished_at"]


def test_library_cover_inventory_contains_only_monthly_variants():
    expected = {
        f"month-{month:02d}-week-{week:02d}.svg"
        for month in range(1, 13)
        for week in range(1, 5)
    }
    actual = {p.name for p in (ASSETS / "covers").glob("*.svg")}
    assert actual == expected
