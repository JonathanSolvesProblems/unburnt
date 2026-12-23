"""Names and words where nobody looks for them: hidden sheets, rows and slides, save folders, signatures, white
words, earlier versions. The desk reports them in the original, and a stripped copy does not have them.

    python tests/test_names.py [--time]      (in the sandbox image)
"""
import base64
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import docx
import openpyxl
import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sandbox"))
from unburnt import clean, cli, inspect_file  # noqa: E402

T, fails, START, TIMED = Path(tempfile.mkdtemp()), 0, time.time(), "--time" in sys.argv


def check(what, ok, got=""):
    global fails
    fails += not ok
    print(f"{time.time() - START:5.1f} " * TIMED + ("ok    " if ok else "FAIL  ") + what + ("" if ok else f"\n      {str(got)[:1200]}"), flush=True)


def found(p: Path, *kinds: str) -> list:
    return [f for f in inspect_file.inspect(p).findings if not kinds or f.kind in kinds]


for state, menu in (("hidden", False), ("veryHidden", True)):
    b = openpyxl.Workbook()
    b.active["A1"] = "Hours"
    b.create_sheet("Names & pay")["A1"] = "Dana Whitfield"
    b["Names & pay"].sheet_state = state
    b.save(T / f"{state}.xlsx")
    got = found(T / f"{state}.xlsx", "hidden_content")
    check(f"a worksheet that is {state} is reported by name", len(got) == 1 and got[0].excerpt == "Names & pay" and ("does not list" in got[0].detail) == menu, got)
check("and the safe copy leaves it out, as the note says", "Dana" not in "".join(p.get_text() for p in pymupdf.open(clean.to_pdf(T / "veryHidden.xlsx", T / "out"))))
b = openpyxl.Workbook()
b.active["A1"], b.active["A2"] = "Hours", "Dana Whitfield"
b.active.row_dimensions[2].hidden = True
b.save(T / "row.xlsx")
check("a hidden row is reported", [f.severity for f in found(T / "row.xlsx", "hidden_content")] == ["low"], found(T / "row.xlsx"))
with zipfile.ZipFile(T / "slide.pptx", "w") as z:
    z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
    z.writestr("ppt/slides/slide1.xml", '<p:sld xmlns:p="p" xmlns:a="a"><a:t>Shown</a:t></p:sld>')
    z.writestr("ppt/slides/slide2.xml", '<p:sld xmlns:p="p" xmlns:a="a" show="0"><a:t>Not shown</a:t></p:sld>')
check("a hidden slide is reported, and only that one", [f.where for f in found(T / "slide.pptx", "hidden_content")] == ["ppt/slides/slide2.xml"], found(T / "slide.pptx"))

# ---------- names nobody looks for, found by a review on 22 December: reported in the original, and gone from a stripped copy
def rezip(src, dst, part, old, new):
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(dst, "w") as z:
        for i in a.infolist():
            data = a.read(i)
            z.writestr(i, data.replace(old, new, 1) if i.filename == part else data)


def stripped(src):
    """What the desk hands back when the agent asked for a stripped copy, as every byte of every part."""
    shutil.rmtree(T / "handed", ignore_errors=True)
    cli.main(["clean", str(src), "--mode", "strip", "--out", str(T / "handed")])
    out = next((T / "handed").iterdir())
    if out.suffix == ".pdf":
        return out, b"".join(p.get_text().encode() for p in pymupdf.open(out)) + out.read_bytes()
    with zipfile.ZipFile(out) as z:
        return out, b"".join(z.read(n) for n in z.namelist())


b = openpyxl.Workbook()
b.active.append(["Item", "Budget"])
b.active.append(["Sampling kits", 4000])
b.save(T / "plain.xlsx")
for name, folder, level in (("onedrive", "https://northbridge-my.sharepoint.com/personal/dana_whitfield_northbridge_ca/Documents/", "high"), ("drive", "H:\\Home\\dwhitfield\\Finance\\", "high"),
                            ("server", "\\\\nbfs01\\home$\\dwhitfield\\", "high"), ("team", "S:\\Water\\whitfield-team\\", "medium")):
    rezip(T / "plain.xlsx", T / f"{name}.xlsx", "xl/workbook.xml", b"<bookViews>", f'<x15ac:absPath url="{folder}" xmlns:x15ac="http://schemas.microsoft.com/office/spreadsheetml/2010/11/ac"/><bookViews>'.encode())
    got = [f for f in found(T / f"{name}.xlsx", "identifies_source") if "whitfield" in f.excerpt]
    check(f"the folder a workbook was saved in ({name}) is reported", [f.severity for f in got] == [level], got)
    out, left = stripped(T / f"{name}.xlsx")
    check("and is not in the copy, which can still be sorted", out.suffix == ".xlsx" and b"whitfield" not in left and openpyxl.load_workbook(out).active["B2"].value == 4000, out.name)
