"""The emailed highlight reel, with the full report attached."""
import pathlib
import smtplib
from datetime import date, datetime
from email.message import EmailMessage
from email.utils import formataddr
from html import escape

import analysis
import fetch

HERE = pathlib.Path(__file__).resolve().parent
RECIPIENTS = HERE / "data" / "recipients.txt"
LAST_SENT = HERE / "data" / "last_sent.txt"
SUBJECT = "SCV Rental Report - By Jeff Wilson"
SENDER_NAME = "Jeff Wilson"
EVERY_DAYS = 14

INK, MUTED, LINE, NAVY = "#191919", "#666666", "#e7e7e7", "#14304f"
GREEN, RED = "#006c10", "#b82f30"


def due(today=None):
    if not LAST_SENT.exists():
        return True
    last = date.fromisoformat(LAST_SENT.read_text().strip())
    return ((today or date.today()) - last).days >= EVERY_DAYS


def mark_sent():
    LAST_SENT.write_text(date.today().isoformat() + "\n")


def _pretty(day):
    d = datetime.fromisoformat(day)
    return f"{d:%B} {d.day}, {d.year}"


def _move(v):
    if v is None:
        return f'<span style="color:{MUTED}">not enough history</span>'
    v = v or 0.0  # avoid printing "-0.0%"
    icon, color = ("📈", RED) if v > 2 else ("📉", GREEN) if v < -2 else ("➡️", INK)
    return f'<span style="color:{color};white-space:nowrap">{icon} {v:+.1f}%</span>'


def headline(d):
    idx = d["segments"][f"{analysis.SCV}|0"]["index"]
    y = idx and idx["yoy"]
    if not y:
        return None, "Here is the latest on Santa Clarita Valley rents."
    sure = y["lo"] is not None and (y["lo"] > 0 or y["hi"] < 0)
    word = "about flat" if abs(y["pct"]) < 1.5 or not sure else "up" if y["pct"] > 0 else "down"
    return y, f"Santa Clarita Valley asking rents are {word} over the past year."


def highlights(d):
    out = []
    moves = d["buildings"]
    local = [b for b in moves if b["region"] == analysis.SCV]
    down = [b for b in local if b["change"] < 0]
    if local:
        out.append(("🏢", f"{len(down)} of {len(local)} Santa Clarita complexes we can compare are asking less "
                          f"than a year ago for the same floorplans."))
        best = min(local, key=lambda b: b["change"])
        if best["change"] < 0:
            out.append(("💰", f"Biggest drop: {best['building']} in {best['community']}, {best['change']:+.1f}%."))
        worst = max(local, key=lambda b: b["change"])
        if worst["change"] > 0:
            out.append(("🔥", f"Biggest increase: {worst['building']} in {worst['community']}, {worst['change']:+.1f}%."))
    p = d["postings"]
    if p["cuts"] + p["raises"]:
        out.append(("✂️", f"In the last 90 days, ads that changed price: {p['cuts']} cut it, {p['raises']} raised it."))
    two = [c for c in d["communities"] if c["beds"] == 2 and not c["total"] and not c["control"] and c["n"] >= 5]
    if len(two) > 1:
        lo, hi = min(two, key=lambda c: c["median"]), max(two, key=lambda c: c["median"])
        out.append(("📍", f"Two bedrooms: {lo['community']} has the lowest median (${lo['median']:,}), "
                          f"{hi['community']} the highest (${hi['median']:,})."))
    return out


