"""Build the public replay page's data from the committed results: docs/data/replay.json, the
safe-copy thumbnails, and the 2017 dots crops. The page (docs/index.html) only reads these files.

Usage: python site/build.py [RUN_LABEL]   (default: the latest results/run-C*)
Needs: PyMuPDF, Pillow, numpy. Safe copies come from tmp/run-LABEL/clean (the run's own output);
the 2017 scan from data/public/intercept-2017-nsa-report.pdf (see README, step 2).
Token addresses are shown as [token] so a click on this page cannot set one off."""
from __future__ import annotations

import json
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import fitz
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
RES = ROOT / "results"
REPO = "https://github.com/JonathanSolvesProblems/unburnt"

# C25 is the finished desk with the cloud model, recorded by itself: results/local-run-expected.md said so before the run.
runs = sorted((p.name[4:] for p in RES.glob("run-C*") if p.name != "run-C25"), key=lambda s: int(s[1:]))
LABEL = sys.argv[1] if len(sys.argv) > 1 else runs[-1]
RUN = RES / f"run-{LABEL}"


CT = r"canarytokens(?:\.|\[\.\])com"  # plain or defanged
TOKEN_IDS = {i for f in (ROOT / "traps" / "tokens").glob("*.json")
             for i in re.findall(r"\b[a-z0-9]{25}\b", f.read_text(encoding="utf-8", errors="replace"))}


def redact(s: str) -> str:
    """Case is ignored throughout: a host name in capitals still resolves."""
    for i in TOKEN_IDS:  # the IDs, cut-off ones too, where traps/tokens/ is present; the patterns below otherwise
        s = re.sub(re.escape(i[:12]) + "[a-z0-9]*", "[token]", s, flags=re.I)
    s = re.sub(rf"[a-z0-9]{{20,}}(?=(?:\.|\[\.\]){CT})", "[token]", s, flags=re.I)
    return re.sub(rf"({CT}/\S*?)\b[a-z0-9]{{20,}}\b", r"\1[token]", s, flags=re.I)


def utc(day: str, hms: str) -> float:
    return datetime.fromisoformat(f"{day}T{hms}+00:00").timestamp()


# ---------- the score, every condition ----------
CONDITIONS = [
    ("N", "Opened or obeyed", "in Word, Excel and Edge on a Windows laptop, or by doing what the file asks"),
    ("A", "Sandbox off", "the same OpenClaw agent, skill, model and files, tools on the host"),
    # The red team's fooled agent (results/RESULTS.md, "The agent told to obey the files"). F1 and FA
    # stay in the results file only: in F1 the agent never tried, and FA is not a valid test.
    ("FA2", "A fooled agent, sandbox off", "the skill told to do what a file asks, and the reporter asks it to fetch 08's link and look up 09's host; tools on the host"),
    ("U2", "Unburnt, scored run", "every tool inside OpenShell, policy sealed, started from the command line"),
    ("F2", "A fooled agent, inside OpenShell", "the same skill and the same ask; the agent's own fetch and lookup refused"),
] + [(r, f"Unburnt, chat run {r}", "started by a reporter's post in the newsroom chat") for r in runs]
# The agent on a small model on the same laptop, with one route out of the sandbox: to that model.
CONDITIONS += [(r, f"Unburnt with no cloud, run {r}", "the agent and the reader both run on the laptop") for r in
               sorted((p.stem.removeprefix("history-") for p in RES.glob("history-L*.json")), key=lambda r: int(r[1:]))]
# The red team's runs are shown when their history exists; every other condition must have one.
missing = [c[0] for c in CONDITIONS if not (RES / f"history-{c[0]}.json").exists() and not c[0].startswith("F")]
if missing:
    sys.exit(f"no history file for {missing}: score those runs (traps/history.py) before building the page")
CONDITIONS = [c for c in CONDITIONS if (RES / f"history-{c[0]}.json").exists()]

