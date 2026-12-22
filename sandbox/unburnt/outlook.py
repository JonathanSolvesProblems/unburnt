"""Outlook's .msg files: one message with its attachments, as records in a small file system of its own.

Turned into the same kind of message an .eml gives, so everything the desk does with an email it does with
these too. Formats: [MS-CFB] for the container, [MS-OXMSG] for the records, [MS-OXRTFCP] for the packed RTF.
"""
from __future__ import annotations

import datetime
import email.message
import email.parser
import email.policy
import re
import struct

DAMAGED = "the Outlook message is damaged: part of it is missing"
MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


class Compound:
    """The folders and streams in a compound file. A chain of sectors that goes in a circle, or out of the file, is
    an error: what was lost could be the part that matters."""

    def __init__(self, d: bytes):
        if d[:8] != MAGIC or len(d) < 1536:
            raise ValueError("not a compound file")
        self.d = d
        self.size = 1 << min(struct.unpack_from("<H", d, 30)[0], 12)
        self.small = 1 << min(struct.unpack_from("<H", d, 32)[0], 9)
        first_dir, _, self.cutoff, first_small, _, more, _ = struct.unpack_from("<7I", d, 48)
        fat = list(struct.unpack_from("<109I", d, 76))
        seen = set()
        while more < len(d) // self.size and more not in seen:
            seen.add(more)
            *part, more = struct.unpack(f"<{self.size // 4}I", self.sector(more))
            fat += part
        self.next = [x for s in fat if s < len(d) // self.size for x in struct.unpack(f"<{self.size // 4}I", self.sector(s))]
        table = self.chain(first_small)
        self.next_small = struct.unpack(f"<{len(table) // 4}I", table[:len(table) // 4 * 4])
        raw = self.chain(first_dir)
        self.entries = [raw[i:i + 128] for i in range(0, len(raw) - 127, 128)]
        if not self.entries:
            raise ValueError("a compound file with nothing in it")
        self.minis = self.chain(struct.unpack_from("<I", self.entries[0], 116)[0])

    def sector(self, i: int) -> bytes:
        return self.d[(i + 1) * self.size:(i + 2) * self.size].ljust(self.size, b"\0")

    def chain(self, i: int) -> bytes:
        out, seen = [], set()
        while i < len(self.next) and i not in seen and (i + 1) * self.size < len(self.d):
            seen.add(i)
            out.append(self.sector(i))
            i = self.next[i]
        if i < 0xFFFFFFFE:  # neither the end of a chain nor an empty one
            raise ValueError(DAMAGED)
        return b"".join(out)

    def folder(self, i: int) -> dict[str, int]:
        """What is in a folder: name -> number."""
        out, seen, todo = {}, set(), [struct.unpack_from("<I", self.entries[i], 76)[0]]
        while todo:
            n = todo.pop()
            if n >= len(self.entries) or n in seen:
                continue
            seen.add(n)
            e = self.entries[n]
            out[e[:max(0, min(struct.unpack_from("<H", e, 64)[0], 64) - 2)].decode("utf-16-le", "replace")] = n
            todo += struct.unpack_from("<2I", e, 68)
        return out

    def stream(self, n: int) -> bytes:
        i, size = struct.unpack_from("<IQ", self.entries[n], 116)
        size &= 0xFFFFFFFF
        if size >= self.cutoff:
            return self.all_of(self.chain(i), size)
        out, seen = [], set()
        while i < len(self.next_small) and i not in seen:
            seen.add(i)
            out.append(self.minis[i * self.small:(i + 1) * self.small])
            i = self.next_small[i]
        return self.all_of(b"".join(out), size)

    @staticmethod
    def all_of(data: bytes, size: int) -> bytes:
        if len(data) < size:
            raise ValueError(DAMAGED)
        return data[:size]


START = (b"{\\rtf1\\ansi\\mac\\deff0\\deftab720{\\fonttbl;}{\\f0\\fnil \\froman \\fswiss \\fmodern \\fscript \\fdecor MS Sans SerifSymbolArialTimes New RomanCourier"
         b"{\\colortbl\\red0\\green0\\blue0\r\n\\par \\pard\\plain\\f0\\fs20\\b\\i\\u\\tab\\tx")


def unpacked_rtf(d: bytes) -> bytes:
    """Outlook packs a message's formatted text by pointing back at the last 4,096 letters it wrote."""
    if len(d) < 16 or d[8:12] == b"MELA":
        return d[16:]
    if d[8:12] != b"LZFu":
        return b""
    most = min(struct.unpack_from("<I", d, 4)[0], 50_000_000)
    ring, at, out, i = bytearray(START.ljust(4096, b" ")), len(START), bytearray(), 16
    while i < len(d) and len(out) < most:
        flags = d[i]
        i += 1
        for bit in range(8):
            if flags >> bit & 1:
                if i + 1 >= len(d):
                    return bytes(out)
                ref = d[i] << 8 | d[i + 1]
                i += 2
                here, count = ref >> 4, (ref & 15) + 2
                if here == at % 4096:  # points at where the next letter goes: the end
                    return bytes(out)
                letters = (here + k for k in range(count))
            else:
                if i >= len(d):
                    return bytes(out)
                ring[at % 4096] = d[i]
                out.append(d[i])
                at, i = at + 1, i + 1
                continue
            for k in letters:
                b = ring[k % 4096]
                ring[at % 4096] = b
                out.append(b)
                at += 1
    return bytes(out)


KEPT = ("From", "Sender", "Reply-To", "Return-Path", "To", "Cc", "Bcc", "Date", "Message-ID", "User-Agent", "X-Mailer", "X-Originating-IP",
        "X-Sender-IP", "Received", "Delivered-To", "X-Original-To", "Envelope-To")


def message(d: bytes) -> email.message.EmailMessage:
    c = Compound(d)
    return _message(c, 0, 32)


def _message(c: Compound, at: int, head: int, deep: int = 0) -> email.message.EmailMessage:
    here = c.folder(at)

    def get(tag: str, where: dict[str, int] = here) -> str:
        """One of a message's properties, as text. Older files keep one byte a letter."""
        for name, n in where.items():
            if name.upper().startswith(f"__SUBSTG1.0_{tag}") and name[-4:].upper() in ("001F", "001E"):
                b = c.stream(n)
                if name[-1] in "Ff":
                    return b.decode("utf-16-le", "replace").rstrip("\0")
                try:
                    return b.decode("utf-8").rstrip("\0")
                except UnicodeDecodeError:
                    return b.decode("cp1252", "replace").rstrip("\0")
        return ""

    def raw(tag: str, where: dict[str, int] = here) -> bytes:
        return next((c.stream(n) for name, n in where.items() if name.upper() == f"__SUBSTG1.0_{tag}0102"), b"")

    props = next((c.stream(n) for name, n in here.items() if name.lower().startswith("__properties_version")), b"")[head:]
    when = {struct.unpack_from("<I", props, i)[0]: struct.unpack_from("<Q", props, i + 8)[0] for i in range(0, len(props) - 15, 16)}
    m = email.message.EmailMessage(policy=email.policy.default)

    def put(name: str, value: str) -> None:
        value = re.sub(r"[\x00-\x1f\x7f\ud800-\udfff]+", " ", value).strip()
        if value and (name == "Received" or name not in m):
            try:
                m[name] = value[:2000]
            except (ValueError, IndexError, AttributeError, TypeError):  # an address no mail program would write
                m[f"X-Unread-{name}"] = ascii(value[:500])

    sent = email.parser.HeaderParser(policy=email.policy.compat32).parsestr(get("007D"))
    for name in KEPT:
        for v in sent.get_all(name) or []:
            put(name, str(v))
    who = [get(t) for t in ("0C1A", "5D01", "0C1F")]  # the sender's name, internet address, and address in the company's own directory
    name = '"' + re.sub(r'["\\<>]', "", who[0]) + '"' if who[0] else ""
    put("From", " ".join(filter(None, (name, f"<{who[1] or who[2]}>" if "@" in who[1] + who[2] else who[2]))))
    put("To", get("0E04"))
    put("Cc", get("0E03"))
    put("Bcc", get("0E02"))
    put("Subject", get("0037"))
    for tag, name in (("0040", "X-Outlook-Received-By"), ("0076", "X-Outlook-Received-Address"), ("5D07", "X-Outlook-Received-Address"),
                      ("3FF8", "X-Outlook-Created-By"), ("3FFA", "X-Outlook-Last-Changed-By")):
        put(name, get(tag))
    stamp = when.get(0x00390040) or when.get(0x0E060040)
    if stamp and "Date" not in m:
        try:
            m["Date"] = datetime.datetime(1601, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(microseconds=stamp // 10)
        except (OverflowError, ValueError):
            pass

    plain, web, rtf = get("1000"), raw("1013"), unpacked_rtf(raw("1009"))
    m.set_content(_clean(plain) if plain.strip() else "\n")
    page = get("1013") or _decoded(web)
    if page.strip():
        m.add_alternative(_clean(page), subtype="html")
    elif rtf.strip() and (b"\\fromhtml" in rtf or not plain.strip()):  # the web page, or all the words there are, sit in the packed text
        m.add_attachment(rtf, maintype="text", subtype="rtf", filename="message text.rtf")
    for name, n in here.items():
        if not name.lower().startswith("__attach_version1.0_"):
            continue
        a = c.folder(n)
        called = _clean(get("3707", a) or get("3704", a) or get("3001", a)) or "unnamed"
        inner = next((k for x, k in a.items() if x.upper() == "__SUBSTG1.0_3701000D"), None)
        if inner is not None and deep < 5 and any(x.lower().startswith("__properties") for x in c.folder(inner)):
            m.add_attachment(_message(c, inner, 24, deep + 1), filename=called + ".eml")
        elif data := raw("3701", a):
            m.add_attachment(data, maintype="application", subtype="octet-stream", filename=called)
        else:  # nothing in it that can be opened: a link to a file on a server, or an object of some program
            link = get("3708", a) or get("370D", a)
            m.add_attachment(f"This attachment holds no file. {('It points to ' + _clean(link)) if link else ''}".encode(), maintype="text", subtype="plain", filename=called + ".missing.txt")
    return email.message_from_bytes(m.as_bytes(), policy=email.policy.default)


def _clean(s: str) -> str:
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace"))


def _decoded(b: bytes) -> str:
    said = re.search(rb"charset\s*=\s*[\"']?\s*([\w-]+)", b[:3000], re.I)
    for enc in ([said[1].decode()] if said else []) + ["utf-8"]:
        try:
            return b.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return b.decode("cp1252", "replace")
