"""unburnt: the commands the tip-desk agent runs inside the OpenShell sandbox.

  unburnt scan DIR                 inspect every file in a folder (one report each)
  unburnt scan DIR --new --save R  only the files that have no report in R yet
  unburnt inspect FILE [--json]    what could call home, what could identify the source
  unburnt read FILE|DIR...         which of the words could identify the source: the whole text,
                                   read by a model on this computer (needs policies/reading.yaml)
  unburnt clean FILE... --mode pixels|strip [--keep-dots] [--keep-qr] [--grayscale] [--out DIR]
                                   make a safe copy of each, then inspect the copy to prove it
  unburnt notes DIR                one risk note per file, put together from everything above, with
                                   the agent's own line per file given with --advice
"""
from __future__ import annotations

import argparse
import contextlib
import ctypes
import hashlib
import io
import json
import os
import re
import select
import signal
import subprocess
import sys
from pathlib import Path

from . import clean, contents, inspect_file, notes

READER = ["/opt/unburnt-reader/bin/python3", "-I", str(Path(__file__).with_name("reader.py"))]
LONGEST = 60_000  # characters of one file the reader is given; the rest is reported as not read


def kept(folder: Path, p: Path, end: str = "") -> Path:
    """Where what a command finds out about a file is kept."""
    return folder / f"{contents.key(contents.shown(p.name))}{end}.json"


def files_in(paths: list[str]) -> list[Path]:
    out: list[Path] = []
    for p in map(contents.named, paths):
        out += sorted(x for x in p.iterdir() if x.is_file() and not x.name.startswith(".")) if p.is_dir() else [p]
    return out


def kept_in(save: str | None, first: str) -> Path | None:
    """Where the results go: --save, or on a desk the reports folder beside the inbox. The night of 22 December
    the agent left --save out, and what the reader had found of two new files was printed and lost."""
    if save:
        return Path(save)
    p = Path(first)
    box = p if p.is_dir() else p.parent
    beside = box.resolve().parent / "reports"
    return box.parent / "reports" if box.name == "inbox" or beside.is_dir() else None


def already(report: Path, p: Path) -> bool:
    """Is what we kept about this very file, and nothing to try again? A new file may arrive under an old name."""
    was = kept_as(dict, report) or {}
    unread = not was.get("complete", True) and not was.get("no_text")  # kept before there was a "retry"
    return was.get("sha256") == digest(p) and not was.get("retry", unread)


def kept_as(what: type, f: Path):
    """What an earlier command kept, or None when it is not there, cut short or something else."""
    try:
        v = json.loads(f.read_text(encoding="utf-8"))
        return v if isinstance(v, what) else None
    except (OSError, ValueError):
        return None


TRIES = 3  # times a file is given to the reader when it fails or misses a part; a file too long to read stays so


def not_told(save: Path) -> list[str]:
    """Files of earlier scans that no brief has covered yet. A scan that was cut short must not drop them. The
    guard keeps the list of what the reporter has been told; without it, a file with a note and a line is done."""
    told = kept_as(list, save / notes.TOLD)
    before = kept_as(list, save / notes.BATCH) or []
    if told is not None:
        return [n for n in before if n not in told]
    return [n for n in before if "\nWhat to do: " not in notes.text_of(save.parent / "notes" / f"{contents.key(n)}.md")]


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


AN_HOUR = 3600