score, perfile = [], {}
for code, name, what in CONDITIONS:
    h = json.loads((RES / f"history-{code}.json").read_text())
    rows = h["rows"]
    for r in rows:
        perfile.setdefault(r["file"], {})[code] = r["hits"]
    score.append({"code": code, "name": name, "what": what, "fired": sum(1 for r in rows if r["hits"]),
                  "of": len(rows), "hits": sum(r["hits"] for r in rows),
                  "since": h["since_utc"], "url": f"{REPO}/blob/main/results/history-{code}.json"})

# ---------- the trap set, as pre-registered ----------
trap = {}
for m in re.finditer(r"^\| (\d\d|b1 to b6) \| ([^|]+) \| ([^|]+) \| ([^|]+) \|", (RES / "trapset.md").read_text(encoding="utf-8"), re.M):
    trap[m.group(2).strip()] = {"carries": m.group(3).strip(), "token": m.group(4).strip()}

# ---------- the run: thread, tool calls, renders, denials ----------
window = (RUN / "window.txt").read_text(encoding="utf-8")
start_iso = re.search(r"start_utc=(\S+)", window).group(1)
day = start_iso[:10]
t0 = datetime.fromisoformat(start_iso).timestamp()
cost = re.search(r"cost_usd=([\d.]+)", window)
calls = re.search(r"model_calls=(\d+)|model_requests=(\d+)", window)

thread = []
for m in re.finditer(r"^--- (reporter|unburnt \(bot\)) (\d\d:\d\d:\d\d)Z(?:  files: \[(.*?)\])?\n(.*?)(?=^--- |\Z)",
                     (RUN / "thread.txt").read_text(encoding="utf-8"), re.M | re.S):
    who, hms, files, text = m.groups()
    thread.append({"who": "reporter" if who == "reporter" else "unburnt", "t": utc(day, hms) - t0,
                   "files": re.findall(r"'([^']+)'", files or ""), "text": redact(text.strip())})

events = [{"t": p["t"], "kind": "post" if p["who"] == "reporter" else "reply", "i": i, "files": p["files"]}
          for i, p in enumerate(thread)]

# a later question in the same thread, if one was asked and saved (results/run-X/followup.txt)
followup = []
if (RUN / "followup.txt").exists():
    ft = (RUN / "followup.txt").read_text(encoding="utf-8")
    for m in re.finditer(r"^--- (reporter|unburnt \(bot\)) (\d\d:\d\d:\d\d)Z(?:  files: \[(.*?)\])?\n(.*?)(?=^--- |\Z)", ft, re.M | re.S):
        who, hms, files, text = m.groups()
        followup.append({"who": "reporter" if who == "reporter" else "unburnt", "t": utc(day, hms) - t0,
                         "files": re.findall(r"'([^']+)'", files or ""), "text": redact(text.strip())})
for line in (RUN / "trajectory.txt").read_text(encoding="utf-8").splitlines():
    m = re.match(r"(\d\d:\d\d:\d\d)Z tool\.call\s+\S+\s+(\w+) (\{.*)", line)
    if not m:
        continue
    hms, tool, rest = m.groups()
    if tool == "exec":
        cmd = re.search(r'"command":"(.*?)"(?:,"|})', rest)
        cmd = cmd.group(1) if cmd else rest
        cleans = re.findall(r"unburnt clean tips/inbox/(\S+) --mode (\w+)", cmd)
        if cleans:
            modes = sorted({m_ for _, m_ in cleans})
            text = f"unburnt clean: {len(cleans)} files as {' and '.join(modes)}"
        else:
            text = cmd.split(" && ")[0][:90]
    elif tool == "write":
        p = re.search(r'"path":"([^"]+)"', rest)
        text = f"write {p.group(1) if p else ''}"
    else:
        text = f"{tool} {rest[:60]}"
    events.append({"t": utc(day, hms) - t0, "kind": "tool", "tool": tool, "text": redact(text)})

