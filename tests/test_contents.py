"""Words and files that sit inside other files: spreadsheet cells, comments, email attachments, archives.

Needs the sandbox's tools (exiftool, poppler, LibreOffice), so run it in the sandbox image:
    docker run --rm --network none -v "$PWD:/repo" -w /repo unburnt-sandbox python3 tests/test_contents.py
"""
import io
import re
import sys
import tempfile
import zipfile
from email.message import EmailMessage
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sandbox"))
import docx  # noqa: E402
import openpyxl  # noqa: E402
import pymupdf  # noqa: E402
from PIL import Image  # noqa: E402
from unburnt import clean, inspect_file  # noqa: E402

fails = 0
T = "http://tracker.example.org/x.png"


def check(what, ok, seen=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", what, "" if ok else f"\n     {str(seen)[:900]}")


def rewrite(data, change):
    """The same Office file with some of its parts changed."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as a, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as b:
        for n in a.namelist():
            b.writestr(n, change(n, a.read(n).decode("utf-8")) if n.endswith((".xml", ".rels")) else a.read(n))
    return out.getvalue()


def word(*paras, tracked=False):
    d, f = docx.Document(), io.BytesIO()
    for p in paras:
        d.add_paragraph(p)
    d.save(f)
    rel = f'<Relationship Id="rId99" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="{T}" TargetMode="External"/></Relationships>'
    return rewrite(f.getvalue(), lambda n, x: x.replace("</Relationships>", rel) if n == "word/_rels/document.xml.rels" else x) if tracked else f.getvalue()


def sheet(rows, inline):
    """A workbook with its words in the cells (as openpyxl writes them) or in the shared table (as Excel does)."""
    wb, f = openpyxl.Workbook(), io.BytesIO()
    for r in rows:
        wb.active.append(r)
    wb.save(f)
    if inline:
        return f.getvalue()
    table = []

    def move(m):
        table.append(m[2])
        return f'<c r="{m[1]}" t="s"><v>{len(table) - 1}</v></c>'

    data = rewrite(f.getvalue(), lambda n, x: re.sub(r'<c r="(\w+)" t="inlineStr"><is><t>([^<]*)</t></is></c>', move, x) if n.startswith("xl/worksheets/") else x)
    out = io.BytesIO(data)
    with zipfile.ZipFile(out, "a") as z:
        z.writestr("xl/sharedStrings.xml", "<sst>" + "".join(f"<si><t>{t}</t></si>" for t in table) + "</sst>")
    return out.getvalue()


def pdf(comment=None, packed=None, text="Page one."):
    d = pymupdf.open()
    page = d.new_page()
    page.insert_text((72, 72), text)
    if comment:
        a = page.add_text_annot((200, 200), comment[1])
        a.set_info(title=comment[0], content=comment[1])
        a.update()
    if packed:
        d.embfile_add(packed[0], packed[1], filename=packed[0])
    return d.tobytes()


def mail(subject, body, *files, html=None):
    m = EmailMessage()
    m["From"], m["Subject"], m["Date"] = "Ana Ruiz <ana.ruiz@example.net>", subject, "Mon, 14 Dec 2026 08:12:00 +0000"
    m.set_content(body)
    if html:
        m.add_alternative(html, subtype="html")
    for name, data in files:
        m.add_attachment(data, maintype="application", subtype="octet-stream", filename=name)
    return m.as_bytes()


def packed(*files):
    f = io.BytesIO()
    with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files:
            z.writestr(name, data)
    return f.getvalue()


with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    out = td / "clean"

    def look(name, data):
        (td / name).write_bytes(data)
        return inspect_file.inspect(td / name)

    def has(r, kind, text, severity="high"):
        return any(f.kind == kind and f.severity == severity and text in f"{f.where} {f.detail} {f.excerpt}" for f in r.findings)

    def words(r):
        return "\n".join(r.texts)

    def copy(name):
        res = clean.pixels(td / name, out)
        left = inspect_file.inspect(res["output"])
        check(f"{name}: nothing serious is left in the copy", not left.errors and not any(f.severity == "high" for f in left.findings), left)
        return res

    for inline in (False, True):
        r = look("pay.xlsx", sheet([["Name", "Paid"], ["Tom Okafor", 84.1], ["Lab courier", 1220]], inline))
        check(f"a spreadsheet's cells are read, row by row (text {'in the cell' if inline else 'in the shared table'})", "Tom Okafor, 84.1\nLab courier, 1220" in words(r), words(r))
    r = look("note.docx", word("Handover notes", "Only Tom & I had the key."))
    check("each paragraph is on its own line, with its characters intact", "Handover notes\nOnly Tom & I had the key." in words(r), words(r))
    r = look("c.pdf", pdf(comment=("Dana Whitfield", "Do not show this to Tom.")))
    check("a PDF comment's author is named and its words are read", has(r, "identifies_source", "Dana Whitfield") and "Do not show this to Tom." in words(r), r)
    r = look("p.pdf", pdf(packed=("draft.docx", word("The real numbers are in the blue binder.", tracked=True))))
    check("a file packed inside a PDF is inspected and read", has(r, "call_home", T) and "blue binder" in words(r) and has(r, "hidden_content", "draft.docx", "medium"), r)
    check("lines a page broke are joined, rows of a table are not",
          inspect_file.unwrap("The meeting on the fourth was only attended by three\nof us, and I took the notes.\n\nName     Paid\nTom      84\n")
          == "The meeting on the fourth was only attended by three of us, and I took the notes.\nName     Paid\nTom      84")

    msg = mail("Station 4 logger, as discussed", "See the attached. It went to three people.",
               ("minutes.docx", word("It only goes to four of us.", tracked=True)), ("scan.pdf", pdf(text="Second attachment.")))
    r = look("tip.eml", msg)
    check("a tracker in an email's attachment is found, and says where", has(r, "call_home", "attached, minutes.docx") and has(r, "call_home", T), r)
    check("subject, message and attachments are all read", all(x in words(r) for x in ("Station 4 logger", "three people", "four of us", "Second attachment")), words(r))
    check("the sender is named in words", has(r, "identifies_source", "who the message says it is from Ana Ruiz"), r)
    res = copy("tip.eml")
    check("the copy holds the message and both attachments", res["pages"] == 5, res)  # message, label, minutes, label, scan

    r = look("inner.eml", mail("Fwd", "Zipped.", ("all.zip", packed(("a/b/minutes.docx", word("Deep words here.", tracked=True)), ("../../etc/x.txt", b"A plain file with enough words in it.")))))
    check("an archive in an email is opened", has(r, "call_home", T) and "Deep words here." in words(r) and "enough words" in words(r), r)
    copy("inner.eml")
    check("no file lands outside the temporary folder", not (td.parent.parent / "etc" / "x.txt").exists() and sorted(p.name for p in td.iterdir() if p.is_dir()) == ["clean"])

    z = packed(("a.txt", b"hello there, this is a letter"))
    for _ in range(4):
        z = packed(("again.zip", z))
    r = look("deep.zip", z)
    check("files packed too deep are said, not skipped", any("deep" in e for e in r.errors), r)
    r = look("bomb.zip", packed(*[(f"{i}.txt", b"x") for i in range(101)]))
    check("an archive with too many files is said", any("101 files" in e for e in r.errors), r)
    for name, data, why in (("deep.zip", z, "deep"), ("song.eml", mail("s", "b", ("voice.bin", bytes(range(256)) * 40)), "voice.bin")):
        (td / name).write_bytes(data)
        try:
            clean.pixels(td / name, out)
            check(f"{name}: no copy when a part of it cannot be shown", False)
        except Exception as e:  # noqa: BLE001
            check(f"{name}: no copy when a part of it cannot be shown", why in str(e) and not (out / f"{Path(name).stem}.unburnt.pdf").exists(), e)

    ims = [Image.new("RGB", (900, 600), c) for c in ("white", "lightgrey", "white")]
    ims[0].save(td / "fax.tif", save_all=True, append_images=ims[1:])
    check("every page of a scanned TIFF is in the copy", copy("fax.tif")["pages"] == 3)
    ex = Image.Exif()
    ex[274] = 6  # a phone held upright
    Image.new("RGB", (800, 400), "white").save(td / "phone.jpg", exif=ex)
    res = copy("phone.jpg")
    with pymupdf.open(res["output"]) as d:
        check("a phone photo is the right way up in the copy", d[0].rect.height > d[0].rect.width, d[0].rect)

    evil = mail("Link", "", html=f'<p>Read <a href="https://evil.example.org/a">this</a><img src="{T}"></p><style>x</style>')
    r = look("web.eml", evil)
    check("an email's web part is still inspected", has(r, "call_home", T), r)
    copy("web.eml")

print("failures:", fails)
sys.exit(1 if fails else 0)
