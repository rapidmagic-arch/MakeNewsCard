"""Shared bounded pagination for local mail grids."""

from meditip.core.messages import MessageError

PAGE_SIZES = (25, 50, 100)
DEFAULT_PAGE_SIZE = 50


def page_options(obj):
    page = obj.get("page", 1)
    size = obj.get("page_size", DEFAULT_PAGE_SIZE)
    search = obj.get("search", "")
    if (
        type(page) is not int
        or page < 1
        or type(size) is not int
        or size not in PAGE_SIZES
    ):
        raise MessageError("MAIL_PAGE_INVALID")
    if not isinstance(search, str) or len(search) > 300:
        raise MessageError("MAIL_PAGE_INVALID")
    return page, size, search.strip().lower()


def page_info(total, page, size):
    pages = max(1, (total + size - 1) // size)
    page = min(page, pages)
    return {"total": total, "page": page, "page_size": size, "pages": pages}
