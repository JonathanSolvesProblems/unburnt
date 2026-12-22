"""Files that hold other files: an email with attachments, a zip archive.

A reporter gets one email, so it stays one file on the desk: everything in it is inspected and read
with it, and its safe copy is the message followed by what was attached. Nothing here is written
outside a temporary folder, and no path from inside an archive is ever used as a path.
"""
from __future__ import annotations

import email
import email.message
import email.policy
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

from . import outlook

DEEPEST = 3  # an archive in an email in an archive
MOST = 100  # files in one email or archive
LARGEST = 300_000_000  # bytes of everything in it, unpacked


@dataclass
class Piece:
    name: str
    data: bytes


def safe_name(name: str) -> str:
    """The file's own name with nothing in it that means something to a shell, a path or LibreOffice. Cut by
    bytes, as Linux counts them: 80 Chinese characters are 240."""
    def cut(s: str, most: int) -> str:
        return s.encode("utf-8", "ignore")[:most].decode("utf-8", "ignore")
    name = re.sub(r"[^\w.\- ]", "_", Path(name.replace("\\", "/")).name).strip(". ") or "file"
    stem, dot, end = name.rpartition(".")
    return f"{cut(stem, 120)}.{cut(end, 10)}" if dot else cut(name, 120)


OOXML_NAMES = (".docx", ".docm", ".dotx", ".dotm", ".xlsx", ".xlsm", ".xltx", ".xltm", ".pptx", ".pptm", ".potx", ".potm", ".ppsx", ".ppsm")


def is_zip(p: Path) -> bool:
    """A zip that starts as one. An old .doc or an Outlook message can have a whole zip somewhere inside, and Word
    and Outlook go by how the file starts."""
    with p.open("rb") as f:
        return f.read(2) == b"PK" and zipfile.is_zipfile(p)


def office_zip(p: Path) -> str | None:
    """An Office file is a zip too. Its own list of parts says so, whatever the file is called."""
    if not is_zip(p):
        return None
    try:
        with zipfile.ZipFile(p) as z:
            names = {n.replace("\\", "/").lstrip("/").lower() for n in z.namelist()}
    except (zipfile.BadZipFile, OSError, ValueError):
        return None
    return "ooxml" if "[content_types].xml" in names else "odf" if "content.xml" in names else None


def kind(p: Path, mime: str) -> str | None:
    end = p.suffix.lower()
    if end == ".zip":
        return "archive"
    if is_outlook(p, mime):
        return "email"
    if mime == "message/rfc822" or end in (".eml", ".mht", ".mhtml") or mime.startswith(("text/", "message/", "application/x-mime")) and _is_mail(p):
        return "email"
    return "archive" if (mime == "application/zip" or end in OOXML_NAMES and is_zip(p)) and not office_zip(p) else None


def is_outlook(p: Path, mime: str) -> bool:
    with p.open("rb") as f:
        return f.read(8) == outlook.MAGIC and (mime == "application/vnd.ms-outlook" or p.suffix.lower() in (".msg", ".oft"))


def load_email(p: Path) -> email.message.EmailMessage:
    data = p.read_bytes()
    return outlook.message(data) if data[:8] == outlook.MAGIC else email.message_from_bytes(data, policy=email.policy.default)


def _is_mail(p: Path) -> bool:
    """A web page saved as one file is an email inside, and Word saves it under the name .doc."""
    with p.open("rb") as f:
        head = f.read(4000)
    return bool(re.search(rb"^MIME-Version:", head, re.I | re.M) and re.search(rb"^Content-Type:\s*multipart/", head, re.I | re.M))


