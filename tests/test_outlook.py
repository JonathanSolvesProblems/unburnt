"""Outlook's .msg files, and other files that hold a zip without being one.

Runs inside the sandbox image:
  docker run --rm --network none -v "$PWD:/repo" -w /repo --entrypoint /opt/unburnt/bin/python3 \
    unburnt-sandbox:dev tests/test_outlook.py
"""
import io
import struct
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "sandbox"))
from unburnt import contents, inspect_file, outlook  # noqa: E402

fails = 0
HOST = "beacon.example.com"
END, FREE, FAT = 0xFFFFFFFE, 0xFFFFFFFF, 0xFFFFFFFD


def check(what: str, ok: bool, got="") -> None:
    global fails
    fails += not ok
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else f"\n       got: {str(got)[:900]}"))


def compound(tree: dict) -> bytes:
    """A compound file (MS-CFB) with these folders and streams. Small streams share sectors, as Outlook writes them."""
    sectors, fat, minis, small, entries = [], [], bytearray(), [], []

    def alloc(data: bytes) -> int:
        if not data:
            return END
        first, n = len(sectors), -(-len(data) // 512)
        for i in range(n):
            sectors.append(data[i * 512:(i + 1) * 512].ljust(512, b"\0"))
            fat.append(first + i + 1 if i < n - 1 else END)
        return first

    def add(name: str, node, kind: int) -> int:
        me = len(entries)
        e = {"name": name, "kind": kind, "child": FREE, "next": FREE, "start": 0, "size": 0}
        entries.append(e)
        if isinstance(node, dict):
            kids = [add(k, v, 1 if isinstance(v, dict) else 2) for k, v in node.items()]
            for a, b in zip(kids, kids[1:]):
                entries[a]["next"] = b
            e["child"] = kids[0] if kids else FREE
        elif len(node) >= 4096:
            e["start"], e["size"] = alloc(node), len(node)
        else:
            first, n = len(small), -(-len(node) // 64)
            small.extend(first + i + 1 if i < n - 1 else END for i in range(n))
            minis.extend(node.ljust(n * 64, b"\0"))
            e["start"], e["size"] = first if n else END, len(node)
        return me

    add("Root Entry", tree, 5)
    entries[0]["start"], entries[0]["size"] = alloc(bytes(minis)), len(minis)
    table = alloc(struct.pack(f"<{len(small)}I", *small).ljust(-(-len(small) * 4 // 512) * 512, b"\xff"))
    folder = alloc(b"".join(e["name"].encode("utf-16-le").ljust(64, b"\0") + struct.pack("<HBBIII", 2 * len(e["name"]) + 2, e["kind"], 1, FREE, e["next"], e["child"])
                            + b"\0" * 36 + struct.pack("<IQ", e["start"], e["size"]) for e in entries))
    n = 1
    while n * 128 < len(sectors) + n:
        n += 1
    at = list(range(len(sectors), len(sectors) + n))
    fat += [FAT] * n
    fat += [FREE] * (n * 128 - len(fat))
    head = outlook.MAGIC + b"\0" * 16 + struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6) + b"\0" * 6 + struct.pack("<9I", 0, n, folder, 0, 4096, table, 1, END, 0)
    head += struct.pack("<109I", *(at + [FREE] * (109 - n)))
    return head + b"".join(sectors) + struct.pack(f"<{len(fat)}I", *fat)


def text(**tags: str) -> dict:
    return {f"__substg1.0_{k[1:]}001F": v.encode("utf-16-le") for k, v in tags.items()}


def docx() -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Budget minutes.</w:t></w:r></w:p></w:body></w:document>')
        z.writestr("word/_rels/document.xml.rels", '<Relationships><Relationship Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
                   f'Target="http://{HOST}/doc.png" TargetMode="External"/></Relationships>')
    return b.getvalue()


web = f'<html><body><p>The second table is wrong.</p><img src="https://{HOST}/mail.png"></body></html>'
inner = {"__properties_version1.0": b"\0" * 24, **text(t0037="Night roster", t1000="Only four of us get this one.", t0C1A="M. Oduya")}
props = b"\0" * 32 + struct.pack("<IIQ", 0x00390040, 6, 134_102_880_000_000_000)
tree = {
    "__properties_version1.0": props, "__nameid_version1.0": {},
    **text(t0037="Fwd: Q3 sampling", t1000="The second table is wrong.", t0C1A="R. Example", t0C1F="/O=WORKS/CN=REXAMPLE", t5D01="r.example@works.example", t0E04="All ward managers",
           t0040="Dana Whitfield", t0076="d.whitfield@works.example", t3FFA="DWHITFIELD-LAPTOP\\dana",
           t007D="Received: from [10.20.30.40] by mx.works.example\r\nMessage-ID: <1@works.example>\r\nX-Originating-IP: [203.0.113.7]\r\n\r\n"),
    "__substg1.0_10130102": web.encode(),
    "__attach_version1.0_#00000000": {"__properties_version1.0": b"\0" * 8, **text(t3707="minutes.docx"), "__substg1.0_37010102": docx()},
    "__attach_version1.0_#00000001": {"__properties_version1.0": b"\0" * 8, **text(t3001="Night roster"), "__substg1.0_3701000D": inner},
    "__attach_version1.0_#00000002": {"__properties_version1.0": b"\0" * 8, **text(t3707="plan.xlsx", t3708=f"https://{HOST}/shared/plan.xlsx")},
    "__attach_version1.0_#00000003": {"__properties_version1.0": b"\0" * 8, **text(t3707="list.txt"), "__substg1.0_37010102": b"Ward 4, night of the third. " * 300},
}
T = Path(tempfile.mkdtemp())
p = T / "fwd.msg"
p.write_bytes(compound(tree))
r = inspect_file.inspect(p)
seen = {(f.severity, f.detail, f.excerpt) for f in r.findings}
said = "\n".join(map(str, sorted(seen))) + str(r.errors)
has = lambda sev, *words: any(s == sev and all(w in d + " " + e for w in words) for s, d, e in seen)  # noqa: E731

check("an Outlook message is an email", contents.kind(p, r.mime) == "email", r.mime)
check("nothing about it failed", not r.errors, r.errors)
check("the picture its web page loads is a call", has("high", "remote resource", f"{HOST}/mail.png"), said)
check("whose mailbox the copy comes from is said", has("high", "whose mailbox", "Dana Whitfield") and has("high", "whose mailbox", "d.whitfield@"), said)
check("so is the account that last changed it", has("high", "last changed", "DWHITFIELD-LAPTOP"), said)
check("the sender, with the address people outside would see", has("high", "who the message says", "R. Example", "<r.example@works.example>"), said)
check("the mail server's own headers are read", has("high", "internet address", "203.0.113.7") and has("medium", "delivery path", "10.20.30.40"), said)
check("who it was sent to", has("medium", "sent to", "All ward managers"), said)
check("the Word file attached to it is inspected", has("high", "linked picture", f"{HOST}/doc.png"), said)
check("a message attached to it is read", any("Only four of us" in t for t in r.texts) and has("high", "who the message says", "M. Oduya"), r.texts)
check("an attachment that is only a link says where to", any(f"https://{HOST}/shared/plan.xlsx" in t for t in r.texts), r.texts)
names = [x.name for x in contents.opened(p, r.mime)]
page = contents.opened(p, r.mime)[0].data.decode("utf-8-sig")
check("the safe copy holds the message and everything attached", len(names) == 5 and names[0] == "message.txt" and "minutes.docx" in names, names)
check("and not who sent it or who got it", "second table is wrong" in page and "2025" in page and not any(x in page for x in ("Example", "Whitfield", "ward managers")), page)

# ---------- the packed text, from the example in [MS-OXRTFCP] 3.1
packed = bytes.fromhex("2d0000002b0000004c5a4675f1c5c7a703000a00726370673132354232 0af32068656c090020627705b06c647d0a800fa0".replace(" ", ""))
check("Outlook's packed text is unpacked", outlook.unpacked_rtf(packed) == b"{\\rtf1\\ansi\\ansicpg1252\\pard hello world}\r\n", outlook.unpacked_rtf(packed))
only = {k: v for k, v in tree.items() if not k.startswith(("__substg1.0_1013", "__substg1.0_1000", "__attach"))}
rtf = b"{\\rtf1\\ansi{\\field{\\*\\fldinst INCLUDEPICTURE \"http://" + HOST.encode() + b"/r.png\"}}Only the four of us know.}"
p.write_bytes(compound({**only, "__substg1.0_10090102": struct.pack("<II4sI", len(rtf) + 12, len(rtf), b"MELA", 0) + rtf}))
r = inspect_file.inspect(p)
check("a message with nothing but packed text is read", any("Only the four" in t for t in r.texts) and any(f.severity == "high" and "INCLUDEPICTURE" in f.detail for f in r.findings), (r.texts, r.errors))

# ---------- damaged, or made to loop
whole = compound(tree)
for what, data in (("cut in half", whole[:len(whole) // 2]), ("cut near the end", whole[:-1500]), ("only a header", whole[:1600])):
    p.write_bytes(data)
    r = inspect_file.inspect(p)
    check(f"an Outlook message that is {what} is not given an all clear", bool(r.errors), (r.errors, [f.detail for f in r.findings]))
loop = bytearray(whole)
at = 512 * (struct.unpack_from("<I", whole, 76)[0] + 1)
loop[at:at + 512] = struct.pack("<128I", *([0] * 128))
p.write_bytes(loop)
check("one whose sectors point in a circle ends", bool(inspect_file.inspect(p).errors))

# ---------- a zip inside is not what the file is
old = T / "memo.doc"
old.write_bytes(outlook.MAGIC + b"\0" * 600 + ("\0\\\\" + HOST + "\\share\\t.dotm\0").encode("utf-16-le") + b"\0" * 600 + docx().replace(HOST.encode(), b"nothing.example.org"))
r = inspect_file.inspect(old)
check("an old .doc with a harmless .docx glued on is read as the .doc", any(HOST in f.excerpt and f.severity == "high" for f in r.findings), [(f.detail, f.excerpt) for f in r.findings])

print(f"\nfailures: {fails}")
sys.exit(1 if fails else 0)
