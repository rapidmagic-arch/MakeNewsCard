"""Source configuration, legacy defaults, and validated strategy selection."""

from urllib.parse import urlsplit

from meditip.core.messages import MessageError

MAX_RECORDS_PER_SOURCE = 60
MAX_SCAN_PAGES = 50
MAX_RECORDS_LIMIT = 500

SOURCE_PROFILES = {
    "guides_staff": (
        "공무원지침서",
        "mfds_board_link_or_onclick",
        "server_period_page",
    ),
    "guides_citizen": (
        "민원인안내서",
        "mfds_board_link_or_onclick",
        "server_period_page",
    ),
    "preannouncements": (
        "입법·행정예고",
        "mfds_board_link_or_onclick",
        "server_period_page",
    ),
    "enacted_notices": (
        "제·개정고시",
        "mfds_board_link_or_onclick",
        "server_period_page",
    ),
    "laws": ("법령", "mfds_board_link_or_onclick", "server_period_page"),
    "press": ("보도자료", "mfds_board_link_or_onclick", "server_period_page"),
    "notice": ("공지", "mfds_board_link_or_onclick", "server_period_page"),
    "announcement": ("공고", "mfds_board_link_or_onclick", "server_period_page"),
    "dailypharm": ("데일리팜", "generic_article_link", "page_param"),
    "medisobizanews": ("메디소비자뉴스", "generic_article_link", "page_param"),
    "medicaltimes": ("메디칼타임즈", "medicaltimes_card", "page_param"),
    "kpanews": ("약사공론", "generic_article_link", "load_more_page"),
    "yakup": ("약업신문", "generic_article_link", "offset_num_start"),
}

DATE_STRATEGY_DEFAULTS = {
    "dailypharm": "trailing_datetime",
    "medicaltimes": "dedicated_list_date",
}
ARTICLE_STRATEGIES = frozenset(
    {"mfds_board_link_or_onclick", "generic_article_link", "medicaltimes_card"}
)
PAGINATION_STRATEGIES = frozenset(
    {"server_period_page", "page_param", "load_more_page", "offset_num_start"}
)
DATE_STRATEGIES = frozenset(
    {
        "mfds_row_date",
        "structured_or_context",
        "trailing_datetime",
        "dedicated_list_date",
    }
)


def source_profile(spec):
    """Resolve defaults for legacy/custom settings; explicit reusable strategies win."""
    key, group = spec.get("key"), spec.get("group")
    label, parse, pagination = SOURCE_PROFILES.get(
        key,
        (
            spec.get("label") or key or "",
            "mfds_board_link_or_onclick" if group == "mfds" else "generic_article_link",
            "server_period_page" if group == "mfds" else "page_param",
        ),
    )
    profile = {
        "label": spec.get("label") or label,
        "parse": spec.get("parse") or parse,
        "pagination": spec.get("pagination") or pagination,
        "date_strategy": spec.get("date_strategy")
        or DATE_STRATEGY_DEFAULTS.get(
            key, "mfds_row_date" if group == "mfds" else "structured_or_context"
        ),
    }
    if (
        profile["parse"] not in ARTICLE_STRATEGIES
        or profile["pagination"] not in PAGINATION_STRATEGIES
        or profile["date_strategy"] not in DATE_STRATEGIES
    ):
        raise MessageError("SOURCE_STRATEGY_INVALID")
    if profile["date_strategy"] == "dedicated_list_date":
        selector = spec.get("date_selector") or (
            ".newsList_cont_date" if key == "medicaltimes" else None
        )
        if not isinstance(selector, str) or not selector.strip():
            raise MessageError("SOURCE_STRATEGY_INVALID")
        profile["date_selector"] = selector
    if "page_start" in spec or key == "medicaltimes":
        page_start = spec.get("page_start", 0)
        if type(page_start) is not int or page_start not in (0, 1):
            raise MessageError("SOURCE_STRATEGY_INVALID")
        profile["page_start"] = page_start
    if profile["pagination"] == "offset_num_start":
        offset_step = spec.get("offset_step", 16)
        if type(offset_step) is not int or offset_step < 1:
            raise MessageError("SOURCE_STRATEGY_INVALID")
        profile["offset_step"] = offset_step
    return profile


DEFAULT_LIST_URLS = {
    "medisobizanews": "https://www.medisobizanews.com/news/articleList.html?box_idxno=&view_type=sm",
    "kpanews": "https://www.kpanews.co.kr/news/articleList.html?view_type=sm",
}


def _known_list_url(spec):
    default = DEFAULT_LIST_URLS.get(spec.get("key"))
    if default and urlsplit(spec.get("url") or "").path in ("", "/"):
        return default
    return spec.get("url")


def source_specs(config):
    for board in config["sources"]["mfds"]["boards"]:
        spec = {**board, "group": "mfds", "method": "mfds_board"}
        yield {**spec, **source_profile(spec)}
    for media in config["sources"]["industry"]["media"]:
        spec = {
            **media,
            "group": "industry",
            "method": "public_list",
            "html_section": "industry.unclassified",
        }
        spec["url"] = _known_list_url(spec)
        yield {**spec, **source_profile(spec)}
