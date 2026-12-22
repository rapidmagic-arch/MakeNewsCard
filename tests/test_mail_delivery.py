"""No real mail is sent: use a fake DirectSend transport."""

import base64
import json
from pathlib import Path

import pytest
import requests

from meditip.core.db import connect, ensure_edition, save_item, setup
from meditip.core.messages import MessageError
from meditip.edit.edition_confirmation import confirm
from meditip.review.editorial_review import prepare

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "meditip/preview/templates/892_slots_original.html"


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "newsletter.db"
    with connect(path) as con:
        setup(con)
        ensure_edition(con, "week", "2026-12-14", "2026-12-20")
        save_item(
            con,
            {
                "source_key": "press",
                "source_group": "mfds",
                "section": "mfds.press",
                "url": "https://example.org/article/1",
                "title": "예제 기사",
                "published_at": "2026-12-15",
            },
        )
        prepare(con, "week")
    return path


def test_csv_preview_import_and_archive(database):
    from meditip.settings.recipients import (
        archive_recipient,
        import_csv,
        preview_csv,
        recipient_page,
    )

    raw = "email,name,company\nAlpha@example.org,김민,샘플\nalpha@example.org,중복,샘플\nwrong,오류,\n".encode(
        "cp949"
    )
    with connect(database) as con:
        preview = preview_csv(con, base64.b64encode(raw).decode())
        assert preview["counts"] == {
            "new": 1,
            "duplicate": 1,
            "invalid": 1,
            "archived": 0,
        }
        assert recipient_page(con, {})["recipients"] == []
        assert (
            import_csv(con, base64.b64encode(raw).decode(), preview["fingerprint"])[
                "added"
            ]
            == 1
        )
        recipient = recipient_page(con, {})["recipients"][0]
        assert recipient["name"] == "김민"
        archive_recipient(con, recipient["id"])
        assert recipient_page(con, {})["recipients"][0]["active"] == 0
        again = preview_csv(con, base64.b64encode(raw).decode())
        assert again["counts"]["archived"] == 1
        assert (
            import_csv(con, base64.b64encode(raw).decode(), again["fingerprint"])[
                "added"
            ]
            == 0
        )
        assert not recipient_page(con, {})["recipients"][0]["active"]


def test_individual_recipient_validation_and_stale_import(database):
    from meditip.settings.recipients import (
        import_csv,
        preview_csv,
        recipient_page,
        save_recipient,
    )

    raw = base64.b64encode(b"email,name\na@example.org,A\n").decode()
    with connect(database) as con:
        preview = preview_csv(con, raw)
        with pytest.raises(MessageError):
            save_recipient(con, {"email": "invalid"})
        row = save_recipient(con, {"email": "a@example.org", "name": "A"})
        with pytest.raises(MessageError):
            save_recipient(con, {"email": "A@example.org"})
        with pytest.raises(MessageError):
            import_csv(con, raw, preview["fingerprint"])
        save_recipient(con, {"id": row["id"], "email": "a@example.org", "name": "new"})
        assert recipient_page(con, {})["recipients"][0]["name"] == "new"


def setup_config(monkeypatch):
    for key, value in {
        "DIRECTSEND_ENABLED": "1",
        "DIRECTSEND_USERNAME": "test-user",
        "DIRECTSEND_API_KEY": "fake-secret-not-real",
        "DIRECTSEND_SENDER": "sender@example.org",
        "DIRECTSEND_SENDER_NAME": "Test Sender",
    }.items():
        monkeypatch.setenv(key, value)


def prepare_edition(database):
    with connect(database) as con:
        result = confirm(con, "week", TEMPLATE, "tester", "901")
        assert result["status"] == "confirmed"
        from meditip.settings.recipients import save_recipient

        return save_recipient(con, {"email": "one@example.org", "name": "One"})["id"]


