"""Reusable article link and headline recognition."""

import re

from meditip.core.metadata_quality import strip_rank_prefix

ARTICLE_RE = re.compile(
    r"(?:/brd/m_\d+/view\.do\?[^#]*seq=\d+|articleView\.html\?idxno=\d+|NewsView\.html\?ID=\d+|mode=view[^#]*nid=\d+|/user/news/\d+)",
    re.I,
)


def _linked_title(anchor):
    """Prefer a dedicated headline; never silently treat an article excerpt as a verified title."""
    raw = " ".join(anchor.get_text(" ", strip=True).split())
    candidates = []
    for attr in ("title", "aria-label"):
        if anchor.get(attr):
            candidates.append(str(anchor.get(attr)).strip())
    # Site-specific lists often put the title in a nested h2/h3 or subject/tit element.
    for el in anchor.select(
        'h1,h2,h3,h4,h5,[class*="title"],[class*="subject"],[class*="tit"]'
    ):
        candidates.append(" ".join(el.get_text(" ", strip=True).split()))
    candidates.append(raw)
    for title in candidates:
        title = strip_rank_prefix(title)
        if 8 <= len(title) <= 190 and "\n" not in title:
            return title, "metadata_only", raw
    if len(raw) >= 8:
        # Display a clearly *unverified* excerpt while preserving the complete link text as evidence.
        return (
            "[제목 확인 필요] "
            + strip_rank_prefix(raw)[:85]
            + ("…" if len(raw) > 85 else ""),
            "needs_title_review",
            raw,
        )
    return None, "needs_title_review", raw
