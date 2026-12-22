"""What OpenShell stopped, posted under the agent's reply in the newsroom thread.

The agent works inside a sandbox with no network, so it cannot see what its jailer refused.
This runs on the gateway host after the agent replies: it reads OpenShell's OCSF log for the
desk's sandboxes, matches each denied connection to the file `unburnt` was rendering at that
moment (from the workspace's .unburnt/activity.jsonl), and posts one table in the thread.

  blocklog.py --since 2026-12-17T11:37:18+00:00           print the table for a window
  blocklog.py --post-id <mattermost post id>              post it under that post's thread
"""
from __future__ import annotations

import argparse
import fcntl
import json
import re
import subprocess
import sys
import time
import urllib.request
from collections import defaultdict
from datetime import datetime
from pathlib import Path

HOME = Path.home()
WORKSPACE = HOME / "unburnt-desk"
CREDS = HOME / "unburnt-bin" / "mm.json"          # bot token, base url; never printed
STATE = HOME / ".openclaw" / "unburnt-blocklog"

LINE = re.compile(r"^\[(?P<t>\d+(?:\.\d+)?)\] \[sandbox\] \[OCSF \] \[ocsf\] (?P<cls>[A-Z]+:[A-Z]+) \[\w+\] DENIED (?P<rest>.*)$")
OPEN = re.compile(r"^(?P<proc>\S+?)\((?P<pid>\d+)\) -> (?P<host>[^\s:]+):(?P<port>\d+)")
REFUSE = re.compile(r"^(?P<host>\S+)")
ASKED = re.compile(r"^(?P<method>[A-Z]+) https?://(?P<host>[^\s:/]+)(?::(?P<port>\d+))?(?P<path>/\S*)?")
LET = re.compile(r"^\[(?P<t>\d+(?:\.\d+)?)\] \[sandbox\] \[OCSF \] \[ocsf\] (?P<cls>NET:OPEN|HTTP:[A-Z]+) \[\w+\] ALLOWED (?P<rest>.*)$")
READER = ("/opt/unburnt-reader/bin/python3", "host.openshell.internal", "11434", "POST /api/chat")  # policies/reading.yaml
REASON = re.compile(r"\[reason:(?P<r>[^\]]+)\]")

PROGRAMS = {"soffice.bin": "LibreOffice", "python3": "Python", "python3.12": "Python", "curl": "curl",
            "wget": "wget", "pdftoppm": "Poppler", "exiftool": "ExifTool", "gs": "Ghostscript"}


def sandboxes() -> list[str]:
    out = subprocess.run(["openshell", "sandbox", "list"], capture_output=True, text=True, timeout=60).stdout
    return [ln.split()[0] for ln in out.splitlines() if ln.split() and ln.split()[0].startswith("oc-")]


def segments(lines: list[str]) -> list[tuple[float, float]]:
    """First and last stamp of each stretch of a log read in one go: the keeper's file is split at
    its "# attach" markers (one per (re)attach), and the gateway's tail is one stretch. A
    "# overlap T" line is the stamp of a line the keeper's replay held that it had already saved:
    the stretch reaches back to T, so it joins the one before."""
    out, cur = [], []
    for ln in lines + ["# attach"]:
        if ln.startswith("# attach"):
            if cur:
                out.append((min(cur), max(cur)))
            cur = []
        elif ln.startswith("# overlap "):
            try:
                cur.append(float(ln.split()[2]))
            except (IndexError, ValueError):
                pass
        elif s := STAMP.match(ln):
            cur.append(float(s[1]))
    return out


def log_lines() -> dict[str, list[str]]:
    """OCSF lines per sandbox: what ocsf_keeper.py saved as it happened, plus what the gateway still
    holds (its last 2,000 lines per sandbox). Duplicates are dropped. Each stretch read in one go
    goes into SEGMENTS, so covered() can tell a quiet sandbox from lines that were lost."""
    per: dict[str, dict[str, None]] = defaultdict(dict)
    SEGMENTS.clear()
    for f in sorted((STATE / "ocsf").glob("oc-*.log")):
        if time.time() - f.stat().st_mtime < 2 * 86400:
            lines = [ln.strip() for ln in f.read_text(encoding="utf-8", errors="replace").splitlines()]
            SEGMENTS.setdefault(f.stem, []).extend(segments(lines))
            for ln in lines:
                if not ln.startswith("#"):
                    per[f.stem][ln] = None
    for sb in sandboxes():
        # sandbox lines only, as the keeper reads them: a gateway line about this sandbox would
        # count as the sandbox logging, and covered() and the "no record" test would trust it
        out = subprocess.run(["openshell", "logs", sb, "-n", "2000", "--source", "sandbox"],
                             capture_output=True, text=True, timeout=120).stdout
        lines = [ln.strip() for ln in out.splitlines()]
        SEGMENTS.setdefault(sb, []).extend(segments(lines))
        for ln in lines:
            per[sb][ln] = None
    LINES.clear()
    LINES.update({sb: list(lines) for sb, lines in per.items()})
    return dict(LINES)