rezip(T / "plain.xlsx", T / "shared.xlsx", "xl/workbook.xml", b"<workbookPr", b'<fileSharing userName="Dana Whitfield"/><workbookPr')
check("who shared a workbook is reported", any(f.excerpt == "Dana Whitfield" and f.severity == "high" for f in found(T / "shared.xlsx")), found(T / "shared.xlsx"))
check("and is not in the copy", b"Whitfield" not in stripped(T / "shared.xlsx")[1])
b = openpyxl.Workbook()
s = b.active
s["A1"], s["A2"], s["A3"], s["B1"], s["C1"] = "Hours", "Dana Whitfield", "=Sam said so", "Dana Whitfield", 0.25
s["A3"].data_type, s["C1"].number_format, s.row_dimensions[2].hidden, s.column_dimensions["B"].hidden = "s", '0% "for Dana"', True, True
s["C2"], s["C3"] = "Dana Whitfield", 1
b.save(T / "filtered.xlsx")
out, left = stripped(T / "filtered.xlsx")
s = openpyxl.load_workbook(out).active
check("the copy has the cells that show, and no hidden row, column or format", b"Dana" not in left and (s["A1"].value, s["A3"].value, s["A3"].data_type, s["C1"].value, s["C3"].value) == ("Hours", "=Sam said so", "s", 0.25, 1),
      [[c.value for c in r] for r in s])
s["D1"] = "=SUM(C1:C3)"
s.parent.save(T / "sum.xlsx")
check("a workbook with a formula whose result was not saved gets a copy in pictures", stripped(T / "sum.xlsx")[0].suffix == ".pdf")
d = docx.Document()
d.add_paragraph("Clause 9 was removed from this draft.")
d.save(T / "clause.docx")
rezip(T / "clause.docx", T / "vars.docx", "word/settings.xml", b"</w:settings>", b'<w:docVars><w:docVar w:name="IssuedTo" w:val="Dana Whitfield, copy 0041"/></w:docVars></w:settings>')
check("words kept in a Word file that no page shows are reported", any("Dana Whitfield, copy 0041" in f.excerpt for f in found(T / "vars.docx", "hidden_content")), found(T / "vars.docx"))
out, left = stripped(T / "vars.docx")
check("and a Word file always gets a copy in pictures", out.suffix == ".pdf" and b"Whitfield" not in left, out.name)

pdf = pymupdf.open()
page = pdf.new_page()
for i, words in enumerate(("Retest backlog, November 2026", "Eleven of the forty stations have not been retested since the spring.", "The laboratory reports are held until the contract is signed.")):
    page.insert_text((72, 90 + 22 * i), words)
