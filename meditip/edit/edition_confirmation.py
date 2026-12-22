"""Issue lifecycle: source period != issue number; confirmation != delivery."""

import hashlib
import json
import re
from datetime import date, datetime, timezone

from meditip.core.db import edition_rows, get_edition
from meditip.core.edition_state import require_draft
from meditip.core.messages import (
    MessageError,
)
from meditip.edit.decisions import company_output_rows
from meditip.preview.content_blocks import top_output_rows
from meditip.preview.rendering import render
from meditip.preview.mail_templates import render_directsend


def week_label(start, end):
    """ISO week only for a full Mon-Sun period, otherwise explicit custom range."""
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    iso = first.isocalendar()
    if first.weekday() == 0 and (last - first).days == 6:
        return f"{iso.year}-W{iso.week:02d}"
    return f"{start} ~ {end} (사용자 지정)"


def normalize_issue_number(value):
    """호수 정규화: 앞뒤 공백 제거, 연속 공백은 하나로. 내부 공백은 허용한다."""
    if not isinstance(value, str):
        raise MessageError('ISSUE_NUMBER_FORMAT')
    normalized = " ".join(value.split())
    if len(normalized) > 30 or not re.fullmatch(
        r"[0-9A-Za-z가-힣_-]+(?: [0-9A-Za-z가-힣_-]+)*", normalized
    ):
        raise MessageError('ISSUE_NUMBER_FORMAT')
    return normalized


def issue_number_in_use(con, issue_number, edition_id):
    """공백 차이는 같은 호수로 본다. 예: '12월3주차'와 '12월 3주차'는 중복."""
    key = "".join(issue_number.split())
    rows = con.execute(
        "SELECT issue_number FROM editions WHERE id<>? AND issue_number IS NOT NULL",
        (edition_id,),
    )
    return any("".join((row[0] or "").split()) == key for row in rows)


def snapshot(con, edition_id, confirmed_at=None, confirmed_by=None):
    ed = get_edition(con, edition_id)
    rows = edition_rows(con, edition_id)
    if confirmed_at:
        ed.update(
            status="confirmed", confirmed_at=confirmed_at, confirmed_by=confirmed_by
        )
    top_output_ids = [x["id"] for x in top_output_rows(rows, ed["top_target"])]
    # Include every decision and original metadata available at confirmation time.
    return {
        "schema_version": "meditip-issue-snapshot-1",
        "edition": ed,
        "week_label": week_label(ed["period_start"], ed["period_end"]),
        "items": rows,
        "top_output_ids": top_output_ids,
    }


def confirm(
    con,
    edition_id,
    template_path,
    confirmed_by,
    issue_number=None,
    publication_date=None,
):
    """Transactional one-time confirmation storing both inspectable JSON and immutable HTML."""
    ed = require_draft(con, edition_id)
    if not isinstance(confirmed_by, str) or not 1 <= len(confirmed_by.strip()) <= 80:
        raise MessageError('CONFIRMER_NAME_REQUIRED')
    if publication_date is None:
        publication_date = ed.get("publication_date")
    elif publication_date == "":
        publication_date = None
    if publication_date is not None and (
        not isinstance(publication_date, str)
        or date.fromisoformat(publication_date).isoformat() != publication_date
    ):
        raise MessageError('PUBLICATION_DATE_INVALID')
    if issue_number is not None:
        issue_number = normalize_issue_number(issue_number)
        if issue_number_in_use(con, issue_number, edition_id):
            raise MessageError('ISSUE_NUMBER_IN_USE')
    rows = edition_rows(con, edition_id)
    if not rows:
        raise MessageError('EMPTY_EDITION_CANNOT_CONFIRM')
    if (
        not any(x["include_detail"] for x in rows)
        and not company_output_rows(rows)
        and not top_output_rows(rows, ed["top_target"])
    ):
        raise MessageError('NO_SELECTED_ARTICLE')
    when = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        con.execute("BEGIN IMMEDIATE")
        con.execute(
            "UPDATE editions SET issue_number=?,publication_date=? WHERE id=?",
            (issue_number, publication_date, edition_id),
        )
        html = render(con, edition_id, template_path, final=True)
        raw = json.dumps(
            snapshot(con, edition_id, when, confirmed_by.strip()),
            ensure_ascii=False,
            sort_keys=True,
        )
        sha = hashlib.sha256(html.encode("utf8")).hexdigest()
        directsend_html = render_directsend(con, edition_id, final=True)
        con.execute(
            """INSERT INTO edition_confirmations(edition_id,confirmed_at,confirmed_by,issue_number,html,raw_json,html_sha256,directsend_html)
                       VALUES(?,?,?,?,?,?,?,?)""",
            (edition_id, when, confirmed_by.strip(), issue_number, html, raw, sha, directsend_html),
        )
        con.execute(
            """UPDATE editions SET status='confirmed',confirmed_at=?,confirmed_by=?,issue_number=? WHERE id=?""",
            (when, confirmed_by.strip(), issue_number, edition_id),
        )
        con.commit()
    except Exception:
        con.rollback()
        raise
    return {
        "edition_id": edition_id,
        "status": "confirmed",
        "confirmed_at": when,
        "confirmed_by": confirmed_by.strip(),
        "issue_number": issue_number,
        "html_sha256": sha,
    }


def confirmed_html(con, edition_id):
    row = con.execute(
        "SELECT html FROM edition_confirmations WHERE edition_id=?", (edition_id,)
    ).fetchone()
    return row["html"] if row else None


def confirm_details(con, edition_id):
    row = con.execute(
        "SELECT edition_id,confirmed_at,confirmed_by,issue_number,html_sha256 FROM edition_confirmations WHERE edition_id=?",
        (edition_id,),
    ).fetchone()
    return dict(row) if row else None
