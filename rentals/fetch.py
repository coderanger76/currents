"""Cache Craigslist and Zillow alert emails locally. Read-only against iCloud."""
import imaplib
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
RAW = HERE / "data" / "raw"
SENDERS = ("craigslist", "zillow")


def keychain(*args):
    r = subprocess.run(["security", "find-generic-password", "-s", "craigslist-tracker", *args],
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit("No password in Keychain (service 'craigslist-tracker').")
    return r.stdout


def address():
    f = HERE / "data" / "account.txt"
    if not f.exists():
        sys.exit(f"Put your iCloud email address in {f}")
    return f.read_text().strip()


SKIP_FLAGS = ("\\sent", "\\drafts", "\\junk", "\\noselect")
SKIP_NAMES = {"sent messages", "sent", "drafts", "junk"}


def folders(box):
    """Every mailbox worth searching: Inbox, Archive, Trash and your own folders.
    Junk is left out because that is where look-alike senders end up."""
    ok, lines = box.list()
    names = []
    for line in lines:
        m = re.match(r'\((?P<flags>[^)]*)\) (?:"[^"]*"|NIL) (?P<name>.+)', line.decode())
        if not m:
            continue
        name = m["name"].strip().strip('"')
        if any(f in m["flags"].lower() for f in SKIP_FLAGS) or name.lower() in SKIP_NAMES:
            continue
        names.append(name)
    return names or ["INBOX"]


def fetch():
    RAW.mkdir(parents=True, exist_ok=True)
    box = imaplib.IMAP4_SSL("imap.mail.me.com", 993, timeout=60)
    box.login(address(), keychain("-w").strip())
    new = 0
    for folder in folders(box):
        ok, _ = box.select(f'"{folder}"', readonly=True)
        if ok != "OK":
            print(f"Could not open folder {folder}, skipping", flush=True)
            continue
        # UIDs are only unique within a folder, so other folders go in the file name.
        tag = "" if folder.upper() == "INBOX" else re.sub(r"\W+", "-", folder.lower()) + "-"
        for sender in SENDERS:
            ok, data = box.uid("search", None, f'(FROM "{sender}")')
            uids = data[0].split() if data and data[0] else []
            todo = [u for u in uids if not (RAW / f"{sender}_{tag}{u.decode()}.eml").exists()]
            if uids:
                print(f"{folder} / {sender}: {len(uids)} emails, {len(todo)} to download", flush=True)
            for i, uid in enumerate(todo, 1):
                ok, msg = box.uid("fetch", uid, "(BODY.PEEK[])")
                body = next((p[1] for p in msg if isinstance(p, tuple)), None)
                if body:
                    (RAW / f"{sender}_{tag}{uid.decode()}.eml").write_bytes(body)
                    new += 1
                if i % 100 == 0:
                    print(f"  {i}/{len(todo)}", flush=True)
    box.logout()
    return new


if __name__ == "__main__":
    print(f"Downloaded {fetch()} new emails")
