"""Where each trap's token shows as text on its rendered pages, so the replay page's thumbnails can
cover it (a token's ID is all anyone needs to fire it, and some traps print theirs, e.g. 09's
nslookup line). Runs inside the sandbox image with no network, converting each file the way the
cleaner does, and writes page-relative boxes to site/token_boxes.json. Only the 12-character
prefixes of the IDs go into the container.

Usage (host): python site/token_boxes.py
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

INNER = r'''
import json, sys, tempfile
from pathlib import Path
import pymupdf as fitz
from unburnt.clean import to_pdf
prefixes = json.load(open("/p/prefixes.json"))
out = {}
for src in sorted(Path("/in").iterdir()):
    try:
        with tempfile.TemporaryDirectory() as td:
            pdf = to_pdf(src, Path(td))
            doc = fitz.open(pdf)
            boxes = []
            for i, page in enumerate(doc):
                W, H = page.rect.width, page.rect.height
                for x0, y0, x1, y1, word, *_ in page.get_text("words"):
                    if any(p in word for p in prefixes):
                        boxes.append([i, round(x0 / W, 4), round(y0 / H, 4), round(x1 / W, 4), round(y1 / H, 4)])
            if boxes:
                out[src.name] = boxes
    except Exception as e:
        print("skip", src.name, type(e).__name__, e, file=sys.stderr)
print(json.dumps(out))
'''

ids = {i for f in (ROOT / "traps" / "tokens").glob("*.json")
       for i in re.findall(r"\b[a-z0-9]{25}\b", f.read_text(encoding="utf-8", errors="replace"))}
if not ids:
    sys.exit("no token IDs in traps/tokens/")
with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as td:
    (Path(td) / "prefixes.json").write_text(json.dumps(sorted(i[:12] for i in ids)))
    (Path(td) / "inner.py").write_text(INNER)
    win = lambda p: str(p).replace("\\", "/")
    res = subprocess.run(["docker", "run", "--rm", "--network", "none",
                          "-v", f"{win(ROOT / 'traps' / 'files')}:/in:ro", "-v", f"{win(td)}:/p:ro",
                          "-e", "PYTHONPATH=/opt/unburnt/src", "-e", "UNBURNT_ACTIVITY=/tmp/activity.jsonl",
                          "--entrypoint", "/opt/unburnt/bin/python3", "unburnt-sandbox:dev", "/p/inner.py"],
                         capture_output=True, text=True, env={**__import__("os").environ, "MSYS_NO_PATHCONV": "1"})
if res.returncode:
    sys.exit(res.stderr[-2000:])
boxes = json.loads(res.stdout.strip().splitlines()[-1])
(ROOT / "site" / "token_boxes.json").write_text(json.dumps(boxes, indent=1) + "\n", encoding="utf-8")
print({k: len(v) for k, v in boxes.items()})
if res.stderr.strip():
    print(res.stderr.strip()[-600:])