def of_email(msg: email.message.EmailMessage) -> tuple[list[tuple[str, str]], list[Piece]]:
    """(the message's own text parts, what is attached). A forwarded message counts as attached."""
    bodies, attached = [], []

    def go(part) -> None:
        ctype, fn = part.get_content_type(), part.get_filename()
        if ctype == "message/rfc822":
            for inner in part.get_payload():
                attached.append(Piece(f"{fn or str(inner.get('Subject') or 'forwarded message')}".removesuffix(".eml") + ".eml", inner.as_bytes()))
        elif part.is_multipart():
            for x in part.iter_parts() if hasattr(part, "iter_parts") else part.get_payload():
                go(x)
        elif fn or ctype not in ("text/plain", "text/html"):
            data = part.get_payload(decode=True) or b""
            if data:
                attached.append(Piece(fn or f"unnamed.{ctype.split('/')[-1]}", data))
        else:
            try:
                bodies.append((ctype, part.get_content()))
            except (LookupError, UnicodeError):  # a character set Python does not know
                bodies.append((ctype, (part.get_payload(decode=True) or b"").decode("utf-8", "replace")))

    go(msg)
    if len(attached) > MOST:
        raise ValueError(f"{len(attached)} files are attached, more than the {MOST} I open")
    return bodies, attached


def of_zip(p: Path) -> list[Piece]:
    out, total = [], 0
    with zipfile.ZipFile(p) as z:
        inside = [i for i in z.infolist() if not i.is_dir()]
        if len(inside) > MOST:
            raise ValueError(f"the archive holds {len(inside)} files, more than the {MOST} I open")
        for i in inside:
            if i.flag_bits & 1:
                raise ValueError(f"{i.filename} is locked with a password")
            with z.open(i) as f:  # the size an archive states is only a claim, so count what comes out
                data = f.read(LARGEST - total + 1)
            total += len(data)
            if total > LARGEST:
                raise ValueError(f"the archive unpacks to more than {LARGEST // 1_000_000} MB")
            if not re.match(r"__MACOSX/|.*\.DS_Store$", i.filename):
                out.append(Piece(i.filename, data))
    return out


def opened(p: Path, mime: str) -> list[Piece] | None:
    """What to put in the safe copy, in order; None when the file is not a container. An email's own page is its
    subject, date and words. Who sent it and who got it stay out of it: the note has them."""
    what = kind(p, mime)
    if what == "archive":
        return of_zip(p)
    if what != "email":
        return None
    msg = load_email(p)
    bodies, attached = of_email(msg)
    plain = "\n\n".join(b for t, b in bodies if t == "text/plain" and not re.search(r"<(?:html|img|link|body)\b", b, re.I)).strip()
    rich = "\n\n".join(_words(b) for t, b in bodies if t != "text/plain" or re.search(r"<(?:html|img|link|body)\b", b, re.I)).strip()
    # Most messages say everything twice, as text and as a web page. The one that says more goes in the copy,
    # and the other with it when it says something else.
    words, other = sorted((plain, rich), key=len, reverse=True) if 2 * len(plain) < len(rich) else (plain, rich)
    has, more = (set(re.findall(r"\w+", x.lower())) for x in (words, other))
    if more and len(more - has) > 0.3 * len(more):
        words += "\n\n" + other
    head = [f"Subject: {msg.get('Subject', '(none)')}", f"Date: {msg.get('Date', '(none)')}", "Sender, recipients and delivery details: left out of this copy, see the note"]
    head += [f"Attached: {', '.join(a.name for a in attached)}"] * bool(attached)
    return [Piece("message.txt", ("\n".join(head) + "\n\n" + (words or "(no text)") + "\n").encode("utf-8-sig")), *attached]


def _words(markup: str) -> str:
    """What a web page says, as plain text. A link shows where it leads."""
    import html
    x = re.sub(r"<(script|style|head)\b.*?</\1\s*>|<!--.*?-->", " ", markup, flags=re.S | re.I)
    x = re.sub(r"\s+", " ", x)
    x = re.sub(r"<br\s*/?>|</(?:p|div|tr|li|h\d)\s*>", "\n", x, flags=re.I)
    x = html.unescape(re.sub(r"<[^>]+>", " ", x))
    return "\n".join(ln.strip() for ln in re.sub(r"[ \t]+", " ", x).split("\n"))
