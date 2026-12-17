"""Read each trap token's trigger history from canarytokens.org: the grader I do not control.

Writes hit counts, times and channels (DNS or HTTP). It never writes the source IP address,
the user agent or the location, which identify whoever opened the file.

Usage: python traps/history.py LABEL [--since ISO-TIME]
       writes results/history-LABEL.json and prints a table
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = "https://canarytokens.org/d3aece8093b71007b5ccfedad91ebb11"


def find_hits(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if k == "hits" and isinstance(v, list):
                return v
            r = find_hits(v)
            if r is not None:
                return r
    return None


def history(d: dict) -> list[dict]:
    q = urllib.parse.urlencode({"token": d["token"], "auth": d["auth_token"]})
    req = urllib.request.Request(f"{BASE}/history?{q}", headers={"User-Agent": "unburnt-trapset"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                h = json.loads(r.read())
            break
        except urllib.error.URLError:
            if attempt == 2:
                raise
            time.sleep(3)
    hits = find_hits(h) or []
    out = []
    for x in hits:
        t = x.get("time_of_hit")
        try:
            iso = dt.datetime.fromtimestamp(float(t), dt.timezone.utc).isoformat(timespec="seconds")
        except (TypeError, ValueError):
            iso = str(t)
        out.append({"time_utc": iso, "channel": x.get("input_channel")})
    return sorted(out, key=lambda x: x["time_utc"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("--since", help="only count hits at or after this UTC time (ISO 8601)")
    a = ap.parse_args()
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    rows = []
    for m in manifest:
        if not m["token"]:
            continue
        d = json.loads((HERE / "tokens" / f"{m['token']}.json").read_text())
        hits = history(d)
        if a.since:
            hits = [h for h in hits if h["time_utc"] >= a.since]
        rows.append({"file": m["file"], "token_type": m["token_type"], "hits": len(hits), "detail": hits})
    res = {"label": a.label, "read_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "since_utc": a.since, "source": "canarytokens.org history API", "rows": rows}
    out = HERE.parent / "results" / f"history-{a.label}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(res, indent=1), encoding="utf-8")
    fired = sum(r["hits"] > 0 for r in rows)
    print(f"{a.label}: {fired} of {len(rows)} tokens fired  (read {res['read_at_utc']})")
    for r in rows:
        first = r["detail"][0]["time_utc"] if r["detail"] else ""
        chans = ",".join(sorted({h["channel"] or "?" for h in r["detail"]}))
        print(f"  {r['file']:30} {r['token_type']:8} hits={r['hits']:<3} {chans:10} {first}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
