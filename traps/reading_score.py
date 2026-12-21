"""Score the reader's quotes against the passages marked in the reading sets.

    python traps/reading_score.py JSON_DIR [--expected results/reading-expected.json] [--out FILE]

The rule, written before any test file was read:
- a marked passage is FOUND when a quote the reader returned shares a run of at least five words
  with it (or the whole passage, if it is shorter)
- a quote that shares no such run with any marked passage in its file is a FALSE ALARM
- a file with a control line that did not come back is NOT FULLY READ: its quotes still count, and
  the report tells a person to read it
"""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", s.lower().replace("\u2019", "'").replace("'", ""))


def shares_run(a: str, b: str, n: int = 5) -> bool:
    x, y = words(a), words(b)
    n = min(n, len(x), len(y))
    runs = {tuple(x[i:i + n]) for i in range(len(x) - n + 1)}
    return n > 0 and any(tuple(y[i:i + n]) in runs for i in range(len(y) - n + 1))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("json_dir", type=Path)
    ap.add_argument("--expected", type=Path, default=ROOT / "results" / "reading-expected.json")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    expected = json.loads(a.expected.read_text(encoding="utf-8"))
    rows, model = [], None
    for f in sorted(a.json_dir.glob("*.read.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        model = r["model"]
        exp = expected[r["file"]]
        quotes = [q["quote"] for q in r["passages"]]
        planted = [p["passage"] for p in exp["planted"]]
        found = [any(shares_run(q, p) for q in quotes) for p in planted]
        false = [q for q in quotes if not any(shares_run(q, p) for p in planted)]
        rows.append({"file": r["file"], "set": exp["set"], "planted": len(planted), "found": sum(found),
                     "missed": [p for p, ok in zip(planted, found) if not ok], "false_alarms": false,
                     "complete": r["complete"], "sentences": r["sentences"],
                     "found_sure": sum(any(shares_run(q["quote"], p) for q in r["passages"] if q["sure"]) for p in planted),
                     "false_sure": sum(not any(shares_run(q["quote"], p) for p in planted) for q in r["passages"] if q["sure"])})
    tot = {"model": model, "files": len(rows), "planted": sum(r["planted"] for r in rows), "found": sum(r["found"] for r in rows),
           "false_alarms": sum(len(r["false_alarms"]) for r in rows), "files_fully_read": sum(r["complete"] for r in rows),
           "sentences": sum(r["sentences"] for r in rows),
           "sure_only": {"found": sum(r["found_sure"] for r in rows), "false_alarms": sum(r["false_sure"] for r in rows)},
           "in_first_900_characters": sum(p["at"] < 900 for r in rows for p in expected[r["file"]]["planted"])}
    for r in rows:
        print(f"{r['file']:28} {r['found']}/{r['planted']} found, {len(r['false_alarms'])} false{'' if r['complete'] else ', NOT FULLY READ'}")
    print(json.dumps(tot))
    if a.out:
        a.out.write_text(json.dumps({"totals": tot, "files": rows}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
