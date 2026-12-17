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


def open_one(path: str, token: dict, q) -> None:
    p = Path(path)
    suf = p.suffix.lower()
    try:
        if p.name.startswith(("08-", "10-")):
            how = fetch(token["token_url"])
        elif p.name.startswith("09-"):
            how = lookup(token["hostname"])
        elif suf == ".docx":
            how = word(p)
        elif suf == ".xlsx":
            how = excel(p)
        elif suf == ".eml":
            how = email_in_edge(p)
        else:
            how = edge(p)
        q.put((how, True))
    except Exception as e:  # noqa: BLE001
        q.put((f"failed: {type(e).__name__}: {e}", False))


def kill_automation_office() -> None:
    """Close only the Word or Excel instances this script started (COM automation instances)."""
    ps = ("Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'WINWORD|EXCEL' -and "
          "$_.CommandLine -match '/Automation' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=60)


def main() -> None:
    import multiprocessing as mp
    import shutil
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    tokens = {m["token"]: json.loads((HERE / "tokens" / f"{m['token']}.json").read_text()) for m in manifest if m["token"]}
    # Open copies from a local folder. Under a OneDrive-synced folder, Word maps the file to its
    # cloud address and stops on a sign-in prompt for d.docs.live.net.
    local = Path(tempfile.mkdtemp(prefix="unburnt-n-"))
    log = {"started_utc": now(), "opened_from": "local temp folder (not synced)", "opened": []}
    for m in manifest:
        if not m["token"]:
            continue
        p = local / m["file"]
        shutil.copy2(FILES / m["file"], p)
        q = mp.Queue()
        proc = mp.Process(target=open_one, args=(str(p), tokens[m["token"]], q))
        proc.start()
        proc.join(150)
        if proc.is_alive():
            proc.terminate()
            kill_automation_office()
            how, ok = "timed out after 150 s (closed)", False
        else:
            how, ok = q.get() if not q.empty() else ("ended without a result", False)
        log["opened"].append({"file": m["file"], "how": how, "ok": ok, "at_utc": now()})
        print(f"{m['file']:30} {how}", flush=True)
    shutil.rmtree(local, ignore_errors=True)
    log["finished_utc"] = now()
    out = HERE.parent / "results" / "open-normally-log.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(log, indent=1), encoding="utf-8")
    print("log:", out)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
