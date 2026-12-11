"""
"Quote of the day" for get-liturgy: reuses the get-quote module's API client
(sibling folder), so the date-seeded pick and offline cache live in one place.
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent / "get-quote"))

try:
    import quote_api
except ImportError:
    quote_api = None


def quote_for(day):
    """Return (item, offline) for `day`, or (None, False) if get-quote is missing."""
    if quote_api is None:
        return None, False
    return quote_api.quote_of_day(day)
