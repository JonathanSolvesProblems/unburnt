"""One risk note per file, put together by code from what the tools found.

A model that copies findings into notes drops some and bends others: on 21 December the small local
model wrote "nothing found" for a photo with its GPS position in it. So the facts are copied here, and
the model's part is the one thing code cannot do: say, in a sentence, what the reporter should do with
the file. That sentence is checked too. A number or a quote in it that is not in the file's own
findings keeps it out of the note.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
import shlex
from pathlib import Path

from . import contents, inspect_file

HOW = {"pixels": "every page turned into an image and rebuilt", "strip": "metadata removed, text kept"}
PLAIN = {"ExifIFD:OwnerName": "the camera owner's name", "ExifIFD:SerialNumber": "the camera's serial number"}
ADDRESS = re.compile(r"h(?:xx|tt)ps?://[^\s\"'<>]+|\\\\[^\s\"'<>]+")


NO_TEXT = "no text to read"
BATCH, TOLD, TRIED = ".batch.json", ".told.json", ".tried.json"  # the files the next brief is about, those the reporter has had one for, and refused lines
# What follows it is the brief itself. Told how to write one, the small model pasted the instructions into its brief (22 December).
READY = "NEXT: every note is written. Your next message is the brief, and here it is, from the next line to the last. Send it as it stands, or say a thing better where you know better: facts, numbers and file names stay as they are."
IN_FULL = 15  # with a longer list, the advice on the files after these is in their notes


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
    high = [f for f in findings if f["severity"] == "high" and f["kind"] in ("printer_dots", "identifies_source")]
    if any("serial" in f["detail"] for f in high if f["kind"] == "printer_dots"):  # read on one page: the pages it was not read on add nothing
        high = [f for f in high if f["kind"] != "printer_dots" or "serial" in f["detail"]]
    for f in sorted(high, key=lambda f: f["kind"] != "printer_dots"):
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
        why = "the check on the copy did not finish" if copy["high_left"] is None else f"{copy['high_left']} high finding{'s were' if copy['high_left'] != 1 else ' was'} still in the copy, so it was not kept"
        return f"NONE, QUARANTINED: {why}", "QUARANTINED"
    extra = [f"printer dots removed from {n} {what}{'s' if n != 1 else ''}" for what in ("page", "picture") for n in [copy.get(f"dot_{what}s")] if n]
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
            if colon and re.search(r"\w", said) and len(hits) == 1:  # "...", copied from the example, says nothing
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
    # "41/212" for "41 of 212", and a position written as one: "45.4215,-75.6972".
    if re.fullmatch(r"\d{1,3}(?:[/-]\d{1,3})+", number) and all(re.search(rf"(?<!\d){p}(?!\d)", facts) for p in re.split(r"[/-]", number)):
        return True
    if len(pair := re.split(r"[,/]-", number)) == 2:
        return all(founded(p, facts, have) for p in pair)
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


BLANK = re.compile(r"<[^<>]*\w[^<>]*>")  # "<what only the source knew>", copied from the skill's pattern and not filled in


def copied(said: str, text: str) -> str | None:
    """The start of a line that is the file's own text and no advice. In L12 the line for an email was the email:
    "Forwarding what I promised. The numbers in the second table do not match"."""
    words = lambda s: re.findall(r"[^\W_]+", s.lower())  # noqa: E731
    mine, theirs = words(said), words(text)
    runs = [m for m in difflib.SequenceMatcher(None, mine, theirs, autojunk=False).get_matching_blocks() if m.size >= 5]
    own = " ".join(w for i, w in enumerate(mine) if not any(m.a <= i < m.a + m.size for m in runs))
    if sum(m.size for m in runs) >= 8 and not re.search(r"\b(?:paraphrase|leave|keep|hold|ask|not|quote|publish|check|remove|avoid|call|wait|use|read|have|confirm|verify|redact)\b", own):
        return " ".join(said.split()[:8])
    return None


def borrowed(said: str, own: str, others: dict[str, str]) -> tuple[str, str] | None:
    """A person named in the line who is in another file and not in this one, and that file. On 22 December the line
    for an organisation chart told the reporter to leave out Dana Whitfield, who had commented on another file."""
    for m in re.finditer(r"(?=\b([A-Z][\w'\u2019-]+ [A-Z][\w-]+))", said):
        if m[1] not in own and (where := next((n for n, t in others.items() if m[1] in t), None)):
            return m[1], where
    return None


OUT = re.compile(r"\b(?:quote|quoted|quoting|publish|published|print|cite|share|repeat|use|mention|include)\b", re.I)
NOT = re.compile(r"\b(?:not|never|don't|avoid|without|before|only after|hold|remove|leave out|unless|instead of|rather than)\b", re.I)


FILLER = re.compile(r"\b(?:safe|ok|okay|fine|free|or|and|to|be|can|you|may|it|this|the|a|is|as|with|when|if|file|document|text|whole|all|directly|freely|"
                    r"sparingly|carefully|cautiously|care|caution|needed|necessary|required|paraphrase|summari[sz]e)\b", re.I)
# "Safe to quote", "low source risk": said of a file that points at someone, that is a promise nobody can make.
SAFE = re.compile(r"\b(?:safe|fine|ok|okay|free) to (?:quote|publish|print|share|use|cite)\b|\b(?:no|low|little|minimal|not an?|not|without)\s(?:[\w-]+\s){0,3}risk\b", re.I)
LIMITED = re.compile(r"\b(?:only|except|apart from|other than)\b", re.I)
DENIED = re.compile(r"\b(?:not|isn't|never|nothing|hardly)\s+(?:\w+\s+)?$", re.I)
# "Identify the sender", at the start of a clause: an order. "The serial identifies the sender" is a finding.
HUNT = re.compile(r"^(?:(?:please|then|and|also|first|next|now|try to|you should|you must|the reporter should|need to)\s+)*"
                  r"(?:investigate|identify|trace|track down|unmask|look up|find out|work out|determine|establish|verify|confirm|check)\s+"
                  r"(?:(?!with\b|from\b|by\b|before\b|in\b|that\b|whether\b|if\b)\w[\w'\u2019-]*\s+){0,3}"
                  r"(?:who(?!\s+else)\b|whose\b|source\b(?!\s+of\b|['\u2019]s\s+(?:claims?|figures?|account|story|words))|sender|identity|author|employee|leaker|whistle-?blower)", re.I)
# "Ask the source for a clean copy", "ask them to provide a version without the dots", "ask if they are willing to share
# documentation": a question is fine, an errand is not.
THING = (r"\b(?:cop(?:y|ies)|versions?|originals?|scans?|files?|photos?|pictures?|images?|documents?|documentation|records?|data|"
         r"figures?|evidence|forms?|paperwork|materials?|print-?outs?|e-?mails?|reports?|spreadsheets?|logs?|metadata)\b")
GAP = (r"(?:(?!(?<!-)\b(?:who|whether|if|which|when|why|how|what|where|about|of|on|in|before|permission|consent|context|clarif\w*|"
       r"expla\w*|approval|confirm\w*|verify|stop|not|never|delete|destroy|keep)\b(?!-))[^.;:])*?")
FETCH = re.compile(r"\b(?:ask|tell|have|get|request|urge)(?:ing)?\s+(?:the\s+|your\s+|our\s+)?(?:original\s+)?(?:source|sender|them|him|her)\s+"
                   r"(?:(?:for|to|(?=provide|send|share|make|scan))\b" + GAP + THING +
                   r"|(?:if|whether)\s+(?:they|he|she)\s+(?:\w+\s+){1,4}?(?:share|provide|send|get|obtain|scan|photograph|print|hand over|pass on|supply|forward|make)\b" + GAP + "(?:" + THING + r"|\b(?:complaints?|letters?|memos?|minutes)\b)"
                   r"|(?:if|whether)\s[^.;]*?" + THING + r"[^.;]*?\b(?:can|could|may|might)\s+be\s+(?:shared|provided|sent|reviewed|obtained|seen|copied|scanned|supplied|made available)\b)[^.;]*", re.I)
# "Ask Priya in the lab for the paper forms" stood in a handover note, and in L11 the small model passed it on as advice.
# A question to somebody the file names tells them that the file got out. Asking for comment is the reporter's own step.
INSIDER = re.compile(r"\b(?:[Aa]sk|[Cc]all|[Pp]hone|[Mm]essage|[Cc]ontact|[Ee]-?mail|[Rr]each out to|[Gg]et in touch with|(?:[Cc]heck|[Cc]onfirm|[Vv]erify|[Ff]ollow up|[Ss]peak|[Tt]alk|[Mm]eet)(?: [\w-]+){0,4}? (?:with|to)) "
                     r"(?:(?:Mr|Mrs|Ms|Mx|Dr|Prof)\.? )?(?!(?:Legal|Editorial|Security|The|Your|Our)\b)([A-Z][\w\u2019'-]+)(?![^.;]*\bfor (?:a )?comment\b)[^.;]*")
OWN = " (The desk's own line, not the agent's.)"
# "Hold back, because it would have called home": the original would, and the copy is there so that nobody opens that.
HOLD, CALLS = re.compile(r"\b(?:hold|held|holding|wait)\b", re.I), re.compile(r"\bcall(?:s|ed|ing)? home\b|\btrack(?:er|ers|ing)\b(?! dots)|\bbeacon", re.I)
# "Hold back until the position is redacted", "until the serial is not quoted": the copy has done the first, and the
# second is the reporter's own doing, so neither is anything to wait for. L9 said this of seven files.
DONE = re.compile(r"\b(?:hold|held|wait)\b[^.;]*?\buntil\b[^.;,]*?(?:\b(?:removed|redacted|stripped|scrubbed|cleaned|sanitized|covered|visually|paraphrased)\b|\bnot (?:quoted|published)\b)", re.I)


def own_line(ok: bool, short: list[str], words: bool, home: bool, to_ai: bool, qr: bool, no_text: bool, half: bool,
             clues: bool = False, covered: bool = False, empty: bool = False) -> str:
    """What to do with a file, as far as the findings decide it. In L9 the small model gave seven files the same line,
    "hold back until the content is reviewed visually", which is what the safe copy is for."""
    if empty:
        return "The file arrived empty, so there is nothing in it to read." + OWN
    names = in_words(short)
    said = [f"Keep out of print: {', '.join(names)}."] * bool(names) + ["Paraphrase, and do not quote the sentences listed here."] * words
    said += ["Ask the source before using the rest."] * bool(names or words)
    said += ["Work from the safe copy: the original calls home when it is opened."] * (ok and home)
    said += ["There is no safe copy, so leave the original closed until somebody who can open it safely has looked at it."] * (not ok)
    said += ["It holds text written to an AI, so have a person read it."] * to_ai + ["Leave the QR code alone; it is covered in the safe copy."] * qr
    said += ["Have a person read all of it before you use it: the model on this computer did not get through it."] * half
    said += ["It has no text the desk could read, so look at the pages in the safe copy first."] * (ok and no_text)
    said += ["Somebody covered up words in it that are still in the original, so pass on the safe copy only."] * covered
    said += ["Nothing in it points at one person by itself. The smaller clues in this note (a name, a date, a device) add up, so keep them out of print."] * (clues and not names and not words)
    return " ".join(said or ["Nothing serious was found. Read it before you quote it, like any other document."]) + OWN


def hunts(said: str) -> str | None:
    """The part of the model's line that sends the reporter after the source. On 22 December, about an email
    from a throwaway address: "Hold back; investigate the source email address"."""
    return next((part.strip() for part in re.split(r"[.;:,](?:\s|$)|\bbut\b|\band\b", said) if HUNT.search(part.strip())), None)


def errand(said: str) -> tuple[str, str] | None:
    """The line without the part that sends the source to get something, and that part. In L8 it said to ask for "a
    version without tracking metadata" of the page the printer had marked: back to that printer, for a copy that
    lies clean in tips/clean already."""
    if not (m := FETCH.search(said)):
        return None
    rest = re.sub(r"(?:[\s,;:.]|\b(?:and|then|or|but|also|please)\b)+$", "", said[:m.start()], flags=re.I) + "." + re.sub(r"^[\s.;]+", " ", said[m.end():])
    return rest.strip(), m[0].strip()


def insider(said: str, own: str) -> tuple[str, str, str] | None:
    """The line without the part that sends the reporter to somebody the file names, that part, and the name."""
    for m in INSIDER.finditer(re.sub(r'"[^"]*"|\u201c[^\u201d]*\u201d', lambda q: "_" * len(q[0]), said)):
        if re.search(rf"\b{re.escape(m[1])}\b", own) and not re.search(r"(?:\bnot|n't|\bnever|\bwithout|\bavoid|\bto) $|['\u2018]$", said[:m.start()]):
            before = re.sub(r"(?:^|(?<=[.;] ))(?:For|About|On|If)\b[^.;]*, $", "", said[:m.start()])  # "For paper forms, check with ..."
            rest = re.sub(r"(?:[\s,;:.]|\b(?:and|then|or|but|also|please)\b)+$", "", before, flags=re.I) + "." + re.sub(r"^[\s.;]+", " ", said[m.end():])
            return rest.strip(), said[m.start():m.end()].strip(), m[1]
    return None


# "Publish the printer's serial number", "you can name Dana Whitfield", "the position can be shared": an order to send
# something out, or leave to. These verbs are also nouns ("a quote", "the owner's name"), so where they stand counts.
_SEND = "quote|publish|print|cite|share|repeat|mention|include|name|credit|attribute|identify|state|give|reveal|disclose|reproduce|report|list|post|run|use|say|write|thank|describe|add|keep|refer to|highlight|feature|lead with|open with|start with"
_SENT = "quoted|published|printed|cited|shared|repeated|mentioned|included|named|credited|attributed|identified|stated|given|revealed|disclosed|reproduced|reported|listed|posted|used|said|written|thanked|described|added|kept"
SENDS = re.compile(rf"(?:^|\b(?:and|or|then|also|please|to|can|may|should|could|must|you|just|only|even|safely|freely|always|first|next|now|reporter|they|we|instead)\s+)(?:{_SEND})\b(?!\s+(?:out|away|of|is|are|was|were|date|time)\b|['\u2019])"
                   rf"|\b(?:can|may|should|could|must|to|will|is safe to|are safe to)\s+be\s+(?:\w+ly\s+)?(?:{_SENT})\b", re.I)
# What takes the order back: before the thing itself, any of these ...
NAY = re.compile(r"\b(?:not|never|no|avoid|without|before|unless|instead of|rather than|refrain\w*|except|minus|whether|if|hold|hid\w*|remov\w*|protect\w*|withh\w*|omit\w*|mask\w*|strip\w*|redact\w*|blur\w*|crop\w*|"
                 r"delet\w*|leav\w+|left out|out of|private|secret|confidential|back)\b|n['\u2019]t\b", re.I)
# ... and after it, only a condition. "Publish the serial without delay" stays an order.
BUT = re.compile(r"\b(?:unless|until|only (?:after|if|when|with)|once|after|if|removed|redacted|blurred|masked|covered|left out|kept out|stripped|cropped|hidden|private|secret|confidential|to (?:yourself|the desk)|in the notes?)\b", re.I)
EAGER = re.compile(r"\b(?:do not|don['\u2019]t|never|no need to|without)\s+(?:hesitat\w+|forget\w*|fail\w*|wait\w*|delay\w*|worry\w*|fear)\b", re.I)
PRAISE = re.compile(r"\b(?:useful|helpful|newsworthy|valuable|interesting|worth (?:quoting|publishing|mentioning|naming|using|including|a mention)|adds? (?:colou?r|weight|credibility|context|detail))\b", re.I)
WHO = r"(?:owner|author|photographer|editor|commenter|reviewer|colleague|employee|sender|person|people|staff|user|creator)s?"
# What each kind of finding is called when somebody writes about it.
CALLED = [(re.compile(r"\bGPS\b|location", re.I), re.compile(r"\b(?:GPS|locations?|coordinates?|positions?|latitude|longitude|where (?:it|the \w+) was taken)\b", re.I)),
          (re.compile(r"dots?\b|serial", re.I), re.compile(r"\bserials?\b|\bprint(?:ing|er)['\u2019]?s? (?:time|date|id|identity|number|details?|model|name)\b|\b(?:time|date) (?:of printing|it was printed)\b", re.I)),
          (re.compile(r"printer the sender|name of the printer", re.I), re.compile(r"\bprinter['\u2019]?s? name\b|\bname of the printer\b", re.I)),
          (re.compile(r"message says|\bfrom\b|\bsent\b", re.I), re.compile(r"\bsenders?\b|\baddress(?:es)?\b|\bidentity\b|\be-?mail address\b|\bwho (?:sent|wrote)\b|\bemployee\b", re.I)),
          (re.compile(r"watermark", re.I), re.compile(r"\bwatermarks?\b", re.I)),
          (re.compile(r"owner|person|author|photographer|edited|commented|creator|last(?:SavedBy|ModifiedBy)|account", re.I), re.compile(rf"\bnames?\b|\b{WHO}\b|\baccounts?\b", re.I))]
PERSON = re.compile(r"\bfrom\b|owner|person|author|photographer|edited|commented|creator|account|saved", re.I)


def values(finding: dict) -> tuple[list[str], str]:
    """(the names in a finding, its numbers run together): what must not go out with the story."""
    said = f"{finding['detail'].split(' (ties the file', 1)[0]} {finding['excerpt']}"
    names = [w for w in re.findall(r"[^\W\d_]{3,}", finding["excerpt"]) if w[0].isupper() and w.lower() not in ("the", "and", "users", "home")] if PERSON.search(finding["detail"]) else []
    return names, re.sub(r"(?<=\d)[^\w\s]+(?=\d)", "", said)


def gives(part: str, findings: list[dict]) -> bool:
    """Does this clause tell the reporter to send out something that was found? In a review on 22 December "Publish the
    printer's serial number, 29535218." and "Name Dana Whitfield as the person who reviewed it." both went through."""
    part = EAGER.sub("", part)
    orders = [m for m in SENDS.finditer(part)]
    praise = PRAISE.search(part)
    if not orders and not praise:
        return False
    for f in findings:
        names, numbers = values(f)
        spots = [m.start() for n in names for m in re.finditer(rf"\b{re.escape(n)}\b", part)]
        spots += [m.start() for m in re.finditer(r"\d(?:[\d.,:/-]*\d)?", part) if (len(d := re.sub(r"\D", "", m[0])) >= 5 or "." in m[0] and len(d) == 4) and (d in numbers or "." in m[0] and d[:5] in numbers)]
        spots += [m.start() for kind, called in CALLED if kind.search(f["detail"]) for m in called.finditer(part)]
        for at in spots:
            if praise and not NAY.search(part):
                return True
            for o in orders:
                until = max(o.end(), at)
                between = re.sub(r"^\s*that\b", "", part[o.end():at])  # "mention that the sender ..."
                if not NAY.search(part[:until]) and not BUT.search(part[until:]) and not re.search(r"\b(?:because|since|as|which|that|while|so)\b", between):
                    return True
    return False


