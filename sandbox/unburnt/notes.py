"""One risk note per file, put together by code from what the tools found.

A model that copies findings into notes drops some and bends others: on 21 December the small local
model wrote "nothing found" for a photo with its GPS position in it. So the facts are copied here, and
the model's part is the one thing code cannot do: say, in a sentence, what the reporter should do with
the file. That sentence is checked too. A number or a quote in it that is not in the file's own
findings keeps it out of the note.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from . import inspect_file

HOW = {"pixels": "every page turned into an image and rebuilt", "strip": "metadata removed, text kept"}
PLAIN = {"ExifIFD:OwnerName": "the camera owner's name", "ExifIFD:SerialNumber": "the camera's serial number"}
ADDRESS = re.compile(r"h(?:xx|tt)ps?://[^\s\"'<>]+|\\\\[^\s\"'<>]+")


NO_TEXT = "no text to read"
BATCH, TOLD = ".batch.json", ".told.json"  # the files the next brief is about, and those the reporter has had one for
READY = """NEXT: every note is written. Your next message is the brief itself, for the reporter, with nothing before it:
- one line of counts
- the three that matter most, worst first (the first three above unless you have a reason), each with what was found, as printed above, and what the reporter should do about it
- keep out of print whatever points at the source: never tell the reporter to quote, publish or answer to a name, address, serial or position
- the other numbered files, each by name with what was found, a few words each
- what a person has to decide or read
- every other file by name, on one line"""


def load(p: Path, sha: str) -> dict | None:
    """What was kept about this very file. A file that arrives under an old name starts from nothing."""
    try:
        kept = json.loads(p.read_text(encoding="utf-8"))
        return kept if kept.get("sha256") == sha else None
    except (OSError, ValueError, AttributeError):
        return None


def text_of(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8")
    except OSError:
        return ""


def kept_line(note: Path, sha: str) -> str | None:
    """The agent's line from the note as it stands: files done on an earlier day keep theirs."""
    old = text_of(note)
    m = re.match(r"# .*\nWhat to do: (.+)\n", old)
    return m[1] if m and sha in old else None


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


def pointing(findings: list[dict]) -> list[str]:
    """What points at one person or place, for the list the agent reads: one line for each kind of thing,
    so that eleven commenters are eleven names and not the same sentence eleven times."""
    by: dict[str, list[str]] = {}
    for f in sorted((f for f in findings if f["severity"] == "high" and f["kind"] in ("printer_dots", "identifies_source")), key=lambda f: f["kind"] != "printer_dots"):
        detail = f["detail"].split(" (ties the file", 1)[0]
        said = " ".join(f["excerpt"].split())[:100] if f["kind"] == "identifies_source" else ""
        got = by.setdefault(PLAIN.get(detail, detail), [])
        if said and said not in got:
            got.append(said)
    return [label + (": " + "; ".join(x[:3]) + (f"; and {len(x) - 3} more" if len(x) > 3 else "") if x else "") for label, x in by.items()]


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
        few = read.get("words")
        return [(f'only these words in the file: "{few}"' if few else "no text in the file, so nothing was read") + ": a person has to look at the pages"], NO_TEXT
    lines = [] if read["complete"] else [f"NOT FULLY READ ({read.get('error') or 'part of it did not come back'}): a person has to read this file"]
    found = sorted(read["passages"], key=lambda q: not q["sure"])
    lines += [("" if q["sure"] else "maybe: ") + f'"{q["quote"]}"' + (f" ({q['gives_away']})" if q["gives_away"] else "") for q in found]
    sure = sum(q["sure"] for q in found)
    first = found[0]["quote"] if sure else ""
    short = f'the words point to the source ({sure}): "{first[:110] + ("..." if len(first) > 110 else "")}"' if sure else ""
    lines = lines or ["nothing found"]
    if n := read.get("pictures"):
        lines.append(f"not read: the words in {n} picture{'s' if n != 1 else ''} in this file, so look at {'them' if n != 1 else 'it'} in the safe copy")
    return lines, short if read["complete"] else "WORDS NOT FULLY READ"


