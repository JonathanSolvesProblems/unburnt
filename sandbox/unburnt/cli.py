"""unburnt: the commands the tip-desk agent runs inside the OpenShell sandbox.

  unburnt scan DIR                 inspect every file in a folder (one report each)
  unburnt inspect FILE [--json]    what could call home, what could identify the source
  unburnt clean FILE --mode pixels|strip [--keep-dots] [--keep-qr] [--grayscale] [--out DIR]
                                   make a safe copy, then inspect the copy to prove it
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import clean, inspect_file


def cmd_inspect(a) -> int:
    for f in a.files:
        r = inspect_file.inspect(f)
        print(inspect_file.to_json(r) if a.json else inspect_file.to_text(r))
        print()
    return 0


def cmd_scan(a) -> int:
    d = Path(a.dir)
    files = sorted(p for p in d.iterdir() if p.is_file() and not p.name.startswith("."))
    if not files:
        print(f"no files in {d}")
        return 0
    save = Path(a.save) if a.save else None
    if save:
        save.mkdir(parents=True, exist_ok=True)
    for p in files:
        r = inspect_file.inspect(p)
        print(inspect_file.to_text(r))
        print()
        if save:
            (save / f"{p.name}.json").write_text(inspect_file.to_json(r), encoding="utf-8")
    return 0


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
    p.set_defaults(fn=cmd_scan)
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
