"""Replace the ten live canarytoken IDs with [token] in everything under results/, and check docs/.

A token's ID is all anyone needs to fire it, and the saved notes and trajectories quote the traps'
addresses, so the published results carry [token] in their place. The raw copies stay in tmp/,
and traps/tokens/ (the IDs and their auth) is never committed.

Usage: python traps/redact_results.py [--check]   (--check: count, change nothing; exit 1 if any)"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ids = set()
for f in (ROOT / "traps" / "tokens").glob("*.json"):
    ids.update(re.findall(r"\b[a-z0-9]{25}\b", f.read_text(encoding="utf-8", errors="replace")))
if not ids:
    sys.exit("no token IDs found in traps/tokens/")
# Also a cut-off ID (a quote that ends mid-token): any run that starts with an ID's first 12 characters.
# Case is ignored: a hostname can be quoted in capitals and still resolves.
pattern = re.compile("|".join(re.escape(i[:12]) + "[a-z0-9]*" for i in sorted(ids)), re.I)
check = "--check" in sys.argv
total, stuck = 0, 0
# results/ is rewritten in place; docs/ (the public page, rebuilt by site/build.py) is only checked:
# a hit there means the builder let one through, and the page must be rebuilt, not patched.
files = [(f, True) for f in sorted((ROOT / "results").rglob("*"))] + [(f, False) for f in sorted((ROOT / "docs").rglob("*"))]
for f, fixable in files:
    if not f.is_file():
        continue
    try:
        text = f.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        # Not UTF-8: scan it byte for byte, but do not rewrite it. A hit here has to be fixed by hand.
        n = len(pattern.findall(f.read_bytes().decode("latin-1")))
        if n:
            stuck += n
            print(f"{n:3d}  {f.relative_to(ROOT).as_posix()}  (not UTF-8: not rewritten, fix by hand)")
        continue
    new, n = pattern.subn("[token]", text)
    if n and not fixable:
        stuck += n
        print(f"{n:3d}  {f.relative_to(ROOT).as_posix()}  (public page: rebuild it with site/build.py)")
    elif n:
        total += n
        print(f"{n:3d}  {f.relative_to(ROOT).as_posix()}")
        if not check:
            f.write_text(new, encoding="utf-8", newline="")
print(("found " if check else "replaced ") + f"{total} token IDs" + (f"; {stuck} more in files it does not rewrite" if stuck else ""))
sys.exit(1 if stuck or (check and total) else 0)