def test_confirmed_preview_and_frozen_body(database, tmp_path, monkeypatch):
    from meditip.settings.mail_delivery import history_page, preview_mail, send_mail
    from meditip.settings.publication_settings import save_branding

    setup_config(monkeypatch)
    with connect(database) as con, pytest.raises(MessageError):
        preview_mail(
            con,
            tmp_path,
            "local-token",
            {
                "mode": "newsletter",
                "edition_id": "week",
                "recipient_ids": [1],
                "subject": "Test",
            },
        )
    rid = prepare_edition(database)
    with connect(database) as con:
        obj = {
            "mode": "newsletter",
            "edition_id": "week",
            "recipient_ids": [rid],
            "subject": "Test",
        }
        preview = preview_mail(con, tmp_path, "local-token", obj)
        assert preview["recipients"][0]["email"] == "one@example.org"
        assert "예제 기사" in preview["body"]
        assert "fake-secret" not in json.dumps(preview)
        save_branding(con, {"contact_name": "Modified"})
        assert (
            preview_mail(con, tmp_path, "local-token", obj)["body"] == preview["body"]
        )
    calls = []

    def fake(payload):
        calls.append(payload)
        return {"status": 0, "mail_id": 101, "sendtime": "2026-12-23 03:00:00"}

    with pytest.raises(MessageError):
        send_mail(
            database,
            tmp_path,
            "local-token",
            {**obj, "preview_token": preview["preview_token"]},
            transport=fake,
        )
    assert calls == []
    result = send_mail(
        database,
        tmp_path,
        "local-token",
        {**obj, "preview_token": preview["preview_token"], "acknowledged": True},
        transport=fake,
    )
    assert result["status"] == "accepted"
    assert result["mail_id"] == "101"
    assert calls[0]["receiver"] == [{"email": "one@example.org", "name": "One"}]
    assert calls[0]["body"] == preview["body"]
    assert "return_url" not in calls[0] and not calls[0].get("return_url_yn")
    with connect(database) as con:
        assert history_page(con, {})["history"][0]["status"] == "accepted"
        assert "fake-secret" not in json.dumps(history_page(con, {})["history"])
        with pytest.raises(MessageError):
            preview_mail(con, tmp_path, "local-token", obj)
    with pytest.raises(MessageError):
        send_mail(
            database,
            tmp_path,
            "local-token",
            {**obj, "preview_token": preview["preview_token"], "acknowledged": True},
            transport=fake,
        )
    assert len(calls) == 1


def test_timeout_not_retried_and_stale_preview(database, tmp_path, monkeypatch):
    from meditip.settings.mail_delivery import history_page, preview_mail, send_mail

    setup_config(monkeypatch)
    rid = prepare_edition(database)
    obj = {
        "mode": "newsletter",
        "edition_id": "week",
        "recipient_ids": [rid],
        "subject": "Test",
    }
    with connect(database) as con:
        preview = preview_mail(con, tmp_path, "token", obj)

    def fake(_):
        raise requests.Timeout("secret must not appear")

    with pytest.raises(MessageError):
        send_mail(
            database,
            tmp_path,
            "token",
            {
                **obj,
                "subject": "Changed",
                "preview_token": preview["preview_token"],
                "acknowledged": True,
            },
            transport=fake,
        )
    result = send_mail(
        database,
        tmp_path,
        "token",
        {**obj, "preview_token": preview["preview_token"], "acknowledged": True},
        transport=fake,
    )
    assert result["status"] == "unknown"
    with connect(database) as con:
        assert history_page(con, {})["history"][0]["status"] == "unknown"
        with pytest.raises(MessageError):
            preview_mail(con, tmp_path, "token", obj)


