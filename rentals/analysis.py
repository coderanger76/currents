"""Market analytics. The unit of analysis is a floorplan-month: the median asking
rent for one floorplan in one calendar month. That stops a complex that reposts
the same unit fifty times from outvoting everyone else."""
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

import numpy as np

from store import DB

START = "2025-07"        # continuous data begins here; older stray emails are ignored
MIN_CELL = 8             # fewer floorplans than this in a month: no point plotted
SCV, PALMDALE = "Santa Clarita Valley", "Palmdale"
BOOT = 300


def month_range(first, last):
    y, m = map(int, first.split("-"))
    out = []
    while f"{y}-{m:02d}" <= last:
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def load():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute(
        """SELECT s.seen_at, s.price, l.uid, l.source, l.floorplan_key, l.property_key, l.community,
                  l.region, l.beds, l.sqft, l.address, l.title, l.url
           FROM sightings s JOIN listings l USING (uid)
           WHERE substr(s.seen_at,1,7) >= ?""", (START,))]
    feats = defaultdict(set)
    for uid, f in con.execute("SELECT uid, feature FROM features"):
        feats[uid].add(f)
    con.close()
    return rows, feats


def floorplan_months(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[(r["floorplan_key"], r["seen_at"][:7])].append(r)
    out = []
    for (fp, month), g in groups.items():
        last = max(g, key=lambda r: r["seen_at"])
        out.append({
            "fp": fp, "month": month, "price": float(np.median([r["price"] for r in g])),
            "building": last["property_key"] or fp, "region": last["region"],
            "community": last["community"], "beds": last["beds"], "sqft": last["sqft"],
        })
    return out


def price_index(cells, months, min_cell=MIN_CELL, seed=7):
    """Like-for-like rent index: log(price) = floorplan effect + month effect.

    Only floorplans seen in two or more months carry information, so a change in
    which apartments happen to be listed does not move the index. Uncertainty is
    bootstrapped by building, because units in one building are repriced together.
    """
    seen = Counter(c["fp"] for c in cells)
    cells = [c for c in cells if seen[c["fp"]] > 1]
    per_month = Counter(c["month"] for c in cells)
    use = [m for m in months if per_month[m] >= min_cell]
    cells = [c for c in cells if c["month"] in use]
    if len(use) < 3:
        return None
    fps = {f: i for i, f in enumerate(sorted({c["fp"] for c in cells}))}
    blds = {b: i for i, b in enumerate(sorted({c["building"] for c in cells}))}
    mi = {m: i for i, m in enumerate(use)}
    f = np.array([fps[c["fp"]] for c in cells])
    t = np.array([mi[c["month"]] for c in cells])
    b = np.array([blds[c["building"]] for c in cells])
    y = np.log([c["price"] for c in cells])

    def solve(w):
        d = np.zeros(len(use))
        for _ in range(300):
            a = np.bincount(f, w * (y - d[t]), len(fps)) / np.maximum(np.bincount(f, w, len(fps)), 1e-12)
            wt = np.bincount(t, w, len(use))
            new = np.where(wt > 0, np.bincount(t, w * (y - a[f]), len(use)) / np.maximum(wt, 1e-12), np.nan)
            new = new - new[0]
            if np.nanmax(np.abs(new - d)) < 1e-7:
                d = new
                break
            d = np.nan_to_num(new)
        return d

    point = solve(np.ones(len(y)))
    rng = np.random.default_rng(seed)
    reps = []
    for _ in range(BOOT):
        w = np.bincount(rng.integers(0, len(blds), len(blds)), minlength=len(blds))[b].astype(float)
        if (np.bincount(t, w, len(use)) > 0).all():
            reps.append(solve(w))
    reps = np.array(reps)
    lo, hi = np.percentile(reps, [10, 90], axis=0)

    # Calendar position in months, so gaps in the data count as elapsed time.
    x = np.array([months.index(m) for m in use], float)
    recent = x >= x[-1] - 12
    slope = lambda d: np.polyfit(x[recent], d[recent], 1)[0]
    annual = (np.exp(slope(point) * 12) - 1) * 100
    boot_annual = (np.exp(np.array([slope(r) for r in reps]) * 12) - 1) * 100
    a_lo, a_hi = np.percentile(boot_annual, [10, 90])
    thin = len(blds) < 5
    span = x[-1] - x[0]
    if thin:
        direction = "too few buildings to say"
    elif span < 6:
        direction = "too little history to say"
    elif a_lo > 0.5:
        direction = "rising"
    elif a_hi < -0.5:
        direction = "falling"
    else:
        direction = "no clear direction"

    def change(back):
        target = x[-1] - back
        i = int(np.argmin(np.abs(x - target)))
        if abs(x[i] - target) > 1 or i == len(use) - 1:
            return None
        diff = point[-1] - point[i]
        spread = np.percentile(reps[:, -1] - reps[:, i], [10, 90])
        return {"from": use[i], "to": use[-1], "pct": pct(diff),
                "lo": None if thin else pct(spread[0]), "hi": None if thin else pct(spread[1])}

    return {
        "months": use,
        "value": [round(float(100 * np.exp(v)), 2) for v in point],
        "lo": [round(float(100 * np.exp(v)), 2) for v in lo],
        "hi": [round(float(100 * np.exp(v)), 2) for v in hi],
        "floorplans": len(fps), "buildings": len(blds), "thin": thin,
        "yoy": change(12), "half": change(6), "quarter": change(3),
        "outlook": None if thin or span < 6 else {
            "annual": round(float(annual), 1), "lo": round(float(a_lo), 1), "hi": round(float(a_hi), 1)},
        "direction": direction,
    }


def pct(logdiff):
    return round(float((np.exp(logdiff) - 1) * 100), 1)


def summarize(cells):
    if not cells:
        return None
    p = np.array([c["price"] for c in cells])
    psf = [c["price"] / c["sqft"] for c in cells if c["sqft"]]
    sq = [c["sqft"] for c in cells if c["sqft"]]
    return {
        "n": len({c["fp"] for c in cells}), "buildings": len({c["building"] for c in cells}),
        "median": round(float(np.median(p))), "mean": round(float(p.mean())),
        "low": round(float(p.min())), "high": round(float(p.max())),
        "p25": round(float(np.percentile(p, 25))),
        "p75": round(float(np.percentile(p, 75))),
        "psf": round(float(np.median(psf)), 2) if psf else None,
        "sqft": round(float(np.median(sq))) if sq else None,
    }


def latest_per_floorplan(cells):
    best = {}
    for c in cells:
        if c["fp"] not in best or c["month"] > best[c["fp"]]["month"]:
            best[c["fp"]] = c
    return list(best.values())


def analyze():
    rows, feats = load()
    cells = floorplan_months(rows)
    last_seen = max(r["seen_at"] for r in rows)
    now = datetime.fromisoformat(last_seen)
    months = month_range(START, last_seen[:7])
    cut = lambda days: (now - timedelta(days=days)).astimezone(timezone.utc).isoformat()

    recent_rows = [r for r in rows if r["seen_at"] >= cut(90)]
    recent = latest_per_floorplan(floorplan_months(recent_rows))

    segments = {}
    for region in (SCV, PALMDALE):
        for beds in (0, 1, 2, 3):   # 0 = all sizes
            sel = [c for c in cells if c["region"] == region and (beds == 0 or c["beds"] == beds)]
            # Palmdale is a small control set, so it gets a lower bar (and a warning in the report).
            min_cell = MIN_CELL if region == SCV else 2
            monthly = []
            for m in months:
                s = summarize([c for c in sel if c["month"] == m])
                monthly.append(s if s and s["n"] >= min_cell else None)
            segments[f"{region}|{beds}"] = {
                "monthly": monthly, "index": price_index(sel, months, min_cell),
                "now": summarize([c for c in recent if c["region"] == region
                                  and (beds == 0 or c["beds"] == beds)]),
            }

    communities = []
    for beds in (1, 2, 3):
        for comm in sorted({c["community"] for c in recent}):
            s = summarize([c for c in recent if c["community"] == comm and c["beds"] == beds])
            if s:
                match = lambda c: c["community"] == comm and c["beds"] == beds
                communities.append({"community": comm, "beds": beds, "total": False,
                                    "control": comm == PALMDALE, **s,
                                    "trend": short_trend(cells, months, match)})
        s = segments[f"{SCV}|{beds}"]["now"]
        if s:
            match = lambda c: c["region"] == SCV and c["beds"] == beds
            communities.append({"community": "All Santa Clarita Valley", "beds": beds, "total": True,
                                "control": False, **s, "trend": short_trend(cells, months, match)})

    buildings = building_moves(rows, cells, months)

    # Price changes on one and the same posting.
    by_uid = defaultdict(list)
    for r in rows:
        by_uid[r["uid"]].append(r)
    cuts = raises = unchanged = 0
    changes = []
    for g in by_uid.values():
        g.sort(key=lambda r: r["seen_at"])
        if len(g) < 2 or g[-1]["seen_at"] < cut(90):
            continue
        a, z = g[0]["price"], g[-1]["price"]
        if z < a:
            cuts += 1
        elif z > a:
            raises += 1
        else:
            unchanged += 1
        if z != a and abs(z - a) / a < 0.35:
            changes.append({"address": g[-1]["address"] or g[-1]["community"], "beds": g[-1]["beds"],
                            "from": a, "to": z, "date": g[-1]["seen_at"][:10], "url": g[-1]["url"]})
    changes.sort(key=lambda c: c["date"], reverse=True)

    # Share of recent SCV postings that mention each feature, and the size-adjusted rent gap.
    scv_posts = list({r["uid"]: r for r in rows if r["region"] == SCV
                      and r["source"] == "craigslist" and r["seen_at"] >= cut(180)}.values())
    typical = {}
    for beds in (1, 2, 3):
        v = [r["price"] / r["sqft"] for r in scv_posts if r["beds"] == beds and r["sqft"]]
        typical[beds] = float(np.median(v)) if v else None
    features = []
    names = Counter(f for r in scv_posts for f in feats[r["uid"]])
    for name, n in names.most_common():
        def gap(has):
            v = [(r["price"] / r["sqft"]) / typical[r["beds"]] - 1 for r in scv_posts
                 if r["sqft"] and (name in feats[r["uid"]]) == has]
            return float(np.median(v)) if len(v) >= 30 else None
        yes, no = gap(True), gap(False)
        features.append({"name": name, "share": round(100 * n / len(scv_posts), 1), "count": n,
                         "gap": round(100 * (yes - no), 1) if yes is not None and no is not None else None})

    specials = []
    for m in months:
        posts = {r["uid"] for r in rows if r["seen_at"][:7] == m and r["region"] == SCV and r["source"] == "craigslist"}
        specials.append(round(100 * sum("Move-in special" in feats[u] for u in posts) / len(posts), 1)
                        if len(posts) >= 50 else None)

    # Listings seen in the last 14 days that are cheap per square foot for their size.
    deals, seen_fp = [], set()
    fresh = sorted((r for r in rows if r["seen_at"] >= cut(14) and r["region"] == SCV and r["sqft"]),
                   key=lambda r: r["seen_at"], reverse=True)
    for r in fresh:
        seg = segments[f"{SCV}|{r['beds']}"]["now"]
        if not seg or not seg["psf"] or r["floorplan_key"] in seen_fp:
            continue
        seen_fp.add(r["floorplan_key"])
        diff = (r["price"] / r["sqft"]) / seg["psf"] - 1
        # More than 30% below typical is far more likely a typo or a scam than a bargain.
        if -0.30 <= diff <= -0.07 and r["price"] <= seg["median"]:
            deals.append({"address": r["address"] or r["community"], "community": r["community"],
                          "beds": r["beds"], "sqft": r["sqft"], "price": r["price"],
                          "vs": round(100 * diff), "url": r["url"], "source": r["source"],
                          "date": r["seen_at"][:10]})
    deals.sort(key=lambda d: d["vs"])

    comps = [{"c": c["community"], "r": c["region"], "b": c["beds"], "s": c["sqft"], "p": round(c["price"])}
             for c in recent]
    month_sources = defaultdict(Counter)
    for r in rows:
        month_sources[r["seen_at"][:7]][r["source"]] += 1

    return {
        "as_of": last_seen[:10], "months": months, "segments": segments, "communities": communities,
        "buildings": buildings, "postings": {"cuts": cuts, "raises": raises, "unchanged": unchanged},
        "changes": changes[:15], "features": features, "specials": specials, "deals": deals[:12],
        "comps": comps,
        "coverage": {m: dict(month_sources[m]) for m in months},
        "totals": {"sightings": len(rows), "postings": len(by_uid),
                   "floorplans": len({c["fp"] for c in cells}),
                   "buildings": len({r["property_key"] for r in rows if r["property_key"]})},
    }


def short_trend(cells, months, match):
    """Same floorplans, last 3 months vs the 3 before. None with fewer than 3 to compare."""
    windows = []
    for span in (months[-3:], months[-6:-3]):
        prices = defaultdict(list)
        for c in cells:
            if c["month"] in span and match(c):
                prices[c["fp"]].append(c["price"])
        windows.append({f: np.median(v) for f, v in prices.items()})
    now, before = windows
    shared = set(now) & set(before)
    if len(shared) < 3:
        return None
    return pct(np.mean([np.log(now[f] / before[f]) for f in shared]))


def building_moves(rows, cells, months):
    """Same floorplans, last 3 months vs the 3 months around a year earlier."""
    idx = {m: i for i, m in enumerate(months)}
    end = len(months) - 1
    now_w = range(end - 2, end + 1)
    then_w = range(end - 14, end - 9)
    grouped = defaultdict(lambda: {"now": defaultdict(list), "then": defaultdict(list)})
    for c in cells:
        i = idx[c["month"]]
        if i in now_w:
            grouped[c["building"]]["now"][c["fp"]].append(c)
        elif i in then_w:
            grouped[c["building"]]["then"][c["fp"]].append(c)
    names = {}
    for r in rows:
        if r["property_key"]:
            street = r["address"].split(",")[0]
            street = re.sub(r"\s*(#|\bapt\b|\bunit\b).*$", "", street, flags=re.I)
            names[r["property_key"]] = (street, r["community"], r["region"])
    out = []
    for b, g in grouped.items():
        shared = set(g["now"]) & set(g["then"])
        if b not in names or not shared:
            continue
        moves = [np.log(np.median([c["price"] for c in g["now"][f]])
                        / np.median([c["price"] for c in g["then"][f]])) for f in shared]
        latest = [c["price"] for f in g["now"] for c in g["now"][f]]
        street, comm, region = names[b]
        out.append({"building": street, "community": comm, "region": region, "floorplans": len(shared),
                    "change": pct(np.mean(moves)), "low": round(min(latest)), "high": round(max(latest))})
    return sorted(out, key=lambda x: x["change"])
