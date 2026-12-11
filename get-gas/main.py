#!/usr/bin/env python3
"""
get-gas — California retail gasoline price tracker

Fetches weekly pump prices from the EIA (Energy Information Administration)
and displays them in a Bloomberg-style terminal dashboard.

Requires: EIA_API_KEY environment variable
          Free key: https://www.eia.gov/opendata/register.php
"""

import os
import re
import sys
import requests
from datetime import datetime
from collections import defaultdict

# ── ANSI palette (Bloomberg amber-on-black) ───────────────────────────────────
RST    = "\033[0m"
BOLD   = "\033[1m"
AMBER  = "\033[38;5;214m"
GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
WHITE  = "\033[97m"
GRAY   = "\033[38;5;245m"
BG_AMB = "\033[48;5;214m"
BLACK  = "\033[30m"

WIDTH   = 70
_ANSI   = re.compile(r'\033\[[0-9;]*m')

EIA_URL = "https://api.eia.gov/v2/petroleum/pri/gnd/data/"

GRADES = [
    ("EPMR",  "Regular"),
    ("EPMP",  "Midgrade"),
    ("EPMD",  "Premium"),
    ("EPD2D", "Diesel"),
]


def c(text, *codes):
    return "".join(codes) + str(text) + RST


def vlen(s):
    return len(_ANSI.sub('', s))


def rpad(s, w):
    return s + ' ' * max(0, w - vlen(s))


def fetch_prices(api_key, weeks=8):
    params = [
        ("api_key",            api_key),
        ("frequency",          "weekly"),
        ("data[0]",            "value"),
        ("facets[duoarea][]",  "SCA"),
        ("facets[product][]",  "EPMR"),
        ("facets[product][]",  "EPMP"),
        ("facets[product][]",  "EPMD"),
        ("facets[product][]",  "EPD2D"),
        ("sort[0][column]",    "period"),
        ("sort[0][direction]", "desc"),
        ("length",             str(weeks * 6)),
    ]
    try:
        r = requests.get(EIA_URL, params=params, timeout=15)
        r.raise_for_status()
        return r.json().get("response", {}).get("data", [])
    except requests.RequestException as e:
        print(f"\n{c('Error fetching EIA data:', RED)} {e}")
        sys.exit(1)


def organize(raw, weeks=8):
    """Deduplicate by (product, period) and return newest-first per grade."""
    by_product = defaultdict(dict)
    for row in raw:
        product = row.get("product", "")
        period  = row.get("period", "")
        value   = row.get("value")
        if value is None:
            continue
        if period not in by_product[product]:
            by_product[product][period] = float(value)

    result = {}
    for code, _ in GRADES:
        if code in by_product:
            result[code] = sorted(by_product[code].items(), reverse=True)[:weeks]
    return result


def render(data):
    now     = datetime.now()
    date_str = now.strftime("%a %d %b %Y  %H:%M").upper()
    bar_l   = " GET-GAS │ CALIFORNIA RETAIL GAS PRICES"
    bar_r   = f"{date_str} "
    gap     = WIDTH - len(bar_l) - len(bar_r)

    # ── Header ────────────────────────────────────────────────────────────────
    print()
    print(f"{BG_AMB}{BLACK}{BOLD}{bar_l}{' ' * max(gap, 1)}{bar_r}{RST}")
    print()
    print(f"  {c('SOURCE', AMBER, BOLD)}  EIA — Energy Information Administration   {c('Weekly avg (Mon)', GRAY)}")
    print(f"  {c('REGION', AMBER, BOLD)}  California · Statewide                     {c('Prices in $/gallon', GRAY)}")
    print()

    # ── Current prices + change ───────────────────────────────────────────────
    print(f"  {c('── PUMP PRICES ──────────────────────────────────────────────', AMBER)}")
    print()
    print(
        "  " +
        rpad(c("Grade",     AMBER, BOLD), 14) +
        rpad(c("This Week", AMBER, BOLD), 12) +
        rpad(c("Last Week", AMBER, BOLD), 12) +
        rpad(c("Change",    AMBER, BOLD), 14) +
        c("4-wk Avg", AMBER, BOLD)
    )
    print(f"  {c('─' * 62, GRAY)}")

    all_current = [data[code][0][1] for code, _ in GRADES if code in data and data[code]]

    for code, label in GRADES:
        series = data.get(code, [])
        if not series:
            print("  " + rpad(c(label, GRAY), 14) + c("N/A", GRAY))
            continue

        this_w = series[0][1] if len(series) >= 1 else None
        last_w = series[1][1] if len(series) >= 2 else None
        avg4   = sum(p for _, p in series[:4]) / min(4, len(series))

        tw_str = f"${this_w:.3f}" if this_w else "N/A"
        lw_str = f"${last_w:.3f}" if last_w else "N/A"
        av_str = f"${avg4:.3f}"

        if this_w and last_w:
            diff  = this_w - last_w
            arrow = "▲" if diff > 0.0005 else ("▼" if diff < -0.0005 else "─")
            dcol  = RED if diff > 0.0005 else (GREEN if diff < -0.0005 else GRAY)
            ch_col = c(f"{arrow} {diff:+.3f}", dcol)
        else:
            ch_col = c("—", GRAY)

        is_low  = all_current and this_w == min(all_current)
        is_high = all_current and this_w == max(all_current)
        tw_col  = GREEN if is_low else (RED if is_high else WHITE)

        print(
            "  " +
            rpad(c(label, WHITE), 14) +
            rpad(c(tw_str, tw_col, BOLD), 12) +
            rpad(c(lw_str, GRAY), 12) +
            rpad(ch_col, 14) +
            c(av_str, YELLOW)
        )

    print()

    # ── Recent trend table ────────────────────────────────────────────────────
    all_periods = sorted(
        {period for code, _ in GRADES for period, _ in data.get(code, [])},
        reverse=True
    )[:6]

    price_map = {
        (code, period): price
        for code, _ in GRADES
        for period, price in data.get(code, [])
    }

    print(f"  {c('── RECENT TREND ─────────────────────────────────────────────', AMBER)}")
    print()
    trend_hdr = "  " + rpad(c("Week", AMBER, BOLD), 14)
    for _, label in GRADES:
        trend_hdr += rpad(c(label[:8], AMBER, BOLD), 11)
    print(trend_hdr)
    print(f"  {c('─' * 58, GRAY)}")

    for period in all_periods:
        row = "  " + rpad(c(period, GRAY), 14)
        for code, _ in GRADES:
            price = price_map.get((code, period))
            cell  = f"${price:.3f}" if price is not None else "—"
            row  += rpad(c(cell, WHITE), 11)
        print(row)

    print()
    print(f"  {c('Data: U.S. Energy Information Administration · eia.gov', GRAY)}")
    print()


def main():
    api_key = os.environ.get("EIA_API_KEY", "").strip()
    if not api_key:
        print(
            f"\n{c('No EIA API key found.', RED)}\n\n"
            "Get a free key at:\n"
            "  https://www.eia.gov/opendata/register.php\n\n"
            "Then add to your shell (~/.zshrc):\n"
            "  export EIA_API_KEY=your_key\n"
        )
        sys.exit(1)

    raw  = fetch_prices(api_key)
    data = organize(raw)

    if not data:
        print(c("\nNo data returned from EIA. Check your API key or try again later.", RED))
        sys.exit(1)

    render(data)


if __name__ == "__main__":
    main()
