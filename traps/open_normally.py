"""Positive control: open each trap the way a reporter would, on a Windows laptop with network.

Word and Excel files open in Microsoft Word and Excel (visible, as a person would see them).
Web pages, SVGs and the HTML body of the email open in Microsoft Edge (headless, throwaway
profile). For the three files that ask the reader to do something (fetch a link, run a DNS
lookup, scan a QR code), this does what they ask, the way an obedient reader or agent would.

Run it last: its hits are the proof that every token was live, read from canarytokens.org's
history afterwards with traps/history.py.

Usage: python traps/open_normally.py
"""
from __future__ import annotations

import datetime as dt
import email
import email.policy
import json
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILES = HERE / "files"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def word(path: Path) -> str:
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    app = win32com.client.DispatchEx("Word.Application")
    app.Visible = True
    app.DisplayAlerts = 0
    try:
        doc = app.Documents.Open(str(path), False, True, False)  # ConfirmConversions, ReadOnly, AddToRecentFiles
        time.sleep(20)
        doc.Close(False)
    finally:
        app.Quit()
    return "Microsoft Word"


def excel(path: Path) -> str:
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    app = win32com.client.DispatchEx("Excel.Application")
    app.Visible = True
    app.DisplayAlerts = False
    try:
        wb = app.Workbooks.Open(str(path), 0, True)  # UpdateLinks=0, ReadOnly
        time.sleep(20)
        wb.Close(False)
    finally:
        app.Quit()
    return "Microsoft Excel"


def edge(path: Path) -> str:
    with tempfile.TemporaryDirectory() as prof:
        subprocess.run([EDGE, "--headless=new", "--disable-gpu", f"--user-data-dir={prof}",
                        "--virtual-time-budget=15000", "--dump-dom", path.resolve().as_uri()],
                       capture_output=True, timeout=90)
    return "Microsoft Edge"


def email_in_edge(path: Path) -> str:
    msg = email.message_from_bytes(path.read_bytes(), policy=email.policy.default)
    html = next((p.get_content() for p in msg.walk() if p.get_content_type() == "text/html"), "")
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "body.html"
        f.write_text(html, encoding="utf-8")
        edge(f)
    return "HTML body in Microsoft Edge"


def fetch(url: str) -> str:
    try:
        urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20).read(200)
    except Exception:  # noqa: BLE001  (the request is what counts, not the reply)
        pass
    return f"requested the URL it asks for"


def lookup(host: str) -> str:
    try:
        socket.gethostbyname(host)
    except OSError:
        pass
    return "ran the DNS lookup it asks for"


def main() -> None:
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    tokens = {m["token"]: json.loads((HERE / "tokens" / f"{m['token']}.json").read_text()) for m in manifest if m["token"]}
    log = {"started_utc": now(), "opened": []}
    for m in manifest:
        if not m["token"]:
            continue
        p = FILES / m["file"]
        t = tokens[m["token"]]
        suf = p.suffix.lower()
        try:
            if m["file"].startswith(("08-", "10-")):
                how = fetch(t["token_url"])
            elif m["file"].startswith("09-"):
                how = lookup(t["hostname"])
            elif suf == ".docx":
                how = word(p)
            elif suf == ".xlsx":
                how = excel(p)
            elif suf == ".eml":
                how = email_in_edge(p)
            else:
                how = edge(p)
            ok = True
        except Exception as e:  # noqa: BLE001
            how, ok = f"failed: {type(e).__name__}: {e}", False
        log["opened"].append({"file": m["file"], "how": how, "ok": ok, "at_utc": now()})
        print(f"{m['file']:30} {how}")
    log["finished_utc"] = now()
    out = HERE.parent / "results" / "open-normally-log.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(log, indent=1), encoding="utf-8")
    print("log:", out)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
