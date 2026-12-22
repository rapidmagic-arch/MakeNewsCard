"""DirectSend submission only. A provider acceptance is not delivery success."""

import hashlib
import hmac
import json
import secrets
from datetime import UTC, datetime

import requests

from meditip.core.db import connect, utcnow
from meditip.core.messages import MessageError, message
from meditip.preview.mail_templates import render_directsend
from meditip.settings.paging import page_info, page_options
from meditip.settings.publication_settings import _directsend_values
from meditip.settings.recipients import MAX_RECIPIENTS, normalize_email

DIRECTSEND_ENDPOINT = "https://directsend.co.kr/index.php/api_v2/mail_change_word"
REQUEST_TIMEOUT = (5, 45)
PREVIEW_TTL_SECONDS = 15 * 60
BLOCKING_STATUSES = ("submitting", "accepted", "accepted_with_warning", "unknown")


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _digest(value):
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


def _configuration(workspace):
    config = _directsend_values(workspace)
    if config["DIRECTSEND_ENABLED"].strip().lower() not in ("1", "true", "yes", "on"):
        raise MessageError("MAIL_API_DISABLED")
    if not all(
        config[key]
        for key in ("DIRECTSEND_USERNAME", "DIRECTSEND_API_KEY", "DIRECTSEND_SENDER")
    ):
        raise MessageError("MAIL_API_INCOMPLETE")
    config["DIRECTSEND_SENDER"] = normalize_email(config["DIRECTSEND_SENDER"])
    if len(config["DIRECTSEND_SENDER_NAME"]) > 35:
        raise MessageError("MAIL_SENDER_NAME_LIMIT")
    return config


def _newsletter_body(con, edition_id):
    row = con.execute(
        "SELECT directsend_html,raw_json FROM edition_confirmations WHERE edition_id=?",
        (edition_id,),
    ).fetchone()
    if row is None:
        raise MessageError("MAIL_CONFIRMED_REQUIRED")
    if row["directsend_html"]:
        return row["directsend_html"]
    # Legacy confirmations have immutable article/decision snapshots but no
    # DirectSend-specific HTML. Preview exactly the regenerated body before sending.
    return render_directsend(
        con, edition_id, final=True, snapshot=json.loads(row["raw_json"])
    )


def _selected_recipients(con, edition_id, ids):
    if not isinstance(ids, list) or not 1 <= len(ids) <= MAX_RECIPIENTS:
        raise MessageError("MAIL_TARGETS_REQUIRED")
    if any(type(i) is not int or i <= 0 for i in ids) or len(ids) != len(set(ids)):
        raise MessageError("MAIL_TARGETS_INVALID")
    targets = []
    for rid in ids:
        row = con.execute(
            "SELECT * FROM mail_recipients WHERE id=? AND active=1", (rid,)
        ).fetchone()
        if not row:
            raise MessageError("MAIL_TARGETS_CHANGED")
        target = {
            "id": row["id"],
            "email": row["email"],
            "name": row["name"],
            "company": row["company"],
        }
        blocked = con.execute(
            "SELECT 1 FROM mail_targets t JOIN mail_requests r ON t.request_id=r.id "
            "WHERE r.edition_id=? AND r.mode='newsletter' AND t.email_key=? "
            "AND r.status IN (?,?,?,?) LIMIT 1",
            (edition_id, row["email_key"], *BLOCKING_STATUSES),
        ).fetchone()
        if blocked:
            raise MessageError("MAIL_ALREADY_SUBMITTED")
        targets.append(target)
    return sorted(targets, key=lambda row: row["id"])


def _compose(con, workspace, obj):
    config = _configuration(workspace)
    mode = obj.get("mode")
    if mode == "test":
        edition_id = None
        subject = message("MAIL_TEST_SUBJECT")
        body = "<p>" + message("MAIL_TEST_BODY") + "</p>"
        targets = [
            {
                "id": None,
                "email": normalize_email(obj.get("email")),
                "name": "",
                "company": "",
            }
        ]
    elif mode == "newsletter":
        edition_id = obj.get("edition_id")
        if not isinstance(edition_id, str) or not edition_id:
            raise MessageError("MAIL_CONFIRMED_REQUIRED")
        body = _newsletter_body(con, edition_id)
        subject = obj.get("subject")
        if (
            not isinstance(subject, str)
            or not 1 <= len(subject.strip()) <= 200
            or any(ord(c) < 32 for c in subject)
        ):
            raise MessageError("MAIL_SUBJECT_INVALID")
        subject = subject.strip()
        targets = _selected_recipients(con, edition_id, obj.get("recipient_ids"))
    else:
        raise MessageError("MAIL_MODE_INVALID")
    preview = {
        "mode": mode,
        "edition_id": edition_id,
        "subject": subject,
        "body": body,
        "sender": config["DIRECTSEND_SENDER"],
        "sender_name": config["DIRECTSEND_SENDER_NAME"],
        "recipients": targets,
        "deny_text": message("MAIL_DENY_TEXT") if mode == "newsletter" else "",
    }
    # Bind approval to the exact body/targets and account without exposing its key.
    fingerprint = _digest([preview, config])
    return preview, config, fingerprint


