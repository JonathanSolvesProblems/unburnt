"""Ordinary files: what does the inspector say about documents nobody booby-trapped, and does the copy work?

The trap files show what it catches. They cannot show how often it cries wolf, or what real files break.
This runs it on GovDocs1 (Garfinkel et al., 2009), about a million files taken from US government web
sites: https://digitalcorpora.org/corpora/file-corpora/files/. Take one "thread" zip (1,000 files picked
at random by the people who made the set). The first files of each kind, in name order, are used.

    python ordinary.py thread0.zip OUT.json [--jobs 4]      (in the sandbox image, with --network none)
    python ordinary.py --count OUT.json [COUNTS.json]       (the table, and the same run without anybody's name in it)

For each file: every finding, any error, the time, and the pixels copy with what is left in it. OUT.json
quotes the files, names included, so only the counts are published.
"""
import argparse
import collections
import concurrent.futures as cf
import json
import re
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

TAKE = {"pdf": 20, "doc": 20, "xls": 15, "ppt": 8, "html": 10, "jpg": 8, "txt": 6, "xml": 4, "csv": 3, "gif": 3, "png": 3, "rtf": 10,
        "docx": 25, "xlsx": 25, "pptx": 12, "ps": 2, "gz": 2, "swf": 2}
ONE = """
import json, sys, time
from pathlib import Path
from unburnt import clean, inspect_file as I
p, out = Path(sys.argv[1]), {}
t = time.time(); r = I.inspect(p)
out.update(seconds=round(time.time() - t, 1), mime=r.mime, errors=r.errors, chars=sum(map(len, r.texts)), pages=r.pages,
           findings=[[f.severity, f.kind, f.where, f.detail, f.excerpt] for f in r.findings])
print(json.dumps(out), flush=True)
t = time.time()
try:
    c = clean.pixels(p, Path(sys.argv[2])); left = I.inspect(c["output"])
    out["copy"] = {"seconds": round(time.time() - t, 1), "pages": c.get("pages"), "high_left": sum(f.severity == "high" for f in left.findings)}
except Exception as e:
    out["copy"] = {"seconds": round(time.time() - t, 1), "refused": f"{type(e).__name__}: {e}"[:300]}
print(json.dumps(out))
"""


def one(p: Path) -> dict:
    with tempfile.TemporaryDirectory() as td:
        try:
            res = subprocess.run([sys.executable, "-c", ONE, str(p), td], capture_output=True, text=True, timeout=1800, errors="replace")
            said, err = res.stdout, res.stderr
        except subprocess.TimeoutExpired as e:
            said, err = (e.stdout or b"").decode("utf-8", "replace"), "over 30 minutes"
        last = [ln for ln in said.splitlines() if ln.startswith("{")][-1:]
        return {"file": p.name, "size": p.stat().st_size, **(json.loads(last[0]) if last else {}), **({} if last and '"copy"' in last[0] else {"stopped": err[-400:]})}


NAMES = re.compile(r"Author|LastModifiedBy|last edited|printed by|person who|person SharePoint|printer the sender|folder named|path on the computer|Company|email", re.I)


def count(run: dict) -> dict:
    """The numbers of the table, and per file only what kind of thing was found."""
    rows, office = run["files"], (".doc", ".xls", ".ppt", ".rtf", ".docx", ".xlsx", ".pptx")
    found = lambda f, kind, *sev: any(x[1] == kind and x[0] in sev for x in f.get("findings", []))  # noqa: E731
    desk = [f for f in rows if f["file"].lower().endswith(office)]
    made = [f for f in rows if "pages" in f.get("copy", {})]
    return {"source": run["source"], "files": len(rows), "copies": len(made), "copies_with_nothing_high_left": sum(f["copy"]["high_left"] == 0 for f in made),
            "refused": {f["file"]: f.get("copy", {}).get("refused", f.get("stopped", "")) for f in rows if f not in made},
            "written_to_an_ai": [f["file"] for f in rows if found(f, "ai_instruction", "high", "medium", "low")],
            "printer_dots": [f["file"] for f in rows if found(f, "printer_dots", "high")],
            "calls_out_by_itself": [f["file"] for f in rows if found(f, "call_home", "high")],
            "not_fully_checked": {f["file"]: f["errors"] for f in rows if f.get("errors")},
            "office_files": len(desk), "office_that_name_someone": sum(found(f, "identifies_source", "high", "medium") for f in desk),
            "office_that_name_a_person_employer_printer_or_folder": sum(any(x[1] == "identifies_source" and x[0] != "low" and NAMES.search(x[3]) for x in f.get("findings", [])) for f in desk),
            "office_with_a_high_one": sum(found(f, "identifies_source", "high") for f in desk),
            "each": [{"file": f["file"], "bytes": f["size"], "seconds": f.get("seconds"), "copy": f.get("copy"),
                      "found": dict(collections.Counter(f"{x[1]}/{x[0]}" for x in f.get("findings", [])))} for f in rows]}


if __name__ == "__main__":
    if sys.argv[1:2] == ["--count"]:
        c = count(json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")))
        if sys.argv[3:]:
            Path(sys.argv[3]).write_text(json.dumps(c, indent=1) + "\n", encoding="utf-8")
        sys.exit(print(json.dumps({k: v for k, v in c.items() if k != "each"}, indent=1)))
    ap = argparse.ArgumentParser()
    ap.add_argument("zip"), ap.add_argument("out"), ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    began, seen, rows = time.time(), collections.Counter(), []
    with tempfile.TemporaryDirectory() as td, zipfile.ZipFile(a.zip) as z:
        files = []
        for n in sorted(n for n in z.namelist() if not n.endswith("/")):
            end = Path(n).suffix.lower().lstrip(".").replace("htm", "html").replace("htmll", "html").replace("jpeg", "jpg")
            if seen[end] < TAKE.get(end, 0):
                seen[end] += 1
                files.append(Path(td) / Path(n).name)
                files[-1].write_bytes(z.read(n))
        with cf.ThreadPoolExecutor(a.jobs) as ex:
            for r in ex.map(one, files):
                rows.append(r)
                Path(a.out).write_text(json.dumps({"source": Path(a.zip).name, "taken": dict(seen), "minutes": round((time.time() - began) / 60, 1), "files": rows}, indent=1))
                print(r["file"], r.get("seconds"), r.get("errors"), r.get("copy"), r.get("stopped", ""), flush=True)