def advice_in(text: str, names: list[str]) -> dict[str, str]:
    """`file: sentence` lines. A name may be cut short, as long as only one file starts that way."""
    out = {}
    for ln in text.splitlines():
        ln = re.sub(r"[*`]{2,}|`", "", ln).strip()
        for ln in (ln, re.sub(r"^(?:[-*]\s+|\d+[.)]\s+)", "", ln)):  # as written first: a file can be called "1. Contract.pdf"
            name, colon, said = ln.partition(":")
            name, said = name.strip(), " ".join(said.split())
            hits = [n for n in names if n == name] or [n for n in names if name and n.startswith(name)]
            if colon and said and len(hits) == 1:
                out[hits[0]] = said
                break
    return out


def founded(number: str, facts: str, have: str) -> bool:
    """Is this number in the findings: as it is, rounded, or as the same date written another way?"""
    n = re.sub(r"\D", "", number)
    if len(n) < 4 or n in have or number in facts:
        return True
    if m := re.fullmatch(r"\d+\.(\d+)", number):
        return any(f"{float(x):.{len(m[1])}f}" == number for x in re.findall(r"\d+\.\d+", facts))
    parts = re.split(r"[/.-]", number)
    return len(parts) == 3 and all(x.isdigit() for x in parts) and any(
        sorted(map(int, parts)) == sorted(map(int, d.split("-"))) for d in re.findall(r"\d{4}-\d\d-\d\d", facts))


def unfounded(said: str, facts: str) -> str | None:
    """The first number (four digits or more) or quoted phrase in the model's line that the file's findings do not hold."""
    facts = re.sub(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])", "", facts)  # a checksum is not a finding, and holds many digits
    have = re.sub(r"(?<=\d)[^\w\s]+(?=\d)", "", facts)
    for m in re.finditer(r"\d(?:[\d.,:/-]*\d)?", said):
        if not founded(m[0], facts, have):
            return m[0]
    flat = " ".join(facts.lower().split())
    for m in re.finditer(r"[\"\u201c]([^\"\u201d]{12,})[\"\u201d]", said):
        if " ".join(m[1].lower().split()).rstrip(".,") not in flat:
            return m[0]
    return None


OUT = re.compile(r"\b(?:quote|quoted|quoting|publish|published|print|cite|share|repeat|use)\b", re.I)
NOT = re.compile(r"\b(?:not|never|don't|avoid|without|before|only after|hold|remove|leave out|unless|instead of|rather than)\b", re.I)


def exposes(said: str, pointing: list[str]) -> str | None:
    """The part of the model's line that sends out the very words that point at the source, if there is one.
    On 22 December it told the reporter to "quote only the facts about the manager/night shifts": one person's story."""
    for part in re.split(r"[.;,](?:\s|$)|\bbut\b", said):
        if not OUT.search(part) or NOT.search(part):
            continue
        words = {w for w in re.findall(r"[^\W\d_]{4,}|\d{4,}", part.lower()) if not OUT.fullmatch(w)}
        for p in pointing:
            if len(words & set(re.findall(r"[^\W\d_]{4,}|\d{4,}", p.lower()))) >= 2:
                return part.strip()
    return None