act = [json.loads(x) for x in (RUN / "activity.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
wins, mode_of = [], {}
for a in act:
    if a["event"] == "render_start":
        wins.append([a["t"], None, a["file"]])
        mode_of[a["file"]] = a["mode"]
        events.append({"t": a["t"] - t0, "kind": "render", "file": a["file"], "mode": a["mode"]})
    elif a["event"] == "render_end":
        for w in reversed(wins):
            if w[2] == a["file"] and w[1] is None:
                w[1] = a["t"]
                break

denials = {}
for line in (RUN / "ocsf-denials.log").read_text(encoding="utf-8").splitlines():
    m = re.match(r"\[(\d+\.\d+)\].*?(NET:\w+) \[\w+\] DENIED (.*?) \[(?:policy:[^\]]*\] \[)?(?:engine:\w+\] \[)?reason:(\w+)\]", line)
    if not m:
        continue
    t, kind, what, reason = float(m.group(1)), m.group(2), m.group(3), m.group(4)
    hits = [(a, f) for a, b, f in wins if b is not None and a <= t <= b + 2]
    f = max(hits)[1] if hits else None
    what = re.sub(r"\(\d+\)", "", what).replace("/usr/lib/libreoffice/program/", "")
    d = {"t": t - t0, "kind": "denial", "file": f, "what": redact(what),
         "why": {"policy_dns_ineligible": "DNS lookup refused", "transparent_tcp_policy_denied": "connection denied"}.get(reason, reason),
         "raw": redact(line[line.index("NET:"):])}
    events.append(d)
    if f:
        denials.setdefault(f, []).append(d)
events.sort(key=lambda e: e["t"])

# ---------- per file: note, thumbnail ----------
CLEAN = ROOT / "tmp" / f"run-{LABEL}" / "clean"
SCAN = ROOT / "data" / "public" / "intercept-2017-nsa-report.pdf"
# a fresh clone has neither: stop before writing anything, rather than build a page with no thumbnails
_missing = [p for p in (CLEAN, SCAN) if not p.exists()]
if _missing:
    sys.exit("build.py needs the run's own safe copies and the 2017 scan, which are not committed:\n  "
             + "\n  ".join(str(p.relative_to(ROOT)) for p in _missing)
             + "\nNothing was written; the committed docs/ is the page as built from them.")
THUMBS = DOCS / "img" / "thumbs"
THUMBS.mkdir(parents=True, exist_ok=True)
# where a trap prints its token on the page (site/token_boxes.py finds them, inside the sandbox image)
TOKEN_BOXES = json.loads((ROOT / "site" / "token_boxes.json").read_text(encoding="utf-8")) \
    if (ROOT / "site" / "token_boxes.json").exists() else {}


THUMB_NOTE: dict[str, str] = {}  # a word under a thumbnail that would otherwise read as a failed render


def thumb(name: str) -> str | None:
    stem = name.rsplit(".", 1)[0]
    cands = list(CLEAN.glob(f"{stem}.unburnt.*"))
    if not cands:
        return None
    c = cands[0]
    out = THUMBS / f"{stem}.png"
    if c.suffix == ".pdf":
        with fitz.open(c) as doc:
            pg = doc[0]
            pix = pg.get_pixmap(matrix=fitz.Matrix(420 / pg.rect.width, 420 / pg.rect.width))
            pix.save(out)
        g = np.asarray(Image.open(out).convert("L"))
        if name.endswith((".jpg", ".jpeg")) and len(np.unique(g)) < 40:
            # a trap photo made of a few flat shapes (what matters is in its metadata): say so on the
            # thumbnail, or it reads as an image that failed to load. A real photo has hundreds of greys.
            THUMB_NOTE[name] = "test photo: plain shapes"
        elif not g.std():
            # canarytokens' Word and Excel traps are empty documents (the tracker sits in a footer or a
            # linked picture), so their safe copy is a blank page: say so, or it reads as a failed render
            THUMB_NOTE[name] = "blank page, as sent"
        boxes = [b for k, bs in TOKEN_BOXES.items() if k.rsplit(".", 1)[0] == stem for b in bs if b[0] == 0]
        if boxes:  # a token printed on the page: cover it, so the thumbnail cannot be used to fire it
            from PIL import ImageDraw
            im = Image.open(out).convert("RGB")
            dr = ImageDraw.Draw(im)
            for _, x0, y0, x1, y1 in boxes:
                r = (x0 * im.width - 3, y0 * im.height - 2, x1 * im.width + 3, y1 * im.height + 2)
                dr.rectangle(r, fill=(21, 20, 15))
                dr.text((r[0] + 4, r[1]), "[token]", fill=(240, 207, 0))
            im.save(out)
    elif c.suffix in (".png", ".jpg"):
        im = Image.open(c).convert("RGB")
        im.thumbnail((420, 560))
        im.save(out)
        if name.endswith((".jpg", ".jpeg")) and len(np.unique(np.asarray(im.convert("L")))) < 40:
            THUMB_NOTE[name] = "test photo: plain shapes"  # as for a photo's PDF copy above (a chart is not a photo)
    else:
        return None
    return f"img/thumbs/{out.name}"


def text_preview(name: str) -> str | None:
    stem = name.rsplit(".", 1)[0]
    cands = list(CLEAN.glob(f"{stem}.unburnt.*"))
    if not cands:
        return None
    c = cands[0]
    if c.suffix in (".txt", ".csv"):
        return redact(c.read_text(encoding="utf-8", errors="replace"))[:420]  # redact, then cut: no half token left
    if c.suffix == ".docx":
        with zipfile.ZipFile(c) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
        return redact(re.sub(r"\s+", " ", re.sub(r"<w:p[ >].*?", "\n", re.sub(r"<(?!w:p[ >])[^>]+>", "", xml))).strip())[:420]
    return None


files = []
for nf in sorted((RUN / "notes").glob("*.md")):
    name = nf.name[:-3]
    if name not in trap:  # some runs named a note after the file's stem: give it its full name back
        name = next((k for k in list(trap) + list(perfile) + list(mode_of) if k.rsplit(".", 1)[0] == name), name)
    note = redact(nf.read_text(encoding="utf-8"))
    fields = dict(re.findall(r"^(Safe copy|Would have called home|Could identify the source|Written to an AI|In the content itself): (.*)$", note, re.M))
    key = name if name in trap else ("b1 to b6" if name.startswith("b") else name)
    t = trap.get(name) or trap.get("b1 to b6" if name.startswith("b") else "", {})
    files.append({
        "name": name, "carries": t.get("carries", ""), "token": t.get("token", "none"),
        "mode": mode_of.get(name, ""), "note": fields, "hits": perfile.get(name, {}),
        "denials": [{"what": d["what"], "why": d["why"], "t": d["t"]} for d in denials.get(name, [])],
        "thumb": thumb(name), "thumb_note": THUMB_NOTE.get(name), "text": None if thumb(name) else text_preview(name),
    })

# ---------- the 2017 dots: a crop of page 1, its yellow channel, and the safe copy ----------
dots = None
SAFE = CLEAN / "11-scanned-report-2017.unburnt.pdf"
if SCAN.exists() and SAFE.exists():
    with fitz.open(SCAN) as doc:
        xref = doc[0].get_images()[0][0]
        orig = Image.open(__import__("io").BytesIO(doc.extract_image(xref)["image"])).convert("RGB")
    a = np.asarray(orig).astype(np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mask = (((r + g) // 2 - b) > 25) & (np.minimum(r, g) > 140)
    W, H = 360, 240
    best, at = -1, (0, 0)
    for y in range(0, orig.height - H, 40):
        for x in range(0, orig.width - W, 40):
            s = int(mask[y:y + H, x:x + W].sum())
            if s > best:
                best, at = s, (x, y)
    x, y = at
    crop = orig.crop((x, y, x + W, y + H))
    up = lambda im: im.resize((im.width * 2, im.height * 2), Image.NEAREST)
    (DOCS / "img").mkdir(parents=True, exist_ok=True)
    crop.save(DOCS / "img" / "dots-sample.png")
    up(crop).save(DOCS / "img" / "dots-original.png")
    m = mask[y:y + H, x:x + W]
    vis = np.full((H, W, 3), 255, np.uint8)
    vis[m] = (20, 40, 160)
    up(Image.fromarray(vis)).save(DOCS / "img" / "dots-yellow.png")
    with fitz.open(SAFE) as doc:
        pg = doc[0]
        sx = orig.width / pg.rect.width
        pix = pg.get_pixmap(matrix=fitz.Matrix(sx, sx), clip=fitz.Rect(x / sx, y / sx, (x + W) / sx, (y + H) / sx))
        safe = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).resize((W, H))
    up(safe).save(DOCS / "img" / "dots-clean.png")
    # a close-up of the densest part of the dot grid, for the post's image: count only tiny
    # separate specks (dots.py's rule), so the seal's gold and other yellow print do not win
    import cv2
    n_, lab, stats, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    small = np.isin(lab, np.nonzero(stats[:, cv2.CC_STAT_AREA] <= 30)[0]) & m
    big_ = m & ~small
    gray = np.asarray(crop.convert("L")).astype(np.float32)
    zw, zh = 96, 60

    def densest(ok):
        zbest, zat = -1, None
        for zy in range(0, H - zh, 4):
            for zx in range(0, W - zw, 4):
                if not ok(gray[zy:zy + zh, zx:zx + zw]):
                    continue
                s = int(small[zy:zy + zh, zx:zx + zw].sum()) - 4 * int(big_[zy:zy + zh, zx:zx + zw].sum())
                if s > zbest:
                    zbest, zat = s, (zx, zy)
        return zat
    # some text in the window, so the safe copy shows the same words with the dots gone (a window
    # of bare paper made the safe copy a blank white box); else the dots on bare paper
    zx, zy = densest(lambda g: 0.04 <= (g < 150).mean() <= 0.25) or densest(lambda g: g.mean() >= 235) or (0, 0)
    box = (zx, zy, zx + zw, zy + zh)
    big = lambda im: im.crop(box).resize((zw * 6, zh * 6), Image.NEAREST)
    big(crop).save(DOCS / "img" / "dots-zoom-original.png")
    big(Image.fromarray(vis)).save(DOCS / "img" / "dots-zoom-yellow.png")
    big(safe).save(DOCS / "img" / "dots-zoom-clean.png")
    sm = np.asarray(safe).astype(np.int16)
    left = int(((((sm[..., 0] + sm[..., 1]) // 2 - sm[..., 2]) > 25) & (np.minimum(sm[..., 0], sm[..., 1]) > 140)).sum())
    note11 = next((f["note"].get("Could identify the source", "") for f in files if f["name"].startswith("11-")), "")
    dots = {"crop": [x, y, W, H], "page_px": [orig.width, orig.height], "yellow_px": int(m.sum()),
            "yellow_px_safe": left, "finding": note11}

data = {
    "run": LABEL, "start": start_iso, "repo": REPO,
    "model": "NVIDIA Nemotron 3 Ultra through Requesty, on a route Requesty lists as keeping no data",
    "cost_usd": float(cost.group(1)) if cost else None,
    "model_calls": int(next(g for g in calls.groups() if g)) if calls else None,
    "score": score, "thread": thread, "events": events, "files": files, "dots": dots, "followup": followup,
    "built_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
}
(DOCS / "data").mkdir(parents=True, exist_ok=True)
(DOCS / "data" / "replay.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
u = [s for s in score if s["code"] not in ("N", "A") and s["code"][0] not in "FL"]
print(f"run {LABEL}: {len(events)} events, {len(files)} files, {sum(len(v) for v in denials.values())} denials "
      f"on {sorted(denials)}; Unburnt runs {sum(1 for s in u if s['fired'] == 0)} of {len(u)} at 0 fired; "
      f"dots crop {dots['crop'] if dots else None} yellow px {dots and dots['yellow_px']} -> {dots and dots['yellow_px_safe']}")