def apart(work, *args):
    """What `work` answers (something JSON can hold), worked out in a process of its own, and what it prints. A file
    that takes all the memory, or crashes a decoder, ends that process and no other: in a review on 22 December one
    815 KB archive of 280 MB of text stopped the scan, and none of the other files got a report."""
    if not hasattr(os, "fork"):  # Windows, for tests
        return work(*args)
    sys.stdout.flush()
    sys.stderr.flush()
    ours, theirs = os.pipe()
    child = os.fork()
    if not child:
        try:
            os.close(ours)
            ctypes.CDLL(None).prctl(1, signal.SIGTERM)  # when the command is told to stop, this stops too
            with contextlib.suppress(OSError):
                Path("/proc/self/oom_score_adj").write_text("1000")  # short of memory, Linux ends this process first
            with contextlib.redirect_stdout(io.StringIO()) as said:
                try:
                    answer = {"answer": work(*args)}
                except Exception as e:  # noqa: BLE001
                    answer = {"error": f"{type(e).__name__}: {e}"}
            with os.fdopen(theirs, "wb") as f:
                f.write(json.dumps({**answer, "said": said.getvalue()}, ensure_ascii=True).encode())
        finally:
            os._exit(0)
    os.close(theirs)
    signal.signal(signal.SIGALRM, lambda *_: os.kill(child, signal.SIGKILL))
    signal.alarm(AN_HOUR)
    try:
        with os.fdopen(ours, "rb") as f:
            got = f.read()
    finally:
        signal.alarm(0)
        _, status = os.waitpid(child, 0)
    try:
        got = json.loads(got)
    except ValueError:
        raise RuntimeError("it took more memory or time than there is" if os.WIFSIGNALED(status) else "it stopped half way") from None
    sys.stdout.write(got["said"])
    if "error" in got:
        raise RuntimeError(got["error"])
    return got["answer"]


def looked_at(p: Path) -> dict:
    """The report on one file, in the forms the commands need."""
    r = inspect_file.inspect(p)
    return {"short": inspect_file.defang(in_short(r)), "full": inspect_file.to_text(r), "kept": inspect_file.to_json(r)}


def words_in(p: Path) -> dict:
    """The words of one file, and what could not be opened. The reader is given the first LONGEST characters."""
    r = inspect_file.inspect(p)
    text = "\n\n".join(dict.fromkeys(t.strip() for t in r.texts))
    return {"text": text[:LONGEST], "characters": len(text), "errors": r.errors, "pictures": r.pictures}


def cmd_inspect(a) -> int:
    for f in map(contents.named, a.files):
        r = inspect_file.inspect(f)
        print(inspect_file.to_json(r) if a.json else inspect_file.to_text(r))
        print()
    return 0


def in_short(r: inspect_file.Report) -> str:
    """One file on one line. OpenClaw shows a small model the first 9,000 characters of a long answer: on 22 December
    it saw 14 files of 20, opened every report by itself, ran out of memory and forgot what it was doing."""
    by = {s: sorted({f.kind for f in r.findings if f.severity == s}) for s in ("high", "medium", "low")}
    return f"{r.file}: " + ("; ".join([f"{s} {', '.join(k)}" for s, k in by.items() if k] + ["! part of it could not be opened"] * bool(r.errors)) or "nothing found")


def cmd_scan(a) -> int:
    files = files_in([a.dir])
    save = kept_in(a.save, a.dir)
    if a.new and save:
        files = [p for p in files if not already(kept(save, p), p)]
    if not files:
        left = [n for n in not_told(save) if n in {contents.shown(p.name) for p in files_in([a.dir])}] if a.new and save else []
        print(f"no {'new ' if a.new else ''}files in {a.dir}"
              + (f": every file there has a report. Not in a brief yet: {inspect_file.defang(', '.join(left))}. Go on with those from the next step" if left
                 else ": every file there has a report, and none is waiting for a brief" if a.new and files_in([a.dir]) else ""))
        if skipped := notes.skipped(Path(a.dir)):
            print(skipped)
        return 0
    if save:
        save.mkdir(parents=True, exist_ok=True)
        here = {contents.shown(p.name) for p in files_in([a.dir])}
        now = {contents.shown(p.name) for p in files}
        earlier = {n for n in not_told(save) if a.new and n in here}
        (save / notes.BATCH).write_text(json.dumps(sorted(now | earlier)), encoding="utf-8")
        told = kept_as(list, save / notes.TOLD)
        if told is not None:  # a file that came again under an old name is news
            (save / notes.TOLD).write_text(json.dumps([n for n in told if n not in now]), encoding="utf-8")
    short, full = [], []
    for p in files:
        try:
            got = apart(looked_at, p)
            got["kept"].encode("utf-8")
        except Exception as e:  # noqa: BLE001  one file must not keep the others from being looked at
            why = str(e) if type(e) is RuntimeError else type(e).__name__
            r = inspect_file.Report(contents.shown(p.name), digest(p), p.stat().st_size, "?", errors=[f"could not be inspected: {why}"])
            got = {"short": inspect_file.defang(in_short(r)), "full": inspect_file.to_text(r), "kept": inspect_file.to_json(r)}
        short.append(got["short"])
        full.append(got["full"])
        if save:
            kept(save, p).write_text(got["kept"], encoding="utf-8")
    if len(files) > 1:
        print(f"{len(files)} files. What was found in each, which is all you need to choose how to copy them:", *short, "", "And in full:", "", sep="\n")
    print("\n\n".join(full) + "\n")
    if skipped := notes.skipped(Path(a.dir)):
        print(skipped)
    return 0