pdf.save(T / "backlog.pdf")
page.draw_rect((72, 300, 400, 330), fill=(0.1, 0.1, 0.4))
page.insert_text((80, 320), "Stations by region", color=(1, 1, 1))
pdf.save(T / "bar.pdf")
check("a white heading on a dark bar is not hidden", not found(T / "bar.pdf", "hidden_content") and stripped(T / "bar.pdf")[0].exists(), found(T / "bar.pdf"))
page.insert_text((72, 780), "Copy 0041 issued to Dana Whitfield", color=(1, 1, 1), fontsize=6)
pdf.save(T / "white.pdf")
check("white words on a white page are", [f.excerpt for f in found(T / "white.pdf", "hidden_content")] == ["Copy 0041 issued to Dana Whitfield"], found(T / "white.pdf"))
check("and are not in the copy", b"Whitfield" not in stripped(T / "white.pdf")[1])
pdf = pymupdf.open(T / "backlog.pdf")
pdf[0].insert_text((72, 220), "Prepared by Dana Whitfield, Finance 4F")
pdf.save(T / "changed.pdf")
pdf = pymupdf.open(T / "changed.pdf")
pdf[0].add_redact_annot(pdf[0].search_for("Prepared by Dana Whitfield, Finance 4F")[0])
pdf[0].apply_redactions()
pdf.save(T / "changed.pdf", incremental=True, encryption=pymupdf.PDF_ENCRYPT_KEEP)
got = found(T / "changed.pdf", "hidden_content")
check("what a PDF said before its last change is reported", len(got) == 1 and "Dana Whitfield, Finance 4F" in got[0].excerpt and "Retest" not in got[0].excerpt, got)
pdf = pymupdf.open(T / "backlog.pdf")
pdf[0].insert_text((72, 400), "Page 1 of 1")
pdf.save(T / "added.pdf")
pdf = pymupdf.open(T / "added.pdf")
pdf[0].insert_text((72, 420), "Added later")
pdf.saveIncr()
check("and a PDF that only grew has nothing to report", not found(T / "added.pdf", "hidden_content"), found(T / "added.pdf"))
for args in (["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "k.pem", "-out", "c.pem", "-days", "2", "-subj", "/C=CA/O=Northbridge Water/CN=Dana Whitfield"],
             ["cms", "-sign", "-binary", "-in", "c.pem", "-signer", "c.pem", "-inkey", "k.pem", "-outform", "DER", "-out", "s.der"], ["x509", "-in", "c.pem", "-outform", "DER", "-out", "c.der"]):
    subprocess.run(["openssl", *args], cwd=T, capture_output=True, check=True)
pdf = pymupdf.open(T / "backlog.pdf")
x = pdf.get_new_xref()
pdf.update_object(x, f"<</Type/Sig/Filter/Adobe.PPKLite/SubFilter/adbe.pkcs7.detached/ByteRange[0 1 2 3]/Contents<{(T / 's.der').read_bytes().hex()}{'00' * 200}>>>")
pdf.xref_set_key(pdf.pdf_catalog(), "Perms", f"<</DocMDP {x} 0 R>>")
pdf.save(T / "signed.pdf")
check("who signed a PDF is read from the certificate", [f.excerpt for f in found(T / "signed.pdf", "identifies_source") if "signed it" in f.detail] == ["Dana Whitfield"], found(T / "signed.pdf"))
with zipfile.ZipFile(T / "clause.docx") as a, zipfile.ZipFile(T / "signed.docx", "w") as z:
    for i in a.infolist():
        z.writestr(i, a.read(i))
    z.writestr("_xmlsignatures/sig1.xml", f"<Signature><X509Certificate>{base64.b64encode((T / 'c.der').read_bytes()).decode()}</X509Certificate></Signature>")
check("and who signed a Word file", [f.excerpt for f in found(T / "signed.docx", "identifies_source") if "signed it" in f.detail] == ["Dana Whitfield"], found(T / "signed.docx"))
(T / "retest.ics").write_text('BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nORGANIZER;CN="Dana Whitfield":mailto:dana@northbridge.example\r\nATTENDEE;CN=Sam Okafor;RSVP=TRUE:mailto:sa\r\n m@northbridge.example\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n', newline="")
got = {f.excerpt for f in found(T / "retest.ics", "identifies_source") if f.severity == "high"}
check("the people in a calendar entry are reported", got == {"Dana Whitfield", "dana@northbridge.example", "Sam Okafor", "sam@northbridge.example"}, got)
(T / "saved.mbox").write_bytes(b"".join(b"From x Mon Nov 02 10:00:00 2026\nFrom: Dana Whitfield <dana@northbridge.example>\nSubject: Backlog %d\n\nSee the numbers.\n\n" % n for n in (1, 2)))
r = inspect_file.inspect(T / "saved.mbox")
check("a mailbox is opened, message by message", any("Dana Whitfield" in f.excerpt and f.severity == "high" for f in r.findings) and len([t for t in r.texts if "See the numbers" in t]) == 2, (r.errors, r.texts))

shutil.rmtree(T, ignore_errors=True)
print("failures:", fails)
sys.exit(bool(fails))
