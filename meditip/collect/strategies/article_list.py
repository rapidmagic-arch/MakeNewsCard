"""Article extraction strategies, bound independently from dates and pagination."""

import re
from functools import partial
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup

from meditip.collect.adapters.medicaltimes import parse_medicaltimes_list
from meditip.collect.adapters.mfds_board import _mfds_click_rows, mfds_law_external_rows
from meditip.collect.source_profiles import source_profile
from meditip.collect.strategies.article_fields import ARTICLE_RE, _linked_title
from meditip.collect.strategies.date_parsing import resolve_date_extractor


def _article_anchors(soup, list_selector="", link_selector=""):
    if list_selector:
        for container in soup.select(list_selector):
            # A card may be the article anchor itself (Yakup), or contain one.
            if container.name == "a" and container.get("href"):
                yield container, container
                continue
            for anchor in container.select(link_selector or "a[href]"):
                if anchor.get("href"):
                    yield anchor, container
        return
    for anchor in soup.select(link_selector or "a[href]"):
        if not anchor.get("href"):
            continue
        context = (
            anchor.find_parent("tr")
            or anchor.find_parent("li")
            or anchor.find_parent("article")
            or anchor.parent
        )
        yield anchor, context


def _parse_link_list(
    content,
    base,
    source_key,
    source_group,
    section,
    date_extractor,
    include_mfds_clicks=False,
    list_selector="",
    link_selector="",
):
    soup = BeautifulSoup(content, "html.parser")
    out = {}
    for a, context in _article_anchors(soup, list_selector, link_selector):
        href = urljoin(base, a["href"])
        p = urlparse(href)
        if p.hostname != urlparse(base).hostname or not ARTICLE_RE.search(href):
            continue
        title, verification, raw_link_text = _linked_title(a)
        # Yakup cards contain title and reporter/date in the same anchor.
        dedicated = a.select_one(".title_con span")
        if dedicated:
            title, verification, _ = _linked_title(dedicated)
        if not title:
            continue
        date, date_method = date_extractor(context)
        query = parse_qs(p.query)
        sid = (
            query.get("seq")
            or query.get("idxno")
            or query.get("ID")
            or query.get("nid")
            or [None]
        )[0]
        if sid is None:
            m = re.fullmatch(r"/user/news/(\d+)/?", p.path)
            if m:
                sid = m.group(1)
        previous = out.get(href)
        if previous and (
            (
                previous["verification"] == "metadata_only"
                and verification == "needs_title_review"
            )
            or (previous["published_at"] and not date)
        ):
            continue
        out[href] = {
            "source_key": source_key,
            "source_group": source_group,
            "section": section,
            "source_id": sid,
            "url": href,
            "title": title,
            "published_at": date,
            "verification": verification,
            "relevance": "review_needed",
            "mandatory": False,
            "original_metadata": {
                "discovery_method": "public_list",
                "list_url": base,
                "title_extraction": "needs_review"
                if verification == "needs_title_review"
                else "headline_candidate",
                "raw_link_text": raw_link_text[:6000],
                "date_extraction": date_method,
            },
        }
    if include_mfds_clicks:
        for row in _mfds_click_rows(
            soup, base, source_key, section, set(out), date_extractor
        ):
            out[row["url"]] = row
    if include_mfds_clicks:
        for row in mfds_law_external_rows(
            soup, base, source_key, section, date_extractor
        ):
            out[row["id"]] = row
    return list(out.values())


def resolve_article_parser(spec, profile, period=None):
    date_extractor = resolve_date_extractor(profile, period)
    key, group = spec["key"], spec["group"]
    section = spec.get("html_section", "industry.unclassified")
    if profile["parse"] == "medicaltimes_card":
        return partial(
            parse_medicaltimes_list,
            section=section,
            source_key=key,
            date_extractor=date_extractor,
        )
    return partial(
        _parse_link_list,
        source_key=key,
        source_group=group,
        section=section,
        date_extractor=date_extractor,
        include_mfds_clicks=profile["parse"] == "mfds_board_link_or_onclick",
        list_selector=profile.get("list_selector", ""),
        link_selector=profile.get("link_selector", ""),
    )


def parse_public_list(content, base, source_key, source_group, section, period=None):
    spec = {"key": source_key, "group": source_group, "html_section": section}
    return resolve_article_parser(spec, source_profile(spec), period)(content, base)
