"""Local newsletter address book; CSV preview never changes the database."""

import base64
import binascii
import csv
import hashlib
import io
import json
import re

from meditip.core.db import utcnow
from meditip.core.messages import MessageError
from meditip.settings.paging import page_info, page_options

MAX_CSV_BYTES = 500_000
MAX_RECIPIENTS = 2_000
EMAIL_PATTERN = re.compile(
    r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
)
HEADER_ALIASES = {
    "email": "email",
    "이메일": "email",
    "메일": "email",
    "name": "name",
    "이름": "name",
    "성명": "name",
    "company": "company",
    "회사": "company",
    "회사명": "company",
}


def normalize_email(value):
    if not isinstance(value, str):
        raise MessageError("MAIL_EMAIL_INVALID")
    value = value.strip()
    if len(value) > 254 or not EMAIL_PATTERN.fullmatch(value):
        raise MessageError("MAIL_EMAIL_INVALID")
    local, domain = value.rsplit("@", 1)
    if len(local) > 64 or local.startswith(".") or local.endswith(".") or ".." in local:
        raise MessageError("MAIL_EMAIL_INVALID")
    return local + "@" + domain.lower()


def recipient_fields(obj):
    result = {"email": normalize_email(obj.get("email"))}
    for field in ("name", "company"):
        value = obj.get(field, "")
        if (
            not isinstance(value, str)
            or len(value) > 100
            or any(ord(c) < 32 for c in value)
        ):
            raise MessageError("MAIL_RECIPIENT_INVALID")
        result[field] = value.strip()
    return result


def recipient_page(con, obj):
    page, size, term = page_options(obj)
    status = obj.get("status", "all")
    if status not in ("all", "active", "archived"):
        raise MessageError("MAIL_PAGE_INVALID")
    ids_only = obj.get("ids_only") is True
    if ids_only:
        status = "active"
    where = []
    params = []
    if status != "all":
        where.append("active=?")
        params.append(int(status == "active"))
    if term:
        where.append("instr(lower(email || ' ' || name || ' ' || company), ?) > 0")
        params.append(term)
    clause = " WHERE " + " AND ".join(where) if where else ""
    total = con.execute(
        "SELECT count(*) FROM mail_recipients" + clause, params
    ).fetchone()[0]
    if ids_only:
        if total > MAX_RECIPIENTS:
            raise MessageError("MAIL_SELECTION_LIMIT")
        return {
            "total": total,
            "ids": [
                r[0]
                for r in con.execute(
                    "SELECT id FROM mail_recipients"
                    + clause
                    + " ORDER BY email_key,id",
                    params,
                )
            ],
        }
    counts = con.execute(
        "SELECT count(*) n,coalesce(sum(active),0) active FROM mail_recipients"
    ).fetchone()
    meta = page_info(total, page, size)
    rows = con.execute(
        "SELECT id,email,name,company,active,updated_at FROM mail_recipients"
        + clause
        + " ORDER BY active DESC,email_key,id LIMIT ? OFFSET ?",
        (*params, size, (meta["page"] - 1) * size),
    )
    return {
        **meta,
        "active_count": counts["active"],
        "archived_count": counts["n"] - counts["active"],
        "recipients": [dict(row) for row in rows],
    }


def _find_recipient(con, rid):
    if type(rid) is not int or rid <= 0:
        raise MessageError("MAIL_RECIPIENT_INVALID")
    row = con.execute("SELECT * FROM mail_recipients WHERE id=?", (rid,)).fetchone()
    if row is None:
        raise MessageError("MAIL_RECIPIENT_MISSING")
    return row


