"""RSS/Atom record extraction, shared date normalization."""

import re
import xml.etree.ElementTree as ET
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from meditip.collect.strategies.date_parsing import norm_date
from meditip.core.metadata_quality import strip_rank_prefix

# Temporarily disabled pending source-specific coverage verification.
RSS_ENABLED = False


def parse_feed(content, base, source_key, section):
    root = ET.fromstring(content)
    out = []
    # RSS2 and Atom supported; XML is not an authenticated completeness signal
    is_atom = root.tag.endswith("feed")
    nodes = (
        root.findall("{http://www.w3.org/2005/Atom}entry")
        if is_atom
        else root.findall(".//item")
    )
    for el in nodes:

        def child(name):
            for x in el:
                if x.tag.rsplit("}", 1)[-1] == name:
                    return (x.text or "").strip()
            return ""

        title = strip_rank_prefix(
            re.sub(
                r"\s+",
                " ",
                BeautifulSoup(child("title"), "html.parser").get_text(" ", strip=True),
            )
        )
        url = ""
        if is_atom:
            for link in el:
                if (
                    link.tag.rsplit("}", 1)[-1] == "link"
                    and link.get("href")
                    and link.get("rel", "alternate") == "alternate"
                ):
                    url = link.get("href")
                    break
        else:
            url = child("link")
        url = urljoin(base, url)
        if not title or urlparse(url).scheme not in ("https", "http"):
            continue
        if urlparse(url).hostname != urlparse(base).hostname:
            continue
        out.append(
            {
                "source_key": source_key,
                "source_group": "mfds",
                "section": section,
                "url": url,
                "source_id": child("guid") or None,
                "title": title,
                "published_at": norm_date(
                    child("pubDate") or child("published") or child("updated")
                ),
                "verification": "metadata_only",
                "mandatory": False,
                "relevance": "review_needed",
                "original_metadata": {"discovery_method": "rss", "rss_url": base},
            }
        )
    return out
