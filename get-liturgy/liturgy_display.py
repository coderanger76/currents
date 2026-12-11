"""
Display and formatting module for get-liturgy
"""

import re
import textwrap

from liturgy_history import entry_url

MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July",
               "August", "September", "October", "November", "December"]

WIDTH = 72
HEAVY = "═" * WIDTH
LIGHT = "─" * WIDTH

# ANSI codes
RESET  = "\033[0m"
BOLD   = "\033[1m"
RED    = "\033[91m"
YELLOW = "\033[93m"
WHITE  = "\033[97m"
GRAY   = "\033[90m"
PURPLE = "\033[35m"
CYAN   = "\033[96m"

# Liturgical colour → (ANSI code, meaning)
LIT_COLOUR = {
    "white":  (WHITE,      "joy & purity"),
    "red":    (RED,        "Holy Spirit & martyrdom"),
    "purple": (PURPLE,     "penance & preparation"),
    "green":  ("\033[32m", "hope & growth"),
    "rose":   ("\033[95m", "joy amid penance"),
}

# API grade number → label
GRADE_LABELS = {
    0: "Weekday",
    1: "Commemoration",
    2: "Optional Memorial",
    3: "Memorial",
    4: "Feast",
    5: "Feast of the Lord",
    6: "Solemnity",
    7: "Highest Solemnity",
}

READING_LABELS = (
    ("first_reading",       "First Reading"),
    ("responsorial_psalm",  "Psalm"),
    ("second_reading",      "Second Reading"),
    ("gospel_acclamation",  "Alleluia"),
    ("gospel",              "Gospel"),
)


def _c(text, code):
    return f"{code}{text}{RESET}"


def is_vigil(ev):
    return bool(ev.get("is_vigil_mass"))


def grade_label(ev):
    if ev["grade"] == 5 and "Sunday" in ev["name"]:
        return "Sunday"
    return GRADE_LABELS.get(ev["grade"], ev.get("grade_lcl", "").title())


def ranked(events):
    """Highest precedence first; vigil Masses sort last."""
    return sorted(events, key=lambda e: (is_vigil(e), -e["grade"]))


def _colour(ev):
    return (ev.get("color") or ["white"])[0]


def _swatch(colour):
    ansi, _ = LIT_COLOUR.get(colour, (GRAY, ""))
    return _c(f"■ {colour.title()}", ansi)


def _ordinal(n):
    if 11 <= n <= 13:
        return f"{n}th"
    return f"{n}{['th','st','nd','rd','th','th','th','th','th','th'][n % 10]}"


def _season_line(ev):
    parts = [ev.get("liturgical_season_lcl", "")]
    if ev.get("liturgical_year"):
        parts.append("Year " + ev["liturgical_year"].split(" ", 1)[-1])
    if ev.get("psalter_week"):
        parts.append(f"Psalter week {ev['psalter_week']}")
    return "  ·  ".join(p for p in parts if p)


SHORT_RANK = {
    0: "Weekday", 1: "Commemoration", 2: "Opt. Memorial", 3: "Memorial",
    4: "Feast", 5: "Feast of Lord", 6: "Solemnity", 7: "Solemnity",
}
WEEKDAY_PREFIX_RE = re.compile(r"^\w+day of the ")

# Week-ahead row: "  Thu Oct 22  ■✠ Opt. Memorial  <name>"
RANK_COL  = 13
NAME_COL  = 2 + 10 + 2 + 3 + RANK_COL + 2          # visible columns before the name
NAME_ROOM = WIDTH - NAME_COL


def _fit(text, room):
    return text if len(text) <= room else text[: room - 1].rstrip() + "…"


def _short_name(name):
    """Drop the weekday prefix (the date column already shows it)."""
    return WEEKDAY_PREFIX_RE.sub("", name).replace("Blessed Virgin Mary", "BVM")


def _section(title):
    print()
    print(_c(f"  {title}", YELLOW + BOLD))
    print(_c(f"  {LIGHT[:-2]}", GRAY))


