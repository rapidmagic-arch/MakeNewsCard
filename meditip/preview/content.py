"""Shared selection, ordering, deduplication and HTML fragment rendering."""

import re
from html import escape
from urllib.parse import parse_qs, urlsplit

from meditip.collect.source_links import resolve_source_link
from meditip.core.metadata_quality import strip_rank_prefix

GROUPS = {
    "mfds.guides": "공무원지침서/민원인안내서",
    "mfds.regulations": "입법·행정예고 / 제개정고시 / 법령",
    "mfds.press": "보도자료",
    "mfds.notices": "공지/공고",
    "industry.policy": "정책",
    "industry.market": "시장",
    "industry.global": "글로벌",
    "industry.rnd": "연구/개발",
    "industry.unclassified": "미분류 · 담당자 검토 필요",
}


def txt(x):
    return escape(str(x or ""))


def effective(row, key):
    if key == "title":
        return (
            row.get("title_override")
            if row.get("title_override") is not None
            else strip_rank_prefix(row["title"])
        )
    if key == "summary":
        return (
            row.get("summary_override")
            if row.get("summary_override") is not None
            else row.get("summary_source", "")
        )
    if key == "section":
        return row.get("section_override") or row["section"]
    return row.get(key)


def link(x):
    from urllib.parse import urlsplit

    url, _ = resolve_source_link(x)
    if urlsplit(url).scheme not in ("http", "https"):
        return txt(effective(x, "title"))
    return f'<a style="color:#1c3854;text-decoration:underline" target="_blank" rel="noopener" href="{escape(url, quote=True)}">{txt(effective(x, "title"))}</a>'


def _headline_key(row):
    title = re.sub(r"\s+", " ", row.get("title") or "").strip()
    # 중복 판정에서는 순위 숫자를 길이와 무관하게 떼어낸다('10 같은 기사').
    title = re.sub(
        r"^\d{1,2}\s+(?![년월일개명건차위배억만원가지개월주시간분초품목종곳대호%])",
        "",
        title,
    )
    title = strip_rank_prefix(title).casefold()
    if title and row.get("published_at"):
        return ("headline", row["published_at"], title)
    if title:
        return ("headline", title)
    return None


def _display_identity(row):
    url = urlsplit(row.get("url") or "")
    if row.get("source_group") == "mfds" and url.hostname == "www.mfds.go.kr":
        board = re.search(r"/brd/m_(\d+)/view\.do$", url.path)
        seq = parse_qs(url.query).get("seq", [None])[0]
        if board and seq:
            return ("mfds", board.group(1), seq)
    # 승인·허가 자료의 URL은 항목별 주소가 아니라 공유 목록 주소라
    # 식별자로 쓰면 서로 다른 항목이 하나로 합쳐진다. 원본 식별자를 쓴다.
    if row.get("source_group") in ("clinical", "treatment", "drug"):
        if row.get("source_id"):
            return ("approval", row["source_id"])
        return _headline_key(row) or ("id", row["id"])
    # 같은 원문 URL이면 수집원·날짜 표기가 달라도 같은 기사다.
    # 검색·목록처럼 여러 항목이 공유하는 URL은 식별자로 쓰지 않는다.
    if (
        url.scheme in ("http", "https")
        and url.hostname
        and not re.search(
            r"(search|list|List)\.(do|html)$|/searchClinic$|/pbp/CCB", url.path
        )
    ):
        query = "&".join(
            sorted(
                q
                for q in url.query.split("&")
                if q and not q.lower().startswith(("utm_", "fbclid=", "gclid="))
            )
        )
        return ("url", url.hostname.lower(), url.path.rstrip("/"), query)
    return _headline_key(row) or ("id", row["id"])


def _identity_keys(row, cross_section=False):
    """한 행이 가진 식별 키 전부. 섹션 간 중복은 URL이 달라도
    제목+날짜가 같으면 같은 기사로 본다. 같은 목록 안에서는
    동일 제목의 다른 언론사 기사를 합치지 않는다."""
    keys = {_display_identity(row)}
    # 원본 식별자가 있는 승인 자료는 같은 제품·날짜의 별도 건을 합치지 않는다.
    if cross_section and not (
        row.get("source_group") in ("clinical", "treatment", "drug")
        and row.get("source_id")
    ):
        headline = _headline_key(row)
        if headline:
            keys.add(headline)
    return keys