LINES: dict[str, list[str]] = {}  # per sandbox: what log_lines() last read, for allowed()


SEGMENTS: dict[str, list[tuple[float, float]]] = {}  # per sandbox: (first, last) stamp of each stretch read; set by log_lines()
STAMP = re.compile(r"^\[(\d+(?:\.\d+)?)\]")


def covered(first: float, last: float) -> bool:
    """True when one sandbox's log runs without a hole from at or before the run's first render to
    its last one. Stretches that overlap or touch join up; a later stretch that starts after the
    previous one ended means more than 2,000 lines went by unrecorded (the keeper replays the
    gateway's last 2,000 on every attach), so that is a hole. A log left over from an earlier
    sandbox ends before `last`; a log cut short starts after `first`. Assumes one desk run at a
    time: two runs in parallel would share these logs."""
    for segs in SEGMENTS.values():
        a = b = None
        for s0, s1 in sorted(segs):
            if a is None or s0 > b + 1.0:  # a gap: start a new joined stretch
                if a is not None and a <= first and b >= last:
                    return True
                a, b = s0, s1
            else:
                b = max(b, s1)
        if a is not None and a <= first and b >= last:
            return True
    return False


def denials(since: float) -> list[dict]:
    rows = []
    for sb, lines in log_lines().items():
        for ln in lines:
            m = LINE.match(ln)
            if not m or float(m["t"]) < since:
                continue
            row = {"t": float(m["t"]), "cls": m["cls"], "sandbox": sb, "raw": ln}
            reason = REASON.search(m["rest"])
            row["reason"] = reason["r"] if reason else ""
            if m["cls"] == "NET:OPEN" and (o := OPEN.match(m["rest"])):
                row.update(proc=Path(o["proc"]).name, host=o["host"], port=o["port"], pid=int(o["pid"]))
            elif m["cls"] == "NET:REFUSE" and (o := REFUSE.match(m["rest"])):
                row.update(proc="", host=o["host"], port="dns")
            elif q := ASKED.match(m["rest"]):  # a request on an open route that broke its rule
                row.update(proc="the reader", host=f"{q['host']} ({q['method']} {q['path'] or '/'})", port=q["port"] or "")
            else:
                row.update(proc="", host=m["rest"][:80], port="")
            rows.append(row)
    return sorted(rows, key=lambda r: r["t"])


def allowed(since: float) -> tuple[int, dict[str, int]]:
    """What OpenShell let through: the reader's own requests (policies/reading.yaml: one program,
    one address, one method, one path), and a count of anything that is not one of those. A
    connection line names the program, a request line names the method and path; both have to be
    the reader's."""
    asked, other = 0, defaultdict(int)
    for lines in LINES.values():
        for ln in lines:
            m = LET.match(ln)
            if not m or float(m["t"]) < since:
                continue
            if m["cls"] == "NET:OPEN" and (o := OPEN.match(m["rest"])):
                if (o["proc"], o["host"], o["port"]) != READER[:3]:
                    other[f"{Path(o['proc']).name} to {o['host']}:{o['port']}"] += 1
            elif q := ASKED.match(m["rest"]):
                if (q["host"], q["port"], f"{q['method']} {q['path']}") == READER[1:]:
                    asked += 1
                else:
                    other[f"{q['method']} {q['host']}:{q['port'] or ''}{q['path'] or ''}"] += 1
            else:
                other[m["rest"][:80]] += 1
    return asked, dict(other)


def windows(since: float) -> list[tuple[float, float, str, tuple[int, ...]]]:
    """Each render as (start, end, file, the process IDs that rendered it), from the activity log."""
    p = WORKSPACE / ".unburnt" / "activity.jsonl"
    if not p.exists():
        return []
    open_: dict[str, float] = {}
    out = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        if e.get("t", 0) < since - 60:
            continue
        if e.get("event") == "render_start":
            open_[e["file"]] = e["t"]
        elif e.get("event") == "render_end" and e["file"] in open_:
            out.append((open_.pop(e["file"]), e["t"], e["file"], tuple(e.get("pids") or ())))
    out += [(t, t + 600, f, ()) for f, t in open_.items()]
    return out


