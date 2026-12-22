"""Common inputs to edition and collection operations."""

import re
from datetime import date

from meditip.core.messages import MessageError


def validate_dates(start, end):
    if not all(
        isinstance(x, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", x)
        for x in (start, end)
    ):
        raise MessageError('DATE_FORMAT_INVALID')
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if last < first or (last - first).days > 366:
        raise MessageError('COLLECTION_PERIOD_INVALID')
    return first, last