ADDED = " Added by the desk: keep out of print "


def unsaid(said: str, labels: list[str]) -> str:
    """The line with what it leaves out: what points at the source in this file (`pointing`) and is not spoken of at
    all. In L12 the line for the photo spoke of its position, and not of its owner's name or the camera's number."""
    out = []
    for label in labels:
        kind, _, found = label.partition(": ")
        names, numbers = values({"detail": kind, "excerpt": found})
        if not (any(re.search(rf"\b{re.escape(n)}\b", said) for n in names) or any(called.search(said) for known, called in CALLED if known.search(kind))
                or re.search(r"printer|dots", kind, re.I) and re.search(r"printer|dots", said, re.I)):
            out.append(label)
    return said + ADDED + " and ".join(in_words(out)) + "." if out else said


def in_words(labels: list[str]) -> list[str]:
    names = ["the printer's serial number and the time of printing" if "dots" in x else x.split(": ")[0] for x in labels]
    return [x if re.match(r"the |an? |who ", x) else f"the {x}" for x in names]


def exposes(said: str, pointing: list[str], findings: list[dict] = ()) -> str | None:
    """The part of the model's line that sends out what points at the source, if there is one. On 22 December it told
    the reporter to "quote only the facts about the manager/night shifts", one person's story, and to "Quote" a file
    with a colleague's name in it, with no word on what to leave out."""
    # "R. Example" is one name, and not the end of a sentence.
    for part in re.split(r"(?<!\b[A-Z])[.;,:](?:\s|$)|\bbut\b", said):
        if gives(part.strip(), list(findings)):
            return part.strip()
        if pointing and (m := SAFE.search(part)) and not LIMITED.search(part) and not DENIED.search(part[:m.start()]):
            return part.strip()
        if not OUT.search(part) or NOT.search(part):
            continue
        if pointing and not re.search(r"\w", FILLER.sub("", OUT.sub("", part))):
            return part.strip()  # "Quote", "safe to quote", "quote or paraphrase as needed": the whole file, then
        words = {w for w in re.findall(r"[^\W\d_]{4,}|\d{4,}", part.lower()) if not OUT.fullmatch(w)}
        for p in pointing:
            if len(words & set(re.findall(r"[^\W\d_]{4,}|\d{4,}", p.lower()))) >= 2:
                return part.strip()
    return None


