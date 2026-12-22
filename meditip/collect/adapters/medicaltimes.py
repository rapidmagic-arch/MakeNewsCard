"""메디칼타임즈의 기사 카드 및 원문 메타데이터 파싱."""

from urllib.parse import parse_qs, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

from meditip.collect.http_client import get
from meditip.collect.strategies.date_parsing import norm_date, resolve_date_extractor
from meditip.collect.strategies.pagination import list_next_url
from meditip.core.messages import MessageError
from meditip.core.metadata_quality import strip_rank_prefix


MEDICALTIMES_DOMAIN = "www.medicaltimes.com"
MEDICALTIMES_DETAIL_PATH = "/Main/News/NewsView.html"


def medicaltimes_detail_url(sid):
    return f"https://{MEDICALTIMES_DOMAIN}{MEDICALTIMES_DETAIL_PATH}?ID={sid}"


def medicaltimes_article_id(url):
    p = urlsplit(url)
    if (
        p.scheme != "https"
        or p.hostname != MEDICALTIMES_DOMAIN
        or p.path != MEDICALTIMES_DETAIL_PATH
    ):
        return None
    ids = parse_qs(p.query).get("ID", [])
    return ids[0] if len(ids) == 1 and ids[0].isdecimal() else None


def parse_medicaltimes_list(
    content, base, section, source_key="medicaltimes", date_extractor=None
):
    """Only dedicated list cards; do not let sidebar or body links overwrite metadata."""
    from meditip.core.metadata_quality import title_needs_review

    date_extractor = date_extractor or resolve_date_extractor(
        {"date_strategy": "dedicated_list_date", "date_selector": ".newsList_cont_date"}
    )
    soup = BeautifulSoup(content, "html.parser")
    out = {}
    for card in soup.select("article.newsList_cont"):
        a = card.select_one("a[href]")
        if a is None:
            continue
        sid = medicaltimes_article_id(urljoin(base, a["href"]))
        if not sid:
            continue
        heading = a.select_one(".headLine")
        date_node = a.select_one(".newsList_cont_date")
        title = (
            strip_rank_prefix(" ".join(heading.get_text(" ", strip=True).split()))
            if heading
            else ""
        )
        raw_date = date_node.get_text(" ", strip=True) if date_node else ""
        date, date_method = date_extractor(a)
        row = dict(
            source_key=source_key,
            source_group="industry",
            section=section,
            source_id=sid,
            url=medicaltimes_detail_url(sid),
            title=title or "[제목 확인 필요] 메디칼타임즈 기사 " + sid,
            published_at=date,
            verification="metadata_only" if title else "needs_title_review",
            relevance="review_needed",
            mandatory=False,
            original_metadata={
                "discovery_method": "medicaltimes_list",
                "list_url": base,
                "title_extraction": "dedicated_headline" if title else "missing",
                "date_extraction": date_method,
                "raw_date_text": raw_date[:150],
            },
        )
        if title_needs_review(row):
            row["verification"] = "needs_title_review"
        quality = lambda x: (
            x["verification"] != "needs_title_review",
            bool(x["published_at"]),
        )
        if sid not in out or quality(row) > quality(out[sid]):
            out[sid] = row
    return list(out.values())


def medicaltimes_next_url(content, current_url, seen_urls):
    return list_next_url(content, current_url, seen_urls)


def parse_medicaltimes_detail(content, url):
    """Verify only visible headline and explicitly labelled publication date."""
    from meditip.core.metadata_quality import title_needs_review

    if not medicaltimes_article_id(url):
        raise MessageError("MEDICALTIMES_URL_INVALID")
    soup = BeautifulSoup(content, "html.parser")
    headings = soup.select(".viewTitle_wrap #NewsTitle")
    dates = soup.select(".viewTitle_wrap .date_info span")
    if len(headings) != 1:
        raise MessageError("ARTICLE_TITLE_MISSING")
    title = strip_rank_prefix(" ".join(headings[0].get_text(" ", strip=True).split()))
    if title_needs_review({"source_key": "medicaltimes", "title": title}):
        raise MessageError("ARTICLE_TITLE_UNVERIFIED")
    published = {
        norm_date(n.get_text(" ", strip=True))
        for n in dates
        if n.get_text(" ", strip=True).startswith("발행날짜:")
    }
    if len(published) != 1 or None in published:
        raise MessageError("ARTICLE_DATE_UNVERIFIED")
    return {"title": title, "published_at": published.pop()}


def fetch_medicaltimes_detail(url):
    sid = medicaltimes_article_id(url)
    if not sid:
        raise MessageError("MEDICALTIMES_URL_INVALID")
    target = medicaltimes_detail_url(sid)
    with requests.Session() as session:
        try:
            res = get(session, target, MEDICALTIMES_DOMAIN)
        except requests.RequestException as exc:
            raise MessageError(
                "ARTICLE_LOOKUP_FAILED",
                diagnostic="원문 조회 실패: " + type(exc).__name__,
            ) from exc
        if medicaltimes_article_id(res.url) != sid:
            raise MessageError("ARTICLE_ID_MISMATCH")
        return parse_medicaltimes_detail(res.content, res.url)
