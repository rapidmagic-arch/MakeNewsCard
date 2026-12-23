"""자료 수집 - 식약처 게시판 8곳: 목록 행 파싱, 기간 조건 URL, RSS 대조."""

import re
from urllib.parse import (
    parse_qs,
    parse_qsl,
    urlencode,
    urlparse,
    urlsplit,
    urlunsplit,
)

from meditip.collect.adapters import rss_parser
from meditip.collect.adapters.rss_parser import parse_feed
from meditip.collect.http_client import get
from meditip.collect.strategies.article_fields import _linked_title

MFDS_SEQ_RES = (
    re.compile(r"view\.do\?[^'\"<>]*?seq=(\d+)", re.I),
    re.compile(r"[?&]seq=(\d+)"),
    re.compile(r"\bseq\s*[:=]\s*['\"]?(\d+)"),
    re.compile(
        r"(?:fn_?view|go_?view|view_?detail|detail_?view|fn_?detail)\w*\s*\(\s*['\"]?(\d{2,})",
        re.I,
    ),
)


def _mfds_click_seq(el):
    """Seq id from a JS-navigation list item (onclick/href/data attributes)."""
    values = []
    for attr in ("href", "onclick", "data-seq", "data-id", "data-value"):
        if el.get(attr):
            values.append(str(el.get(attr)))
    field = (
        el.select_one('input[name="seq"][value]') if hasattr(el, "select_one") else None
    )
    if field is not None and str(field.get("value", "")).isdecimal():
        return str(field.get("value"))
    for value in values:
        if value.strip().isdecimal() and el.get("data-seq"):
            return value.strip()
        for pattern in MFDS_SEQ_RES:
            m = pattern.search(value)
            if m:
                return m.group(1)
    return None


def _mfds_click_rows(soup, base, source_key, section, existing, date_extractor):
    """MFDS boards whose list items navigate via onclick instead of href.

    The laws board (m_203) renders number/title/department/date rows whose
    title click is JavaScript; the detail URL form is the same as other
    boards: /brd/m_<board>/view.do?seq=<id>.
    """
    board = re.fullmatch(r"/brd/(m_\d+)/list\.do", urlparse(base).path)
    if not board:
        return []
    out = []
    for el in soup.select("a[onclick],li[onclick],tr[onclick],[data-seq]"):
        seq = _mfds_click_seq(el)
        if not seq:
            continue
        href = f"{urlparse(base).scheme}://{urlparse(base).netloc}/brd/{board.group(1)}/view.do?seq={seq}"
        if href in existing or any(r["url"] == href for r in out):
            continue
        title_el = (
            el
            if el.name == "a"
            else (
                el.select_one('a,[class*="tit"],[class*="subject"],strong,h3,h4') or el
            )
        )
        title, verification, raw = _linked_title(title_el)
        if not title:
            continue
        surrounding = el.find_parent("tr") or el.find_parent("li") or el
        date, date_method = date_extractor(surrounding)
        out.append(
            {
                "source_key": source_key,
                "source_group": "mfds",
                "section": section,
                "source_id": seq,
                "url": href,
                "title": title,
                "published_at": date,
                "verification": verification,
                "relevance": "review_needed",
                "mandatory": False,
                "original_metadata": {
                    "discovery_method": "mfds_board_onclick",
                    "list_url": base,
                    "raw_link_text": raw[:6000],
                    "date_extraction": date_method,
                },
            }
        )
    return out


def mfds_post_key(url):
    """Stable ID for one MFDS board posting, regardless of page/search parameters."""
    p = urlsplit(url)
    m = re.fullmatch(r"/brd/m_(\d+)/view\.do", p.path)
    seq = parse_qs(p.query).get("seq", [None])[0]
    if (
        p.hostname not in ("www.mfds.go.kr", "mfds.go.kr")
        or not m
        or not seq
        or not seq.isdecimal()
    ):
        return None
    return (m.group(1), seq)


def mfds_canonical_link(url):
    """Strip page/search parameters only when a board/seq identity is verified."""
    key = mfds_post_key(url)
    if key is None:
        return url
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, p.path, urlencode({"seq": key[1]}), ""))


