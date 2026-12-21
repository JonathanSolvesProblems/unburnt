"""Decode printer tracking dots in a scanned PDF without Docker: the desk's dots step on its own.

Usage: python sandbox/decode_scan.py data/public/intercept-2017-nsa-report.pdf
Needs: pip install pymupdf deda

It pulls each colour page image out of the PDF at its own resolution, as the sandbox does with
pdfimages, and hands it to DEDA (TU Dresden). It reads the file and writes page images to a
temporary folder; nothing goes over the network. The full inspector (trackers, metadata, QR
codes, safe copies) needs the sandbox image's tools: see README, step 2.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path

import fitz  # PyMuPDF

# pip puts the command in the interpreter's scripts folder, which is not always on PATH (pip install --user)
DEDA = shutil.which("deda_parse_print") or shutil.which("deda_parse_print", path=sysconfig.get_path("scripts"))


def main(pdf: Path) -> int:
    if not DEDA:
        print("deda_parse_print not found: pip install deda")
        return 2
    found = 0
    with fitz.open(pdf) as doc, tempfile.TemporaryDirectory() as tmp:
        for page in doc:
            for info in page.get_images(full=True):
                xref, w = info[0], info[2]
                pix = fitz.Pixmap(doc, xref)
                if pix.n - pix.alpha < 3:  # grey or black and white: no yellow toner to read
                    continue
                if pix.n - pix.alpha > 3:
                    pix = fitz.Pixmap(fitz.csRGB, pix)
                rects = page.get_image_rects(xref)
                if not rects:
                    continue
                ppi = round(w / (rects[0].width / 72))
                img = Path(tmp) / f"p{page.number + 1}-{xref}.png"
                pix.save(img)
                try:
                    res = subprocess.run([DEDA, "-d", str(ppi), str(img)], capture_output=True, timeout=180)
                except subprocess.TimeoutExpired:
                    print(f"page {page.number + 1}: DEDA took over 3 minutes; skipped")
                    continue
                text = res.stdout.decode("utf-8", "replace")
                if "Decoded:" not in text:
                    print(f"page {page.number + 1}: no dots decoded ({ppi} ppi)")
                    continue
                fields = dict(re.findall(r"^\s*([a-z0-9_]+):\s*(.+?)\s*$", text.split("Decoded:", 1)[1], re.M))
                found += 1
                print(f"page {page.number + 1}: printer serial {fields.get('printer', '?')}, "
                      f"printed {fields.get('timestamp', '?')} ({fields.get('manufacturer', '?')}), {ppi} ppi")
    return 0 if found else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(Path(sys.argv[1])))