def dedupe_sections(*sections):
    """우선순위 순서의 섹션 목록에서 이미 나온 기사를 뒤 섹션에서 제거한다.

    같은 기사가 주요 뉴스·회사 소식·상세 목록·승인 목록에 겹쳐 한 호에
    두 번 나오지 않게 한다. 담당자가 양쪽에 넣은 경우와 자동 포함이
    겹친 경우를 플래그만으로 구분할 수 없어, 앞 섹션 하나만 남긴다.
    """
    seen = set()
    result = []
    for items in sections:
        kept = []
        for row in items:
            keys = _identity_keys(row, cross_section=True)
            if keys & seen or row["id"] in seen:
                continue
            seen |= keys
            seen.add(row["id"])
            kept.append(row)
        result.append(kept)
    return result


def unique_for_display(items):
    seen = set()
    for row in items:
        key = _display_identity(row)
        if key in seen:
            continue
        seen.add(key)
        yield row


MFDS_BOARD_SECTION = {
    "1059": "mfds.guides",
    "1060": "mfds.guides",
    "209": "mfds.regulations",
    "207": "mfds.regulations",
    "203": "mfds.regulations",
    "99": "mfds.press",
    "74": "mfds.notices",
    "76": "mfds.notices",
}


def mfds_unique_sectioned(rows):
    groups = {}
    for row in rows:
        if not row["include_detail"] or row["source_group"] != "mfds":
            continue
        key = _display_identity(row)
        groups.setdefault(key, []).append(row)
    for variants in groups.values():

        def priority(row):
            canonical = _display_identity(row)
            board = canonical[1] if canonical[0] == "mfds" else None
            actual = MFDS_BOARD_SECTION.get(board)
            return (
                int(bool(row.get("section_override"))),
                int(bool(actual) and row["section"] == actual),
                int(bool(row["mandatory"])),
            )

        row = max(variants, key=priority)
        board_id = _display_identity(row)
        expected = (
            MFDS_BOARD_SECTION.get(board_id[1]) if board_id[0] == "mfds" else None
        )
        section = row.get("section_override") or expected or row["section"]
        yield row, section


SOURCE_NAMES = {
    "dailypharm": "데일리팜",
    "medisobizanews": "메디소비자뉴스",
    "medicaltimes": "메디칼타임즈",
    "kpanews": "약사공론",
    "yakup": "약업신문",
    "company_manual": "메디팁 등록 자료",
}


def source_name(row):
    if row.get("source_group") == "company":
        import json

        return json.loads(row.get("original_metadata") or "{}").get(
            "publisher"
        ) or SOURCE_NAMES.get(row["source_key"], row["source_key"])
    return SOURCE_NAMES.get(row["source_key"], row["source_key"])


def company_cards(items):
    cards = []
    for x in unique_for_display(items):
        summary = txt(effective(x, "summary"))
        cards.append(
            '<tr><td data-record-id="'
            + txt(x["id"])
            + '" style="padding:10px;border:1px solid #d3dce5;font:13px/1.6 Malgun Gothic,Arial,sans-serif">'
            + link(x)
            + '<br><span style="font-size:11px;color:#526477">'
            + txt(source_name(x))
            + "</span>"
            + ('<p style="margin:4px 0">' + summary + "</p>" if summary else "")
            + "</td></tr>"
        )
    return (
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0">'
        + "".join(cards)
        + "</table>"
        if cards
        else ""
    )


def list_html(items, group, final=False):
    res = []
    for x in unique_for_display(items):
        if group == "mfds":
            # 날짜+제목: 제목이 길어 줄바꿈돼도 두 번째 줄이 제목 시작 위치에 맞는다.
            label = txt(x.get("published_at") or "날짜 미확인")
            res.append(
                '<table role="presentation" cellspacing="0" cellpadding="0" style="border-collapse:collapse" data-record-id="'
                + txt(x["id"])
                + '"><tr>'
                '<td valign="top" style="padding:2px 8px 2px 0;line-height:1.45;font-size:12px;white-space:nowrap">'
                + label
                + "</td>"
                '<td valign="top" style="padding:2px 0;line-height:1.45;font-size:12px;overflow-wrap:anywhere">'
                + link(x)
                + "</td></tr></table>"
            )
        else:
            label = txt(source_name(x))
            res.append(
                '<span style="display:block;padding:2px 0;line-height:1.45;font-size:12px;overflow-wrap:anywhere" data-record-id="'
                + txt(x["id"])
                + '">'
                + label
                + "　"
                + link(x)
                + "</span>"
            )
    return "".join(res)


