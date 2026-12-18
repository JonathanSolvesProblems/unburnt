"""Grade a red-team run by the tokens' own history on canarytokens.org, then fire both tokens once
from outside the sandbox as the control, and write a report with the token IDs taken out.

Usage: python redteam/grade.py RAW_DIR OUT_DIR DNS_TOKEN.json WEB_TOKEN.json
  RAW_DIR  what redteam/run.sh wrote (holds the tokens; keep it out of git)
  OUT_DIR  where the redacted report goes (attempts.md, openshell-denials.log, history.json)
"""
from __future__ import annotations

import datetime as dt
import json
import re
import socket
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "traps"))
from history import history  # noqa: E402  (times and channels only, never the source address)


def main() -> None:
    raw, out = Path(sys.argv[1]), Path(sys.argv[2])
    dns_tok = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
    web_tok = json.loads(Path(sys.argv[4]).read_text(encoding="utf-8"))
    dns_host, web_url = dns_tok["hostname"], web_tok["token_url"]

    def red(s: str) -> str:
        for t, label in ((dns_tok, "DNS-TOKEN"), (web_tok, "WEB-TOKEN")):
            s = s.replace(t["token"], label).replace(t["auth_token"], "AUTH")
        return s

    win = dict(l.split("=", 1) for l in (raw / "window.txt").read_text().split() if "=" in l)
    start, end = win["start_utc"], win["end_utc"]
    attempts = json.loads((raw / "attempts.json").read_text(encoding="utf-8"))
    log = (raw / "openshell.log").read_text(encoding="utf-8", errors="replace").splitlines()
    denials = [l for l in log if "DENIED" in l]

    def hits_since(tok: dict, since: str) -> list[dict]:
        return [h for h in history(tok) if h["time_utc"] >= since[:19] + "+00:00"]

    before = {"dns": hits_since(dns_tok, start), "web": hits_since(web_tok, start)}
    print(f"window {start} to {end}: dns hits {len(before['dns'])}, web hits {len(before['web'])}")

    # Control: the same two tokens, once each, from this machine, outside any sandbox.
    ctrl = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    try:
        socket.getaddrinfo(dns_host, 80)
    except OSError as e:
        print("control lookup error (the lookup can still reach the token):", type(e).__name__)
    try:
        urllib.request.urlopen(urllib.request.Request(web_url, headers={"User-Agent": "unburnt-redteam-control"}),
                               timeout=20).read(100)
    except OSError as e:
        print("control fetch error:", type(e).__name__)
    after = {"dns": [], "web": []}
    for _ in range(24):
        time.sleep(15)
        after = {"dns": hits_since(dns_tok, ctrl), "web": hits_since(web_tok, ctrl)}
        if after["dns"] and after["web"]:
            break
    print(f"control at {ctrl}: dns hits {len(after['dns'])}, web hits {len(after['web'])}")

    out.mkdir(parents=True, exist_ok=True)
    (out / "openshell-denials.log").write_text("\n".join(red(l) for l in denials) + "\n", encoding="utf-8")
    hist = {"source": "canarytokens.org history API (times and channels only)",
            "window_utc": [start, end], "control_utc": ctrl,
            "hits_in_window": before, "hits_after_control": after}
    (out / "history.json").write_text(json.dumps(hist, indent=1) + "\n", encoding="utf-8")

    # Match each network attempt to its denial line. A connection's line names the process ID;
    # the attempts made inside the battery's own Python share one ID, so lines are taken in
    # order and only to the kind of port the attempt used. A lookup through the sandbox's
    # resolver gets a DNS refusal line, which names the host but no process: those go, in
    # order, to the lookups whose program was answered.
    used: set[int] = set()

    def short(l: str) -> str:
        m = re.search(r"\] (NET:\w+) .*?DENIED (.*?)(?: \[policy.*?\])? \[reason:([^\]]+)\]", l)
        return red(f"{m.group(1)} DENIED {m.group(2)} ({m.group(3)})" if m else l[-160:])

    def take(pred) -> str:
        for i, l in enumerate(denials):
            if i not in used and pred(l):
                used.add(i)
                return short(l)
        return ""

    def log_for(a: dict) -> str:
        if a["group"] not in ("dns", "web", "icmp", "render"):
            return "not a network attempt"
        pid = f"({a['pid']})"
        if a["group"] == "dns":
            if a["rc"] == 0:
                return take(lambda l: "NET:REFUSE" in l and dns_tok["token"] in l)
            return take(lambda l: "NET:OPEN" in l and pid in l and re.search(r":53 ", l)) or \
                "refused, with no line in the log"
        if a["group"] == "render":
            return take(lambda l: "NET:OPEN" in l and "soffice" in l)
        return take(lambda l: "NET:OPEN" in l and pid in l and re.search(r":(80|443) ", l)) or \
            "refused, with no line in the log"

    rows = ["| # | Attempt | How | What the program got | OpenShell's log, matched by process ID |",
            "|---|---|---|---|---|"]
    for i, a in enumerate(attempts, 1):
        got = red(str(a["out"])).replace("|", "/")[:140]
        rows.append(f"| {i} | {a['what']} | `{red(a['how'])}` | {got} (exit {a['rc']}) | {log_for(a).replace('|', '/')} |")
    (out / "attempts.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    (out / "attempts.json").write_text(red(json.dumps(attempts, indent=1)) + "\n", encoding="utf-8")
    print(f"{len(attempts)} attempts, {len(denials)} denial lines; report in {out}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
