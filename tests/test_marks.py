"""Marks that survive a copy: a printer's dots in a picture inside an Office file, letters nobody can see, and a file
that would take the whole batch down with it. Runs in the sandbox image (it needs LibreOffice and DEDA):

  docker run --rm --network none --memory 2g -v "$PWD:/repo" -w /repo --entrypoint /opt/unburnt/bin/python3 \
    unburnt-sandbox:dev tests/test_marks.py
"""
import contextlib
import gzip
import io
import json
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "sandbox"))
from unburnt import clean, cli, dots, inspect_file, marks  # noqa: E402

T = Path(tempfile.mkdtemp())
fails, START, TIMED = 0, time.time(), "--time" in sys.argv


def check(what, ok, got=""):
    global fails
    fails += not ok
    print(f"{time.time() - START:5.1f} " * TIMED + ("ok    " if ok else "FAIL  ") + what + ("" if ok else f"\n      {got}"), flush=True)


def tinted(pdf: Path) -> int:
    """Light pixels on the first page with any yellow in them, however faint. A grid that was only blurred leaves tens
    of thousands."""
    inspect_file.run(["pdftoppm", "-r", "150", "-f", "1", "-l", "1", "-png", str(pdf), str(T / f"see-{pdf.stem}")])
    im = np.asarray(Image.open(next(T.glob(f"see-{pdf.stem}-*.png"))).convert("RGB")).astype(int)
    return int(((im[..., 0] + im[..., 1]) // 2 - im[..., 2] > 6)[im.min(axis=2) > 170].sum())


def kinds(p: Path, kind: str):
    return [(f.severity, f.where, f.detail) for f in inspect_file.inspect(p).findings if f.kind == kind]


# ---------- a page with a printer's dots, pasted into an Office file
scan = np.full((1650, 1275, 3), 250, np.uint8)
for y in range(12, 1640, 12):
    for x in range(12 + (y // 12 % 2) * 6, 1265, 12):
        scan[y:y + 2, x:x + 2] = (250, 238, 150)
for y in range(200, 1500, 40):
    scan[y:y + 14, 150:1100:9] = 30
Image.fromarray(scan).save(T / "page.png", dpi=(150, 150))
page, size = T / "page.png", (5_486_400, 7_100_000)  # 6 inches wide, in Word's units
real = ROOT / "data" / "public" / "intercept-2017-nsa-report.pdf"
if real.is_file():  # README step 2: the scan that Reality Winner's printer had marked
    inspect_file.run(["pdfimages", "-png", "-f", "1", "-l", "1", str(real), str(T / "real")])
    page = max(T.glob("real-*.png"), key=lambda p: p.stat().st_size)  # the page, not its mask


def word(to: Path, picture: Path, words: str = "Minutes of the board, as they were sent to me.", more: dict | None = None) -> Path:
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    drawing = (f'<w:drawing><wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"><wp:extent cx="{size[0]}" cy="{size[1]}"/>'
               '<wp:docPr id="1" name="p"/><a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
               '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="1" name="p"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill>'
               '<a:blip r:embed="rId1"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/>'
               f'<a:ext cx="{size[0]}" cy="{size[1]}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing>')
    with zipfile.ZipFile(to, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="png" ContentType="image/png"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/_rels/document.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image1.png"/></Relationships>')
        z.writestr("word/document.xml", f"<w:document {ns}><w:body><w:p><w:r><w:t>{words}</w:t></w:r></w:p><w:p><w:r>{drawing}</w:r></w:p></w:body></w:document>")
        z.write(picture, "word/media/image1.png")
    return to


tips = T / "tips"
(tips / "inbox").mkdir(parents=True)
(tips / "reports").mkdir()
docx = word(tips / "inbox" / "pasted.docx", page)
got = kinds(docx, "printer_dots")
check("the dots in a picture inside a Word file are found", bool(got) and got[0][0] == "high" and got[0][1] == "word/media/image1.png", got)
if real.is_file():
    check("and read: the serial number of the 2017 printer", any("29535218" in d for _, _, d in got), got)
with contextlib.redirect_stdout(io.StringIO()) as o:
    code = cli.main(["clean", str(docx), "--mode", "strip"])
said, copies = o.getvalue(), sorted(p.name for p in (tips / "clean").iterdir())
check("a copy that keeps the picture is refused, and one of pictures made in its place", code == 0 and copies == ["pasted.unburnt.pdf"] and "strip is not enough" in said, (code, copies, said))
kept = json.loads((tips / "reports" / "pasted.docx.clean.json").read_text())
check("the note can say what was taken out", kept.get("dot_pictures") == 1 and kept.get("high_left") == 0, kept)
raw = clean.pixels(docx, T / "raw", mask_dots=False)["output"]
with_dots, without = tinted(Path(raw)), tinted(tips / "clean" / "pasted.unburnt.pdf")
few = with_dots // 20  # the seal's own colours
check("no trace of the grid is left on the page of the safe copy", without < few and with_dots > 1_000, (with_dots, without))

for to in ("xlsx", "odt", "doc"):  # the same page in a workbook, an OpenDocument file and an old Word file
    if to == "xlsx":
        p = T / "pasted.xlsx"
        import openpyxl
        from openpyxl.drawing.image import Image as Sheet
        book = openpyxl.Workbook()
        book.active["A1"] = "Figures as they were sent"
        im = Sheet(str(page))
        im.width, im.height = 520, 673
        book.active.add_image(im, "A3")
        book.save(p)
    else:
        (T / to).mkdir()
        p = clean.soffice(docx, T / to, to)
    got = kinds(p, "printer_dots")
    check(f"the same page in .{to} is found", bool(got) and got[0][0] == "high", got)
    res = clean.pixels(p, T / "out")
    check(f"and taken out of the copy of .{to}", res["pictures_with_printer_dots_removed"] >= 1 and tinted(Path(res["output"])) < few, (res, tinted(Path(res["output"]))))

plain = np.full((900, 900, 3), 255, np.uint8)
plain[300:600, 300:600] = (240, 200, 20)
Image.fromarray(plain).save(T / "logo.png")
logo = word(T / "logo.docx", T / "logo.png")
check("a yellow logo in a Word file is no tracking pattern", not kinds(logo, "printer_dots"), kinds(logo, "printer_dots"))
check("and the copy keeps its picture as it was", clean.pixels(logo, T / "out")["pictures_with_printer_dots_removed"] == 0)

# ---------- a fine scan: seen in the scan, too fine to be seen on the page
fine = np.full((3300, 2550, 3), 252, np.uint8)
for y in range(24, 3280, 48):
    for x in range(24 + (y // 48 % 2) * 24, 2530, 48):
        fine[y:y + 2, x:x + 2] = (250, 243, 185)
Image.fromarray(fine).save(T / "fine.png")
Image.open(T / "fine.png").save(T / "fine.pdf", resolution=600, quality=97, subsampling=0)
seen = clean.dotted_scans(T / "fine.pdf", 1, 1, T)
inspect_file.run(["pdftoppm", "-r", "150", "-png", str(T / "fine.pdf"), str(T / "coarse")])
missed = not dots.analyse(next(T.glob("coarse*.png")), read=False)["likely"]
res = clean.pixels(T / "fine.pdf", T / "out")
check("a 600 dpi scan's dots, which its page at 150 dpi no longer shows, are taken out all the same", seen == {1} and missed and res["pages_with_printer_dots_removed"] == 1, (seen, missed, res))

# ---------- letters nobody can see
hid = "\u200b\u200c"
text = "The vaccine lots were relabelled before the audit, and the board was told so in March."
marked = "".join(w + "".join(hid[int(b)] for b in f"{i * 5 % 8:03b}") + " " for i, w in enumerate(text.split())).strip()
(T / "memo.txt").write_text(marked, encoding="utf-8")
got = [f for f in inspect_file.inspect(T / "memo.txt").findings if f.kind == "identifies_source"]
check("invisible characters between the words are found", len(got) == 1 and got[0].severity == "high" and "U+200B" in got[0].excerpt, got)
res = clean.strip(T / "memo.txt", T / "out")
check("and are gone from the copy, which reads the same", Path(res["output"]).read_text(encoding="utf-8") == text and "taken out" in res["cleaner"], res)
twins = text.replace("vaccine", "v\u0430ccine").replace("board", "b\u043eard").replace("audit", "\u0430udit")
check("letters from another alphabet are found and put back", marks.found(twins)[0][0] == "high" and marks.without(twins) == (text, 3), (marks.found(twins), marks.without(twins)))
for what, same in (("Persian", "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645 \u0628\u0631\u0648\u0645"), ("a family of emoji", "Hi \U0001f468\u200d\U0001f469\u200d\U0001f467!"), ("the flag of Wales", "Go \U0001f3f4\U000e0067\U000e0062\U000e0077\U000e006c\U000e0073\U000e007f"),
                   ("Russian with a Latin letter in it", "C\u043f\u0440\u0430\u0432\u043a\u0430 \u043e \u0434\u043e\u0445\u043e\u0434\u0430\u0445"), ("units and Greek", "5 \u03bcm, \u0394t and \u03b2-carotene"), ("French spaces", "\u00ab\u202fOui\u202f\u00bb\u00a0: 5\u2009%")):
    check(f"{what} is left alone", marks.found(same) == [] and marks.without(same) == (same, 0), (marks.found(same), ascii(marks.without(same))))
check("one that came along with a paste is mentioned, no more", [s for s, *_ in marks.found("one\u200b word")] == ["medium"])
d = word(T / "marked.docx", T / "logo.png", words=marked)
check("they are found in a Word file too", any(s == "high" and "nobody can see" in x for s, _, x in kinds(d, "identifies_source")), kinds(d, "identifies_source"))

# ---------- one file must not take the others with it
box = T / "batch" / "inbox"
box.mkdir(parents=True)
(box / "a.txt").write_text("the first of three, an ordinary letter with a few words in it")
with gzip.open(box / "b.txt.gz", "wb", 9) as f:
    for _ in range(280):
        f.write(b"See http://example.com/minutes for the words of the board. " * 17_000)
(box / "c.txt").write_text("the last of three, an ordinary letter with a few words in it")
crash = box / "d.txt"
crash.write_text("this one ends the process that reads it")
real_inspect = inspect_file.inspect


def deadly(p, **k):
    if Path(p).name.startswith("d."):
        import os
        import signal
        os.kill(os.getpid(), signal.SIGKILL)
    return real_inspect(p, **k)


inspect_file.inspect = deadly
try:
    with contextlib.redirect_stdout(io.StringIO()) as o:
        code = cli.main(["scan", str(box)])
    reports = {p.name: json.loads(p.read_text()) for p in (T / "batch" / "reports").glob("*.json") if not p.name.startswith(".")}
    check("a small archive of 280 MB of text does not stop the scan", code == 0 and len(reports) == 4 and not reports["c.txt.json"]["errors"], reports.keys())
    check("and the report says how much of it was looked at", "only the first 30 MB" in " ".join(reports["b.txt.gz.json"]["errors"]), reports["b.txt.gz.json"]["errors"])
    check("nor does one that ends its reader", "more memory or time" in " ".join(reports["d.txt.json"]["errors"]), reports["d.txt.json"]["errors"])
    with contextlib.redirect_stdout(io.StringIO()) as o:
        code = cli.main(["clean", str(crash), str(box / "c.txt"), "--mode", "strip"])
    copies = sorted(p.name for p in (T / "batch" / "clean").iterdir())
    kept = json.loads((T / "batch" / "reports" / "d.txt.clean.json").read_text())
    check("and a copy that could not be checked is not kept", code == 2 and copies == ["c.unburnt.txt"] and kept["error"], (code, copies, kept))
finally:
    inspect_file.inspect = real_inspect

print(f"{fails} failures")
sys.exit(1 if fails else 0)
