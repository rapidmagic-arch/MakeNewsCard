"""Shared pagination strategies; source-specific settings are supplied once."""

import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from meditip.collect.strategies.article_fields import ARTICLE_RE

PAGE_PARAM_NAMES = (
    "page",
    "pageno",
    "page_no",
    "pg",
    "p",
    "pagenum",
    "page_num",
    "currentpage",
    "current_page",
    "pageindex",
    "page_index",
    "curpage",
    "pagenumber",
)


def _page_param(query):
    for k, v in parse_qsl(query, keep_blank_values=True):
        if k.lower() in PAGE_PARAM_NAMES and v.isdecimal():
            return k, int(v)
    return None, None


def _list_current_page(soup, current_url):
    _, page_no = _page_param(urlsplit(current_url).query)
    if page_no is not None:
        return page_no
    for el in soup.select(
        "a.on,a.active,a.current,span.on,span.active,span.current,strong.on"
    ):
        label = " ".join(el.get_text(" ", strip=True).split())
        if label.isdecimal():
            return int(label)
    return 1


def _list_form_url(soup, current_url, target):
    """Build a page URL from the list page's own form fields (JS pagination)."""
    fields = {}
    page_fields = set()
    for form in soup.find_all("form"):
        for field in form.find_all("input"):
            name = field.get("name")
            if not name:
                continue
            if name.lower() in PAGE_PARAM_NAMES:
                page_fields.add(name)
            elif (field.get("type") or "text").lower() in ("hidden", "text"):
                fields.setdefault(name, field.get("value") or "")
    if len(page_fields) != 1:
        return None
    query = dict(parse_qsl(urlsplit(current_url).query, keep_blank_values=True))
    for name, value in fields.items():
        query.setdefault(name, value)
    query[page_fields.pop()] = str(target)
    base = urlsplit(current_url)
    return urlunsplit((base.scheme, base.netloc, base.path, urlencode(query), ""))


def _page_query_url(current_url, target):
    """Next page from the current URL itself, keeping its other parameters.

    Medicaltimes list URLs carry page plus MainCate/SubCate/News_Level/
    SectionTop/ReporterID/TargetDate/keyword; when JS pagination cannot be
    rebuilt from form fields, only the page value changes.
    """
    base = urlsplit(current_url)
    query = dict(parse_qsl(base.query, keep_blank_values=True))
    name, _ = _page_param(base.query)
    query[name or "page"] = str(target)
    return urlunsplit((base.scheme, base.netloc, base.path, urlencode(query), ""))


def _pagination_extra_params(soup):
    """total/box_idxno from the page's own pagination links (NDSoft lists).

    articleList platforms carry total/box_idxno alongside page; dropping
    them can make the server repeat the first page, which the scan then
    reads as a repeated signature and stops after one page.
    """
    extra = {}
    for a in soup.find_all("a", href=True):
        for name, value in parse_qsl(urlsplit(a["href"]).query, keep_blank_values=True):
            if name in ("total", "box_idxno") and name not in extra:
                extra[name] = value
    return extra


def _offset_next_url(content, current_url, seen_urls, offset_step):
    """Offset strategies must never turn numbered article links into page= parameters."""
    here = urlsplit(current_url)
    query = dict(parse_qsl(here.query, keep_blank_values=True))
    try:
        current = int(query.get("num_start", "0"))
    except ValueError:
        return None
    candidates = []
    for anchor in BeautifulSoup(content, "html.parser").find_all("a", href=True):
        href = urljoin(current_url, anchor["href"])
        if ARTICLE_RE.search(href):
            continue
        u = urlsplit(href)
        values = dict(parse_qsl(u.query, keep_blank_values=True))
        raw = values.get("num_start", "")
        if (
            u.scheme != "https"
            or u.hostname != here.hostname
            or u.path != here.path
            or not raw.isdecimal()
            or int(raw) <= current
        ):
            continue
        merged = {**query, **values}
        merged.pop("page", None)
        url = urlunsplit((u.scheme, u.netloc, u.path, urlencode(merged), ""))
        if url not in seen_urls and url != current_url:
            candidates.append((int(raw), url))
    if candidates:
        return min(candidates)[1]
    query["num_start"] = str(current + offset_step)
    query.pop("page", None)
    nxt = urlunsplit((here.scheme, here.netloc, here.path, urlencode(query), ""))
    return nxt if nxt not in seen_urls and nxt != current_url else None