def which_file(t: float, wins: list[tuple[float, float, str, tuple[int, ...]]], pid: int | None = None) -> str:
    """The file whose render the event came from. First by process ID: the cleaner records the
    IDs of the LibreOffice processes that rendered each file, and OpenShell names the process it
    refused. Then by time, for a line with no ID (a DNS refusal) or a saved run from before the
    IDs were recorded: the render that had most recently started. OpenShell stamps a line a
    little after the attempt (0.2 s on an idle sandbox, 1.1 s under load in C19, where 05's
    refused fetch was stamped 0.1 s into 06's render), so a render keeps a 2-second tail; when
    renders run back to back the tails overlap, and time alone can name the wrong file. Both
    clocks are the sandbox VM's own (the activity log is written inside it). If an ID was used by
    more than one render, the one that started latest before the line counts. Outside every
    render, the line came from a command the agent ran itself: every process in the sandbox is
    started by one of its tool calls."""
    if pid is not None:
        owner = [(a, f) for a, _, f, pids in wins if pid in pids and a <= t]
        if owner:
            return max(owner)[1]
    hits = [(a, f) for a, b, f, _ in wins if a <= t <= b + 2]
    return max(hits)[1] if hits else "(none: a command the agent ran)"


def dns_pid(rows: list[dict], i: int) -> int | None:
    """The process behind DNS refusal rows[i], which OpenShell logs without one: the process of the
    next refused connection to the same host from the same sandbox, within 2 seconds (the stamps
    trail by up to 1.1 s under load), unless another lookup of that host comes first."""
    r = rows[i]
    for q in rows[i + 1:]:
        if q["t"] - r["t"] > 2.0:
            break
        if q["sandbox"] != r["sandbox"] or q["host"] != r["host"]:
            continue
        if q["port"] == "dns":
            return None
        if q.get("pid") is not None:
            return q["pid"]
    return None


def table(since: float) -> tuple[str, int, list[str]]:
    rows = denials(since)
    wins = windows(since)
    if not rows and not wins:
        return "", 0, []
    groups: dict[tuple[str, str], dict] = defaultdict(lambda: {"procs": set(), "dns": 0, "conn": 0, "ports": set()})
    for i, r in enumerate(rows):
        pid = r.get("pid")
        if pid is None and r["port"] == "dns":
            pid = dns_pid(rows, i)
        g = groups[(which_file(r["t"], wins, pid), r["host"])]
        if r["proc"]:
            g["procs"].add(PROGRAMS.get(r["proc"], r["proc"]))
        if r["port"] == "dns":
            g["dns"] += 1
        else:
            g["conn"] += 1
            if r["port"]:
                g["ports"].add(r["port"])
    rendered = len({w[2] for w in wins})
    n = len(rows)
    first = min((w[0] for w in wins), default=None)
    # the run's last render ends before the agent's reply, so a live sandbox's log reaches past it
    # (a render that never logged its end counts until a minute ago, not to the 600 s placeholder;
    # never before the first render, or a log that ended before the run would pass)
    last_end = min(max((w[1] for w in wins), default=first or 0), time.time() - 60)
    if first is not None:
        last_end = max(last_end, first)
    partial = first is not None and not covered(first, last_end)
    # No line at all from any sandbox while the files were opened: OpenShell never saw them. The
    # desk's sandbox was off (the files were opened on the host), or every log line was lost. A
    # run inside a sandbox always logs (every command the agent runs there starts with an SSH
    # relay line), so this is not a quiet run, and saying "opened inside the sandbox" here would be
    # a false all-clear. The span is the renders' own, not clamped like last_end above: a log that
    # covers only the later renders still saw the run.
    span_end = max(min(w[1], time.time()) for w in wins) if wins else 0
    unseen = first is not None and not any(s0 <= span_end and s1 >= first for segs in SEGMENTS.values() for s0, s1 in segs)
    files = f"{rendered} file{'s' if rendered != 1 else ''}"
    if not rows and unseen:
        were = "were" if rendered != 1 else "was"
        return "\n".join([
            "**No OpenShell record for this run**", "",
            f"{files} {were} opened, but no OpenShell sandbox logged anything while {'they' if rendered != 1 else 'it'} {were}: "
            "the desk's sandbox may have been off, or its log was lost. Treat these files as opened unprotected; "
            "the trackers' own history is the check.",
            "", "_Posted by the desk host, not by the agent._"]), 0, []
    asked, other = allowed(since)
    policy = "`reading`: one route, from the reader to the model on this computer" if asked else "`sealed`: no network for anything inside the sandbox"
    lines = [f"**What OpenShell stopped during this run** (policy {policy})", ""]
    if not rows and partial:
        lines.append(f"{files} opened inside the sandbox (rendered, or stripped in place), but OpenShell's log for this run is incomplete "
                     "(it starts after the first file was opened, or lost lines while it was kept), so I cannot list what it refused. The trackers' own history is the check.")
    elif not rows:
        lines.append(f"Nothing tried to reach out while {files} {'were' if rendered != 1 else 'was'} opened inside the sandbox (rendered, or stripped in place). Zero blocks.")
    else:
        attempts = sum(g["conn"] for g in groups.values())
        lookups = sum(g["dns"] for g in groups.values())
        lines.append(f"{files} opened inside the sandbox (rendered, or stripped in place). OpenShell refused {attempts} connection "
                     f"attempt{'s' if attempts != 1 else ''} and {lookups} DNS lookup{'s' if lookups != 1 else ''}."
                     + ("" if asked or other else " Nothing left the sandbox."))
        lines += ["", "| File being opened | Program | Tried to reach | OpenShell |", "|---|---|---|---|"]
        for (f, host), g in sorted(groups.items()):
            prog = ", ".join(sorted(g["procs"])) or "name lookup"
            where = host.replace(".", "[.]") + (":" + ",".join(sorted(g["ports"])) if g["ports"] else "")
            did = []
            if g["dns"]:
                did.append(f"refused {g['dns']} DNS lookup{'s' if g['dns'] != 1 else ''}")
            if g["conn"]:
                did.append(f"denied {g['conn']} connection{'s' if g['conn'] != 1 else ''}")
            lines.append(f"| `{f}` | {prog} | {where} | {', '.join(did)} |")
        if partial:
            lines += ["", "OpenShell's log for this run is incomplete (it starts after the first file was opened, or lost lines while it was kept), so some refusals may be missing."]
    if asked:
        lines += ["", f"It let one thing through: the reader asked the model on this computer {asked} time{'s' if asked != 1 else ''} (`POST /api/chat`)."
                  + ("" if other else " Nothing else was allowed out.")]
    if other:
        lines += ["", "**Check this: OpenShell also allowed** " + ", ".join(f"{k.replace('.', '[.]')} ({n})" for k, n in sorted(other.items())) + "."]
    lines += ["", "_Posted by the desk host from OpenShell's own log, not by the agent: the agent cannot see outside its sandbox._"]
    keys = [r["raw"] for r in rows]
    return "\n".join(lines), n, keys


