#!/usr/bin/env python3
"""Fetch new alert emails, rebuild the database, write the report, print a summary."""
import argparse
import json
import pathlib
import subprocess
import sys

import analysis
import emailer
import fetch
import store

HERE = pathlib.Path(__file__).resolve().parent
REPORT = HERE / "report" / "index.html"
B, DIM, GREEN, RED, AMBER, X = "\033[1m", "\033[2m", "\033[32m", "\033[31m", "\033[33m", "\033[0m"
if not sys.stdout.isatty():
    B = DIM = GREEN = RED = AMBER = X = ""


def change(v):
    if v is None:
        return f"{DIM}      –{X}"
    color = GREEN if v < 0 else RED if v > 0 else ""
    return f"{color}{v:+6.1f}%{X}"


def spark(values):
    v = [x for x in values if x is not None]
    if len(v) < 2:
        return ""
    lo, hi = min(v), max(v)
    return "".join("▁▂▃▄▅▆▇█"[int((x - lo) / ((hi - lo) or 1) * 7)] for x in v)


def arrow(t):
    if t is None:
        return f"{DIM}—{X}"
    if t > 2:
        return f"📈 {RED}{t:+.1f}%{X}"
    if t < -2:
        return f"📉 {GREEN}{t:+.1f}%{X}"
    return f"➡️  {t:+.1f}%"


def neighborhoods(d):
    print(f"\n{AMBER}{B}Price Summary by Neighborhood{X} {DIM}(last 90 days; trend = same floorplans, 3 months vs prior 3){X}")
    for beds in (1, 2, 3):
        group = [c for c in d["communities"] if c["beds"] == beds]
        ranked = [c["median"] for c in group if not (c["total"] or c["control"]) and c["n"] >= 5]
        print(f"\n  {AMBER}{B}── {'🛏️ ' * beds} {beds} BEDROOM {'─' * 40}{X}")
        print(f"  {B}{'Neighborhood':26}{'Plans':>6}{'Median':>9}{'Average':>9}{'Gap':>7}{'Low':>8}{'High':>8}{'$/SqFt':>8}   Trend{X}")
        group.sort(key=lambda c: (2 if c["total"] else 1 if c["control"] else 0, c["median"]))
        for c in group:
            mark = ""
            if len(ranked) > 1 and c["n"] >= 5 and not (c["total"] or c["control"]):
                mark = " 🔥" if c["median"] == max(ranked) else " 💰" if c["median"] == min(ranked) else ""
            if c["n"] < 5:
                mark = " ⚠️"
            name = "ALL SANTA CLARITA VALLEY" if c["total"] else c["community"] + (" (control)" if c["control"] else "")
            # Emoji take two columns, so pad around them by hand.
            label = f"{name}{mark}" + " " * max(0, 26 - len(name) - (3 if mark else 0))
            money = lambda v: f"${v:,}"
            gap = c["mean"] - c["median"]
            psf = f"${c['psf']:.2f}" if c["psf"] else "—"
            if c["total"]:
                print(f"  {DIM}{'─' * 92}{X}")
            print(f"  {label}{c['n']:>6}{money(c['median']):>9}{money(c['mean']):>9}{gap:>+7,}"
                  f"{money(c['low']):>8}{money(c['high']):>8}{psf:>8}   {arrow(c['trend'])}")
    print(f"\n  {DIM}🔥 highest median  💰 lowest  ⚠️ fewer than 5 floorplans  Gap = average minus median{X}")


def summary(d):
    print(f"\n{AMBER}{B}SCV RENT REPORT{X}  {DIM}data through {d['as_of']}{X}\n")
    print(f"{B}{'':22}{'Median':>9}{'$/sqft':>8}{'1 year':>9}   Like-for-like trend{X}")
    for region in (analysis.SCV, analysis.PALMDALE):
        print(f"{B}{region}{X}")
        for beds in (1, 2, 3):
            s = d["segments"][f"{region}|{beds}"]
            now, idx = s["now"], s["index"]
            if not now:
                continue
            yoy = idx["yoy"]["pct"] if idx and idx["yoy"] else None
            thin = f" {DIM}({now['n']} floorplans, thin){X}" if now["n"] < 8 else ""
            psf = f"${now['psf']:.2f}" if now["psf"] else "–"
            print(f"  {str(beds) + ' bedroom':20}{'$' + format(now['median'], ','):>9}{psf:>8}  {change(yoy)}"
                  f"   {spark(idx['value']) if idx else ''}{thin}")
    neighborhoods(d)
    idx = d["segments"][f"{analysis.SCV}|0"]["index"]
    if idx and idx["yoy"]:
        y = idx["yoy"]
        print(f"\n{B}Bottom line:{X} Santa Clarita asking rents {y['pct']:+.1f}% year over year "
              f"(likely {y['lo']:+.1f}% to {y['hi']:+.1f}%). Direction: {idx['direction']}.")
    p = d["postings"]
    print(f"Last 90 days, same post repriced: {p['cuts']} cuts, {p['raises']} raises.")
    if d["buildings"]:
        print(f"\n{B}Buildings, same floorplans vs a year ago{X}")
        for b in d["buildings"]:
            print(f"  {b['building'][:30]:30} {b['community'][:16]:16} {change(b['change'])}")


def main():
    ap = argparse.ArgumentParser(description="Santa Clarita Valley rent market report")
    ap.add_argument("--offline", action="store_true", help="skip email download, use cached emails")
    ap.add_argument("--no-open", action="store_true", help="do not open the report in a browser")
    ap.add_argument("--email", action="store_true", help="send the report to everyone in data/recipients.txt")
    ap.add_argument("--email-test", action="store_true", help="send the report to yourself only")
    ap.add_argument("--scheduled", action="store_true", help="send only if two weeks have passed (used by launchd)")
    args = ap.parse_args()

    sending = args.email or args.email_test or args.scheduled
    if sending and args.offline:
        ap.error("emailing always fetches fresh mail; drop --offline")
    if args.scheduled and not emailer.due():
        return

    if not args.offline:
        try:
            print(f"Downloaded {fetch.fetch()} new emails")
        except (OSError, fetch.imaplib.IMAP4.error) as exc:
            if sending:  # never mail out stale numbers; the scheduler retries tomorrow
                sys.exit(f"Could not fetch mail ({exc}). Nothing was sent.")
            print(f"{RED}Could not fetch mail ({exc}). Using cached emails.{X}")
    count, errors = store.build()
    print(f"Parsed {count} emails" + (f", {RED}{len(errors)} failed: {errors[0]}{X}" if errors else ""))

    data = analysis.analyze()
    data["warnings"] = store.health()
    payload = json.dumps(data).replace("<", "\\u003c")  # listing text must not close the script tag
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text((HERE / "template.html").read_text().replace("/*DATA*/null", payload))
    summary(data)
    for w in data["warnings"]:
        print(f"\n⚠️  {RED}{B}{w}{X}")
    print(f"\nReport: {REPORT}")
    if sending:
        count = emailer.send(data, REPORT, test=args.email_test)
        if not args.email_test:
            emailer.mark_sent()
        print(f"Emailed the report to {count} recipient(s).")
    if not args.no_open and not args.scheduled:
        subprocess.run(["open", str(REPORT)], check=False)


if __name__ == "__main__":
    main()