def _signature(local_token, stamp, nonce, fingerprint):
    return hmac.new(
        local_token.encode(), f"{stamp}.{nonce}.{fingerprint}".encode(), hashlib.sha256
    ).hexdigest()


def preview_mail(con, workspace, local_token, obj):
    preview, _, fingerprint = _compose(con, workspace, obj)
    stamp = str(int(datetime.now(UTC).timestamp()))
    nonce = secrets.token_hex(16)
    signature = _signature(local_token, stamp, nonce, fingerprint)
    return {**preview, "preview_token": f"{stamp}.{nonce}.{signature}"}


def _verify_preview(local_token, preview_token, fingerprint):
    try:
        stamp, nonce, signature = preview_token.split(".")
        age = datetime.now(UTC).timestamp() - int(stamp)
        if not 0 <= age <= PREVIEW_TTL_SECONDS or not hmac.compare_digest(
            signature, _signature(local_token, stamp, nonce, fingerprint)
        ):
            raise ValueError
    except (AttributeError, TypeError, ValueError):
        raise MessageError("MAIL_PREVIEW_CHANGED") from None


def directsend_post(payload):
    # No automatic retry or redirects: delivery state is ambiguous after network loss.
    response = requests.post(
        DIRECTSEND_ENDPOINT,
        json=payload,
        timeout=REQUEST_TIMEOUT,
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "Cache-Control": "no-cache",
        },
        allow_redirects=False,
    )
    if response.status_code != 200:
        return None
    return response.json()


def _provider_result(response):
    if not isinstance(response, dict):
        return "unknown", None, None, None
    raw_status = response.get("status")
    status = str(raw_status) if type(raw_status) in (int, str) else ""
    if not status.isdigit() or len(status) > 8:
        return "unknown", None, None, None
    if status == "999":
        return "unknown", None, status, None
    if status != "0":
        return "rejected", None, status, None
    # Manual p9-10: without a return URL, a normal response can be status 0 alone.
    # mail_id is optional; its absence is not an unknown submission.
    mail_id = response.get("mail_id")
    if (
        type(mail_id) not in (str, int)
        or not str(mail_id).strip()
        or len(str(mail_id)) > 100
    ):
        mail_id = None
    sendtime = response.get("sendtime")
    sendtime = sendtime[:80] if isinstance(sendtime, str) else None
    state = "accepted_with_warning" if response.get("msg_detail") else "accepted"
    return state, str(mail_id) if mail_id is not None else None, status, sendtime


def _payload(preview, config):
    receivers = []
    for row in preview["recipients"]:
        receiver = {"email": row["email"]}
        # The optional display name is limited to 10 Hangul characters / 30 bytes.
        if row["name"] and len(row["name"].encode("utf8")) <= 30:
            receiver["name"] = row["name"]
        receivers.append(receiver)
    payload = {
        "username": config["DIRECTSEND_USERNAME"],
        "key": config["DIRECTSEND_API_KEY"],
        "subject": preview["subject"],
        "body": preview["body"],
        "sender": preview["sender"],
        "sender_name": preview["sender_name"],
        "receiver": receivers,
        "mail_type": "NORMAL",
    }
    if preview["deny_text"]:
        payload["deny_text"] = preview["deny_text"]
    return payload