class LiturgyDisplay:

    def __init__(self, calendar_label):
        self.calendar_label = calendar_label

    def show_header(self, day, events):
        date_str = day.strftime("%A, %B %-d, %Y")
        padding  = WIDTH - len("  LITURGY  ✝") - len(date_str) - 2
        print()
        print(_c(HEAVY, YELLOW))
        print(_c(f"  LITURGY  ✝{' ' * padding}{date_str}", YELLOW))
        if events:
            print(_c(f"  {_season_line(ranked(events)[0])}", GRAY))
        print(_c(HEAVY, YELLOW))

    def show_today(self, events):
        _section("TODAY'S OBSERVANCES")
        if any(e.get("holy_day_of_obligation") and not is_vigil(e) for e in events):
            print(_c("  ✠  HOLY DAY OF OBLIGATION — Mass attendance required", RED + BOLD))
            print()
        if not events:
            print(_c("  No calendar data for this date.", GRAY))
            return

        for i, ev in enumerate(ranked(events)):
            colour = _colour(ev)
            label  = "VIGIL MASS" if is_vigil(ev) else grade_label(ev).upper()
            badge  = f"[{label}]"
            swatch = f"■ {colour.title()}"
            gap    = WIDTH - 2 - len(badge) - len(swatch) - 2
            if i:
                print()
            print(f"  {_c(badge, BOLD)}{' ' * gap}{_swatch(colour)}")
            print(_c(f"  {ev['name']}", WHITE + BOLD))
            if ev.get("common_lcl"):
                print(_c(f"  {_fit(ev['common_lcl'], WIDTH - 4)}", CYAN))
            _, meaning = LIT_COLOUR.get(colour, (GRAY, ""))
            if meaning:
                ansi, _ = LIT_COLOUR[colour]
                print(_c(f"  Liturgical Colour:  {colour.title()} — {meaning}", ansi))
            self._readings(ev)

    def _readings(self, ev):
        readings = ev.get("readings") or {}
        rows = [(lbl, readings[k]) for k, lbl in READING_LABELS if readings.get(k)]
        if not rows:
            return
        print()
        for lbl, ref in rows:
            print(f"  {_c(f'{lbl:<15}', GRAY)}{_fit(ref, WIDTH - 17)}")

    def show_history(self, day, found):
        """found: result of liturgy_history.closest_first_mass, or None."""
        if not found:
            return
        entry, year, month, d, offset = found
        when = f"{MONTH_NAMES[month - 1]} {d}, {year}"
        if offset == 0:
            gap = "this very date"
        else:
            n = abs(offset)
            gap = f"{n} day{'s' if n != 1 else ''} {'earlier' if offset < 0 else 'later'} in the year"
        _section("FIRST MASS NEAREST THIS DATE")
        place = ", ".join(p for p in (entry.get("location"), entry.get("state_territory")) if p)
        print(_c(f"  {_fit(place, WIDTH - 4)}", WHITE + BOLD))
        print(f"  {when}  {_c('(' + gap + ')', GRAY)}")
        priest = (entry.get("priest") or "").split(" — ")[0].strip()
        if priest:
            print(_c(f"  {_fit(priest, WIDTH - 4)}", CYAN))
        url = entry_url(entry)
        if len(url) + 2 > WIDTH:    # drop the scheme rather than wrap past the margin
            url = url.split("://", 1)[-1]
        print(_c(f"  {url}", GRAY))

    def show_quote(self, item, offline=False):
        """item: a Catholic Quotes API record, or None to skip the section."""
        if not item:
            return
        _section("QUOTE OF THE DAY")
        for line in textwrap.wrap(f"“{item['text']}”", WIDTH - 4):
            print(_c(f"  {line}", WHITE))
        who = item.get("author") or item.get("collection") or "Unknown"
        print(_c(f"  — {who}", YELLOW + BOLD))
        detail = item.get("citation") or item.get("title") or item.get("work")
        if detail:
            print(_c(f"    {textwrap.shorten(detail, WIDTH - 6)}", GRAY))
        url = (item.get("source") or {}).get("url", "")
        if url:
            print(_c(f"    {url.split('://', 1)[-1] if len(url) + 6 > WIDTH else url}", GRAY))
        if offline:
            print(_c("    (offline — showing a cached quote)", RED))

    def show_week_ahead(self, week):
        """week: {date: [events]} for the days after today."""
        _section("WEEK AHEAD")

        for day, events in week.items():
            events = [e for e in ranked(events) if not is_vigil(e)]
            if not events:
                continue
            primary  = events[0]
            label    = "Sunday" if grade_label(primary) == "Sunday" else SHORT_RANK.get(primary["grade"], "")
            rank_col = YELLOW if primary["grade"] >= 6 else (CYAN if primary["grade"] >= 3 else GRAY)
            date_str = f"{day.strftime('%a %b')} {day.day:>2}"
            mark     = _c("✠", RED + BOLD) if primary.get("holy_day_of_obligation") else " "
            ansi, _  = LIT_COLOUR.get(_colour(primary), (GRAY, ""))
            name     = _fit(_short_name(primary["name"]), NAME_ROOM)
            print(f"  {_c(date_str, WHITE)}  {_c('■', ansi)}{mark} {_c(f'{label:<{RANK_COL}}', rank_col)}  {name}")
            for extra in events[1:]:
                if extra["grade"] >= 1:
                    print(_c(f"{' ' * NAME_COL}+ {_fit(_short_name(extra['name']), NAME_ROOM - 2)}", GRAY))

    def show_footer(self):
        print()
        print(_c(HEAVY, YELLOW))
        print(_c("  Source: Liturgical Calendar API · litcal.johnromanodorazio.com", GRAY))
        print(_c("  Quotes: catholic-quotes-api.vercel.app · Wikiquote (CC BY-SA)", GRAY))
        print(_c(f"  Roman Rite · {self.calendar_label}", GRAY))
        print(_c(HEAVY, YELLOW))
        print()
