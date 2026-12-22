"""The official public 더보기 control's list response (no hidden endpoints)."""

import html
import json
import re
from dataclasses import dataclass
from urllib.parse import unquote, urlencode, urljoin, urlsplit

from bs4 import BeautifulSoup

from meditip.collect.strategies.date_parsing import norm_date
from meditip.core.messages import MessageError
from meditip.core.metadata_quality import strip_rank_prefix

PUBLIC_HOST = "www.kpanews.co.kr"
AJAX_PATH = "/news/ajaxArticlePaging.php"
PARAMETERS = (
    "view_type",
    "total",
    "list_per_page",
    "page_per_page",
    "page",
    "box_idxno",
    "list_page_limit",
)


def uses_public_more(spec, profile):
    url = urlsplit(spec["url"])
    return (
        spec["key"] == "kpanews"
        and url.scheme == "https"
        and url.hostname == PUBLIC_HOST
        and url.path == "/news/articleList.html"
        and profile["pagination"] == "load_more_page"
    )


@dataclass(frozen=True)
class KpanewsMore:
    base: str
    params: dict
    max_page: int

    @classmethod
    def from_page(cls, content, base):
        u = urlsplit(base)
        if (
            u.scheme != "https"
            or u.hostname != PUBLIC_HOST
            or u.path != "/news/articleList.html"
        ):
            raise MessageError("SOURCE_STRATEGY_INVALID")
        soup = BeautifulSoup(content, "html.parser")
        button = soup.select_one("button.list-btn-more[data-page]")
        if button is None:
            return None
        params = {}
        for script in soup.find_all("script"):
            text = script.get_text()
            if (
                "articlePaging.evtMoreList" not in text
                and "articlePaging.vars.params" not in text
                and "var params" not in text
            ):
                continue
            for key, value in re.findall(
                r"params\[['\"]([a-z_]+)['\"]\]\s*=\s*['\"]([^'\"]*)['\"]", text
            ):
                if key in PARAMETERS:
                    params[key] = value
        if not all(k in params for k in PARAMETERS) or not all(
            params[k].isdigit() for k in PARAMETERS if k != "view_type"
        ):
            raise MessageError("SOURCE_STRATEGY_INVALID")
        if (
            not button["data-page"].isdigit()
            or int(button["data-page"]) != 1
            or int(params["page"]) != 1
        ):
            raise MessageError("SOURCE_STRATEGY_INVALID")
        limit = int(params.pop("list_page_limit"))
        if not 1 <= limit <= 500 or int(params["list_per_page"]) < 1:
            raise MessageError("SOURCE_STRATEGY_INVALID")
        return cls(base, params, limit)

    def page_url(self, page):
        if page < 2 or page > self.max_page:
            return None
        return (
            urljoin(self.base, AJAX_PATH)
            + "?"
            + urlencode({**self.params, "page": str(page)})
        )

    @property
    def headers(self):
        return {"Referer": self.base, "X-Requested-With": "XMLHttpRequest"}


def parse_kpanews_json(content, base, source_key, section):
    try:
        data = json.loads(content)
        if data.get("result") != "success" or not isinstance(data.get("data"), list):
            raise ValueError("public list result invalid")
    except (ValueError, TypeError, AttributeError) as exc:
        raise MessageError("SOURCE_STRATEGY_INVALID") from exc
    out = []
    for row in data["data"]:
        if not isinstance(row, dict):
            continue
        sid = str(row.get("idxno", ""))
        if not sid.isdecimal():
            continue
        title = strip_rank_prefix(
            " ".join(html.unescape(unquote(str(row.get("title", "")))).split())
        )
        if not title:
            continue
        date = norm_date(row.get("pub_date"))
        href = urljoin(base, "/news/articleView.html?idxno=" + sid)
        out.append(
            {
                "source_key": source_key,
                "source_group": "industry",
                "section": section,
                "source_id": sid,
                "url": href,
                "title": title,
                "published_at": date,
                "verification": "metadata_only",
                "relevance": "review_needed",
                "mandatory": False,
                "original_metadata": {
                    "discovery_method": "public_more_json",
                    "list_url": base,
                    "date_extraction": "public_pub_date" if date else "unknown",
                },
            }
        )
    return out
