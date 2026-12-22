"""What .doc, .xls and .ppt files remember about the people who worked on them, besides the author field.

Word up to 2003 kept the last ten people who saved a document, each with the folder they saved it in. In
2003 that list named the officials behind a UK government dossier on Iraq. Excel keeps the name of the
last person who had the workbook open, and both can keep the printer. All of it sits in the file's
binary records, so it is read from there: nothing in this module opens the file in a program.
"""
from __future__ import annotations

import re
import struct

_PATH = re.compile(r"[A-Za-z]:|\\\\|[\w ]\\|\.(?:doc|dot|asd|rtf|wpd)\b", re.I)
_NAME = re.compile(r"[ -~\xa0-\u024f\u0370-\u05ff\u3040-\u9fff]{2,}")


def save_history(d: bytes) -> list[tuple[str, str]]:
    """(who, where) for each save, oldest first: a table of strings, a name then a path, by turns."""
    for m in re.finditer(rb"\xff\xff([\x02-\x28])\x00\x00\x00", d):
        n, at, out = m[1][0], m.end(), []
        while len(out) < n and at + 2 <= len(d):
            size = struct.unpack_from("<H", d, at)[0]
            s = d[at + 2:at + 2 + 2 * size].decode("utf-16-le", "replace")
            if size > 400 or re.search(r"[\x00-\x1f\ufffd]", s):
                break
            out.append(s)
            at += 2 + 2 * size
        if n % 2 == 0 and len(out) == n and all(_PATH.search(p) for p in out[1::2]):
            return list(zip(out[::2], out[1::2]))
    return []


def printers(d: bytes) -> list[str]:
    """Windows' own record of a printer's settings starts with its name, in a field of 64 bytes."""
    got = set()
    for m in re.finditer(rb"\x01\x04[\s\S]{2}[\xdc\x9c\x94]\x00", d):
        s = d[max(0, m.start() - 64):m.start()].decode("utf-16-le", "replace").split("\0")[0].strip()
        if len(s) > 2 and _NAME.fullmatch(s):
            got.add(s)
    return sorted(got)


def last_user(d: bytes) -> list[str]:
    """Excel's WRITEACCESS record: the user name set in the Excel that last opened the workbook."""
    got = set()
    for m in re.finditer(rb"\x5c\x00\x70\x00([\s\S]{112})", d):
        size, wide = struct.unpack_from("<HB", m[1])
        if 0 < size <= 109 and wide in (0, 1):
            s = m[1][3:3 + size * (1 + wide)].decode("utf-16-le" if wide else "latin-1", "replace").strip()
            if _NAME.fullmatch(s):
                got.add(s)
    return sorted(got)
