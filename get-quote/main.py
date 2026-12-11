#!/usr/bin/env python3
"""
get-quote — Catholic quotes for the terminal

Quote of the day or a random quote, from the Catholic Quotes API
(Wikiquote attributed quotations, plus cited primary-text excerpts).
"""

import sys
import argparse

import quote_api
import quote_display as disp


def getch():
    import tty, termios
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        return sys.stdin.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def show(mode, source, interactive):
    if mode == "today":
        item, offline = quote_api.quote_of_day()
        label = "QUOTE OF THE DAY"
    else:
        item, offline = quote_api.random_quote(source)
        label = "RANDOM QUOTE"
    disp.show_header(label)
    disp.show_quote(item, offline)
    disp.show_footer(interactive)


def main():
    parser = argparse.ArgumentParser(
        prog="get-quote",
        description="get-quote — Catholic quotes",
        epilog="examples:\n  get-quote                 # quote of the day (interactive)\n"
               "  get-quote --random        # one random quote\n"
               "  get-quote --random --source catena   # cited primary-text excerpt",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--random", action="store_true", help="start with a random quote")
    parser.add_argument("--source", choices=["wikiquote", "catena", "all"], default="wikiquote")
    args = parser.parse_args()

    interactive = sys.stdin.isatty() and sys.stdout.isatty()
    mode = "random" if args.random else "today"
    show(mode, args.source, interactive)
    if not interactive:
        return

    while True:
        ch = getch().lower()
        if ch == "\x03":
            break
        if ch == "r":
            print("\033[2J\033[H", end="")
            show("random", args.source, interactive)
        elif ch == "d":
            print("\033[2J\033[H", end="")
            show("today", args.source, interactive)
        else:
            break


if __name__ == "__main__":
    main()
