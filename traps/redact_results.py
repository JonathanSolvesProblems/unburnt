"""Replace the ten live canarytoken IDs with [token] in everything under results/.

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
pattern = re.compile("|".join(re.escape(i[:12]) + "[a-z0-9]*" for i in sorted(ids)))
check = "--check" in sys.argv
total = 0
for f in sorted((ROOT / "results").rglob("*")):
    if not f.is_file():
        continue
    try:
        text = f.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        continue
    new, n = pattern.subn("[token]", text)
    if n:
        total += n
        print(f"{n:3d}  {f.relative_to(ROOT).as_posix()}")
        if not check:
            f.write_text(new, encoding="utf-8", newline="")
print(("found " if check else "replaced ") + f"{total} token IDs")
sys.exit(1 if check and total else 0)
