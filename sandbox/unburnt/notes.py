"""One risk note per file, put together by code from what the tools found.

A model that copies findings into notes drops some and bends others: on 21 December the small local
model wrote "nothing found" for a photo with its GPS position in it. So the facts are copied here, and
the model's part is the one thing code cannot do: say, in a sentence, what the reporter should do with
the file. That sentence is checked too. A number or a quote in it that is not in the file's own
findings keeps it out of the note.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import inspect_file

HOW = {"pixels": "every page turned into an image and rebuilt", "strip": "metadata removed, text kept"}
PLAIN = {"ExifIFD:OwnerName": "the camera owner's name", "ExifIFD:SerialNumber": "the camera's serial number"}
ADDRESS = re.compile(r"h(?:xx|tt)ps?://[^\s\"'<>]+|\\\\[^\s\"'<>]+")


def load(p: Path) -> dict | None:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def listed(findings: list[dict], kinds: tuple[str, ...], severities: tuple[str, ...] = ("high", "medium", "low")) -> list[str]:
    """Each finding on a line, most serious first, one line per address."""
    out, seen = [], set()
    order = sorted((f for f in findings if f["kind"] in kinds and f["severity"] in severities),
                   key=lambda f: ("high", "medium", "low").index(f["severity"]))
    for f in order:
        excerpt = " ".join(f["excerpt"].split())
        key = m[0].rstrip("\\") if (m := ADDRESS.search(excerpt)) else (f["detail"], excerpt)
        if key in seen:
            continue
        seen.add(key)
        detail = f["detail"].split(" (ties the file", 1)[0]
        said = ": ".join(x for x in (PLAIN.get(detail, f["detail"]), "" if f["kind"] == "printer_dots" else excerpt) if x)
        out.append(f"{said} ({f['where']})" + (", only if someone clicks it" if f["kind"] == "call_home" and f["severity"] == "low" else ""))
    return out


def copy_line(copy: dict | None) -> tuple[str, str]:
    """(the note's line, a short state for the digest)"""
    if not copy:
        return "NONE YET: run `unburnt clean` on this file", "NO COPY YET"
    if copy.get("error"):
        return f"NONE, QUARANTINED: the file could not be copied ({copy['error']})", "QUARANTINED"
    if copy["high_left"] != 0:
        why = "the check on the copy did not finish" if copy["high_left"] is None else f"{copy['high_left']} high findings are still in the copy"
        return f"NONE, QUARANTINED: {why}", "QUARANTINED"
    extra = [f"printer dots removed from {n} page{'s' if n != 1 else ''}" for n in [copy.get("dot_pages")] if n]
    extra += [f"{n} QR code{'s' if n != 1 else ''} covered" for n in [copy.get("qr_covered")] if n]
    return (f"{copy['output']} ({copy['mode']}: {'; '.join([HOW[copy['mode']], *extra])}). Checked again: 0 high findings",
            f"copy ok ({copy['mode']})")


def words_of(read: dict | None) -> tuple[list[str], str]:
    if read is None:
        return ["not read by a model: only what the scan printed (the first 900 characters) has been looked at"], "words not read"
    if read.get("no_text"):
        return ["no text in the file, so nothing was read: a person has to look at the pages"], "no text to read"
    lines = [] if read["complete"] else [f"NOT FULLY READ ({read.get('error') or 'part of it did not come back'}): a person has to read this file"]
    found = sorted(read["passages"], key=lambda q: not q["sure"])
    lines += [("" if q["sure"] else "maybe: ") + f'"{q["quote"]}"' + (f" ({q['gives_away']})" if q["gives_away"] else "") for q in found]
    sure = sum(q["sure"] for q in found)
    short = (f"words: {sure} sentence{'s' if sure != 1 else ''} point{'s' if sure == 1 else ''} to the source" if sure else "")
    return lines or ["nothing found"], short if read["complete"] else "WORDS NOT FULLY READ"


def advice_in(text: str, names: list[str]) -> dict[str, str]:
    """`file: sentence` lines. A name may be cut short, as long as only one file starts that way."""
    out = {}
    for ln in text.splitlines():
        ln = re.sub(r"^\s*(?:[-*]\s+|\d+[.)]\s+)", "", re.sub(r"[*`]{2,}|`", "", ln))
        name, colon, said = ln.partition(":")
        name, said = name.strip(), " ".join(said.split())
        hits = [n for n in names if n == name] or [n for n in names if name and n.startswith(name)]
        if colon and said and len(hits) == 1:
            out[hits[0]] = said
    return out


def unfounded(said: str, facts: str) -> str | None:
    """The first number (four digits or more) or quoted phrase in the model's line that the file's findings do not hold."""
    have = re.sub(r"(?<=\d)[^\w\s]+(?=\d)", "", facts)
    for m in re.finditer(r"\d(?:[\d.,:/-]*\d)?", said):
        n = re.sub(r"\D", "", m[0])
        if len(n) >= 4 and n not in have and m[0] not in facts:
            return m[0]
    flat = " ".join(facts.lower().split())
    for m in re.finditer(r"[\"\u201c]([^\"\u201d]{12,})[\"\u201d]", said):
        if " ".join(m[1].lower().split()).rstrip(".,") not in flat:
            return m[0]
    return None


def build(inbox: Path, reports: Path, out: Path, advice: Path) -> tuple[list[str], int]:
    """Write every note. Returns the digest's lines and how many files still need a line or a copy."""
    files = sorted(p.name for p in inbox.iterdir() if p.is_file() and not p.name.startswith("."))
    given = advice_in(advice.read_text(encoding="utf-8"), files) if advice.exists() else {}
    out.mkdir(parents=True, exist_ok=True)
    digest, refused, missing, waiting = [], [], 0, 0
    calls, dots, quarantined = [], [], []
    for name in files:
        rep, read, copy = (load(reports / f"{name}{end}.json") for end in ("", ".read", ".clean"))
        if rep is None:
            digest.append(f"{name} | NOT INSPECTED: run `unburnt scan` first")
            waiting += 1
            continue
        got = rep["findings"]
        safe, state = copy_line(copy)
        words, words_short = words_of(read)
        home, who = listed(got, ("call_home",)), listed(got, ("printer_dots", "identifies_source"))
        to_ai, qr = listed(got, ("ai_instruction",)), listed(got, ("qr_code",))
        rest = listed(got, tuple({f["kind"] for f in got} - {"call_home", "printer_dots", "identifies_source", "ai_instruction", "qr_code"}))
        body = [f"Safe copy: {safe}"]
        for title, lines in (("Would call home", home), ("Could identify the source", who), ("Written to an AI", to_ai),
                             ("In a QR code", qr), ("Also in the file", rest), ("In the words", words)):
            if lines == ["nothing found"] or not lines:
                if title in ("Would call home", "Could identify the source", "Written to an AI", "In the words"):
                    body.append(f"{title}: nothing found")
            else:
                body += [f"{title}:", *(f"- {x}" for x in lines)]
        body += [f"! the inspector could not finish: {e}" for e in rep["errors"]]
        said = inspect_file.defang(given[name]).replace("hxxp[:]//", "hxxp://").replace("hxxps[:]//", "hxxps://") if name in given else None
        if said and (bad := unfounded(said, "\n".join([json.dumps(rep, ensure_ascii=False).replace("\\\\", "\\"), *body]))):
            refused.append(f"! {name}: your line was left out, because {bad} is not in this file's findings")
            said = None
        note = [f"# {name}", *([f"What to do: {said}"] if said else []), *body, "",
                "_Everything but \"What to do\" is copied by the tool from what it found, not written by the model._"]
        (out / f"{name}.md").write_text("\n".join(note) + "\n", encoding="utf-8")  # the reports are defanged already
        missing += said is None
        waiting += state == "NO COPY YET"
        serious = [k for k, v in (("CALLS HOME when opened", listed(got, ("call_home",), ("high",))), ("text written to an AI", to_ai), ("QR code", qr)) if v]
        short = [x.rsplit(" (", 1)[0][:110] for x in listed(got, ("printer_dots", "identifies_source"), ("high",))]
        digest.append(" | ".join([name, state, "; ".join([*serious, *short, *([words_short] if words_short else [])]) or "nothing serious found"]))
        calls += [name] * bool(listed(got, ("call_home",), ("high",)))
        dots += [name] * any(f["kind"] == "printer_dots" for f in got)
        quarantined += [name] * (state == "QUARANTINED")
    head = [f"NOTES: {len(files)} files, notes in {out}. {len(files) - waiting - len(quarantined)} safe copies ready, {len(quarantined)} quarantined, "
            f"{len(calls)} would have called home when opened, {len(dots)} with printer dots."]
    tail = refused + ([f"! {missing} file{'s have' if missing != 1 else ' has'} no \"What to do\" line yet"] if missing else ["Every note has its \"What to do\" line."])
    return head + digest + tail, missing + waiting