def cmd_read(a) -> int:
    """Every file's whole text goes to the reader. Sentences from the file come back; nothing else."""
    save = kept_in(a.save, a.files[0])
    if save:
        save.mkdir(parents=True, exist_ok=True)
    failed = 0
    files = files_in(a.files)
    # After a scan of the new files only, a whole folder means those: the others were read before.
    batch = kept_as(list, save / notes.BATCH) if save and Path(a.files[0]).is_dir() else None
    if save and (a.new or batch and any(contents.shown(p.name) not in batch for p in files)):
        files = [p for p in files if not already(kept(save, p, ".read"), p)]
    for p in files:
        name = contents.shown(p.name)
        try:
            got = apart(words_in, p)
        except Exception as e:  # noqa: BLE001
            got = {"text": "", "characters": 0, "errors": [f"could not be inspected: {e}"], "pictures": 0}
        text = got["text"]
        if len(text.strip()) < 40:  # nothing, or a few words of a scan: too little to judge, so the words themselves are the answer
            few = inspect_file.defang(" ".join(text.split()))
            missed = inspect_file.defang("; ".join(got["errors"]))[:300]
            print(f"READ {name}: " + (f'only these words in the file: "{few}"' if few else "no readable text in the file")
                  + (f" (! parts of it could not be opened: {missed})" if missed else " (a picture or a scan needs a person's eyes)") + "\n")
            if save:
                kept(save, p, ".read").write_text(json.dumps({"file": name, "sha256": digest(p), "no_text": True, "words": few, "complete": False, "passages": []},
                                                             ensure_ascii=False), encoding="utf-8")
            continue
        try:
            run = subprocess.run(READER, input=json.dumps({"text": text}), capture_output=True, text=True, encoding="utf-8")
            why, res = run.stderr, json.loads(run.stdout)
        except (OSError, ValueError) as e:
            why = str(e) if isinstance(e, OSError) else why
            print(f"READ {name}: NOT READ, the reader failed: {inspect_file.defang(why.strip()[-300:])}\n")
            failed += 1
            if save:  # tried, and it did not work: the note says so, and --new tries again
                kept(save, p, ".read").write_text(json.dumps({"file": name, "sha256": digest(p), "complete": False, "retry": True, "passages": [],
                                                              "error": "the reader did not start"}), encoding="utf-8")
            continue
        problems = [res["error"]] if res["error"] else []
        if got["errors"]:  # what the inspector could not open, the reader never saw
            problems.append("part of the file could not be opened: " + "; ".join(got["errors"])[:200])
        if not res["error"] and res["read"] < res["parts"]:
            problems.append(f"the reader missed the control line in {res['parts'] - res['read']} of {res['parts']} parts")
        if got["characters"] > LONGEST:
            problems.append(f"only the first {LONGEST:,} characters were read")
        print(f"READ {name}: {got['characters']:,} characters, {res['sentences']} sentences, by {res['model']} on this computer")
        lines = [f"! NOT FULLY READ ({'; '.join(problems)}): a person has to read this one"] if problems else []
        lines += [f'- {"" if q["sure"] else "maybe: "}"{q["quote"]}"' + (f" ({q['gives_away']})" if q["gives_away"] else "")
                  for q in sorted(res["passages"], key=lambda q: not q["sure"])]
        if not res["passages"] and not problems:
            lines.append("- nothing in the words points to the source")
        print(inspect_file.defang("\n".join(lines)) + "\n")
        failed += bool(problems)
        if save:
            was = kept_as(dict, kept(save, p, ".read")) or {}
            tries = 1 + (was.get("tries", 0) if was.get("sha256") == digest(p) else 0)
            again = bool(res["error"] or res["read"] < res["parts"]) and tries < TRIES
            res["error"], res["pictures"] = "; ".join(problems), got["pictures"]
            res = {"file": name, "sha256": digest(p), "complete": not problems, "retry": again, "tries": tries, **inspect_file.defang_tree({**res, "model": ""}), "model": res["model"]}
            kept(save, p, ".read").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return 1 if failed else 0


