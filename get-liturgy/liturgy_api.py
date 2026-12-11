"""
Liturgical Calendar API client for get-liturgy

Source: https://github.com/Liturgical-Calendar/LiturgicalCalendarAPI
One request returns a whole liturgical year, so each year is cached on disk.
"""

import json
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

# The production (v5) endpoint returns empty readings; the dev endpoint has them.
# Try dev first and fall back to v5 so the calendar still works if dev is down.
API_BASES = (
    "https://litcal.johnromanodorazio.com/api/dev",
    "https://litcal.johnromanodorazio.com/api/v5",
)
CACHE_DIR = Path.home() / ".cache" / "get-liturgy"
CACHE_TTL = 7 * 24 * 3600   # seconds


class LiturgyError(Exception):
    pass


def _cache_path(kind, code, year):
    return CACHE_DIR / f"{kind}-{code}-{year}.json"


def _get_json(path):
    error = None
    for base in API_BASES:
        req = urllib.request.Request(f"{base}/{path}", headers={"Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code == 400:   # bad calendar/year: the other endpoint will say the same
                raise LiturgyError(f"API rejected {path} (HTTP 400)") from e
            error = LiturgyError(f"API returned HTTP {e.code} for {path}")
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            error = LiturgyError(f"could not reach the API: {e}")
    raise error


def load_year(kind, code, year, refresh=False):
    """Return the event list for one liturgical year, from cache when fresh.

    kind is "nation" or "diocese"; code is the calendar id (e.g. US, boston_us).
    """
    path = _cache_path(kind, code, year)
    stale = None
    if path.exists():
        try:
            stale = json.loads(path.read_text())
            if not refresh and time.time() - path.stat().st_mtime < CACHE_TTL:
                return stale["litcal"]
        except (OSError, json.JSONDecodeError, KeyError):
            stale = None
    try:
        data = _get_json(f"calendar/{kind}/{code}/{year}?locale=en")
    except LiturgyError:
        if stale:                 # fall back to an expired cache rather than fail
            return stale["litcal"]
        raise
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
    except OSError:
        pass
    return data["litcal"]


def fetch_range(kind, code, start, count=7, refresh=False):
    """Return {date: [events]} for `count` days from `start`."""
    days = [start + timedelta(days=i) for i in range(count)]
    by_date = {}
    seen = set()

    def absorb(events):
        for e in events:
            key = (e["event_key"], e["date"])
            if key in seen:
                continue
            seen.add(key)
            by_date.setdefault(date.fromisoformat(e["date"][:10]), []).append(e)

    for year in sorted({d.year for d in days}):
        absorb(load_year(kind, code, year, refresh))
    # A liturgical year runs Advent to Advent, so late-year dates live in next year's file.
    if any(d not in by_date for d in days):
        absorb(load_year(kind, code, days[-1].year + 1, refresh))

    return {d: by_date.get(d, []) for d in days}


def list_dioceses():
    """Return the diocesan calendars the API knows, as a list of dicts."""
    meta = _get_json("calendars")["litcal_metadata"]
    return meta.get("diocesan_calendars", [])
