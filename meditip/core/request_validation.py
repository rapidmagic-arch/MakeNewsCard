"""Common inputs to edition and collection operations."""

import re
from datetime import date


def validate_dates(start, end):
    if not all(
        isinstance(x, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", x)
        for x in (start, end)
    ):
        raise ValueError("Dates must use YYYY-MM-DD")
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if last < first or (last - first).days > 366:
        raise ValueError("Invalid collection period (maximum 367 calendar days)")
    return first, last
