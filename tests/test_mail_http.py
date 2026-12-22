"""End-to-end localhost test with fake provider, no external mail."""

import http.client
import json
import re
import socket
import threading
import time
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from meditip.core.db import connect, ensure_edition, save_item, setup
from meditip.core.server import serve
from meditip.edit.edition_confirmation import confirm
from meditip.review.editorial_review import prepare

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "meditip/preview/templates/892_slots_original.html"


@contextmanager
def launch_mail(home, *, confirmed=True):
    path = home / "data/newsletter.db"
    with connect(path) as con:
        setup(con)
        ensure_edition(con, "week", "2026-12-14", "2026-12-20")
        save_item(
            con,
            {
                "source_key": "press",
                "source_group": "mfds",
                "section": "mfds.press",
                "url": "https://example.org/test",
                "title": "샘플 기사",
                "published_at": "2026-12-15",
            },
        )
        prepare(con, "week")
        if confirmed:
            confirm(con, "week", TEMPLATE, "테스트", "901")
    calls = []

    def fake(payload):
        calls.append(payload)
        if payload["subject"] == "MakeNewsCard 연동 테스트":
            return {"status": 0}
        return {"status": 0, "mail_id": 987, "sendtime": "2026-12-23 02:45:00"}

    environment = {
        "DIRECTSEND_ENABLED": "1",
        "DIRECTSEND_USERNAME": "fixture-user",
        "DIRECTSEND_API_KEY": "fixture-placeholder-not-real",
        "DIRECTSEND_SENDER": "sender@example.org",
        "DIRECTSEND_SENDER_NAME": "Sample",
    }
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    token = None

    def req(method, route, obj=None, authorized=True):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            headers = {"Content-Type": "application/json", "Origin": base}
            if token and authorized:
                headers["X-Local-Token"] = token
            connection.request(
                method,
                route,
                body=json.dumps(obj).encode() if obj is not None else None,
                headers=headers,
            )
            response = connection.getresponse()
            text = response.read().decode("utf8")
            data = (
                json.loads(text)
                if response.getheader("Content-Type", "").startswith("application/json")
                else text
            )
            return response.status, data
        finally:
            connection.close()

    req.base = base
    # The server runs in-process so no real provider request can leave the test.
    servers = []

    def server_factory(*args, **kwargs):
        instance = ThreadingHTTPServer(*args, **kwargs)
        servers.append(instance)
        return instance

    with (
        patch("meditip.core.server.ThreadingHTTPServer", side_effect=server_factory),
        patch.dict("os.environ", environment),
        patch("meditip.settings.mail_delivery.directsend_post", fake),
    ):
        thread = threading.Thread(
            target=serve,
            args=(path, TEMPLATE, ROOT / "meditip/ui/editor.html", "week", port),
            kwargs={"workspace": home},
            daemon=True,
        )
        thread.start()
        try:
            for _ in range(100):
                try:
                    status, html = req("GET", "/")
                    if status == 200:
                        token = re.search(
                            r'name="local-token" content="([^"]+)"', html
                        ).group(1)
                        break
                except OSError:
                    time.sleep(0.05)
            assert token is not None
            yield req, calls, path
        finally:
            if servers:
                servers[0].shutdown()
            thread.join(timeout=5)


def test_mail_api_confirmation_and_restart_data(tmp_path):
    with launch_mail(tmp_path) as (req, calls, path):
        assert req("POST", "/api/mail/history", {}, authorized=False)[0] == 403
        status, recipients = req(
            "POST",
            "/api/mail/recipients/save",
            {"email": "recipient@example.org", "name": "Sample"},
        )
        assert status == 200
        rid = recipients["recipients"][0]["id"]
        obj = {
            "mode": "newsletter",
            "edition_id": "week",
            "recipient_ids": [rid],
            "subject": "샘플 뉴스레터",
        }
        status, preview = req("POST", "/api/mail/preview", obj)
        assert status == 200 and "샘플 기사" in preview["body"] and calls == []
        assert (
            req(
                "POST",
                "/api/mail/send",
                {**obj, "preview_token": preview["preview_token"]},
            )[0]
            == 400
        )
        assert calls == []
        status, sent = req(
            "POST",
            "/api/mail/send",
            {**obj, "preview_token": preview["preview_token"], "acknowledged": True},
        )
        assert (
            status == 200 and sent["status"] == "accepted" and sent["mail_id"] == "987"
        )
        assert (
            len(calls) == 1
            and calls[0]["receiver"][0]["email"] == "recipient@example.org"
        )
        assert (
            req(
                "POST",
                "/api/mail/send",
                {
                    **obj,
                    "preview_token": preview["preview_token"],
                    "acknowledged": True,
                },
            )[0]
            == 400
        )
        assert len(calls) == 1
        status, history = req("POST", "/api/mail/history", {})
        assert status == 200 and history["history"][0]["mail_id"] == "987"
        status, archived = req("POST", "/api/mail/recipients/archive", {"id": rid})
        assert status == 200 and not archived["recipients"][0]["active"]
        with connect(path) as con:
            setup(con)
            assert con.execute("SELECT count(*) FROM mail_targets").fetchone()[0] == 1
            assert not con.execute("SELECT active FROM mail_recipients").fetchone()[0]