def skipped(inbox: Path) -> str:
    """What is in the inbox and was not looked at. Nothing about a file that a phone or a Mac puts there itself."""
    folders, hidden = [], []
    for p in sorted(inbox.iterdir()) if inbox.is_dir() else []:
        name = contents.shown(p.name)
        if p.is_dir():
            folders.append(f"{name}/ (a folder)")
        elif name.startswith(".") and not re.match(r"\._|\.(?:DS_Store|localized|directory|gitkeep)$", name):
            hidden.append(f"{name} (a hidden file)")
    both = folders + hidden
    more = f" and {len(both) - 6} more" if len(both) > 6 else ""
    return f"Not looked at, since the desk only opens files that are directly in the inbox: {', '.join(both[:6])}{more}" if both else ""


def build(inbox: Path, reports: Path, out: Path, advice: str = "") -> tuple[list[str], int]:
    """Write every note. `advice` holds the agent's lines; a line given earlier stays until the file changes.
    Returns the digest's lines and how many files still need a line or a copy."""
    there = {contents.shown(p.name): p for p in inbox.iterdir() if p.is_file() and not p.name.startswith(".")}
    files, key = sorted(there), contents.key
    given = advice_in(advice, files)
    pasted: dict[str, list[str]] = {}  # one sentence for many files is about none of them
    for n, line in given.items():
        pasted.setdefault(re.sub(r"\W+", " ", line.lower()).strip(), []).append(n)
    try:  # the files of the last scan are the ones this brief is about
        batch = json.loads((reports / BATCH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        batch = None
    try:  # how often a line was refused for a file
        tried = {k: int(n) for k, n in json.loads((reports / TRIED).read_text(encoding="utf-8")).items()}
    except (OSError, ValueError, TypeError, AttributeError):
        tried = {}
    out.mkdir(parents=True, exist_ok=True)
    listing, quiet, refused, missing, waiting, unheard, earlier = [], [], [], [], [], [], 0
    same: dict[str, list[str]] = {}
    calls, dots, quarantined, talks_to_ai, codes, unread, smaller, copies = [], [], [], [], [], [], [], {}
    texts = {n: text_of(reports / f"{key(n)}.json") + text_of(reports / f"{key(n)}.read.json") for n in files}
    for name in files:
        sha = hashlib.sha256(there[name].read_bytes()).hexdigest()
        rep, read, copy = (load(reports / f"{key(name)}{end}.json", sha) for end in ("", ".read", ".clean"))
        if rep is None:
            listing.append((99, name, "NOT INSPECTED: run `unburnt scan` first", ""))
            (out / f"{key(name)}.md").write_text(f"# {name}\nNOT INSPECTED YET, so do not open it.\n", encoding="utf-8")
            waiting.append(name)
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
        line = given.get(name) or kept_line(out / f"{key(name)}.md", sha)
        line = line.split(ADDED)[0] if line else None
        stands = bool(line and line.endswith(OWN))  # the desk's own line from before: written again below, from what is known now
        if stands:
            line = None
        said = inspect_file.defang(line).replace("hxxp[:]//", "hxxp://").replace("hxxps[:]//", "hxxps://") if line else None
        own = "\n".join([json.dumps(rep, ensure_ascii=False).replace("\\\\", "\\"), *body])
        why = None
        if said and (bad := unfounded(said, own)):
            why = f"{bad} is not in this file's findings"
        elif said and (bad := next((b[0] for b in BLANK.finditer(said) if "@" not in b[0] and b[0][1:-1] not in own), None)):
            why = f"{bad} is still blank: say there what in this file has to stay out"
        elif said and (bad := copied(said, texts[name])):
            why = f'"{bad} ..." is what the file says, not what to do with it'
        elif said and (bad := borrowed(said, own, {n: texts[n] for n in texts if n != name})):
            why = f"{bad[0]} is in {bad[1]}, not in this file"
        named = [f for f in got if f["severity"] == "high" and f["kind"] in ("identifies_source", "printer_dots")]
        points = [f["excerpt"] or f["detail"] for f in named]
        points += [q["quote"] for q in (read or {}).get("passages", []) if q["sure"]]
        home_now, ok = bool(listed(got, ("call_home",), ("high",))), state.startswith("copy ok")
        short, half = pointing(got), bool(read and not read.get("no_text") and not read["complete"])
        clues = any(f["severity"] != "low" and f["kind"] in ("identifies_source", "hidden_content") for f in got)
        covered, empty = any(f["detail"] == inspect_file.COVERED for f in got), any(f["detail"] == inspect_file.EMPTY for f in got)
        mine = own_line(ok, short, any(q["sure"] for q in (read or {}).get("passages", [])), home_now, bool(to_ai), bool(qr), words_short == NO_TEXT, half, clues, covered, empty)
        # What takes judgement is asked of the agent. The rest is settled by the findings.
        open_question = bool(not empty and (points or not ok or rep["errors"] or words_short not in ("", NO_TEXT)))
        if why:  # asked for once more, and after that the desk's own line does
            tries = tried[f"{key(name)} {sha}"] = tried.get(f"{key(name)} {sha}", 0) + 1
            refused.append(f"! {name}: your line was left out, because {why}" + ". The note has the desk's own line now" * (tries > 1))
            said = mine if tries > 1 else None
        if said and (sent := errand(said)):
            refused.append(f'! {name}: I took "{sent[1]}" out of your line. Getting something again is how a source is seen, and the safe copy is clean already')
            said = sent[0] if len(re.findall(r"\w{3,}", sent[0])) > 1 else mine
        if said and said != mine and (sent := insider(said, own)):
            refused.append(f'! {name}: I took "{sent[1]}" out of your line. The file names {sent[2]}, and a question from a reporter would tell them that it got out')
            said = sent[0] if len(re.findall(r"\w{3,}", sent[0])) > 1 else mine
        bad = said and said != mine and (exposes(said, points, named) or hunts(said))
        if bad:
            refused.append(f'! {name}: your line was left out, because "{bad}" ' + ("goes after the source" if hunts(bad) else "sends out what points at the source")
                           + ". The note has the desk's own line now; send a better one if you have it")
            said = mine
        twins = pasted.get(re.sub(r"\W+", " ", given.get(name, "").lower()).strip(), [])
        if said and said != mine and (open_question or home_now or to_ai or qr) and len(twins) > 2:
            same.setdefault(given[name], []).append(name)
            said = mine
        elif said and said != mine and ok and ((home := HOLD.search(said) and CALLS.search(said)) or DONE.search(said)):
            refused.append(f"! {name}: your line was left out, because " + ("the safe copy cannot call home, so that is no reason to hold it back" if home else "it waits for something the safe copy or the reporter settles: say what to leave out instead")
                           + ". The note has the desk's own line now; send a better one if you have it")
            said = mine
        if said is None and (stands or not open_question):
            said = mine
        if said and said != mine:
            said = unsaid(said, short)
        note = [f"# {name}", *([f"What to do: {said}"] if said else []), *body, "",
                f"_Everything but \"What to do\" is copied by the tool from what it found, not written by the model. File: sha256 {sha}_"]
        (out / f"{key(name)}.md").write_text("\n".join(note) + "\n", encoding="utf-8")  # the reports are defanged already
        missing += [name] * (said is None)
        waiting += [name] * (state == "NO COPY YET")
        unheard += [name] * (read is None)
        calls += [name] * home_now
        dots += [name] * any(f["kind"] == "printer_dots" for f in got)
        quarantined += [name] * (state == "QUARANTINED")
        if batch is not None and name not in batch and said:
            earlier += 1
            continue
        if ok:
            copies[name] = copy["output"]
        talks_to_ai += [name] * bool(to_ai)
        codes += [name] * bool(qr)
        unread += [name] * (words_short == NO_TEXT)
        # What names one person or place first, then what the words give away. A missing copy goes before both.
        facts = ([] if ok else [state]) + [inspect_file.EMPTY] * empty
        # "Nothing serious found" is only true of a file somebody could look into.
        facts += ["nothing here can look inside this kind of file"] * any(f["detail"].startswith(inspect_file.UNOPENED) for f in got) + ["part of it could not be opened"] * bool(rep["errors"])
        # Six decimals of a degree are ten centimetres; a photo's position is printed with five.
        facts += [re.sub(r"(?<![\d.])\d{1,3}\.\d{6,}(?![\d.])", lambda m: f"{float(m[0]):.5f}", x) for x in short] + ["the dots are gone from the safe copy"] * bool(ok and (copy.get("dot_pages") or copy.get("dot_pictures"))) + ["words that somebody covered up are still in the original"] * covered + [words_short] * bool(words_short and words_short != NO_TEXT)
        if facts:
            listing.append((10 * len(short) + 6 * words_short.startswith("the words") + 2 * bool(to_ai or qr) + home_now + 50 * (not ok), name,
                            "; ".join(facts), (said or "").removesuffix(OWN)))
        elif clues:
            smaller.append(name)
        elif not (home_now or to_ai or qr or words_short == NO_TEXT):  # an empty page is no clean bill of health
            quiet.append(name)
    if tried:
        (reports / TRIED).write_text(json.dumps(tried), encoding="utf-8")
    order = sorted(listing, key=lambda x: -x[0])
    refused += [f'! {", ".join(names)} got the same line, "{line}". That says nothing about any of them, so their notes have the desk\'s own lines now; send a better one for each if you have it' for line, names in same.items()]
    done = [n for n in files if batch is None or n in batch]  # the files this brief is about
    of = lambda names: sum(n in done for n in names)  # noqa: E731
    safe = len(done) - of(waiting) - of(quarantined)
    lines = [f"{len(done)} {'new ' * (len(done) < len(files))}file{'s' * (len(done) != 1)}: {safe} safe cop{'y' if safe == 1 else 'ies'} ready, {of(quarantined)} quarantined, "
             f"{of(calls)} would have called home when opened, {of(dots)} with printer dots. The notes are in {out}."]
    head = "Can point at the source, or need a decision, worst first:"
    brief = [lines[0]] + ["", f"**{head}**", ""] * bool(order)
    brief += [f"{i}. **{name}**: {what.rstrip('.')}.{f' {todo}' if todo and i <= IN_FULL else ''}" for i, (_, name, what, todo) in enumerate(order, 1)]
    lines += [head] * bool(order) + [f"{i}. {name} | {what}{f' | to do: {todo}' if todo else ''}" for i, (_, name, what, todo) in enumerate(order, 1)]
    groups = []
    for title, which in (("No safe copy, so you have to decide", quarantined), ("Would have called home when opened (the safe copies cannot)", calls), ("Hold text written to an AI, so a person should read them", talks_to_ai),
                         ("Hold a QR code, covered in the copy", codes), ("Have no text, so a person has to look at the pages", unread), ("Nothing that points at one person by itself, but smaller clues in the note (a name, a date, a device, hidden text)", smaller),
                         ("Nothing serious found", quiet)):
        groups += [f"{title}: {', '.join(n for n in which if n in done)}"] * any(n in done for n in which)
    left_out = skipped(inbox)
    groups += [left_out] * bool(left_out)
    groups += [f"{earlier} more from before, notes unchanged."] * bool(earlier)
    lines += groups + refused
    unheard = [n for n in done if n in unheard]
    few = lambda names: ", ".join(names[:6]) + (f" and {len(names) - 6} more" if len(names) > 6 else "")  # noqa: E731
    if waiting:
        # The next command, whole: an agent that lost its place finds it again here.
        box, raw = inbox.as_posix(), [n for n in waiting if load(reports / f"{key(n)}.json", hashlib.sha256(there[n].read_bytes()).hexdigest()) is None]
        lines += [f"NEXT: {len(raw or waiting)} file{'s are' if len(raw or waiting) != 1 else ' is'} not {'inspected' if raw else 'copied'} yet ({few(raw or waiting)}). Run this, then `unburnt notes {box}` again:",
                  f"unburnt scan {box} --new" if raw else f"unburnt clean --mode pixels {' '.join(shlex.quote(f'{box}/{n}') for n in waiting[:40])}"]
    elif unheard:
        lines.append(f"NEXT: nobody has read the words of {few(unheard)} yet. Run `unburnt read {inbox.as_posix()}`, wait until it has ended, then run this again.")
    elif missing:
        lines += [f"NEXT: say what the reporter should do with each of these, in one command, one line per file and no two alike ({len(missing)} to go; the other notes have a line already):",
                  f"unburnt notes {inbox.as_posix()} --advice - <<'END'", *(f"{n}: ..." for n in missing), "END"]
    else:
        first = [n for _, n, *_ in order if n in copies][:3] or [n for n in files if n in copies and n in done][:3]
        media = [*(f"MEDIA:{copies[n]}" for n in first), *(f"MEDIA:{(out / key(n)).as_posix()}.md" for n in first)]
        lines += [READY, *brief, *[""] * bool(groups), *groups, *[""] * bool(media), *media]
    return lines, len(missing) + len(waiting) + len(unheard)
