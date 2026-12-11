"""SQLite storage. The database is rebuilt from the cached emails on each run,
so a parser fix applies to all history."""
import pathlib
import re
import sqlite3
from datetime import datetime, timedelta, timezone

from parsers import parse_file, region_for

HERE = pathlib.Path(__file__).resolve().parent
RAW = HERE / "data" / "raw"
DB = HERE / "data" / "rentals.db"

SCHEMA = """
CREATE TABLE emails (file TEXT PRIMARY KEY, source TEXT, seen_at TEXT, subject TEXT, listing_count INTEGER);
CREATE TABLE properties (property_key TEXT PRIMARY KEY, address TEXT, community TEXT, region TEXT);
CREATE TABLE listings (
  uid TEXT PRIMARY KEY, source TEXT, floorplan_key TEXT, property_key TEXT,
  community TEXT, region TEXT, beds INTEGER, baths REAL, sqft INTEGER,
  title TEXT, address TEXT, url TEXT, image TEXT,
  first_seen TEXT, last_seen TEXT, first_price INTEGER, last_price INTEGER, times_seen INTEGER);
CREATE TABLE sightings (uid TEXT, email_file TEXT, seen_at TEXT, price INTEGER, UNIQUE(uid, email_file));
CREATE TABLE features (uid TEXT, feature TEXT, UNIQUE(uid, feature));
CREATE TABLE rejects (email_file TEXT, uid TEXT, reason TEXT, price INTEGER, title TEXT);
CREATE INDEX sightings_uid ON sightings(uid);
"""

SUFFIXES = {"st", "street", "ave", "avenue", "av", "rd", "road", "dr", "drive", "ln", "lane", "ct", "court",
            "blvd", "boulevard", "pkwy", "parkway", "way", "pl", "place", "cir", "circle", "ter", "terrace"}
DIRECTIONS = {"n", "s", "e", "w", "north", "south", "east", "west"}


def property_key(address):
    """'17621 W. Pauline Ct., Canyon Country' and '17621 Pauline Court #4' -> '17621 pauline'."""
    street = (address or "").split(",")[0].lower()
    street = re.split(r"#|\b(?:apt|unit|ste|suite|bldg)\b", street)[0]
    words = re.findall(r"[a-z0-9]+", street)
    if len(words) < 2 or not words[0].isdigit():
        return None
    name = [w for w in words[1:] if w not in SUFFIXES and w not in DIRECTIONS]
    return " ".join([words[0]] + (name or words[1:]))


def reject_reason(x):
    if x["price"] is None:
        return "no price"
    if x["beds"] is None:
        return "no bedroom count"
    if x["beds"] not in (1, 2, 3):
        return "not 1-3 bedrooms"
    if re.search(r"room for rent|private room|shared (room|bath|house)|\broommate|^room\b", x["title"], re.I):
        return "room share"
    if not 1000 <= x["price"] <= 8000:
        return "price out of range"
    if region_for(x["community"]) == "Other":
        return "outside study area"
    return None


# Subjects of emails that should always contain at least one rental.
ALERT_SUBJECTS = {"craigslist": r"new results?\b", "zillow": r"Rental Results?\b|Rental Match|just listed in"}
WINDOW_DAYS = 14


def health(now=None, db=DB):
    """Warnings for the two ways this can fail quietly: a site changes its email
    layout (alerts arrive but nothing is read), or alerts stop arriving."""
    now = now or datetime.now(timezone.utc)
    con = sqlite3.connect(db)
    mails = con.execute("SELECT source, seen_at, subject, listing_count FROM emails").fetchall()
    con.close()
    warnings = []
    for source, pattern in ALERT_SUBJECTS.items():
        name = source.title()
        recent = [count for src, seen, subject, count in mails
                  if src == source and re.search(pattern, subject, re.I)
                  and datetime.fromisoformat(seen) >= now - timedelta(days=WINDOW_DAYS)]
        empty = sum(c == 0 for c in recent)
        if not recent:
            warnings.append(f"No {name} alert emails in the last {WINDOW_DAYS} days. Check that your saved "
                            f"searches are still on, still reach your Inbox, and use the usual subject lines.")
        elif empty >= 2 and empty / len(recent) >= 0.2 or empty == len(recent):
            warnings.append(f"{empty} of {len(recent)} recent {name} alert emails had no readable listings. "
                            f"{name} may have changed its email layout, so the parser needs updating.")
    return warnings


def build():
    DB.parent.mkdir(exist_ok=True)
    tmp = DB.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    con.executescript(SCHEMA)
    parsed, errors = [], []
    for path in RAW.glob("*.eml"):
        try:
            parsed.append((path.name, parse_file(path)))
        except Exception as exc:  # one bad email must not stop the run, but is reported
            errors.append((path.name, repr(exc)))
    parsed.sort(key=lambda p: p[1]["seen_at"])

    seen_ids = set()
    for name, mail in parsed:
        if mail["message_id"] in seen_ids:  # same email found in two folders
            continue
        seen_ids.add(mail["message_id"])
        con.execute("INSERT INTO emails VALUES (?,?,?,?,?)",
                    (name, mail["source"], mail["seen_at"], mail["subject"], len(mail["listings"])))
        for x in mail["listings"]:
            pkey = property_key(x["address"])
            sqft = x["sqft"] if x["sqft"] and 250 <= x["sqft"] <= 3500 else None
            # Floorplan = same building (or community when no street address), beds and size.
            where = pkey or f"~{(x['community'] or '').lower()}"
            size = sqft or f"title:{x['title'].lower()[:40]}"
            fkey = f"{where}|{x['beds']}br|{size}"
            sid = x["source_id"] or fkey
            uid = f"{x['source']}:{sid}"
            reason = reject_reason(x)
            if reason:
                con.execute("INSERT INTO rejects VALUES (?,?,?,?,?)", (name, uid, reason, x["price"], x["title"]))
                continue
            region = region_for(x["community"])
            if pkey:
                con.execute("INSERT OR IGNORE INTO properties VALUES (?,?,?,?)",
                            (pkey, x["address"], x["community"], region))
            con.execute("""INSERT INTO listings VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)
                ON CONFLICT(uid) DO UPDATE SET last_seen=excluded.last_seen, last_price=excluded.last_price""",
                        (uid, x["source"], fkey, pkey, x["community"], region, x["beds"], x["baths"], sqft,
                         x["title"], x["address"], x["url"], x["image"], mail["seen_at"], mail["seen_at"],
                         x["price"], x["price"]))
            con.execute("INSERT OR IGNORE INTO sightings VALUES (?,?,?,?)", (uid, name, mail["seen_at"], x["price"]))
            con.executemany("INSERT OR IGNORE INTO features VALUES (?,?)", [(uid, f) for f in x["features"]])

    # One building, one community: use the most specific name its listings give.
    con.execute("""UPDATE listings SET community = (
        SELECT community FROM listings l2 WHERE l2.property_key = listings.property_key
        GROUP BY community ORDER BY community='Santa Clarita', COUNT(*) DESC LIMIT 1)
        WHERE property_key IS NOT NULL""")
    con.execute("""UPDATE properties SET community = (
        SELECT community FROM listings l WHERE l.property_key = properties.property_key LIMIT 1)""")
    con.execute("UPDATE listings SET times_seen=(SELECT COUNT(*) FROM sightings s WHERE s.uid=listings.uid)")
    con.commit()
    con.close()
    tmp.replace(DB)
    return len(seen_ids), errors