def save_recipient(con, obj):
    values = recipient_fields(obj)
    rid = obj.get("id")
    email_key = values["email"].casefold()
    previous = con.execute(
        "SELECT id FROM mail_recipients WHERE email_key=?", (email_key,)
    ).fetchone()
    if previous and previous["id"] != rid:
        raise MessageError("MAIL_RECIPIENT_DUPLICATE")
    now = utcnow()
    if rid is None:
        cursor = con.execute(
            "INSERT INTO mail_recipients(email,email_key,name,company,active,created_at,updated_at) "
            "VALUES(?,?,?,?,1,?,?)",
            (values["email"], email_key, values["name"], values["company"], now, now),
        )
        rid = cursor.lastrowid
    else:
        if not _find_recipient(con, rid)["active"]:
            raise MessageError("MAIL_RECIPIENT_ARCHIVED")
        con.execute(
            "UPDATE mail_recipients SET email=?,email_key=?,name=?,company=?,updated_at=? WHERE id=?",
            (values["email"], email_key, values["name"], values["company"], now, rid),
        )
    return dict(_find_recipient(con, rid))


def archive_recipient(con, rid):
    _set_active(con, rid, False)


def restore_recipient(con, rid):
    _set_active(con, rid, True)


def _set_active(con, rid, active):
    _find_recipient(con, rid)
    con.execute(
        "UPDATE mail_recipients SET active=?,updated_at=? WHERE id=?",
        (int(active), utcnow(), rid),
    )


def _decode_csv(encoded):
    if not isinstance(encoded, str) or len(encoded) > (MAX_CSV_BYTES * 2):
        raise MessageError("MAIL_CSV_SIZE")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise MessageError("MAIL_CSV_INVALID") from exc
    if not 0 < len(raw) <= MAX_CSV_BYTES:
        raise MessageError("MAIL_CSV_SIZE")
    for codec in ("utf-8-sig", "cp949"):
        try:
            return raw.decode(codec)
        except UnicodeDecodeError:
            continue
    raise MessageError("MAIL_CSV_ENCODING")


def preview_csv(con, encoded):
    reader = csv.reader(io.StringIO(_decode_csv(encoded), newline=""), strict=True)
    try:
        header = next(reader, [])
        fields = [HEADER_ALIASES.get(x.strip().lower()) for x in header]
        known = [f for f in fields if f]
        if "email" not in known or len(known) != len(set(known)):
            raise MessageError("MAIL_CSV_HEADER")
        known_addresses = {
            row["email_key"]: bool(row["active"])
            for row in con.execute("SELECT email_key,active FROM mail_recipients")
        }
        seen = set()
        result = []
        counts = dict.fromkeys(("new", "duplicate", "invalid", "archived"), 0)
        for number, row in enumerate(reader, 2):
            if not any(x.strip() for x in row):
                continue
            if len(result) >= MAX_RECIPIENTS:
                raise MessageError("MAIL_CSV_ROWS")
            raw_values = {key: value for key, value in zip(fields, row) if key}
            try:
                if len(row) != len(fields):
                    raise MessageError("MAIL_CSV_INVALID")
                values = recipient_fields(raw_values)
                email_key = values["email"].casefold()
                if email_key in seen:
                    status = "duplicate"
                elif email_key in known_addresses:
                    status = "duplicate" if known_addresses[email_key] else "archived"
                else:
                    status = "new"
                seen.add(email_key)
            except MessageError:
                values = {
                    key: str(raw_values.get(key, ""))[:254]
                    for key in ("email", "name", "company")
                }
                status = "invalid"
            result.append({"row": number, "status": status, **values})
            counts[status] += 1
    except csv.Error as exc:
        raise MessageError("MAIL_CSV_INVALID") from exc
    if not result:
        raise MessageError("MAIL_CSV_EMPTY")
    fingerprint = hashlib.sha256(
        json.dumps(result, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    return {"rows": result, "counts": counts, "fingerprint": fingerprint}


def import_csv(con, encoded, fingerprint):
    if not con.in_transaction:
        con.execute("BEGIN IMMEDIATE")
    preview = preview_csv(con, encoded)
    if preview["fingerprint"] != fingerprint:
        raise MessageError("MAIL_CSV_CHANGED")
    for row in preview["rows"]:
        if row["status"] == "new":
            save_recipient(con, row)
    return {"added": preview["counts"]["new"], "counts": preview["counts"]}
