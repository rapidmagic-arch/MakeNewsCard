"""편집: 수록·TOP 결정 저장과 회사 소식 등록·순서."""

from datetime import date
from urllib.parse import urlsplit

from meditip.core.db import canonical_url, edition_rows, save_item
from meditip.core.edition_state import require_draft
from meditip.core.messages import MessageError
from meditip.review.editorial_review import prepare


def update_decision(con, edition_id, item_id, changes):
    require_draft(con, edition_id)
    valid = {
        "include_detail",
        "top_selected",
        "top_rank",
        "section_override",
        "title_override",
        "summary_override",
        "company_selected",
    }
    unknown = set(changes) - valid
    if unknown:
        raise MessageError('EDITORIAL_FIELDS_UNKNOWN', diagnostic="Unknown editorial fields: " + ",".join(sorted(unknown)))
    row = con.execute(
        """SELECT d.*,i.mandatory,i.source_group FROM decisions d JOIN items i ON i.id=d.item_id
                      WHERE d.edition_id=? AND d.item_id=?""",
        (edition_id, item_id),
    ).fetchone()
    if row is None:
        raise MessageError('EDITION_ITEM_NOT_FOUND')
    if "company_selected" in changes and (
        row["source_group"] != "industry"
        or not isinstance(changes["company_selected"], bool)
    ):
        raise MessageError('COMPANY_SELECTION_INVALID')
    if row["mandatory"] and changes.get("include_detail") is False:
        raise MessageError('REQUIRED_ITEM_CANNOT_EXCLUDE')
    if changes.get("section_override") is not None:
        section = str(changes["section_override"])
        permitted = {
            "mfds": "mfds.",
            "industry": "industry.",
            "company": "company.",
            "clinical": "clinical.",
            "treatment": "clinical.",
            "drug": "drug.",
        }.get(row["source_group"], "")
        if not permitted or not section.startswith(permitted):
            raise MessageError('SECTION_INCOMPATIBLE')
    if "include_detail" in changes:
        changes["detail_reviewed"] = 1
    if "section_override" in changes:
        changes["section_reviewed"] = 1
    for flag in ("top_selected", "include_detail", "company_selected"):
        if flag in changes:
            changes[flag] = int(bool(changes[flag]))
    if "top_rank" in changes and changes["top_rank"] is not None:
        if not isinstance(changes["top_rank"], int) or changes["top_rank"] < 1:
            raise MessageError('TOP_RANK_INVALID')
    for text_field in ("summary_override", "title_override"):
        if (
            text_field in changes
            and changes[text_field] is not None
            and len(changes[text_field]) > 2000
        ):
            raise MessageError('TEXT_TOO_LONG')
    if changes:
        columns = ",".join(f"{k}=?" for k in changes)
        con.execute(
            f"UPDATE decisions SET {columns} WHERE edition_id=? AND item_id=?",
            (*changes.values(), edition_id, item_id),
        )
        con.commit()


def set_top_order(con, edition_id, ids):
    require_draft(con, edition_id)
    if len(ids) != len(set(ids)):
        raise MessageError('ARTICLE_DUPLICATE_IDS')
    available = {x["id"] for x in edition_rows(con, edition_id)}
    if not set(ids).issubset(available):
        raise MessageError('ARTICLE_IDS_UNKNOWN')
    con.execute(
        "UPDATE decisions SET top_selected=0,top_rank=NULL WHERE edition_id=?",
        (edition_id,),
    )
    for i, id in enumerate(ids, 1):
        con.execute(
            "UPDATE decisions SET top_selected=1,top_rank=? WHERE edition_id=? AND item_id=?",
            (i, edition_id, id),
        )
    con.commit()


def register_company(con, edition_id, payload, config=None):
    ed = require_draft(con, edition_id)

    def field(key, limit, required=True):
        value = payload.get(key, "")
        if (
            not isinstance(value, str)
            or len(value.strip()) > limit
            or (required and not value.strip())
        ):
            raise MessageError('COMPANY_FIELD_INVALID', diagnostic="Invalid company news " + key)
        return value.strip()

    # Operator-supplied news: only title and a usable URL are required.
    # Publisher, date and summary are optional, and the date is not limited
    # to the edition period.
    try:
        title = field("title", 500)
    except ValueError:
        raise MessageError('ARTICLE_TITLE_REQUIRED')
    try:
        url = canonical_url(field("url", 2000))
    except ValueError:
        raise MessageError('ARTICLE_URL_INVALID')
    parsed = urlsplit(url)
    if not parsed.hostname or parsed.username or parsed.password:
        raise MessageError('ARTICLE_URL_INVALID')
    publisher = field("publisher", 100, False)
    published = field("published_at", 10, False) or None
    if published:
        try:
            valid = date.fromisoformat(published).isoformat() == published
        except ValueError:
            valid = False
        if not valid:
            raise MessageError('ARTICLE_DATE_INVALID')
    summary = field("summary", 2000, False)
    previous = next(
        (
            x
            for x in edition_rows(con, edition_id)
            if x["source_group"] in ("company", "industry") and x["url"] == url
        ),
        None,
    )
    if previous:
        raise MessageError('COMPANY_ALREADY_REGISTERED')
    if con.execute(
        "SELECT 1 FROM items WHERE source_group='company' AND url=?", (url,)
    ).fetchone():
        raise MessageError('COMPANY_URL_DUPLICATED')
    iid = save_item(
        con,
        {
            "source_key": "company_manual",
            "source_group": "company",
            "section": "company.news",
            "url": url,
            "title": title,
            "published_at": published,
            "summary_source": summary,
            "verification": "operator_provided",
            "original_metadata": {"publisher": publisher},
        },
    )
    # Manual registration belongs to this edition even when its date is
    # outside the collection period (or absent), so seed its decision row
    # directly instead of relying on prepare()'s period filter.
    con.execute(
        "INSERT OR IGNORE INTO decisions (edition_id,item_id,include_detail) VALUES (?,?,1)",
        (edition_id, iid),
    )
    con.commit()
    prepare(con, edition_id, config)
    return iid


def company_rows(rows):
    return sorted(
        (
            r
            for r in rows
            if r["source_group"] == "company" or r.get("company_selected")
        ),
        key=lambda r: (
            r.get("company_rank") if r.get("company_rank") is not None else 999999,
            r["id"],
        ),
    )


def company_output_rows(rows):
    return [
        r
        for r in company_rows(rows)
        if (
            r["include_detail"]
            if r["source_group"] == "company"
            else r.get("company_selected")
        )
    ]


def set_company_order(con, edition_id, ids):
    require_draft(con, edition_id)
    expected = {r["id"] for r in company_rows(edition_rows(con, edition_id))}
    if (
        not isinstance(ids, list)
        or any(not isinstance(x, str) for x in ids)
        or len(ids) != len(expected)
        or set(ids) != expected
    ):
        raise MessageError('COMPANY_ORDER_MISMATCH')
    for rank, iid in enumerate(ids, 1):
        con.execute(
            "UPDATE decisions SET company_rank=? WHERE edition_id=? AND item_id=?",
            (rank, edition_id, iid),
        )
    con.commit()
