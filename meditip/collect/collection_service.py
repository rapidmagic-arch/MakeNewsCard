"""Coordinate collection, coverage checks, de-duplication and persistence."""

import time
from urllib.parse import urlparse

import requests

from meditip.collect.adapters import rss_parser
from meditip.collect.adapters.kpanews import (
    KpanewsMore,
    parse_kpanews_json,
    uses_public_more,
)
from meditip.collect.adapters.mfds_board import (
    mfds_canonical_link,
    mfds_page_info,
    mfds_post_key,
    mfds_rss_ids,
    mfds_rss_records,
)
from meditip.collect.http_client import get, read_timeout_for, source_request_headers
from meditip.collect.source_profiles import (
    MAX_RECORDS_LIMIT,
    MAX_RECORDS_PER_SOURCE,
    MAX_SCAN_PAGES,
    source_profile,
)
from meditip.collect.strategies.article_list import resolve_article_parser
from meditip.collect.strategies.pagination import resolve_pagination
from meditip.core.db import log_run, save_item, sync_source_labels
from meditip.core.messages import (
    MessageError,
    exception_payload,
    log_diagnostic,
    message,
)


def collect_source(
    con,
    spec,
    start,
    end,
    mode="board",
    max_records=MAX_RECORDS_PER_SOURCE,
    delay=None,
    session=None,
    edition_id=None,
):
    """Collect metadata; never label a limited or unverified scan as complete.

    Pages are followed until the period start is reached, keeping at most
    max_records newest in-range records per source. Approval sources use a
    separate official-total path and are not capped here.
    """
    if (
        isinstance(max_records, bool)
        or not isinstance(max_records, int)
        or not 1 <= max_records <= MAX_RECORDS_LIMIT
    ):
        raise MessageError("RECORD_LIMIT_INVALID", limit=MAX_RECORDS_LIMIT)
    session = session or requests.Session()
    key = spec["key"]
    grp = spec["group"]
    domain = urlparse(spec["url"]).hostname
    records = []
    pages = 0
    issues = []
    issue_details = []
    status = "partial"

    def add_issue(code, severity="warning", **params):
        text = message(code, **params)
        issues.append(text)
        issue_details.append({"code": code, "severity": severity, "message": text})

    seen = set()
    duplicate_rows = 0
    undated = 0
    truncated = False
    profile = source_profile(spec)
    delay = profile["page_delay"] if delay is None else delay
    audit = {
        "mode": mode,
        "period": {"start": start, "end": end},
        "max_records": max_records,
        "profile": profile,
    }
    try:
        if mode == "rss":
            if not rss_parser.RSS_ENABLED:
                raise MessageError("RSS_DISABLED")
            if grp != "mfds" or not mfds_rss_ids(spec):
                raise MessageError("RSS_MAPPING_MISSING")
            feed_records, feeds = mfds_rss_records(session, spec, domain)
            pages += feeds
            for item in feed_records:
                if item["published_at"] is not None and not (
                    start <= item["published_at"] <= end
                ):
                    continue
                identity = mfds_post_key(item["url"]) or ("url", item["url"])
                if identity in seen:
                    duplicate_rows += 1
                    continue
                if len(records) >= max_records:
                    truncated = True
                    break
                seen.add(identity)
                records.append(item)
                if item["published_at"] is None:
                    undated += 1
            if truncated:
                add_issue("COLLECTION_LIMIT_REACHED", limit=max_records)
            add_issue("RSS_DISCOVERY_ONLY", "info")
        else:
            pagination = resolve_pagination(spec, profile)
            article_parser = resolve_article_parser(spec, profile, (start, end))
            next_url = pagination.initial_url
            seen_urls = set()
            prev_signature = None
            more = None
            older_pages = 0
            public_more = uses_public_more(spec, profile)
            for page in range(1, MAX_SCAN_PAGES + 1):
                url = pagination.request_url(page, next_url, start, end)
                if url in seen_urls:
                    break
                seen_urls.add(url)
                headers = (
                    more.headers
                    if more is not None and page > 1
                    else source_request_headers(key)
                )
                r = get(
                    session,
                    url,
                    domain,
                    read_timeout=read_timeout_for(key, page, profile),
                    extra_headers=headers,
                )
                pages += 1
                board_page = (
                    mfds_page_info(r.content)
                    if grp == "mfds" and profile["pagination"] == "server_period_page"
                    else None
                )
                if board_page:
                    audit["board_pagination"] = board_page
                if public_more and page == 1:
                    more = KpanewsMore.from_page(r.content, r.url)
                if public_more and page > 1:
                    rows = parse_kpanews_json(
                        r.content,
                        more.base,
                        key,
                        spec.get("html_section", "industry.unclassified"),
                    )
                else:
                    rows = article_parser(r.content, r.url)

                if not rows:
                    if (
                        rss_parser.RSS_ENABLED
                        and page == 1
                        and grp == "mfds"
                        and mfds_rss_ids(spec)
                    ):
                        # 게시판 직접 수집이 실패한 경우에만 공식 RSS로 대체한다.
                        try:
                            feed_records, feeds = mfds_rss_records(
                                session, spec, domain
                            )
                            pages += feeds
                        except Exception as exc:
                            log_diagnostic(exc, context="rss_fallback:" + key)
                            feed_records = []
                        for item in feed_records:
                            published = item["published_at"]
                            if published is not None and not (
                                start <= published <= end
                            ):
                                continue
                            identity = mfds_post_key(item["url"]) or (
                                "url",
                                item["url"],
                            )
                            if identity in seen:
                                duplicate_rows += 1
                                continue
                            if len(records) >= max_records:
                                truncated = True
                                continue
                            seen.add(identity)
                            records.append(item)
                            if published is None:
                                undated += 1
                        if records or feed_records:
                            add_issue("RSS_FALLBACK", "info")
                            if truncated:
                                add_issue("COLLECTION_LIMIT_REACHED", limit=max_records)
                            break
                    if page == 1:
                        add_issue("COLLECTION_EMPTY_FIRST_PAGE", page=page)
                    break
                signature = tuple((x.get("source_id") or x["url"]) for x in rows)
                if signature == prev_signature:
                    dated = [x["published_at"] for x in rows if x["published_at"]]
                    if dated and min(dated) >= start:
                        add_issue("COLLECTION_PAGE_REPEAT")
                    break  # site ignored the page parameter; further pages repeat
                prev_signature = signature
                fresh = 0
                remaining = False
                for item in rows:
                    published = item["published_at"]
                    if published is not None and not (start <= published <= end):
                        continue
                    if grp == "mfds":
                        item["url"] = mfds_canonical_link(item["url"])
                    identity = mfds_post_key(item["url"]) if grp == "mfds" else None
                    identity = identity or (
                        ("source_id", item["source_id"])
                        if item.get("source_id")
                        else ("url", item["url"])
                    )
                    if identity in seen:
                        duplicate_rows += 1
                        continue
                    if len(records) >= max_records:
                        remaining = True
                        continue
                    seen.add(identity)
                    records.append(item)
                    fresh += 1
                    if published is None:
                        undated += 1
                dated = [x["published_at"] for x in rows if x["published_at"]]
                if len(records) >= max_records and (
                    remaining or (dated and min(dated) >= start)
                ):
                    truncated = True
                    add_issue("COLLECTION_LIMIT_REACHED", limit=max_records)
                    break
                if dated and len(dated) == len(rows) and max(dated) < start:
                    older_pages += 1
                    # The public more-list can contain out-of-order stories; verify two older pages.
                    if not public_more or older_pages >= 2:
                        break
                else:
                    older_pages = 0
                if (
                    board_page
                    and board_page["current_page"] == page
                    and page >= board_page["last_page"]
                ):
                    break
                if len(records) >= max_records:
                    break  # cap reached and this page already passed the period start
                if page >= MAX_SCAN_PAGES:
                    if dated and min(dated) >= start:
                        add_issue("COLLECTION_SCAN_LIMIT", pages=MAX_SCAN_PAGES)
                    break
                if pagination.uses_list_navigation:
                    nxt = (
                        more.page_url(page + 1)
                        if public_more and more
                        else (
                            None
                            if public_more
                            else pagination.next_url(r.content, r.url, seen_urls)
                        )
                    )
                    if nxt is None:
                        if dated and min(dated) >= start:
                            add_issue("COLLECTION_NEXT_LINK_MISSING")
                        break
                    next_url = nxt
                time.sleep(delay)
            add_issue("COLLECTION_COVERAGE_UNVERIFIED", "info")
            # Compare only overlapping observed RSS/board IDs. RSS may be truncated.
            if rss_parser.RSS_ENABLED and grp == "mfds" and mfds_rss_ids(spec):
                try:
                    rss_records, _feeds = mfds_rss_records(session, spec, domain)
                    rss_ids = {
                        x
                        for row in rss_records
                        if row["published_at"] is not None
                        and start <= row["published_at"] <= end
                        if (x := mfds_post_key(row["url"])) is not None
                    }
                    board_ids = {
                        x
                        for row in records
                        if (x := mfds_post_key(row["url"])) is not None
                    }
                    missing = sorted(rss_ids - board_ids)
                    audit["rss_crosscheck"] = {
                        "status": "compared",
                        "rss_identified": len(rss_ids),
                        "board_identified": len(board_ids),
                        "rss_not_on_board": [
                            f"m_{b}:seq={seq}" for b, seq in missing[:25]
                        ],
                        "rss_not_on_board_count": len(missing),
                    }
                    if missing:
                        add_issue("RSS_BOARD_MISSING", count=len(missing))
                except Exception as exc:
                    audit["rss_crosscheck"] = {
                        "status": "failed",
                        "error": type(exc).__name__,
                    }
                    log_diagnostic(exc, context="rss_crosscheck:" + key)
                    add_issue("RSS_COMPARISON_FAILED")
            elif grp == "mfds":
                audit["rss_crosscheck"] = {
                    "status": "not_configured" if rss_parser.RSS_ENABLED else "disabled"
                }
        if key == "medicaltimes" and not records and pages and status != "failed":
            if any(
                detail["severity"] == "warning"
                and detail["code"] != "COLLECTION_LIMIT_REACHED"
                for detail in issue_details
            ):
                pass
            elif undated:
                add_issue("COLLECTION_DATE_UNVERIFIED")
            else:
                add_issue("COLLECTION_ZERO", "info")
        if undated:
            add_issue("COLLECTION_UNDATED", count=undated)
    except Exception as exc:
        failure = exception_payload(
            exc, context="collection:" + key, fallback="COLLECTION_FAILED"
        )
        issues.append(failure["error"])
        issue_details.append(
            {
                "code": failure["error_code"],
                "severity": "warning",
                "message": failure["error"],
            }
        )
        status = "failed" if pages == 0 else "partial"
    # Preserve usable earlier pages even if a subsequent page or cross-check fails.
    stats = {"new": 0, "unchanged": 0, "changed": 0}
    sync_source_labels(con, [{"key": key, "label": profile["label"]}])
    item_ids = [save_item(con, item, stats=stats) for item in records]
    con.commit()
    audit.update(
        in_period_records=sum(bool(row.get("published_at")) for row in records),
        issues=issues,
        issue_details=issue_details,
        duplicate_rows=duplicate_rows,
        undated=undated,
        save_counts=stats,
        truncated=truncated,
    )
    log_run(
        con, key, start, end, status, pages, len(records), audit, edition_id=edition_id
    )
    return {
        "source": key,
        "status": status,
        "pages": pages,
        "records": len(records),
        "in_period_records": sum(bool(row.get("published_at")) for row in records),
        "item_ids": item_ids,
        "duplicate_rows": duplicate_rows,
        "undated": undated,
        "save_counts": stats,
        "truncated": truncated,
        "max_records": max_records,
        "rss_crosscheck": audit.get("rss_crosscheck"),
        "issues": issues,
        "issue_details": issue_details,
    }


