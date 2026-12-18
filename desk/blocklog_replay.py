"""Rebuild the block-log table for a saved run from its activity log and its denial lines.
Usage (Linux or WSL): python3 desk/blocklog_replay.py results/run-C2
(RUN_DIR holds activity.jsonl and the OpenShell lines in ocsf*.log). Writes a scratch copy of the
activity log to RUN_DIR/../_ws, which it removes again."""
import glob
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blocklog  # noqa: E402

run = Path(sys.argv[1])
lines = set()  # a run folder may hold the full log and its DENIED lines: count each line once
segs = {}  # per full log file, as the live block log keeps them per sandbox
for f in glob.glob(str(run / "ocsf*.log")):
    text = open(f, encoding="utf-8").read().splitlines()
    lines |= {l.strip() for l in text if "DENIED" in l}
    if "denials" not in Path(f).name:  # a full log: its stretches say whether it is complete
        segs[Path(f).stem] = blocklog.segments([l.strip() for l in text])


def denials(since):
    blocklog.SEGMENTS.clear()
    # The saved logs' stretches, split at the keeper's "# attach" markers as the live block log
    # splits them. Only the DENIED lines were kept for the earliest runs: the check cannot be made,
    # and the output says so below instead of warning or vouching.
    blocklog.SEGMENTS.update(segs or {"saved": [(0.0, float("inf"))]})
    rows = []
    for ln in lines:
        m = blocklog.LINE.match(ln)
        if not m or float(m["t"]) < since:
            continue
        row = {"t": float(m["t"]), "cls": m["cls"], "sandbox": "saved", "raw": ln}
        if m["cls"] == "NET:OPEN" and (o := blocklog.OPEN.match(m["rest"])):
            row.update(proc=Path(o["proc"]).name, host=o["host"], port=o["port"], pid=int(o["pid"]))
        elif m["cls"] == "NET:REFUSE" and (o := blocklog.REFUSE.match(m["rest"])):
            row.update(proc="", host=o["host"], port="dns")
        else:
            row.update(proc="", host=m["rest"][:80], port="")
        rows.append(row)
    return sorted(rows, key=lambda r: r["t"])


blocklog.denials = denials
blocklog.WORKSPACE = run.parent / "_ws"
activity = (run / "activity.jsonl").read_text()
stamps = [float(m["t"]) for l in lines if (m := blocklog.LINE.match(l))]
events = [json.loads(l)["t"] for l in activity.splitlines() if l.strip().startswith("{")]
if not stamps and not events:
    sys.exit(f"no OpenShell denials and no renders saved in {run}")
# The run starts at the reporter's post (window.txt); without it, at the first render or refusal.
# A minute of slack either way, so every render of the run falls inside the window however long it ran.
win = (run / "window.txt").read_text() if (run / "window.txt").exists() else ""
start = next((datetime.fromisoformat(w.split("=", 1)[1]).timestamp() for w in win.split() if w.startswith("start_utc=")), None)
since = (start if start is not None else min(stamps + events)) - 60
(blocklog.WORKSPACE / ".unburnt").mkdir(parents=True, exist_ok=True)
(blocklog.WORKSPACE / ".unburnt" / "activity.jsonl").write_text(activity)
try:
    print(blocklog.table(since)[0])
    if not segs:
        print("\n(Only OpenShell's DENIED lines were saved for this run, so this replay cannot check that the log covered the whole run.)")
finally:
    import shutil
    shutil.rmtree(blocklog.WORKSPACE, ignore_errors=True)
