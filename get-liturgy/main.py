#!/usr/bin/env python3
"""
get-liturgy — Daily Catholic liturgical calendar for the terminal

Shows today's celebrations, rank, liturgical colour, Mass readings and the
week ahead. Data from the Liturgical Calendar API (national calendars).
"""

import sys
import argparse
from datetime import date

from liturgy_api import fetch_range, list_dioceses, LiturgyError
from liturgy_display import LiturgyDisplay
from liturgy_history import closest_first_mass
from liturgy_quote import quote_for


def main():
    parser = argparse.ArgumentParser(
        prog="get-liturgy",
        description="get-liturgy — Catholic liturgical calendar",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  get-liturgy                        # today and the week ahead (US calendar)
  get-liturgy --date 2026-12-25      # look up a specific date
  get-liturgy --nation IT --days 14  # Italian calendar, two weeks
  get-liturgy --diocese boston_us    # a diocesan calendar
  get-liturgy --list-dioceses        # which diocesan calendars exist
  get-liturgy --refresh              # ignore the 7-day local cache
  get-liturgy --no-quote             # hide the quote of the day

data sources: litcal.johnromanodorazio.com · Liturgical Calendar API
              catholic-quotes-api.vercel.app · quote of the day
        """,
    )
    parser.add_argument("--date", metavar="YYYY-MM-DD",
                        help="look up a specific date (default: today)")
    parser.add_argument("--nation", default="US", metavar="CODE",
                        help="national calendar code (default: US)")
    parser.add_argument("--diocese", metavar="ID",
                        help="diocesan calendar id, e.g. boston_us (see --list-dioceses)")
    parser.add_argument("--list-dioceses", action="store_true",
                        help="list available diocesan calendars and exit")
    parser.add_argument("--no-history", action="store_true",
                        help="hide the nearest-first-Mass section")
    parser.add_argument("--no-quote", action="store_true",
                        help="hide the quote of the day")
    parser.add_argument("--days", type=int, default=7, metavar="N",
                        help="days to show, including the first (default: 7)")
    parser.add_argument("--refresh", action="store_true",
                        help="bypass the local cache and re-download")

    args   = parser.parse_args()
    nation = args.nation.upper()

    if args.list_dioceses:
        try:
            dioceses = list_dioceses()
        except LiturgyError as e:
            print(f"Error: {e}.")
            sys.exit(1)
        for d in sorted(dioceses, key=lambda x: (x.get("nation", ""), x.get("diocese", ""))):
            print(f"  {d['calendar_id']:<14} {d.get('nation', ''):<3} {d.get('diocese', '')}")
        return

    if args.diocese:
        kind, code = "diocese", args.diocese.lower()
        label = f"{code} diocesan calendar"
    else:
        kind, code = "nation", nation
        label = f"{nation} national calendar"

    try:
        start = date.fromisoformat(args.date) if args.date else date.today()
    except ValueError:
        print("Error: --date must be YYYY-MM-DD.")
        sys.exit(2)
    if args.days < 1:
        print("Error: --days must be at least 1.")
        sys.exit(2)
    if start.year < 1970:
        print("Error: the API only covers years 1970 and later.")
        sys.exit(2)

    try:
        days = fetch_range(kind, code, start, args.days, args.refresh)
    except LiturgyError as e:
        print(f"Error: {e}.")
        sys.exit(1)

    first, *rest = days.items()
    display = LiturgyDisplay(label)
    display.show_header(first[0], first[1])
    display.show_today(first[1])
    if not args.no_history:
        display.show_history(first[0], closest_first_mass(first[0]))
    if not args.no_quote:
        display.show_quote(*quote_for(first[0]))
    if rest:
        display.show_week_ahead(dict(rest))
    display.show_footer()


if __name__ == "__main__":
    main()