def import_snapshot(con, payload, source="historical_sample"):
    """Imports prior 892-derived 7-record sample as unverified historical fixture."""
    data = payload.get("records") if isinstance(payload, dict) else payload
    if not isinstance(data, list):
        raise MessageError("RECORDS_ARRAY_REQUIRED")
    n = 0
    for r in data:
        url = r.get("original_url") or r.get("url")
        if not url or not r.get("title"):
            continue
        cat = r.get("category") or "unclassified"
        group = (
            "mfds"
            if cat.startswith("mfds.")
            else ("industry" if cat.startswith("industry.") else "company")
        )
        # preserve original IDs and summaries, but not claim that the source was rechecked
        item = {
            "id": r.get("id"),
            "source_key": source,
            "source_group": group,
            "section": cat,
            "url": url,
            "title": r["title"],
            "published_at": r.get("published_at"),
            "summary_source": r.get("summary") or "",
            "verification": "historical_fixture_not_rechecked",
            "relevance": "review_needed",
            "mandatory": group == "mfds",
            "original_metadata": {
                "fixture_source": source,
                "original_verification": r.get("verification"),
            },
        }
        save_item(con, item)
        n += 1
    con.commit()
    log_run(
        con,
        source,
        None,
        None,
        "partial",
        0,
        n,
        {"import_type": "historical_fixture", "not_a_live_collection": True},
    )
    return n