def test_test_send_partial_and_rejected(database, tmp_path, monkeypatch):
    from meditip.settings.mail_delivery import history_page, preview_mail, send_mail

    setup_config(monkeypatch)
    obj = {"mode": "test", "email": "test@example.org"}
    with connect(database) as con:
        preview = preview_mail(con, tmp_path, "token", obj)
    result = send_mail(
        database,
        tmp_path,
        "token",
        {**obj, "preview_token": preview["preview_token"], "acknowledged": True},
        transport=lambda payload: {
            "status": "0",
            "mail_id": "101",
            "msg_detail": ["invalid"],
        },
    )
    assert result["status"] == "accepted_with_warning"
    with connect(database) as con:
        preview2 = preview_mail(con, tmp_path, "token", obj)
    result = send_mail(
        database,
        tmp_path,
        "token",
        {**obj, "preview_token": preview2["preview_token"], "acknowledged": True},
        transport=lambda payload: {"status": 205},
    )
    assert result["status"] == "rejected" and result["provider_status"] == "205"
    with connect(database) as con:
        assert {r["mode"] for r in history_page(con, {})["history"]} == {"test"}


def test_transport_uses_fixed_endpoint_and_no_redirect(monkeypatch):
    from meditip.settings.mail_delivery import DIRECTSEND_ENDPOINT, directsend_post

    captured = {}

    class FakeResponse:
        status_code = 200

        def json(self):
            return {"status": 0, "mail_id": 101}

    def fake_post(url, **kwargs):
        captured.update(url=url, **kwargs)
        return FakeResponse()

    monkeypatch.setattr(requests, "post", fake_post)
    assert directsend_post({"key": "test"})["mail_id"] == 101
    assert captured["url"] == DIRECTSEND_ENDPOINT
    assert captured["allow_redirects"] is False
    assert captured["timeout"]


def test_provider_status_only_response_without_return_url(
    database, tmp_path, monkeypatch
):
    from meditip.settings.mail_delivery import history_page, preview_mail, send_mail

    setup_config(monkeypatch)
    obj = {"mode": "test", "email": "test@example.org"}
    with connect(database) as con:
        preview = preview_mail(con, tmp_path, "token", obj)
    result = send_mail(
        database,
        tmp_path,
        "token",
        {**obj, "preview_token": preview["preview_token"], "acknowledged": True},
        transport=lambda payload: {"status": "0"},
    )
    assert result["status"] == "accepted" and result["mail_id"] is None
    with connect(database) as con:
        assert history_page(con, {})["history"][0]["status"] == "accepted"
        second = preview_mail(con, tmp_path, "token", obj)
    result = send_mail(
        database,
        tmp_path,
        "token",
        {**obj, "preview_token": second["preview_token"], "acknowledged": True},
        transport=lambda payload: {"status": "0", "msg_detail": "invalid"},
    )
    assert result["status"] == "accepted_with_warning" and result["mail_id"] is None


def test_directsend_settings_keep_key_and_preserve_other_env(tmp_path, monkeypatch):
    from meditip.settings.publication_settings import (
        DIRECTSEND_ENV_KEYS,
        _directsend_settings,
        _directsend_values,
        _save_directsend_settings,
    )

    for key in DIRECTSEND_ENV_KEYS:
        monkeypatch.setenv(key, "")
    (tmp_path / ".env").write_text("OPENAI_MODEL=fixture-model\n", encoding="utf8")
    saved = _save_directsend_settings(
        tmp_path,
        {
            "enabled": True,
            "username": "fixture",
            "api_key": "not-real-fixture-secret",
            "sender": "sender@example.org",
            "sender_name": '테스트 # 팀 "A"',
        },
    )
    assert saved["key_configured"] and "not-real-fixture-secret" not in str(saved)
    for key in DIRECTSEND_ENV_KEYS:
        monkeypatch.setenv(key, "")
    assert (
        _directsend_values(tmp_path)["DIRECTSEND_API_KEY"] == "not-real-fixture-secret"
    )
    assert _directsend_settings(tmp_path)["sender_name"] == '테스트 # 팀 "A"'
    _save_directsend_settings(tmp_path, {"api_key": "", "enabled": False})
    assert "OPENAI_MODEL=fixture-model" in (tmp_path / ".env").read_text(
        encoding="utf8"
    )
    assert (
        _directsend_values(tmp_path)["DIRECTSEND_API_KEY"] == "not-real-fixture-secret"
    )
    assert not _directsend_settings(tmp_path)["enabled"]
