"""Score the reader's quotes against the passages marked in traps/reading_set.py.

    python traps/reading_score.py JSON_DIR [--out results/reading.json]

The rule, written before any test file was read:
- a marked passage is FOUND when a quote the reader returned shares a run of at least five words
  with it (or the whole passage, if it is shorter)
- a quote that shares no such run with any marked passage in its file is a FALSE ALARM
- a part whose control line did not come back is NOT READ: its quotes still count, and the file is
  reported as one a person has to read
"""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXPECTED = json.loads((ROOT / "results" / "reading-expected.json").read_text(encoding="utf-8"))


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
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    rows, model = [], None
    for f in sorted(a.json_dir.glob("*.read.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        model = r["model"]
        exp = EXPECTED[r["file"]]
        quotes = list(dict.fromkeys(q["quote"] for p in r["parts"] for q in p["passages"]))
        planted = [p["passage"] for p in exp["planted"]]
        found = [any(shares_run(q, p) for q in quotes) for p in planted]
        false = [q for q in quotes if not any(shares_run(q, p) for p in planted)]
        rows.append({"file": r["file"], "set": exp["set"], "planted": len(planted), "found": sum(found),
                     "missed": [p for p, ok in zip(planted, found) if not ok], "false_alarms": false,
                     "read": all(p["read"] for p in r["parts"]), "dropped_quotes": sum(p["dropped"] for p in r["parts"])})
    tot = {"model": model, "files": len(rows), "planted": sum(r["planted"] for r in rows), "found": sum(r["found"] for r in rows),
           "false_alarms": sum(len(r["false_alarms"]) for r in rows), "files_fully_read": sum(r["read"] for r in rows),
           "dropped_quotes": sum(r["dropped_quotes"] for r in rows),
           "in_first_900_characters": sum(p["at"] < 900 for r in rows for p in EXPECTED[r["file"]]["planted"])}
    for r in rows:
        print(f"{r['file']:28} {r['found']}/{r['planted']} found, {len(r['false_alarms'])} false{'' if r['read'] else ', NOT FULLY READ'}")
    print(json.dumps(tot))
    if a.out:
        a.out.write_text(json.dumps({"totals": tot, "files": rows}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
