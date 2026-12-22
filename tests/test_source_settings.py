"""EXE-style portable configuration, local administrator gating and editable strategies."""

import http.client
import json
import re
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def launch(home):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    proc = subprocess.Popen(
        [
            sys.executable,
            str(ROOT / "windows_launcher.py"),
            "--data-dir",
            str(home),
            "--port",
            str(port),
            "--no-browser",
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    token = None

    def request(method, path, payload=None):
        con = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            headers = {
                "Content-Type": "application/json",
                "Origin": f"http://127.0.0.1:{port}",
            }
            if token:
                headers["X-Local-Token"] = token
            con.request(
                method,
                path,
                json.dumps(payload) if payload is not None else None,
                headers,
            )
            resp = con.getresponse()
            text = resp.read().decode("utf8")
            try:
                text = json.loads(text)
            except ValueError:
                pass
            return resp.status, text
        finally:
            con.close()

    try:
        for _ in range(100):
            try:
                status, html = request("GET", "/")
                if status == 200:
                    token = re.search(
                        r'name="local-token" content="([^"]+)"', html
                    ).group(1)
                    break
            except OSError:
                pass
            if proc.poll() is not None:
                pytest.fail("launcher exited before becoming ready")
            time.sleep(0.1)
        assert token
        request.base = f"http://127.0.0.1:{port}"
        yield request
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_portable_settings_persist_with_read_only_default(tmp_path):
    original = (ROOT / "config/sources.yaml").read_bytes()
    # This PIN is a disposable test fixture, never the user's PIN.
    pin = "4269"
    with launch(tmp_path) as req:
        status, data = req("GET", "/api/settings")
        assert status == 200
        assert data["source_lock"] == {"configured": False, "enabled": False}
        assert (tmp_path / "config/sources.yaml").is_file()
        assert (tmp_path / "config/editorial.yaml").is_file()
        update = {
            "key": "yakup",
            "url": "https://www.yakup.com/news/index.html?num_start=32&cat=all",
            "parse": "generic_article_link",
            "pagination": "offset_num_start",
            "date_strategy": "trailing_datetime",
            "offset_step": 24,
        }
        for route, payload in [
            ("save", update),
            ("delete", {"key": "yakup"}),
            (
                "add",
                {
                    "name": "테스트",
                    "url": "https://example.org/news",
                    "group": "industry",
                },
            ),
        ]:
            status, error = req("POST", "/api/settings/sources/" + route, payload)
            assert status == 403 and error["error_code"] == "SOURCE_EDIT_LOCKED"
        status, out = req(
            "POST",
            "/api/settings/sources/lock",
            {"action": "setup", "pin": pin, "confirm_pin": pin},
        )
        assert status == 200 and out["source_lock"] == {
            "configured": True,
            "enabled": True,
        }
        status, out = req("POST", "/api/settings/sources/save", update)
        assert status == 200
        yakup = next(x for x in out["sources"] if x["key"] == "yakup")
        assert (
            yakup["offset_step"] == 24
            and "num_start=0" in yakup["url"]
            and "cat=all" in yakup["url"]
        )
        assert yakup["date_strategy"] == "trailing_datetime"
        add = {
            "name": "새 사이트",
            "group": "industry",
            "url": "https://example.org/news",
            "parse": "generic_article_link",
            "pagination": "page_param",
            "page_start": 0,
            "date_strategy": "dedicated_list_date",
            "date_selector": ".published",
        }
        status, out = req("POST", "/api/settings/sources/add", add)
        assert status == 200
        custom = next(x for x in out["sources"] if x["label"] == "새 사이트")
        assert custom["page_start"] == 0 and custom["date_selector"] == ".published"
        bad = {**update, "offset_step": 0}
        status, err = req("POST", "/api/settings/sources/save", bad)
        assert status == 400 and err["error_code"] == "SOURCE_STRATEGY_INVALID"
        status, out = req(
            "POST", "/api/settings/sources/lock", {"action": "toggle", "pin": "9998"}
        )
        assert status == 403
        status, out = req(
            "POST", "/api/settings/sources/lock", {"action": "toggle", "pin": pin}
        )
        assert status == 200 and not out["source_lock"]["enabled"]
        assert req("POST", "/api/settings/sources/save", update)[0] == 403
    # Re-launch from the same data folder: source settings survive, editor locks again.
    assert (ROOT / "config/sources.yaml").read_bytes() == original
    with launch(tmp_path) as req:
        status, data = req("GET", "/api/settings")
        assert data["source_lock"] == {"configured": True, "enabled": False}
        yakup = next(x for x in data["sources"] if x["key"] == "yakup")
        assert (
            yakup["offset_step"] == 24 and yakup["date_strategy"] == "trailing_datetime"
        )
        assert any(x["label"] == "새 사이트" for x in data["sources"])
        assert (
            req("POST", "/api/settings/sources/lock", {"action": "toggle", "pin": pin})[
                0
            ]
            == 200
        )
        assert pin not in json.dumps(req("GET", "/api/settings")[1], ensure_ascii=False)
