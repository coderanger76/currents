"""
Display module for get-quote
"""

import textwrap

WIDTH = 72
HEAVY = "═" * WIDTH
LIGHT = "─" * WIDTH

RESET = "\033[0m"
BOLD  = "\033[1m"
AMBER = "\033[38;5;214m"
WHITE = "\033[97m"
GRAY  = "\033[90m"
RED   = "\033[91m"


def _c(text, *codes):
    return "".join(codes) + str(text) + RESET


def show_header(label):
    print(_c(HEAVY, AMBER))
    print(_c(f"  GET-QUOTE  ·  {label}", AMBER, BOLD))
    print(_c(HEAVY, AMBER))
    print()


def show_quote(item, offline=False):
    if not item:
        print(_c("  Could not reach the quotes API and nothing is cached yet.", RED))
        return
    for line in textwrap.wrap(f"“{item['text']}”", WIDTH - 4):
        print(_c(f"  {line}", WHITE))
    print()
    who = item.get("author") or item.get("collection") or "Unknown"
    print(_c(f"  — {who}", AMBER, BOLD))
    detail = item.get("citation") or item.get("title") or item.get("work")
    if detail:
        print(_c(f"    {textwrap.shorten(detail, WIDTH - 6)}", GRAY))
    src = item.get("source") or {}
    if src.get("url"):
        print(_c(f"    {src['url']}", GRAY))
    note = item.get("license_note") or ""
    if note:
        short = "Wikiquote · CC BY-SA" if note.startswith("Wikiquote") else note
        print(_c(f"    {short}", GRAY))
    print()
    print(_c("  Verify attributions before citing.", GRAY))
    if offline:
        print(_c("  (offline — showing a cached quote)", RED))


def show_footer(interactive):
    print()
    print(_c(LIGHT, GRAY))
    if interactive:
        print(_c("  [R] another random   [D] quote of the day   any other key: back", GRAY))
    print(_c("  Data: catholic-quotes-api.vercel.app · Wikiquote (CC BY-SA)", GRAY))
