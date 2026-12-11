"""
"This day in history" for get-liturgy: the first Mass closest to a calendar date,
drawn from the firstmass.net dataset (masses.json).
"""

import json
import re
import urllib.request
from datetime import date
from pathlib import Path

LOCAL_JSON = Path(__file__).resolve().parent.parent / "firstmass" / "masses.json"
REMOTE_JSON = "https://firstmass.net/data/masses.json"
ENTRY_URL = "https://firstmass.net/entries/{id}.html"

MONTHS = {m: i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"], 1)}
DATE_RE = re.compile(r"^(" + "|".join(MONTHS) + r")\s+(\d{1,2}),\s+(\d{3,4})\b")


def _load():
    try:
        data = json.loads(LOCAL_JSON.read_text())
    except (OSError, json.JSONDecodeError):
        try:
            with urllib.request.urlopen(REMOTE_JSON, timeout=15) as resp:
                data = json.load(resp)
        except Exception:
            return []
    return data if isinstance(data, list) else data.get("entries", [])


def _parse(entry):
    """(year, month, day) for an exactly-dated entry, else None.

    Reads date_display rather than date_sort, which has a few swapped
    month/day values.
    """
    if entry.get("date_precision") != "exact":
        return None
    m = DATE_RE.match(entry.get("date_display", ""))
    if not m:
        return None
    month, day, year = MONTHS[m.group(1)], int(m.group(2)), int(m.group(3))
    try:
        date(2000, month, day)   # leap year, so Feb 29 is valid
    except ValueError:
        return None
    return year, month, day


def _yday(month, day):
    return date(2001, month, min(day, 28) if month == 2 and day == 29 else day).timetuple().tm_yday


def closest_first_mass(day):
    """Return (entry, year, month, day, offset_days) nearest `day` by month/day.

    offset_days is signed: negative means the Mass fell earlier in the year
    than `day`. Ties go to the earliest year. None if the dataset is empty.
    """
    target = _yday(day.month, day.day)
    best = None
    for entry in _load():
        parsed = _parse(entry)
        if not parsed:
            continue
        year, month, d = parsed
        diff = _yday(month, d) - target
        if diff > 182:
            diff -= 365
        elif diff < -182:
            diff += 365
        key = (abs(diff), year)
        if best is None or key < best[0]:
            best = (key, entry, year, month, d, diff)
    if best is None:
        return None
    _, entry, year, month, d, diff = best
    return entry, year, month, d, diff


def entry_url(entry):
    return ENTRY_URL.format(id=entry["id"])
