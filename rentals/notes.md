# rentals (v2): renter's market tracker for the Santa Clarita Valley

Replaces `../craigslist_rental_tracker` (v1). Started 2026-12-10.

## Goal
Price trends and market analysis ("Yardi for renters"), ahead of next year's lease
renewal and to share with other renters. Santa Clarita Valley is the study area,
Palmdale is a control. 1-3 bedrooms.

## Run
    ./get-market              # fetch new mail, rebuild, report, open in browser
    ./get-market --offline    # no mail fetch
Report: `report/index.html` (self-contained, can be sent to someone as one file).

## Files
- `fetch.py`      downloads Craigslist + Zillow alert emails to `data/raw/` (read-only IMAP)
- `parsers.py`    one email -> listings
- `store.py`      SQLite `data/rentals.db`, rebuilt from cached mail every run
- `analysis.py`   floorplan-month stats, like-for-like index, building moves
- `template.html` the report; `market.py` fills it in and prints the terminal summary

## Health warnings
`store.health()` warns (terminal + report banner) if recent alert emails parse to zero
listings (site changed its layout) or no alerts arrived in 14 days.

## Secrets
App password lives in macOS Keychain, service `craigslist-tracker`. Email address is
in `data/account.txt`. `data/`, `report/`, `venv/` are gitignored.
Never write a password into a file. v1 did, and it was pushed to the public
`coderanger76/currents` repo; revoked 2026-12-10.

## How the numbers work
- Floorplan = street address (or neighborhood if none) + beds + sqft. Each counts once a month.
- Index: log(rent) = floorplan effect + month effect; 80% range from bootstrapping buildings.
- No direction is claimed with under 5 buildings or under 6 months of history.

## Known limits
- Asking rents only. Craigslist volume is dominated by a few large complexes.
- Craigslist emails carry at most about 25-29 listings, even when the subject says more.
- No Craigslist mail for Aug-Sep 2026.
- Palmdale is very thin (about one complex supplies most of it).
- 3BR history only starts Oct 2026.
- Listing pages are not fetched: both sites restrict automated access.

## Verified 2026-12-10
Craigslist parser against each email's plain-text part: 17,895 exact, 0 wrong, 0 missed.
Headline index agrees with a plain matched-floorplan comparison (-0.8%).
Zillow parsing was spot-checked only.

## Progress as of 2026-12-10
Done:
- Craigslist + Zillow parsing into SQLite, like-for-like index, HTML report and terminal summary.
- Neighborhood tables with median and average, emoji markers, click-to-sort columns.
- Parser health warnings for both sources.
- Biweekly email via launchd (see Email below). Test send worked and the attachment arrived.

Current reading: SCV asking rents about -0.9% year over year (likely -2.7% to +0.8%).
Medians: 1BR $2,212, 2BR $2,675, 3BR $3,200.

Open:
- The emailed HTML attachment will not open in Safari (NSURLErrorDomain -3001). Cause not
  confirmed. On a Mac, try saving it to Downloads and opening it from there.

Paused:
- Hosting the report as a web page with a "View full report" button in the email
  (firstmass.net/rent/ or GitHub Pages). It would make the report public.

## Ideas
- Saved searches for more Palmdale buildings, and 3BR on Zillow.
- Filter suspiciously cheap listings (e.g. a $1,000 1BR).

## Email (added 2026-12-10)
    ./get-market --email-test   # to yourself only
    ./get-market --email        # to everyone in data/recipients.txt (BCC), resets the 14-day clock
- Subject "SCV Rental Report - By Jeff Wilson"; summary in body, full report attached (`emailer.py`).
- Schedule: `~/Library/LaunchAgents/com.jeffrey.scv-rent-report.plist` runs daily at 9:00 and at login
  with `--scheduled`; sends only if 14+ days since `data/last_sent.txt`. Log: `data/schedule.log`.
- If the mail fetch fails, nothing is sent and it retries the next day.
- First scheduled send to all recipients: 2026-12-24.
- Stop it: `launchctl bootout gui/$(id -u)/com.jeffrey.scv-rent-report`
- Fetch searches every mail folder except Sent, Drafts and Junk; duplicates removed by Message-ID.

## GitHub
Lives in `coderanger76/currents` under `rentals/`. On 2026-12-10 the repo was deleted and
recreated with a single clean commit to remove the old leaked password from public history.
Previous history is kept only on this Mac: `~/currents-old-history.bundle` (do not publish it).