def list_next_url(
    content,
    current_url,
    seen_urls,
    page_fallback=False,
    *,
    strategy=None,
    offset_step=16,
):
    """Follow the list page's own pagination; never guess parameter names.

    Numeric labels decide the target page, so an unrecognised parameter name
    cannot reorder pages lexicographically (10 before 2) or send the scan
    back to page 1. JavaScript pagination anchors are rebuilt from the
    page's own form fields.
    """
    if strategy == "offset_num_start":
        return _offset_next_url(content, current_url, seen_urls, offset_step)
    soup = BeautifulSoup(content, "html.parser")
    current = _list_current_page(soup, current_url)
    candidates = []
    for a in soup.find_all("a", href=True):
        label = " ".join(a.get_text(" ", strip=True).split())
        if label.isdecimal():
            target = int(label)
        elif label in ("다음", "다음페이지", ">", "›", "»", "Next", "next"):
            target = None
        else:
            continue
        href = urljoin(current_url, a["href"])
        if ARTICLE_RE.search(href):
            continue  # 순위 숫자 기사 링크는 페이지가 아니다
        u = urlsplit(href)
        here = urlsplit(current_url)
        if u.scheme == "https" and u.hostname == here.hostname and u.path == here.path:
            # href의 page 값이 실제 페이지 번호다. 메디칼타임즈는 0부터
            # 시작해 표시 라벨 1이 page=0, 라벨 2가 page=1이다.
            _, href_page = _page_param(u.query)
            if href_page is not None:
                target = href_page
            if target is not None and target <= current:
                continue
            merged = dict(parse_qsl(here.query, keep_blank_values=True))
            merged.update(dict(parse_qsl(u.query, keep_blank_values=True)))
            url = urlunsplit((u.scheme, u.netloc, u.path, urlencode(merged), ""))
        else:
            if target is None:
                numbers = re.findall(r"\d+", (a.get("onclick") or "") + " " + a["href"])
                target = int(numbers[-1]) if numbers else None
            if target is None or target <= current:
                continue
            url = _list_form_url(soup, current_url, target) or _page_query_url(
                current_url, target
            )
        if url in seen_urls or url == current_url:
            continue
        candidates.append((target if target is not None else 10**9, url))
    if candidates:
        candidates.sort()
        return candidates[0][1]
    # "더보기" (load-more) lists such as kpanews have no numeric pagination.
    # The button's data-page attribute is the next page number (confirmed
    # from the kpanews button markup: class "list-btn-more", data-page="5"),
    # and the server serves that page directly with ?page=N (the same
    # articleList platform medisobizanews paginates with ?page=N). Without
    # a usable data-page, fall back to incrementing the current page.
    for el in soup.find_all(["a", "button"]):
        label = " ".join(el.get_text(" ", strip=True).split())
        if label not in ("더보기", "더 보기"):
            continue
        data_page = (el.get("data-page") or "").strip()
        target = int(data_page) if data_page.isdecimal() else None
        if target is not None and target <= current:
            target = None
        if target is None:
            href = el.get("href") or ""
            if href and not href.startswith(("javascript:", "#")):
                url = urljoin(current_url, href)
                if url not in seen_urls and url != current_url:
                    return url
            target = current + 1
        url = _list_form_url(soup, current_url, target)
        if url is None:
            name, current_no = _page_param(urlsplit(current_url).query)
            query = dict(parse_qsl(urlsplit(current_url).query, keep_blank_values=True))
            for pname, pvalue in _pagination_extra_params(soup).items():
                query.setdefault(pname, pvalue)
            query[name or "page"] = str(target)
            base = urlsplit(current_url)
            url = urlunsplit(
                (base.scheme, base.netloc, base.path, urlencode(query), "")
            )
        return url if url not in seen_urls and url != current_url else None
    query = dict(parse_qsl(urlsplit(current_url).query, keep_blank_values=True))
    if (
        strategy in (None, "offset_num_start")
        and query.get("num_start", "").isdecimal()
    ):
        # 약업신문 오프셋 페이징: 숫자 링크가 없어도 16씩 올려 요청한다.
        query["num_start"] = str(int(query["num_start"]) + offset_step)
        base = urlsplit(current_url)
        url = urlunsplit((base.scheme, base.netloc, base.path, urlencode(query), ""))
        if url not in seen_urls and url != current_url:
            return url
    if page_fallback:
        # page 파라미터 수집원인데 숫자·다음·더보기 링크를 찾지 못한 경우:
        # 현재 주소의 파라미터를 유지한 채 page만 올려 직접 요청한다.
        # 서버가 page를 무시하면 같은 목록 반복 검사에서 멈춘다.
        query = dict(parse_qsl(urlsplit(current_url).query, keep_blank_values=True))
        for pname, pvalue in _pagination_extra_params(soup).items():
            query.setdefault(pname, pvalue)
        name, _ = _page_param(urlsplit(current_url).query)
        query[name or "page"] = str(current + 1)
        base = urlsplit(current_url)
        url = urlunsplit((base.scheme, base.netloc, base.path, urlencode(query), ""))
        if url not in seen_urls and url != current_url:
            return url
    return None


def normalize_start_url(url, key=None, *, profile=None):
    """Initialize a zero-based page index or offset only when configured."""
    from meditip.collect.source_profiles import source_profile

    profile = profile or source_profile({"key": key, "group": "industry"})
    kind = profile["pagination"]
    base = urlsplit(url)
    query = dict(parse_qsl(base.query, keep_blank_values=True))
    if kind == "offset_num_start":
        query["num_start"] = "0"
    elif "page_start" in profile:
        name, _ = _page_param(base.query)
        query[name or "page"] = str(profile["page_start"])
    else:
        return url
    return urlunsplit((base.scheme, base.netloc, base.path, urlencode(query), ""))


@dataclass(frozen=True)
class PaginationStrategy:
    kind: str
    initial_url: str
    offset_step: int = 16

    def request_url(self, page, current_url, start, end):
        if self.kind == "server_period_page":
            from meditip.collect.adapters.mfds_board import mfds_list_url

            return mfds_list_url(self.initial_url, page, start, end)
        return current_url

    @property
    def uses_list_navigation(self):
        return self.kind != "server_period_page"

    def next_url(self, content, current_url, seen_urls):
        return list_next_url(
            content,
            current_url,
            seen_urls,
            page_fallback=self.kind == "page_param",
            strategy=self.kind,
            offset_step=self.offset_step,
        )


def resolve_pagination(spec, profile):
    """Select a navigation strategy independently of article/date parsing."""
    from meditip.collect.source_profiles import _known_list_url

    base = _known_list_url(spec)
    return PaginationStrategy(
        profile["pagination"],
        normalize_start_url(base, profile=profile),
        profile.get("offset_step", 16),
    )