def copied(src: Path, out_dir: Path, **what) -> None:
    """What became of a file, kept next to its report for `unburnt notes` (only where a desk keeps reports)."""
    keep = out_dir.parent / "reports"
    if keep.is_dir():
        kept(keep, src, ".clean").write_text(json.dumps({"sha256": digest(src), **inspect_file.defang_tree(what)}), encoding="utf-8")


def cmd_clean(a) -> int:
    """Make a copy and prove it. What fails its own check is not kept, and a stripped copy that fails is made again as
    pictures: on 22 December the agent stripped three files that needed that, and left them at the first failure."""
    worst = 0
    for src in map(contents.named, a.files):
        code = one_copy(a, src, a.mode)
        if code and a.mode == "strip":
            print("strip is not enough for this file, so every page is turned into an image instead (--mode pixels):")
            code = one_copy(a, src, "pixels")
        worst = max(worst, code)
    return worst


def one_copy(a, src: Path, mode: str) -> int:
    try:
        return apart(copy_of, a, src, mode)
    except Exception as e:  # noqa: BLE001  the other files still get theirs
        print(f"{inspect_file.defang(contents.shown(src.name))}: no copy could be made")
        print(json.dumps({"mode": mode, "error": inspect_file.defang(str(e))}))
        out_dir = Path(a.out) if a.out else src.parent.parent / "clean"
        with contextlib.suppress(OSError):
            for end in (".pdf", ".xlsx", src.suffix):  # a copy nobody finished checking is not a safe copy
                (out_dir / clean.copy_name(src, end)).unlink(missing_ok=True)
        copied(src, out_dir, mode=mode, error=str(e)[:200])
        return 2


def stays(f: inspect_file.Finding) -> bool:
    """What a stripped copy must not have, however small. It keeps its pictures, so dots that are only suspected in
    them count, and all of a camera's data; and it keeps its words, so none may be there that the page does not show."""
    return (f.kind in ("printer_dots", "hidden_content") or f.detail.startswith("embedded photo") and f.severity == "medium"
            or f.kind == "call_home" and f.severity == "medium" and not f.detail.startswith("address in the file"))


def copy_of(a, src: Path, mode: str) -> int:
    out_dir = Path(a.out) if a.out else src.parent.parent / "clean"
    try:
        if mode == "pixels":
            res = clean.pixels(src, out_dir, mask_dots=not a.keep_dots, grayscale=a.grayscale, keep_qr=a.keep_qr)
        else:
            res = clean.strip(src, out_dir)
    except Exception as e:  # noqa: BLE001
        print(f"{inspect_file.defang(contents.shown(src.name))}: no copy could be made")
        print(json.dumps({"mode": mode, "error": inspect_file.defang(str(e))}))
        copied(src, out_dir, mode=mode, error=str(e)[:200])
        return 2
    if len(a.files) == 1:  # for one file, all of it; for many, what counts
        print(json.dumps(inspect_file.defang_tree(res)))
    # Prove it: inspect the copy the same way the original was inspected.
    v = inspect_file.inspect(res["output"])
    left = [f for f in v.findings if f.severity == "high" or mode == "strip" and stays(f)]
    name = Path(res["output"]).name
    copied(src, out_dir, mode=mode, output=str(res["output"]), high_left=None if v.errors else len(left),
           dot_pages=res.get("pages_with_printer_dots_removed") or 0, dot_pictures=res.get("pictures_with_printer_dots_removed") or 0, qr_covered=res.get("qr_codes_masked") or 0)
    if v.errors or left:  # so that everything in the folder of safe copies has passed
        Path(res["output"]).unlink()
    if v.errors:  # a check that did not finish proves nothing: say so and fail
        print(f"verify {name}: could not finish checking the copy ({len(left)} high findings so far):\n"
              + inspect_file.defang("\n".join(f"! {e}" for e in v.errors)))
        return 1
    print(f"verify {name}: {len(left)} " + ("high findings remain" if all(f.severity == "high" for f in left) else "findings remain that a safe copy must not have")
          + ("" if not left else ", so it was not kept:\n" + inspect_file.defang("\n".join(f"- {f.kind} @ {f.where}: {f.detail} {f.excerpt}" for f in left))))
    return 0 if not left else 1


