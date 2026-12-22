"""Shared collection HTTP boundary and resource limits."""

from urllib.parse import urlparse

from meditip.core.messages import MessageError

UA = "MeditipNewsletterMVP/0.1 (public metadata; manual newsletter review)"
CONNECT_TIMEOUT_SECONDS = 5
READ_TIMEOUT_SECONDS = 15
FIRST_PAGE_READ_TIMEOUT_SECONDS = 40
MAX_RESPONSE_BYTES = 8_000_000
# This public HTML list returns page 1 repeatedly for generic Accept requests.
# Keep the actual collector identity; request the documented HTML representation.
SOURCE_REQUEST_HEADERS = {
    "medisobizanews": {"Accept": "text/html,application/xhtml+xml"},
}


def source_request_headers(key):
    return dict(SOURCE_REQUEST_HEADERS.get(key, {}))


def read_timeout_for(key, page, profile=None):
    if profile is not None:
        return profile["first_page_timeout"] if page == 1 else profile["read_timeout"]
    # 메디칼타임즈는 오랜만에 접속하면 첫 응답이 매우 느려 첫 페이지만
    # 읽기 제한을 40초로 늘린다. 이후 페이지와 다른 수집원은 15초 유지.
    return (
        FIRST_PAGE_READ_TIMEOUT_SECONDS
        if key == "medicaltimes" and page == 1
        else READ_TIMEOUT_SECONDS
    )


def get(
    session,
    url,
    allowed_domain,
    read_timeout=READ_TIMEOUT_SECONDS,
    *,
    extra_headers=None,
):
    p = urlparse(url)
    if p.scheme != "https" or p.hostname != allowed_domain:
        raise MessageError("SOURCE_DOMAIN_UNAPPROVED")
    res = session.get(
        url,
        timeout=(CONNECT_TIMEOUT_SECONDS, read_timeout),
        headers={
            "User-Agent": UA,
            "Accept-Encoding": "gzip, deflate",
            **(extra_headers or {}),
        },
        allow_redirects=True,
    )
    res.raise_for_status()
    if urlparse(res.url).hostname != allowed_domain:
        raise MessageError("SOURCE_REDIRECT_DOMAIN")
    if len(res.content) > MAX_RESPONSE_BYTES:
        raise MessageError("RESPONSE_TOO_LARGE")
    return res