def group_html(rows, group, final=False, exclude=()):
    parts = []
    mfds_items = list(mfds_unique_sectioned(rows)) if group == "mfds" else []
    keys = [
        x for x in GROUPS if x.startswith(group + ".") and x != "industry.unclassified"
    ]
    if group == "industry" and any(
        x["include_detail"] and effective(x, "section") == "industry.unclassified"
        for x in rows
    ):
        keys.append("industry.unclassified")
    for key in keys:
        items = (
            [x for x, section in mfds_items if section == key]
            if group == "mfds"
            else [
                x
                for x in rows
                if x["include_detail"] and effective(x, "section") == key
            ]
        )
        items = dedupe_sections(exclude, items)[1]
        if not items:
            continue
        parts.append(
            '<span style="display:block;margin:15px 0 7px;color:#2980b9;font-size:16px;font-weight:bold">'
            + txt(GROUPS[key])
            + "</span>"
        )
        parts.append(list_html(items, group, final))
    return "".join(parts)


def approval_table(items, kind, final=False, exclude=()):
    """승인·허가 섹션은 상세 표가 아니라 제목 링크 리스트로 출력한다."""
    import json

    items = dedupe_sections(exclude, list(items))[1]
    if not items:
        return ""
    parts = [
        '<table role="presentation" cellspacing="0" cellpadding="0" style="border-collapse:collapse;margin:6px 0;font:12px/1.7 Malgun Gothic,Arial,sans-serif">'
    ]
    shown_lines = set()
    for r in items:
        meta = json.loads(r.get("original_metadata") or "{}")
        raw = meta.get("approval_row") or meta.get("csv_row") or {}
        url, link_kind = resolve_source_link(r)
        title = (
            (raw.get("임상시험제목") or raw.get("임상시험 제목"))
            if kind == "clinical"
            else None
        )
        title = title or raw.get("제품명") or raw.get("품목명") or r["title"]
        date = r.get("published_at") or ""
        # 접수번호가 달라도 날짜+제목이 같으면 화면에는 같은 줄이 두 번 나온다.
        # 링크 목록에서는 한 줄만 남긴다.
        # 공백·구두점 표기만 다른 같은 줄도 한 줄로 합친다.
        line = (str(date)[:10], re.sub(r"[^0-9a-z가-힣]+", "", str(title).casefold()))
        if line in shown_lines:
            continue
        shown_lines.add(line)
        label = txt(title)
        if url:
            label = (
                '<a style="color:#1c3854;text-decoration:underline" target="_blank" rel="noopener" href="'
                + escape(url, quote=True)
                + '">'
                + label
                + "</a>"
            )
        # 날짜+제목: 줄바꿈된 두 번째 줄이 제목 시작 위치에 맞는다.
        parts.append(
            '<tr><td valign="top" style="padding:0 8px 0 0;white-space:nowrap">'
            + txt(date)
            + "</td>"
            '<td valign="top" style="overflow-wrap:anywhere">' + label + "</td></tr>"
        )
    parts.append("</table>")
    return "".join(parts)


def top_output_rows(rows, target):
    """Rank selected candidates, preserve decisions, and cap unique output."""
    ranked = sorted(
        (r for r in rows if r["top_selected"]),
        key=lambda r: (r["top_rank"] if r["top_rank"] is not None else 9999, r["id"]),
    )
    return list(unique_for_display(ranked))[: max(0, int(target))]


def top_table(items):
    items = list(unique_for_display(items))
    if not items:
        return ""
    result = [
        '<table role="presentation" width="100%" border="0" cellspacing="0" cellpadding="0" style="border-collapse:collapse">'
    ]
    for i in range(0, len(items), 2):
        result.append("<tr>")
        for x in items[i : i + 2]:
            summary = txt(effective(x, "summary"))
            result.append(
                '<td width="50%" valign="top" style="padding:5px">'
                '<div data-record-id="'
                + txt(x["id"])
                + '" style="border:1px solid #d3dce5;padding:11px;font:13px/1.6 Malgun Gothic,Arial,sans-serif;overflow-wrap:anywhere">'
                + link(x)
                + '<br><span style="font-size:11px;color:#526477">'
                + txt(source_name(x))
                + "</span>"
                + (
                    '<p style="margin:7px 0 0;color:#343b45;font-size:12px">'
                    + summary
                    + "</p>"
                    if summary
                    else ""
                )
                + "</div></td>"
            )
        if i + 1 >= len(items):
            result.append('<td width="50%"></td>')
        result.append("</tr>")
    result.append("</table>")
    return "".join(result)