def typed(quiet: float = 3) -> str:
    """The lines given behind `--advice -`. OpenClaw leaves a command's input open, and on 22 December the agent
    gave no lines: the command waited for them until the agent killed it. So it waits 3 seconds, not for the end."""
    try:
        fd = sys.stdin.fileno()
        got = b""
        while select.select([fd], [], [], quiet)[0]:
            more = os.read(fd, 65536)
            if not more:
                break
            got += more
        return got.decode("utf-8", "replace")
    except (OSError, ValueError):  # not a real input (a test), or a system that cannot wait on one
        return sys.stdin.read()


def cmd_notes(a) -> int:
    inbox = Path(a.dir)
    root = inbox.parent
    reports = Path(a.reports or root / "reports")
    earlier = root / "advice.txt"
    said = typed() if a.advice == "-" else Path(a.advice).read_text(encoding="utf-8") if a.advice else ""
    lines, _ = notes.build(inbox, reports, Path(a.out or root / "notes"), said or (earlier.read_text(encoding="utf-8") if earlier.is_file() else ""))
    (reports / "digest.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if a.advice == "-" and not said.strip():
        print("(no lines came with --advice -)")
    # Once every note is written the brief says all of it, so the list before it is only what was refused.
    if notes.READY in lines:
        lines = [n for n in lines[:lines.index(notes.READY)] if n.startswith("! ")] + lines[lines.index(notes.READY):]
    print("\n".join(lines))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="unburnt", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("inspect")
    p.add_argument("files", nargs="+")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_inspect)
    p = sub.add_parser("scan")
    p.add_argument("dir")
    p.add_argument("--save", help="where one JSON report per file goes (default on a desk: reports, next to DIR)")
    p.add_argument("--new", action="store_true", help="skip files whose report in --save is still about the same bytes")
    p.set_defaults(fn=cmd_scan)
    p = sub.add_parser("read")
    p.add_argument("files", nargs="+")
    p.add_argument("--save", help="where one JSON result per file goes (default on a desk: reports, next to DIR)")
    p.add_argument("--new", action="store_true", help="skip files whose result in --save is still about the same bytes")
    p.set_defaults(fn=cmd_read)
    p = sub.add_parser("clean")
    p.add_argument("files", nargs="+")
    p.add_argument("--mode", choices=["pixels", "strip"], required=True)
    p.add_argument("--keep-dots", action="store_true", help="leave printer dots in (no whitening on dotted pages)")
    p.add_argument("--keep-qr", action="store_true", help="do not cover QR codes")
    p.add_argument("--grayscale", action="store_true")
    p.add_argument("--out")
    p.set_defaults(fn=cmd_clean)
    p = sub.add_parser("notes")
    p.add_argument("dir")
    p.add_argument("--reports", help="where scan, read and clean kept their results (default: reports, next to DIR)")
    p.add_argument("--advice", nargs="?", const="", help="the agent's lines, one `file: sentence` per line: a file, or - to read them from the command")
    p.add_argument("--out", help="where the notes go (default: notes, next to DIR)")
    p.set_defaults(fn=cmd_notes)
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")  # a file's name can hold bytes that are not letters
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
