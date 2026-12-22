"""Shared rules for mutable draft editions."""

from meditip.core.db import get_edition
from meditip.core.messages import CONFIRMED_EDITION_LOCKED


def require_draft(con, edition_id):
    edition = get_edition(con, edition_id)
    if edition["status"] != "draft":
        raise ValueError(CONFIRMED_EDITION_LOCKED)
    return edition
