"""Turn one cached alert email into a list of listing sightings."""
import email
import re
import urllib.parse
from email import policy
from email.utils import parsedate_to_datetime

from bs4 import BeautifulSoup

SCV = ["Canyon Country", "Stevenson Ranch", "Newhall", "Saugus", "Valencia", "Castaic", "Santa Clarita"]
CONTROL = ["Palmdale"]

FEATURES = {
    "In-unit laundry": r"washer.{0,12}dryer|\bw/d\b|in.unit laundry|in.home laundry",
    "Pool / spa": r"\bpools?\b|\bspas?\b|jacuzzi",
    "Parking / garage": r"garage|parking|carport",
    "Pet friendly": r"\bpets?\b|\bdogs?\b|\bcats?\b|bark park",
    "Fitness center": r"fitness|\bgym\b",
    "Balcony / patio": r"balcon|patio|\byard\b",
    "Air conditioning": r"air.condition|central air|\ba/c\b",
    "Dishwasher": r"dishwasher",
    "Renovated": r"renovat|remodel|upgraded|brand new",
    "Gated": r"\bgated\b",
    "Move-in special": r"\bspecials?\b|weeks? free|months? free|\$\d+ off|move.in bonus|look (and|&) lease|waived",
}


def features_in(text):
    return [name for name, rx in FEATURES.items() if re.search(rx, text, re.I)]


def _num(s):
    return int(s.replace(",", "")) if s else None


def community_for(address, slug=""):
    """Most specific community named in the address, falling back to the URL slug."""
    # Match only the city part so that e.g. "Valencia Blvd" is not read as a city.
    parts = [p.strip() for p in (address or "").split(",") if p.strip()]
    if parts and re.fullmatch(r"CA(\s+\d{5})?", parts[-1], re.I):
        parts = parts[:-1]
    if len(parts) > 1 and re.match(r"\d", parts[0]):
        city = parts[-1]
    else:
        city = ", ".join(parts)
    slug_text = slug.replace("-", " ").lower()
    from_slug = next((c for c in SCV + CONTROL + ["Lancaster"] if slug_text.startswith(c.lower())), None)
    named = [c for c in SCV + CONTROL if c.lower() in city.lower()]
    if named:
        if named[0] == "Santa Clarita" and from_slug in SCV:
            return from_slug
        return named[0]
    # Some SCV and Palmdale buildings give "Los Angeles" or just a ZIP as the city.
    vague = city.lower() == "los angeles" or city.isdigit()
    if city and not vague and re.match(r"\d", parts[0]) and len(parts) > 1:
        return city  # a real address somewhere else
    return from_slug or (city or None)


def region_for(community):
    if community in SCV:
        return "Santa Clarita Valley"
    if community in CONTROL:
        return "Palmdale"
    return "Other"


def _clean(s):
    """Repair UTF-8 text that was decoded as Latin-1 upstream (garbled emoji)."""
    try:
        return s.encode("latin-1").decode("utf-8")
    except UnicodeError:
        return s


def _html(msg):
    part = msg.get_body(("html",))
    return BeautifulSoup(part.get_content(), "html.parser") if part else None


def parse_craigslist(soup):
    out = []
    for p in soup.find_all("p"):
        links = [a for a in p.find_all("a", href=True)
                 if re.search(r"craigslist\.org/(view/d/|.*/d/.*\.html)", a["href"])]
        title_link = next((a for a in links if a.get_text(strip=True)), None)
        if not title_link:
            continue
        url = title_link["href"].split("?")[0]
        head = ""
        for node in p.children:
            if node is title_link:
                break
            head += node.get_text() if hasattr(node, "get_text") else str(node)
        price = re.search(r"\$\s?(\d[\d,]*)", head)
        beds = re.search(r"(\d+)\s*br\b", head, re.I)
        sqft = re.search(r"(\d[\d,]*)\s*ft", head)
        small = p.find("small")
        address = _clean(small.get_text(" ", strip=True).strip("() ")) if small else ""
        title = _clean(title_link.get_text(" ", strip=True))
        old = re.search(r"/(\d{8,})\.html", url)
        slug = re.search(r"/d/([^/]+)/", url)
        img = p.find("img", src=True)
        baths = re.search(r"(\d(?:\.5)?)\s*(?:ba\b|bath)", title, re.I)
        if not baths:
            baths = re.search(r"\d\s*b\w*\s*/\s*(\d(?:\.5)?)\s*b", title, re.I)
        out.append({
            "source": "craigslist",
            "source_id": old[1] if old else url.rstrip("/").split("/")[-1],
            "price": _num(price[1]) if price else None,
            "beds": int(beds[1]) if beds else None,
            "baths": float(baths[1]) if baths else None,
            "sqft": _num(sqft[1]) if sqft else None,
            "title": title,
            "address": address,
            "community": community_for(address, slug[1] if slug else ""),
            "url": url,
            "image": img["src"] if img else None,
            "features": features_in(title),
        })
    return out


def parse_zillow(soup):
    out = []
    for a in soup.find_all("a", href=True):
        text = " ".join(a.get_text(" ", strip=True).split())
        # Rentals carry "/mo"; for-sale cards do not and are skipped.
        price = re.search(r"\$([\d,]+)\+?\s*/\s*mo", text)
        beds = re.search(r"(\d+|Studio)\s*(?:bd|bds|beds?)\b", text, re.I)
        address = re.search(r"(?:sqft|Pets|\bba\b)\s*\|?\s*(?:Pets\s*\|?\s*)?([^|]*?,\s*[A-Za-z .]+,\s*CA(?:\s+\d{5})?)", text)
        if not (price and beds and address):
            continue
        address = re.sub(r"^.*\bsqft\b|^(?:\s*(?:Pets\b|\W))+", "", address[1]).strip()
        address = re.sub(r"\s+,", ",", address)
        baths = re.search(r"([\d.]+)\s*ba\b", text)
        sqft = re.search(r"([\d,]+)\s*sqft", text)
        target = urllib.parse.parse_qs(urllib.parse.urlparse(a["href"]).query).get("target", [a["href"]])[0]
        url = target.split("?")[0]
        zpid = re.search(r"(\d+)_zpid", url)
        if zpid:  # email routing links carry a per-recipient token; use the public address
            url = f"https://www.zillow.com/homedetails/{zpid[1]}_zpid/"
        elif "/routing/" in url:
            url = ""
        out.append({
            "source": "zillow",
            "source_id": zpid[1] if zpid else None,  # filled from the floorplan key if absent
            "price": _num(price[1]),
            "beds": 0 if beds[1].lower() == "studio" else int(beds[1]),
            "baths": float(baths[1]) if baths and baths[1] != "." else None,
            "sqft": _num(sqft[1]) if sqft else None,
            "title": address,
            "address": address,
            "community": community_for(address),
            "url": url if "zillow.com" in url else None,
            "image": None,
            "features": ["Pet friendly"] if re.search(r"\bPets\b", text) else [],
        })
    return out


def parse_file(path):
    with open(path, "rb") as fh:
        msg = email.message_from_binary_file(fh, policy=policy.default)
    soup = _html(msg)
    source = path.name.split("_")[0]
    seen = parsedate_to_datetime(str(msg["date"]))
    listings = []
    if soup:
        listings = parse_craigslist(soup) if source == "craigslist" else parse_zillow(soup)
    return {"source": source, "message_id": str(msg["message-id"] or path.name), "seen_at": seen.isoformat(), "subject": str(msg["subject"]), "listings": listings}
