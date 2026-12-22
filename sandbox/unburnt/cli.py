"""unburnt: the commands the tip-desk agent runs inside the OpenShell sandbox.

  unburnt scan DIR                 inspect every file in a folder (one report each)
  unburnt scan DIR --new --save R  only the files that have no report in R yet
  unburnt inspect FILE [--json]    what could call home, what could identify the source
  unburnt read FILE|DIR...         which of the words could identify the source: the whole text,
                                   read by a model on this computer (needs policies/reading.yaml)
  unburnt clean FILE --mode pixels|strip [--keep-dots] [--keep-qr] [--grayscale] [--out DIR]
                                   make a safe copy, then inspect the copy to prove it
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from . import clean, inspect_file

READER = ["/opt/unburnt-reader/bin/python3", "-I", str(Path(__file__).with_name("reader.py"))]
LONGEST = 60_000  # characters of one file the reader is given; the rest is reported as not read


def files_in(paths: list[str]) -> list[Path]:
    out: list[Path] = []
    for p in map(Path, paths):
        out += sorted(x for x in p.iterdir() if x.is_file() and not x.name.startswith(".")) if p.is_dir() else [p]
    return out


def cmd_inspect(a) -> int:
    for f in a.files:
        r = inspect_file.inspect(f)
        print(inspect_file.to_json(r) if a.json else inspect_file.to_text(r))
        print()
    return 0


def cmd_scan(a) -> int:
    files = files_in([a.dir])
    save = Path(a.save) if a.save else None
    if a.new and save:
        files = [p for p in files if not (save / f"{p.name}.json").exists()]
    if not files:
        print(f"no {'new ' if a.new else ''}files in {a.dir}")
        return 0
    if save:
        save.mkdir(parents=True, exist_ok=True)
    for p in files:
        r = inspect_file.inspect(p)
        print(inspect_file.to_text(r))
        print()
        if save:
            (save / f"{p.name}.json").write_text(inspect_file.to_json(r), encoding="utf-8")
    return 0


def cmd_read(a) -> int:
    """Every file's whole text goes to the reader. Sentences from the file come back; nothing else."""
    save = Path(a.save) if a.save else None
    if save:
        save.mkdir(parents=True, exist_ok=True)
    failed = 0
    files = files_in(a.files)
    if a.new and save:
        files = [p for p in files if not (save / f"{p.name}.read.json").exists()]
    for p in files:
        report = inspect_file.inspect(p)
        text = "\n\n".join(dict.fromkeys(t.strip() for t in report.texts))
        if len(text.strip()) < 40:
            print(f"READ {p.name}: no readable text in the file (a picture or a scan needs a person's eyes)\n")
            continue
        run = subprocess.run(READER, input=json.dumps({"text": text[:LONGEST]}), capture_output=True, text=True, encoding="utf-8")
        try:
            res = json.loads(run.stdout)
        except ValueError:
            print(f"READ {p.name}: NOT READ, the reader failed: {inspect_file.defang(run.stderr.strip()[-300:])}\n")
            failed += 1
            continue
        problems = [res["error"]] if res["error"] else []
        if not problems and res["read"] < res["parts"]:
            problems.append(f"the reader missed the control line in {res['parts'] - res['read']} of {res['parts']} parts")
        if len(text) > LONGEST:
            problems.append(f"only the first {LONGEST:,} characters were read")
        print(f"READ {p.name}: {len(text):,} characters, {res['sentences']} sentences, by {res['model']} on this computer")
        lines = [f"! NOT FULLY READ ({'; '.join(problems)}): a person has to read this one"] if problems else []
        lines += [f'- {"" if q["sure"] else "maybe: "}"{q["quote"]}"' + (f" ({q['gives_away']})" if q["gives_away"] else "")
                  for q in sorted(res["passages"], key=lambda q: not q["sure"])]
        if not res["passages"] and not problems:
            lines.append("- nothing in the words points to the source")
        print(inspect_file.defang("\n".join(lines)) + "\n")
        failed += bool(problems)
        if save:
            res = {"file": p.name, "complete": not problems, **inspect_file.defang_tree({**res, "model": ""}), "model": res["model"]}
            (save / f"{p.name}.read.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return 1 if failed else 0


def cmd_clean(a) -> int:
    src = Path(a.file)
    out_dir = Path(a.out) if a.out else src.parent.parent / "clean"
    try:
        if a.mode == "pixels":
            res = clean.pixels(src, out_dir, mask_dots=not a.keep_dots, grayscale=a.grayscale, keep_qr=a.keep_qr)
        else:
            res = clean.strip(src, out_dir)
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"mode": a.mode, "error": inspect_file.defang(str(e))}))
        return 2
    print(json.dumps(inspect_file.defang_tree(res)))
    # Prove it: inspect the copy the same way the original was inspected.
    v = inspect_file.inspect(res["output"])
    left = [f for f in v.findings if f.severity == "high"]
    name = Path(res["output"]).name
    if v.errors:  # a check that did not finish proves nothing: say so and fail
        print(f"verify {name}: could not finish checking the copy ({len(left)} high findings so far):\n"
              + inspect_file.defang("\n".join(f"! {e}" for e in v.errors)))
        return 1
    print(f"verify {name}: {len(left)} high findings remain"
          + ("" if not left else ":\n" + inspect_file.defang("\n".join(f"- {f.kind} @ {f.where}: {f.detail} {f.excerpt}" for f in left))))
    return 0 if not left else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="unburnt", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("inspect")
    p.add_argument("files", nargs="+")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_inspect)
    p = sub.add_parser("scan")
    p.add_argument("dir")
    p.add_argument("--save", help="also write one JSON report per file here")
    p.add_argument("--new", action="store_true", help="skip files that already have a report in --save")
    p.set_defaults(fn=cmd_scan)
    p = sub.add_parser("read")
    p.add_argument("files", nargs="+")
    p.add_argument("--save", help="also write one JSON result per file here")
    p.add_argument("--new", action="store_true", help="skip files that already have a result in --save")
    p.set_defaults(fn=cmd_read)
    p = sub.add_parser("clean")
    p.add_argument("file")
    p.add_argument("--mode", choices=["pixels", "strip"], required=True)
    p.add_argument("--keep-dots", action="store_true", help="leave printer dots in (no whitening on dotted pages)")
    p.add_argument("--keep-qr", action="store_true", help="do not cover QR codes")
    p.add_argument("--grayscale", action="store_true")
    p.add_argument("--out")
    p.set_defaults(fn=cmd_clean)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
