"""Normalize date formats and select a reusable publication-date extractor."""

import email.utils
import re
from datetime import datetime, timedelta, timezone
from functools import partial

DATE_RE = re.compile(
    r"(?<!\d)((?:20\d\d)[.\-/](?:0?[1-9]|1[0-2])[.\-/](?:0?[1-9]|[12]\d|3[01]))(?!\d)"
)


KST = timezone(timedelta(hours=9))


def norm_date(text):
    if not text:
        return None
    # Offset-aware timestamps refer to publication time in the Korean collection period.
    iso = re.search(
        r"(?<!\d)20\d\d-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})(?!\d)",
        text,
    )
    if iso:
        try:
            return (
                datetime.fromisoformat(iso.group().replace("Z", "+00:00"))
                .astimezone(KST)
                .date()
                .isoformat()
            )
        except ValueError:
            pass
    km = re.search(r"(20\d\d)년\s*(\d{1,2})월\s*(\d{1,2})일", text)
    if km:
        try:
            return (
                datetime(int(km.group(1)), int(km.group(2)), int(km.group(3)))
                .date()
                .isoformat()
            )
        except ValueError:
            return None
    m = DATE_RE.search(text)
    if m:
        try:
            return (
                datetime.strptime(re.sub(r"[./]", "-", m.group(1)), "%Y-%m-%d")
                .date()
                .isoformat()
            )
        except ValueError:
            return None
    try:
        dt = email.utils.parsedate_to_datetime(text)
        return (dt.astimezone(KST) if dt.tzinfo is not None else dt).date().isoformat()
    except (ValueError, TypeError, IndexError):
        return None


def _short_date_with_period_year(text, period):
    """연도 없는 MM-DD HH:MM 날짜(약사공론)에 기간 기준 연도를 붙인다.

    기간에 가장 가까운 연도를 골라 연말연시 기간에서는 12월 기사가
    전년도, 1월 기사가 다음 해로 붙는다.
    """
    if not period:
        return None
    m = re.search(
        r"(?<!\d)(0?[1-9]|1[0-2])-(0?[1-9]|[12]\d|3[01])\s+\d{1,2}:\d{2}", text
    )
    if not m:
        return None
    start = datetime.strptime(period[0], "%Y-%m-%d").date()
    end = datetime.strptime(period[1], "%Y-%m-%d").date()
    best = None
    for year in range(start.year - 1, end.year + 2):
        try:
            candidate = datetime(year, int(m.group(1)), int(m.group(2))).date()
        except ValueError:
            continue
        distance = (
            0
            if start <= candidate <= end
            else min(abs((candidate - start).days), abs((candidate - end).days))
        )
        if best is None or distance < best[0]:
            best = (distance, candidate)
    return best[1].isoformat() if best else None


def _structured_date(context):
    for el in context.select(
        'time[datetime],[datetime],[class*="date"],[class*="time"]'
    )[:12]:
        value = (
            el.get("datetime") or el.get("data-date") or el.get_text(" ", strip=True)
        )
        found = norm_date(str(value))
        if found:
            return found
    return None


def _context_date(text, period):
    value = norm_date(text[:500])
    if value:
        return value, "list_context"
    short = _short_date_with_period_year(text, period)
    if short:
        return short, "short_date_period_year"
    return None, "unknown"


def _structured_or_context(context, period):
    found = _structured_date(context)
    if found:
        return found, "structured_list_date"
    return _context_date(context.get_text(" ", strip=True), period)


def _mfds_row_date(context, period):
    found = _structured_date(context)
    if found:
        return found, "structured_list_date"
    # Posting column follows the headline and attachment names.
    dates = [
        norm_date(m.group(1))
        for m in DATE_RE.finditer(context.get_text(" ", strip=True))
    ]
    dates = [date for date in dates if date]
    return (dates[-1], "mfds_row_date_column") if dates else (None, "unknown")


def _trailing_datetime(context, period):
    found = _structured_date(context)
    if found:
        return found, "structured_list_date"
    text = context.get_text(" ", strip=True)
    # Excerpts can mention unrelated dates; prefer the trailing timestamp.
    stamps = re.findall(r"(20\d\d-\d{2}-\d{2})\s+\d{1,2}:\d{2}:\d{2}", text)
    if stamps:
        found = norm_date(stamps[-1])
        return (found, "trailing_datetime") if found else (None, "unknown")
    return _context_date(text, period)


def _dedicated_list_date(context, period, selector):
    element = context.select_one(selector)
    if element is None:
        return None, "unknown"
    raw = str(
        element.get("datetime")
        or element.get("data-date")
        or element.get_text(" ", strip=True)
    )
    date = norm_date(raw)
    if date:
        return date, "dedicated_list_date"
    short = _short_date_with_period_year(raw, period)
    return (short, "short_date_period_year") if short else (None, "unknown")


DATE_EXTRACTORS = {
    "structured_or_context": _structured_or_context,
    "mfds_row_date": _mfds_row_date,
    "trailing_datetime": _trailing_datetime,
    "dedicated_list_date": _dedicated_list_date,
}


def resolve_date_extractor(profile, period=None):
    """Bind the extraction method once for one source/collection period."""
    strategy = profile["date_strategy"]
    if strategy == "dedicated_list_date":
        return partial(
            _dedicated_list_date, period=period, selector=profile["date_selector"]
        )
    return partial(DATE_EXTRACTORS[strategy], period=period)
