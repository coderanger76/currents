"""
Catholic Quotes API client for get-quote (stdlib only)
"""

import hashlib
import json
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

API_BASE  = "https://catholic-quotes-api.vercel.app/api"
CACHE     = Path(__file__).parent / ".cache.json"
MAX_LEN   = 600     # skip long chronicle-style passages
TIMEOUT   = 10
HEADERS   = {"Accept": "application/json", "User-Agent": "get-quote/1.0 (Currents terminal)"}


def _get(path, **params):
    url = f"{API_BASE}/{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.load(resp)


def _load_cache():
    try:
        return json.loads(CACHE.read_text())
    except Exception:
        return {}


def _save_cache(**fields):
    cache = _load_cache()
    cache.update(fields)
    try:
        CACHE.write_text(json.dumps(cache))
    except OSError:
        pass


def random_quote(source="wikiquote", tries=6):
    """One random quote under MAX_LEN; falls back to the last cached one offline."""
    try:
        item = None
        for _ in range(tries):
            item = _get("random", source=source)["item"]
            if len(item["text"]) <= MAX_LEN:
                break
        _save_cache(last=item)
        return item, False
    except Exception:
        last = _load_cache().get("last")
        return last, True


def quote_of_day(day=None):
    """Same quote all day: date hash picks an offset; result is cached per date."""
    day = day or date.today()
    cache = _load_cache()
    if cache.get("day") == day.isoformat() and cache.get("day_item"):
        return cache["day_item"], False
    try:
        window = 25
        count = _get("quotes", source="wikiquote", limit=1)["count"]
        start = int(hashlib.sha256(day.isoformat().encode()).hexdigest(), 16) % max(count - window, 1)
        items = _get("quotes", source="wikiquote", limit=window, offset=start)["items"]
        item = next((i for i in items if len(i["text"]) <= MAX_LEN and "Martyrology" not in (i.get("author") or "")), items[0])
        _save_cache(day=day.isoformat(), day_item=item)
        return item, False
    except Exception:
        return cache.get("day_item") or cache.get("last"), True
