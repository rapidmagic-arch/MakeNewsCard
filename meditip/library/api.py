"""Library screen HTTP endpoints (transport handled by core.http)."""

from urllib.parse import parse_qs, urlsplit

from meditip.core.db import connect
from meditip.core.messages import CONFIRMED_NOT_ACCESSIBLE
from meditip.library.library import archived_html, library_page


def route_get_api_library(self, ctx, p):
    db_path = ctx.db_path
    params = parse_qs(urlsplit(self.path).query)
    status = params.get("status", ["confirmed"])[0]
    query = params.get("q", [""])[0]
    page = int(params.get("page", ["1"])[0])
    with connect(db_path) as con:
        data = library_page(con, status, query, page, 12)
    self._json(data)
    return


def route_get_api_library_html(self, ctx, p):
    db_path = ctx.db_path
    managed = ctx.managed
    params = parse_qs(urlsplit(self.path).query)
    eid = params.get("edition_id", [""])[0]
    with connect(db_path) as con:
        html = archived_html(con, eid)
    if html is None:
        self._json({"error": CONFIRMED_NOT_ACCESSIBLE}, 404)
    else:
        filename = (
            "newsletter_archive.html"
            if params.get("download", ["0"])[0] == "1"
            else None
        )
        if filename:
            managed.export_file(eid, "confirmed", "newsletter", html, ".html")
        self._respond(200, html, "text/html; charset=utf-8", download=filename)
    return


GET_ROUTES = {
    "/api/library": route_get_api_library,
    "/api/library/html": route_get_api_library_html,
}


POST_ROUTES = {}