def mfds_list_url(base, page, start, end):
    """Send the official site's documented search parameter names, verify results client-side too."""
    p = urlsplit(base)
    q = dict(parse_qsl(p.query, keep_blank_values=True))
    # Match the board search form's own parameter set (the laws board m_203
    # list is served with itm_seq/company fields present); page/date override.
    for name, value in (
        ("srchWord", ""),
        ("srchTp", ""),
        ("itm_seq_1", "0"),
        ("itm_seq_2", "0"),
        ("multi_itm_seq", "0"),
        ("company_cd", ""),
        ("company_nm", ""),
    ):
        q.setdefault(name, value)
    q.update(page=str(page), srchFr=start, srchTo=end)
    return urlunsplit((p.scheme, p.netloc, p.path, urlencode(q), ""))


def mfds_rss_ids(spec):
    """RSS board ids for a source: single rss_id and/or rss_ids list, de-duplicated."""
    ids = []
    for value in [spec.get("rss_id")] + list(spec.get("rss_ids") or []):
        if value and value not in ids:
            ids.append(value)
    return ids


def mfds_rss_records(session, spec, domain):
    """Fetch every configured official RSS feed for an MFDS source.

    Fallback/cross-check only: board list collection (href or onclick rows)
    is primary; RSS is used when a board page cannot be read at all.
    Returns (records, feeds_read); records carry canonical board links.
    """
    if not rss_parser.RSS_ENABLED:
        return [], 0
    records = []
    feeds = 0
    for rss_id in mfds_rss_ids(spec):
        url = f"https://www.mfds.go.kr/www/rss/brd.do?brdId={rss_id}"
        r = get(session, url, domain)
        feeds += 1
        for item in parse_feed(r.content, url, spec["key"], spec["html_section"]):
            item["url"] = mfds_canonical_link(item["url"])
            records.append(item)
    return records, feeds


def mfds_law_external_rows(soup, base, source_key, section, date_extractor):
    """Official law.go.kr links on the MFDS m_203 list identify publication events."""
    import hashlib

    if urlparse(base).path != "/brd/m_203/list.do":
        return []
    rows = []
    for li in soup.select(".bbs_list01 li"):
        anchor = li.select_one(".center_column a.title[href]")
        if anchor is None:
            continue
        href = anchor["href"]
        u = urlparse(href)
        if (
            u.scheme != "https"
            or u.hostname not in ("www.law.go.kr", "law.go.kr")
            or not u.path.startswith("/법령/")
        ):
            continue
        title, verification, raw = _linked_title(anchor)
        if not title:
            continue
        date, method = date_extractor(li)
        # A law slug can represent more than one notice/revision. Derive a local event ID,
        # rather than inventing an official sequence or fetching the external page.
        identity = hashlib.sha256(
            f"{source_key}|{href}|{date or ''}|{title}".encode("utf8")
        ).hexdigest()[:24]
        rows.append(
            {
                "id": identity,
                "source_key": source_key,
                "source_group": "mfds",
                "section": section,
                "source_id": "external-law-" + identity,
                "url": href,
                "title": title,
                "published_at": date,
                "verification": verification,
                "relevance": "review_needed",
                "mandatory": False,
                "original_metadata": {
                    "discovery_method": "mfds_public_law_link",
                    "list_url": base,
                    "date_extraction": method,
                    "identity": "derived_notice_event",
                },
            }
        )
    return rows


def mfds_page_info(content):
    """Read visible official pagination, not a claim of date-filtered total."""
    from bs4 import BeautifulSoup

    box = BeautifulSoup(content, "html.parser").select_one(".bbs_data_info")
    if box is None:
        return None
    match = re.search(
        r"전체\s*([\d,]+)\s*건,?\s*현재페이지\s*(\d+)\s*/\s*(\d+)",
        box.get_text(" ", strip=True),
    )
    if not match:
        return None
    total = int(match.group(1).replace(",", ""))
    current, last = int(match.group(2)), int(match.group(3))
    if current < 1 or last < 0:
        return None
    return {"total": total, "current_page": current, "last_page": last}