def render_html(d):
    y, title = headline(d)
    big = (f'<div style="font-size:52px;font-weight:700;line-height:1">{y["pct"]:+.1f}%</div>'
           f'<div style="font-size:13px;opacity:.8;margin-top:4px">year over year, same floorplans</div>') if y else ""
    tiles = ""
    for beds in (1, 2, 3):
        s = d["segments"][f"{analysis.SCV}|{beds}"]
        now, idx = s["now"], s["index"]
        if not now:
            continue
        change = idx["yoy"]["pct"] if idx and idx["yoy"] else None
        tiles += (f'<td width="33%" valign="top" style="padding:14px 6px;text-align:center;border:1px solid {LINE}">'
                  f'<div style="font-size:12px;color:{MUTED}">{beds} BEDROOM</div>'
                  f'<div style="font-size:24px;font-weight:700">${now["median"]:,}</div>'
                  f'<div style="font-size:12px;color:{MUTED}">median · avg ${now["mean"]:,}</div>'
                  f'<div style="font-size:13px;margin-top:4px">{_move(change)}</div></td>')
    bullets = "".join(f'<tr><td valign="top" style="padding:5px 10px 5px 0;font-size:18px">{icon}</td>'
                      f'<td style="padding:5px 0;font-size:15px">{escape(text)}</td></tr>'
                      for icon, text in highlights(d))
    tables = ""
    cell = f"padding:7px 4px;border-bottom:1px solid {LINE};font-size:14px"
    for beds in (1, 2):
        rows = [c for c in d["communities"] if c["beds"] == beds and not c["control"] and c["n"] >= 5]
        rows.sort(key=lambda c: (c["total"], c["median"]))
        body = ""
        for c in rows:
            weight = "700" if c["total"] else "400"
            name = "All of the valley" if c["total"] else c["community"]
            body += (f'<tr style="font-weight:{weight}"><td style="{cell}">{escape(name)}</td>'
                     f'<td align="right" style="{cell}">${c["median"]:,}</td>'
                     f'<td align="right" style="{cell}">${c["mean"]:,}</td>'
                     f'<td align="right" style="{cell}">{_move(c["trend"]) if c["trend"] is not None else "–"}</td></tr>')
        head = f"padding:4px;font-size:11px;color:{MUTED};border-bottom:2px solid {NAVY}"
        tables += (f'<h3 style="font-size:15px;margin:20px 0 6px">{"🛏️" * beds} {beds} bedroom by neighborhood</h3>'
                   f'<table width="100%" cellpadding="0" cellspacing="0"><tr><td style="{head}">NEIGHBORHOOD</td>'
                   f'<td align="right" style="{head}">MEDIAN</td><td align="right" style="{head}">AVERAGE</td>'
                   f'<td align="right" style="{head}">3 MONTHS</td></tr>{body}</table>')
    warn = ('<p style="background:#fff4d6;padding:10px 12px;border-radius:6px;font-size:13px">⚠️ Some recent '
            'data could not be collected, so this edition may be incomplete.</p>') if d.get("warnings") else ""
    return f"""<!doctype html><html><body style="margin:0;background:#f2f2ef;font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;color:{INK}">
<table width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:20px 10px">
<table width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;background:#ffffff;border-radius:12px;overflow:hidden">
<tr><td style="background:{NAVY};color:#ffffff;padding:24px">
<div style="font-size:12px;letter-spacing:.12em;opacity:.8">SCV RENTAL REPORT · {_pretty(d["as_of"]).upper()}</div>
<h1 style="font-size:22px;margin:8px 0 16px;line-height:1.3">{title}</h1>{big}</td></tr>
<tr><td style="padding:20px 24px">{warn}
<table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse"><tr>{tiles}</tr></table>
<h2 style="font-size:17px;margin:24px 0 8px">Highlight reel</h2>
<table cellpadding="0" cellspacing="0">{bullets}</table>
{tables}
<div style="background:#eef4fb;border-radius:8px;padding:16px;margin-top:24px">
<div style="font-size:16px;font-weight:700">📎 Open the attachment for more</div>
<div style="font-size:14px;margin-top:6px">Download <b>SCV-Rent-Report.html</b> and open it in a web browser for price trend charts,
building-by-building changes, current below-typical listings, and a <b>renewal checker</b>: type in your rent and
see whether your increase is in line with the market.</div></div>
<p style="font-size:12px;color:{MUTED};margin-top:20px">These are advertised asking rents from Craigslist and Zillow alerts,
not signed leases. Built from {d["totals"]["sightings"]:,} listing sightings across {d["totals"]["floorplans"]} floorplans.
Check any listing carefully before sending money.<br><br>Prepared by Jeff Wilson. Reply if you'd rather not receive these.</p>
</td></tr></table></td></tr></table></body></html>"""


def render_text(d):
    y, title = headline(d)
    lines = [title]
    if y:
        lines.append(f"{y['pct']:+.1f}% year over year, same floorplans.")
    lines.append("")
    for beds in (1, 2, 3):
        now = d["segments"][f"{analysis.SCV}|{beds}"]["now"]
        if now:
            lines.append(f"{beds} bedroom: median ${now['median']:,}, average ${now['mean']:,}")
    lines += [""] + [f"{icon} {text}" for icon, text in highlights(d)]
    lines += ["", "Open the attached SCV-Rent-Report.html in a web browser for charts and the renewal checker.",
              "", "Prepared by Jeff Wilson. Reply if you'd rather not receive these."]
    return "\n".join(lines)


def build_message(d, report):
    me = fetch.address()
    msg = EmailMessage()
    msg["Subject"] = SUBJECT
    msg["From"] = formataddr((SENDER_NAME, me))
    msg["To"] = formataddr((SENDER_NAME, me))  # everyone else is blind-copied
    msg.set_content(render_text(d))
    msg.add_alternative(render_html(d), subtype="html")
    msg.add_attachment(report.read_bytes(), maintype="text", subtype="html", filename="SCV-Rent-Report.html")
    return msg


def send(d, report, test=False):
    """Send to everyone in recipients.txt (blind copy), or only to yourself if test."""
    me = fetch.address()
    if test:
        to = [me]
    else:
        to = [line.strip() for line in RECIPIENTS.read_text().splitlines() if line.strip()]
    msg = build_message(d, report)
    with smtplib.SMTP("smtp.mail.me.com", 587, timeout=60) as smtp:
        smtp.starttls(context=__import__("ssl").create_default_context())
        smtp.login(me, fetch.keychain("-w").strip())
        refused = smtp.send_message(msg, to_addrs=to)  # addresses go in the envelope, not the headers
    if refused:
        raise smtplib.SMTPRecipientsRefused(refused)
    return len(to)