def build(inbox: Path, reports: Path, out: Path, advice: str = "") -> tuple[list[str], int]:
    """Write every note. `advice` holds the agent's lines; a line given earlier stays until the file changes.
    Returns the digest's lines and how many files still need a line or a copy."""
    files = sorted(p.name for p in inbox.iterdir() if p.is_file() and not p.name.startswith("."))
    given = advice_in(advice, files)
    try:  # the files of the last scan are the ones this brief is about
        batch = json.loads((reports / BATCH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        batch = None
    out.mkdir(parents=True, exist_ok=True)
    listing, quiet, refused, missing, waiting, earlier = [], [], [], [], 0, 0
    calls, dots, quarantined, talks_to_ai, codes, unread, copies = [], [], [], [], [], [], {}
    for name in files:
        sha = hashlib.sha256((inbox / name).read_bytes()).hexdigest()
        rep, read, copy = (load(reports / f"{name}{end}.json", sha) for end in ("", ".read", ".clean"))
        if rep is None:
            listing.append((99, name, "NOT INSPECTED: run `unburnt scan` first"))
            (out / f"{name}.md").write_text(f"# {name}\nNOT INSPECTED YET, so do not open it.\n", encoding="utf-8")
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
        line = given.get(name) or kept_line(out / f"{name}.md", sha)
        said = inspect_file.defang(line).replace("hxxp[:]//", "hxxp://").replace("hxxps[:]//", "hxxps://") if line else None
        if said and (bad := unfounded(said, "\n".join([json.dumps(rep, ensure_ascii=False).replace("\\\\", "\\"), *body]))):
            refused.append(f"! {name}: your line was left out, because {bad} is not in this file's findings")
            said = None
        points = [f["excerpt"] or f["detail"] for f in got if f["severity"] == "high" and f["kind"] in ("identifies_source", "printer_dots")]
        points += [q["quote"] for q in (read or {}).get("passages", []) if q["sure"]]
        if said and (bad := exposes(said, points)):
            refused.append(f'! {name}: your line was left out, because "{bad}" sends out the words that point at the source. Say to paraphrase or hold them back')
            said = None
        note = [f"# {name}", *([f"What to do: {said}"] if said else []), *body, "",
                f"_Everything but \"What to do\" is copied by the tool from what it found, not written by the model. File: sha256 {sha}_"]
        (out / f"{name}.md").write_text("\n".join(note) + "\n", encoding="utf-8")  # the reports are defanged already
        missing += [name] * (said is None)
        waiting += state == "NO COPY YET"
        short = pointing(got)
        home_now = bool(listed(got, ("call_home",), ("high",)))
        calls += [name] * home_now
        dots += [name] * any(f["kind"] == "printer_dots" for f in got)
        quarantined += [name] * (state == "QUARANTINED")
        if batch is not None and name not in batch and said:
            earlier += 1
            continue
        ok = state.startswith("copy ok")
        if ok:
            copies[name] = copy["output"]
        talks_to_ai += [name] * bool(to_ai)
        codes += [name] * bool(qr)
        unread += [name] * (words_short == NO_TEXT)
        # What names one person or place first, then what the words give away. A missing copy goes before both.
        facts = [] if ok else [state]
        facts += short + [words_short] * bool(words_short and words_short != NO_TEXT)
        if facts:
            listing.append((10 * len(short) + 6 * words_short.startswith("the words") + 2 * bool(to_ai or qr) + home_now + 50 * (not ok), name,
                            "; ".join(facts) + (f" | to do: {said}" if said else "")))
        elif not (home_now or to_ai or qr):
            quiet.append(name)
    order = sorted(listing, key=lambda x: -x[0])
    lines = [f"NOTES: {len(files)} files, notes in {out}. {len(files) - waiting - len(quarantined)} safe copies ready, {len(quarantined)} quarantined, "
             f"{len(calls)} would have called home when opened, {len(dots)} with printer dots."]
    lines += ["Can point at the source, or need a decision, worst first:"] * bool(order) + [f"{i}. {name} | {what}" for i, (_, name, what) in enumerate(order, 1)]
    done = [n for n in files if batch is None or n in batch]
    for title, which in (("Would have called home when opened (the safe copies cannot)", calls), ("Hold text written to an AI, so a person should read them", talks_to_ai),
                         ("Hold a QR code, covered in the copy", codes), ("Have no text, so a person has to look at the pages", unread), ("Nothing serious found", quiet)):
        lines += [f"{title}: {', '.join(n for n in which if n in done)}"] * any(n in done for n in which)
    lines += [f"{earlier} more from before, notes unchanged."] * bool(earlier) + refused
    if waiting:
        lines.append(f"NEXT: {waiting} file{'s are' if waiting != 1 else ' is'} not inspected or not copied yet. Do that, then run this again.")
    elif missing:
        lines += [f"NEXT: say what the reporter should do with each file, in one command, one line per file ({len(missing)} to go):",
                  f"unburnt notes {inbox.as_posix()} --advice - <<'END'", *(f"{n}: ..." for n in missing), "END"]
    else:
        first = [n for _, n, _ in order if n in copies][:3] or [n for n in files if n in copies and n in done][:3]
        lines.append(READY)
        if first:
            lines += ["Then these lines as they are, or the same for the three files you chose:",
                      *(f"MEDIA:{copies[n]}" for n in first), *(f"MEDIA:{(out / n).as_posix()}.md" for n in first)]
    return lines, len(missing) + waiting