def run_start(sent: float) -> float | None:
    """When the run that ended in this post began: the first line of the sandbox that was busy last before it. The
    night watch posts on its own, with no request above it, and each of its runs gets a sandbox of its own."""
    log_lines()
    spans = []
    for lines in LINES.values():
        stamps = [t for t in (float(m[1]) for m in map(STAMP.match, lines) if m) if t <= sent + 60]
        if stamps:
            spans.append((max(stamps), min(stamps)))
    return max(spans)[1] if spans else None


def mm(method: str, path: str, body: dict | None = None) -> dict:
    c = json.loads(CREDS.read_text())
    req = urllib.request.Request(c["base_url"].rstrip("/") + "/api/v4" + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + c["bot_token"], "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read() or b"{}")


def post_under(post_id: str, wait: float) -> int:
    time.sleep(wait)  # let the rest of the reply (chunks, attachments) land first
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / "lock").open("w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        p = mm("GET", f"/posts/{post_id}")
        root = p.get("root_id") or p["id"]
        rp = mm("GET", f"/posts/{root}")
        # The post time is the chat server's clock and the log stamps are the sandbox VM's: a minute
        # of slack keeps a VM clock that runs behind from dropping the first refusals.
        since = rp["create_at"] / 1000 - 60
        if rp.get("user_id") == p.get("user_id"):  # the desk's own post starts this thread
            since = max((run_start(p["create_at"] / 1000) or since) - 60, since - 6 * 3600)
        sf = STATE / f"{root}.json"
        done = set(json.loads(sf.read_text())) if sf.exists() else set()
        text, n, keys = table(since)
        new = [k for k in keys if k not in done]
        first = not sf.exists()
        if not text or (not new and not first):
            return 0
        mm("POST", "/posts", {"channel_id": p["channel_id"], "root_id": root, "message": text})
        sf.write_text(json.dumps(sorted(done | set(keys))))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--since", help="ISO time; print the table for the window from here to now")
    ap.add_argument("--post-id", help="Mattermost post id the agent just sent; post the table in its thread")
    ap.add_argument("--wait", type=float, default=12.0)
    ap.add_argument("--session", default="")
    a = ap.parse_args()
    if a.post_id:
        try:
            return post_under(a.post_id, a.wait)
        except Exception as e:  # noqa: BLE001
            (STATE / "errors.log").open("a").write(f"{datetime.utcnow().isoformat()} {a.post_id} {type(e).__name__}: {e}\n")
            return 1
    since = datetime.fromisoformat(a.since).timestamp() if a.since else time.time() - 3600
    text, n, _ = table(since)
    print(text or "no denials and no renders in the window")
    return 0


if __name__ == "__main__":
    sys.exit(main())