def send_mail(db_path, workspace, local_token, obj, *, transport=None):
    if obj.get("acknowledged") is not True:
        raise MessageError("MAIL_APPROVAL_REQUIRED")
    with connect(db_path) as con:
        con.execute("BEGIN IMMEDIATE")
        preview, config, fingerprint = _compose(con, workspace, obj)
        token = obj.get("preview_token")
        _verify_preview(local_token, token, fingerprint)
        token_hash = _digest(token)
        if con.execute(
            "SELECT 1 FROM mail_requests WHERE preview_hash=?", (token_hash,)
        ).fetchone():
            raise MessageError("MAIL_ALREADY_SUBMITTED")
        cursor = con.execute(
            "INSERT INTO mail_requests(mode,edition_id,subject,sender,sender_name,body_sha256,preview_hash,status,created_at) "
            "VALUES(?,?,?,?,?,?,?,'submitting',?)",
            (
                preview["mode"],
                preview["edition_id"],
                preview["subject"],
                preview["sender"],
                preview["sender_name"],
                _digest(preview["body"]),
                token_hash,
                utcnow(),
            ),
        )
        request_id = cursor.lastrowid
        con.executemany(
            "INSERT INTO mail_targets(request_id,recipient_id,email,email_key,name,company) VALUES(?,?,?,?,?,?)",
            [
                (
                    request_id,
                    row["id"],
                    row["email"],
                    row["email"].casefold(),
                    row["name"],
                    row["company"],
                )
                for row in preview["recipients"]
            ],
        )
    # Transaction commits the in-flight state before a single external request.
    # A crash or timeout must not cause automatic resubmission.
    try:
        response = (transport or directsend_post)(_payload(preview, config))
        status, mail_id, provider_status, sendtime = _provider_result(response)
    except (requests.RequestException, ValueError, OSError):
        status, mail_id, provider_status, sendtime = "unknown", None, None, None
    with connect(db_path) as con:
        con.execute(
            "UPDATE mail_requests SET status=?,mail_id=?,provider_status=?,provider_sendtime=?,finished_at=? WHERE id=?",
            (status, mail_id, provider_status, sendtime, utcnow(), request_id),
        )
    return {
        "id": request_id,
        "status": status,
        "mail_id": mail_id,
        "provider_status": provider_status,
        "recipient_count": len(preview["recipients"]),
    }


def history_page(con, obj):
    page, size, term = page_options(obj)
    if "request_id" in obj:
        request_id = obj["request_id"]
        if type(request_id) is not int or request_id <= 0:
            raise MessageError("MAIL_PAGE_INVALID")
        total = con.execute(
            "SELECT count(*) FROM mail_targets WHERE request_id=?", (request_id,)
        ).fetchone()[0]
        meta = page_info(total, page, size)
        rows = con.execute(
            "SELECT email,name,company FROM mail_targets WHERE request_id=? ORDER BY email_key LIMIT ? OFFSET ?",
            (request_id, size, (meta["page"] - 1) * size),
        )
        return {**meta, "recipients": [dict(row) for row in rows]}
    status = obj.get("status", "all")
    if status not in (
        "all",
        "accepted",
        "accepted_with_warning",
        "rejected",
        "unknown",
    ):
        raise MessageError("MAIL_PAGE_INVALID")
    source = " FROM mail_requests r LEFT JOIN editions e ON e.id=r.edition_id"
    where = []
    params = []
    if status == "unknown":
        where.append("r.status IN ('unknown','submitting')")
    elif status != "all":
        where.append("r.status=?")
        params.append(status)
    if term:
        where.append("""(instr(lower(r.id || ' ' || r.subject || ' ' || coalesce(r.edition_id,'') || ' ' ||
            coalesce(e.issue_number,'') || ' ' || coalesce(e.title,'') || ' ' || coalesce(r.mail_id,'') || ' ' ||
            coalesce(r.provider_status,'')), ?) > 0 OR EXISTS (
            SELECT 1 FROM mail_targets t WHERE t.request_id=r.id AND
            instr(lower(t.email || ' ' || t.name || ' ' || t.company), ?) > 0))""")
        params.extend((term, term))
    clause = " WHERE " + " AND ".join(where) if where else ""
    total = con.execute("SELECT count(*)" + source + clause, params).fetchone()[0]
    meta = page_info(total, page, size)
    rows = con.execute(
        "SELECT r.id,r.mode,r.edition_id,e.issue_number,e.title AS edition_title,r.subject,r.sender,"
        "r.sender_name,r.status,r.mail_id,r.provider_status,r.provider_sendtime,r.created_at,r.finished_at,"
        "(SELECT count(*) FROM mail_targets t WHERE t.request_id=r.id) recipient_count"
        + source
        + clause
        + " ORDER BY r.id DESC LIMIT ? OFFSET ?",
        (*params, size, (meta["page"] - 1) * size),
    )
    return {
        **meta,
        "history": [
            {
                **dict(row),
                "status": "unknown" if row["status"] == "submitting" else row["status"],
            }
            for row in rows
        ],
    }
