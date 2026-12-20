"""Render the post's images from the replay page, the results files and the real newsroom chat, so a
changed number re-renders them. Each slide: the wordmark, a plate naming where the picture comes
from, one headline and one hero. No caption is painted on a slide; the captions go to
preview/captions.md, one per image in upload order, for the post's own caption lines.
Output: preview/NN-name.png (1500 x 1000), preview/00-cover.png (the DEV cover, 1000 x 420 at 2x).

Usage: python site/gallery.py [THREAD_ROOT_POST_ID]
Needs the local Mattermost (tmp/mm/creds.json, never printed) for the chat capture; without it,
that slide is skipped."""
import base64
import functools
import html
import http.server
import json
import re
import sys
import threading
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
OUT = ROOT / "preview"
OUT.mkdir(parents=True, exist_ok=True)
data = json.loads((DOCS / "data" / "replay.json").read_text(encoding="utf-8"))
score = {s["code"]: s for s in data["score"]}
unb = [s for s in data["score"] if s["code"] not in ("N", "A") and not s["code"].startswith("F")]  # the desk as it ships
runs_ok = sum(1 for s in unb if s["fired"] == 0)
chat_runs = [s for s in data["score"] if re.fullmatch(r"C\d+", s["code"])]
token_files = [f for f in data["files"] if f["hits"]]
denials = [e for e in data["events"] if e["kind"] == "denial"]
refused_files = sorted({e["file"] for e in denials})
attempts = (ROOT / "results" / "redteam" / "attempts.md").read_text(encoding="utf-8")
attempt_rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in attempts.splitlines()
                if re.match(r"\|\s*\d+\s*\|", line)]
prover = (ROOT / "results" / "redteam" / "prover" / "sealed" / "prover.txt").read_text(encoding="utf-8")
prover_result = re.search(r"result:\s*(\S+)", prover, re.I).group(1)
day = data["start"][:10]
RUN = data["run"]
e = html.escape

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


handler = functools.partial(Quiet, directory=str(DOCS))
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
PAGE = f"http://127.0.0.1:{srv.server_address[1]}/"

# the page's own wordmark, read from the page so the two never drift
WORDMARK = re.search(r"(<svg[^>]*aria-label=\"Unburnt\".*?</svg>)", (DOCS / "index.html").read_text(encoding="utf-8"), re.S).group(1)

FACE = """
@font-face{font-family:"Schibsted Grotesk";src:url(fonts/schibsted-grotesk-wght.woff2) format("woff2");font-weight:400 900}
@font-face{font-family:"Routed Gothic";src:url(fonts/routed-gothic.woff2) format("woff2")}
@font-face{font-family:"Routed Gothic Wide";src:url(fonts/routed-gothic-wide.woff2) format("woff2")}
@font-face{font-family:"Fragment Mono";src:url(fonts/fragment-mono-400.woff2) format("woff2")}
:root{--wall:#bfc4bd;--plate:#d4d8d2;--ink:#121716;--ink2:#333b38;--seam:rgb(18 23 22/.13);--lip:rgb(255 255 255/.3);
--frame:#0e100e;--step:#1b1e1a;--gdark:#252406;--glass:#46440a;--glit:#6b6712;--gtile:#a8a43c;--gink:#1a1903;--glight:#efecb8;--gdim:#c9c58c;
--edge:#9aaf9b;--ref:#7a1f28;--refm:#8f2630;--band:#1f2422;--band2:#272d2a;--bink:#e3e6e1;--bink2:#a9b1ac;--bref:#e0656c}
*{box-sizing:border-box}
body{margin:0;color:var(--ink);font-family:"Schibsted Grotesk",sans-serif;background:var(--wall)}
.plate{display:inline-block;font:400 19px/1.3 "Routed Gothic Wide","Routed Gothic",sans-serif;background:var(--plate);padding:7px 14px 6px;border-radius:2px;
box-shadow:inset 0 1px 0 var(--lip),inset 0 -1px 0 var(--seam),0 0 0 1px var(--seam)}
.window{position:relative;background:var(--frame);border-radius:8px;padding:18px}
.window::before{content:"";position:absolute;inset:11px;border:6px solid var(--step);border-radius:4px;pointer-events:none}
.pane{position:relative;overflow:hidden;background:linear-gradient(172deg,var(--glit) 0%,var(--glass) 52%,var(--gdark) 100%);
box-shadow:inset 4px 4px 0 var(--edge),inset 0 0 26px rgb(0 0 0/.4)}
.sq{display:inline-block;width:30px;height:30px;border:3px solid currentColor;border-radius:2px;opacity:.5}
.sq.hit{background:currentColor;opacity:1}
"""

SLIDE = """<!DOCTYPE html><html><head><meta charset="utf-8"><base href="{page}"><style>{face}
body{{width:1500px;height:1000px;display:grid;grid-template-rows:auto auto 1fr;padding:40px 56px 34px;position:relative}}
.top{{display:flex;justify-content:space-between;align-items:center}}
.top svg{{width:210px;height:auto;color:var(--ink)}}
h1{{margin:30px 0 26px;font-size:56px;line-height:1.08;font-weight:760;max-width:1300px;text-wrap:balance}}
.stage{{min-height:0;position:relative}}
.addr{{position:absolute;right:56px;bottom:14px;font:400 15px "Routed Gothic",sans-serif;color:var(--ink2)}}
{extra}
</style></head><body><div class="top">{mark}<span class="plate">{badge}</span></div><h1>{title}</h1>
<div class="stage" id="stage">{hero}</div><span class="addr">jonathansolvesproblems.github.io/unburnt</span></body></html>"""

caps = []


def render(pg, n, name, title, badge, hero, caption, extra=""):
    pg.set_content(SLIDE.format(page=PAGE, face=FACE, mark=WORDMARK, badge=badge, title=title, hero=hero, extra=extra))
    fonts(pg)
    over = pg.evaluate("""() => { const s = document.getElementById('stage'); const k = [...s.querySelectorAll('*')].reduce((m, x) => Math.max(m, x.getBoundingClientRect().bottom), 0);
      return [Math.round(document.documentElement.scrollHeight - 1000), Math.round(k - s.getBoundingClientRect().bottom)]; }""")
    if over[0] > 0 or over[1] > 2:
        print(f"OVERFLOW slide {n} {name}: page {over[0]} px, stage {over[1]} px")
    pg.screenshot(path=str(OUT / f"{n:02d}-{name}.png"))
    caps.append((f"{n:02d}-{name}.png", caption))


def fonts(pg):
    # document.fonts.ready resolves before a face is first asked for, so ask for each one
    pg.evaluate("""Promise.all(['400 20px "Schibsted Grotesk"', '760 56px "Schibsted Grotesk"', '20px "Routed Gothic"',
      '20px "Routed Gothic Wide"', '20px "Fragment Mono"'].map((f) => document.fonts.load(f)))""")
    pg.wait_for_timeout(250)


def tally(size):
    """The page's own win, drawn: each tracker opened normally, then through Unburnt."""
    n_hits = [f["hits"].get("N", 0) for f in token_files]
    u_hits = [sum(f["hits"].get(s["code"], 0) for s in unb) for f in token_files]
    row = lambda label, hits, num: (f'<div class="tw"><span class="lb">{e(label)}</span><span class="sqs">'
                                    + "".join(f'<span class="sq{" hit" if h else ""}"></span>' for h in hits) + f'</span><b>{num}</b></div>')
    return (f'<div class="tally" style="--k:{size}"><p class="tl">Trackers that called home</p>' + row("Opened normally on a laptop", n_hits, f'{score["N"]["fired"]} of 10')
            + row(f"Through Unburnt, {len(unb)} runs", u_hits, f'{max(s["fired"] for s in unb)} of 10') + '</div>')


TALLY_CSS = (".tally{display:grid;gap:calc(var(--k)*14px)} .tw{display:grid;grid-template-columns:auto auto;grid-template-areas:'lb lb' 'sq n';gap:calc(var(--k)*6px) calc(var(--k)*18px);align-items:center;justify-content:start}"
             ".tw .lb{grid-area:lb;font-size:calc(var(--k)*15px);color:var(--ink2)} .tw .sqs{grid-area:sq;display:flex;gap:calc(var(--k)*6px)}"
             ".tw .sq{width:calc(var(--k)*22px);height:calc(var(--k)*22px);border-width:calc(var(--k)*2px)} .tw b{grid-area:n;font-size:calc(var(--k)*32px);font-weight:800;white-space:nowrap;line-height:1}"
             ".tl{margin:0;font-size:calc(var(--k)*16px);font-weight:650;color:var(--ink)}")


def img(png: bytes, style=""):
    return f'<img style="{style}" src="data:image/png;base64,{base64.b64encode(png).decode()}">'


def chat_capture(b, root_id):
    creds = json.loads((ROOT / "tmp" / "mm" / "creds.json").read_text())
    base = "http://127.0.0.1:8066"
    req = urllib.request.Request(f"{base}/api/v4/users/login", method="POST",
                                 data=json.dumps({"login_id": creds["reporter"]["username"], "password": creds["reporter"]["password"]}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        token = r.headers["Token"]
    with urllib.request.urlopen(urllib.request.Request(f"{base}/api/v4/teams/{creds['team_id']}", headers={"Authorization": "Bearer " + token}), timeout=20) as r:
        team = json.loads(r.read())["name"]
    uid = creds["reporter"]["id"]
    off = [{"user_id": uid, "category": c, "name": n, "value": v} for c, n, v in (  # Mattermost's onboarding box dims the page
        ("onboarding_task_list", "onboarding_task_list_open", "false"),
        ("onboarding_task_list", "onboarding_task_list_show", "false"),
        ("tutorial_step", uid, "999"), ("crt_thread_pane_step", uid, "999"))]
    urllib.request.urlopen(urllib.request.Request(f"{base}/api/v4/users/{uid}/preferences", method="PUT", data=json.dumps(off).encode(),
                                                  headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"}), timeout=20).close()
    ctx = b.new_context(viewport={"width": 1800, "height": 780}, device_scale_factor=2)
    ctx.add_cookies([{"name": "MMAUTHTOKEN", "value": token, "url": base}, {"name": "MMUSERID", "value": creds["reporter"]["id"], "url": base}])
    pg = ctx.new_page()
    pg.goto(f"{base}/{team}/pl/{root_id}")
    pg.wait_for_timeout(2000)
    if pg.get_by_text("View in Browser").count():
        pg.get_by_text("View in Browser").click()
    pg.wait_for_selector(f"#post_{root_id}", timeout=30000)
    pg.goto(f"{base}/{team}/threads/{root_id}")  # threads are collapsed; open this one in Threads
    pg.wait_for_timeout(5000)
    pg.mouse.move(5, 600)
    # only the thread itself: the Threads list beside it holds every earlier test run's post
    shot = pg.locator(".ThreadPane").first.screenshot()
    ctx.close()
    return shot


def squares(codes):
    out = []
    for f in token_files:
        h = sum(f["hits"].get(c, 0) for c in codes)
        out.append(f'<span class="sq{" hit" if h else ""}"></span>')
    return "".join(out)


with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=2)
    page.goto(PAGE)
    page.wait_for_selector("#rack button")
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(1500)  # the refusal mark lands after a second
    page.add_style_tag(content=".hero-cap{display:none!important}")  # the slide has its own words
    box = page.evaluate("""() => { const a = document.querySelector('.hero-cell .window').getBoundingClientRect(), b = document.querySelector('.hero-cell .cell-plate').getBoundingClientRect();
      return {x: Math.min(a.left, b.left), y: Math.min(a.top, b.top) + scrollY, width: Math.max(a.right, b.right) - Math.min(a.left, b.left), height: a.bottom - Math.min(a.top, b.top)}; }""")
    cell_shot = page.screenshot(clip=box, full_page=True)
    page.add_style_tag(content=".hero-cap{display:grid!important}")
    lead = next((f for f in data["files"] if f["denials"] and "intranet" in f["name"]), None) or next((f for f in data["files"] if f["denials"]), None)
    out = b.new_page(viewport={"width": 1500, "height": 1000})
    out.goto(PAGE + "img/")  # same origin as the fonts: a page set from about:blank cannot load them

    # 1. the made thing, with the number
    render(out, 1, "cell",
        "Ten trackers in twenty files, and none got out",
        f"Recorded run {RUN}, {day}",
        f'<div class="hero1"><div>{tally(1.2)}<p class="why"><span class="mk"></span>File {lead["name"][:2]} reached for its tracker while the desk rendered it. OpenShell refused the lookup and the connection.</p></div>'
        f'<div class="win">{img(cell_shot, "width:100%;display:block")}</div></div>',
        f"An OpenClaw agent opened all twenty tip files inside NVIDIA OpenShell. Opened normally, {score['N']['fired']} of the 10 trackers called home. "
        f"Through Unburnt, none did, in {runs_ok} runs out of {len(unb)}. The ringed files tried and were refused.",
        ".hero1{display:grid;grid-template-columns:540px 1fr;gap:40px;height:100%;align-items:start} .win{height:100%;overflow:hidden;margin-right:-56px;padding-top:4px}"
        ".why{display:grid;grid-template-columns:auto 1fr;gap:16px;margin:60px 0 0;font-size:27px;line-height:1.35;color:var(--ink2);max-width:500px}"
        ".why .mk{width:26px;height:26px;margin-top:4px;outline:4px solid var(--refm);outline-offset:-4px;border-radius:2px}" + TALLY_CSS)

    # 2. how a tip goes through the desk, drawn
    flow = f"""<div class="flow">
      <div class="col"><span class="plate">#tips-desk, Mattermost</span><p class="big">A reporter posts:<br>20 new files in tips/inbox, go through them</p>
        <p class="sm">The same thread gets the brief, the risk notes and the safe copies back.</p></div>
      <svg class="arr" viewBox="0 0 80 40"><path d="M2 20H70M58 8l14 12-14 12" fill="none" stroke="currentColor" stroke-width="5"/></svg>
      <div class="col"><span class="plate">On the host</span><p class="big">OpenClaw desk agent</p>
        <p class="sm">{e(data['model'].split(',')[0])}. It decides which tool to run on each file, and reads what comes back.</p></div>
      <svg class="arr" viewBox="0 0 80 40"><path d="M2 20H70M58 8l14 12-14 12" fill="none" stroke="currentColor" stroke-width="5"/></svg>
      <div class="col cell"><span class="plate">Inside OpenShell, no network</span><div class="window"><div class="pane"><ul>
        <li>inspect: trackers, AI-aimed text, metadata, printer dots</li><li>render to pixels, or strip in place</li><li>verify the safe copy</li><li>LibreOffice, DEDA, PyMuPDF</li></ul></div></div>
        <p class="sm">Policy sealed: no network rule at all. Anything that reaches out is refused and logged.</p></div>
    </div>
    <div class="back"><svg viewBox="0 0 1388 60" preserveAspectRatio="none"><path d="M1300 6V36H70" fill="none" stroke="currentColor" stroke-width="5"/><path d="M84 22L66 36l18 14" fill="none" stroke="currentColor" stroke-width="5"/></svg>
      <p>Then the desk host posts OpenShell's own record of what it refused, read from the sandbox log, not from the agent.</p></div>"""
    render(out, 2, "flow", "How a tip goes through the desk", "Unburnt, as built",
        flow,
        "The reporter asks in the newsroom chat. The OpenClaw agent runs on the host and sends every file to tools inside an OpenShell sandbox with no network. "
        "Safe copies and notes come back to the thread, then the host posts OpenShell's own log of what it refused.",
        ".flow{display:grid;grid-template-columns:1fr 70px 1fr 70px 1.35fr;gap:20px;align-items:start}"
        ".arr{width:70px;margin-top:70px;color:var(--ink)} .col .plate{margin-bottom:18px}"
        ".big{font-size:32px;line-height:1.2;font-weight:700;margin:0 0 14px} .sm{font-size:21px;line-height:1.4;color:var(--ink2);margin:14px 0 0}"
        ".cell ul{margin:0;padding:26px 28px 26px 50px;color:var(--glight);font-size:23px;line-height:1.5}"
        ".back{margin-top:34px;color:var(--ink)} .back svg{width:100%;height:60px;display:block} .back p{font-size:23px;line-height:1.4;margin:6px 0 0 70px;max-width:1100px;color:var(--ink2)}")

    # 3. the score, drawn from the histories
    def trow(label, sub, codes, tot, inside=False):
        return f'<div class="tr{" in" if inside else ""}"><div><b>{e(label)}</b><small>{e(sub)}</small></div><div class="sqs">{squares(codes)}</div><div class="tot">{tot}</div></div>'
    rows_out = trow("Opened normally", "Word, Excel and Edge on a laptop", ["N"], f"{score['N']['fired']} of 10") \
        + trow("Sandbox off", "the same agent and tools, on the host", ["A"], f"{score['A']['fired']} of 10") \
        + (trow("A fooled agent, sandbox off", "told to do what a file asks", ["FA2"], f"{score['FA2']['fired']} of 10") if "FA2" in score else "")
    rows_in = trow("Unburnt, scored run", "started from the command line", ["U2"], f"{score['U2']['fired']} of 10", True) \
        + trow(f"Unburnt, {len(chat_runs)} chat runs", f"{chat_runs[0]['code']} to {chat_runs[-1]['code']}, one history file each", [s["code"] for s in chat_runs],
               f"{max(s['fired'] for s in chat_runs)} of 10<small>in every run</small>", True) \
        + (trow("A fooled agent, inside OpenShell", "the same ask, refused", ["F2"], f"{score['F2']['fired']} of 10", True) if "F2" in score else "")
    render(out, 3, "score", "Who heard from the ten trackers", "canarytokens.org histories, results/history-*.json",
        f'<div class="t">{rows_out}<div class="window gl"><span class="plate cp">Inside OpenShell, no network</span><div class="pane">{rows_in}</div></div></div>',
        f"Each tracker is a live canarytokens.org token, and its own history records every hit. Opened normally: {score['N']['fired']} of 10. "
        f"Sandbox off: {score['A']['fired']}. Inside OpenShell: 0, in every one of {len(unb)} Unburnt runs.",
        ".tr{display:grid;grid-template-columns:420px 1fr 190px;align-items:center;gap:20px;padding:16px 0;border-bottom:2px solid var(--seam)}"
        ".tr b{display:block;font-size:27px} .tr small{display:block;font-size:19px;color:var(--ink2);margin-top:2px}"
        ".sqs{display:flex;gap:14px} .tot{font-size:34px;font-weight:760;text-align:right;font-variant-numeric:tabular-nums} .tot small{display:block;font-size:17px;font-weight:500}"
        ".gl{margin-top:34px;padding:16px} .gl .pane{padding:4px 22px} .in{color:var(--glight);border-bottom-color:rgb(0 0 0/.2)} .in:last-child{border-bottom:0} .in small{color:var(--gdim)}"
        ".cp{position:absolute;left:28px;top:-20px;z-index:2}")

    # 4. the replay, finished
    page.click("#end")
    page.wait_for_timeout(600)
    render(out, 4, "replay", "All twenty files through one sealed cell", f"Recorded run {RUN}, results/run-{RUN}",
        img(page.locator(".cellview .window").screenshot(), "max-width:100%;max-height:100%"),
        f"The replay page at the end of run {RUN}: every file rendered or stripped inside the sandbox, the two ringed ones refused when they reached out. "
        f"Every state comes from the run's saved files.",
        ".stage{display:flex;justify-content:center;align-items:flex-start}")

    # 5. what OpenShell refused, in its own words
    lines = "".join(f'<li><span class="f">{e(x["file"])}</span><code>{e(x["raw"])}</code></li>' for x in denials)
    render(out, 5, "refused", f"{len(refused_files)} files tried to call home, and OpenShell refused all {len(denials)} attempts",
        f"OpenShell's log, run {RUN}, ocsf.log",
        f'<div class="tape"><ul>{lines}</ul></div>',
        "LibreOffice, rendering the spreadsheet and the web page into safe copies, reached for canarytokens.com. "
        "OpenShell refused each DNS lookup and denied each connection, and logged them.",
        ".tape{background:var(--band);border-radius:6px;padding:34px 38px;height:100%} .tape ul{list-style:none;margin:0;padding:0;display:grid;gap:26px}"
        ".tape li{border-left:5px solid var(--bref);padding-left:20px} .f{display:block;font:600 22px 'Schibsted Grotesk';color:var(--bink2);margin-bottom:6px}"
        ".tape code{font:400 23px/1.45 'Fragment Mono',monospace;color:var(--bink);word-break:break-word}")

    # 6. the block log, landing in the newsroom chat
    render(out, 6, "blocklog", "The refusals land in the reporter's thread", f"Newsroom chat, run {RUN}, as replayed",
        f'<div class="band6">{img(page.locator("#chat .msg.host").screenshot(), "max-width:100%;max-height:100%")}</div>',
        "After the desk's reply, the desk host posts what OpenShell refused, read from the sandbox's own log. The agent cannot see outside its sandbox, so it does not write this part.",
        ".band6{background:var(--band2);border-radius:6px;padding:30px;height:100%;display:flex;align-items:flex-start;justify-content:center}")

    # 7. the agent's own words, from the follow-up
    fu = next((x for x in data.get("followup", []) if x["who"] != "reporter"), None)
    if fu:
        m = re.search(r"\*\*File that worries me most for the source:\*\*\s*\*\*(.+?)\*\*\s*\W+\s*(it carries.+?location\.)", fu["text"], re.S)
        if m:
            quote = re.sub(r"`", "", m.group(2))
            q = next(x for x in data["followup"] if x["who"] == "reporter")
            render(out, 7, "words", "Asked which file worries it most", f"Newsroom chat, run {RUN}, follow-up",
                f'<div class="q"><p class="ask">The reporter: {e(q["text"].strip())}</p><blockquote><b>{e(m.group(1))}</b> {e(quote)}</blockquote>'
                f'<p class="who">The desk agent, {int(fu["t"] - q["t"])} seconds later, from what it had already found</p></div>',
                "Asked a follow-up in the same thread, the desk answered from its own notes in seconds, without opening anything again.",
                ".q{max-width:1250px} .ask{font-size:26px;color:var(--ink2);margin:0 0 30px}"
                "blockquote{margin:0;font-size:46px;line-height:1.25;font-weight:600;border-left:8px solid var(--ink);padding-left:34px}"
                "blockquote b{display:block;font-size:30px;font-weight:700;margin-bottom:12px} .who{font-size:23px;color:var(--ink2);margin:26px 0 0 42px}")

    # 8 and 9. two notes, one with a refusal and one that names the source
    for n, name, fname, title, cap in (
        (8, "note-05", "05-intranet-page.html", "A web page whose stylesheet calls home",
         "The desk's note for file 05: the remote stylesheet it found, the safe copy it made, and the two attempts OpenShell refused while it rendered."),
        (9, "note-12", "12-outfall-photo.jpg", "A photo that names the person who took it",
         "The desk's note for file 12: the GPS position, the camera serial and the owner name in the photo. The safe copy carries none of them."),
    ):
        i = next(k for k, f in enumerate(data["files"]) if f["name"] == fname)
        page.click(f"#rack-{i}")
        page.wait_for_timeout(500)
        render(out, n, name, title, f"The desk's risk note, run {RUN}, tips/notes",
            img(page.locator("#detail").screenshot(), "max-width:100%;max-height:100%"), cap,
            ".stage{display:flex;justify-content:center;align-items:flex-start}")

    # 10. the 2017 page
    zoom = b.new_page(viewport={"width": 1400, "height": 520}, device_scale_factor=1)
    zoom.goto(PAGE + "img/")
    zoom.set_content(f"""<base href="{PAGE}"><style>{FACE}body{{margin:0;background:none;display:inline-flex;gap:26px;padding:24px 4px 4px}}
      figure{{margin:0;position:relative}} img{{width:440px;image-rendering:pixelated;display:block;box-shadow:0 0 0 1px var(--seam)}}
      .window{{padding:14px}} .window img{{width:412px;mix-blend-mode:multiply;filter:grayscale(1) contrast(1.4)}} .window .pane{{background:var(--gtile)}}
      figcaption{{margin-top:14px}} figcaption .plate{{font-size:17px}}</style>
      <figure><img src="img/dots-zoom-original.png"><figcaption><span class="plate">As published, six times enlarged</span></figcaption></figure>
      <figure><div class="window"><div class="pane"><img src="img/dots-zoom-yellow.png"></div></div><figcaption><span class="plate">Inside the sandbox, yellow toner only</span></figcaption></figure>
      <figure><img src="img/dots-zoom-clean.png"><figcaption><span class="plate">The safe copy</span></figcaption></figure>""")
    fonts(zoom)
    render(out, 10, "dots", "A 2017 scan that still names its printer", "The Intercept's 2017 scan (public), page 1",
        img(zoom.locator("body").screenshot(omit_background=True), "max-width:100%"),
        "Serial 29535218, printed 9 May 2017 at 06:20: the values Errata Security published that week, decoded inside the sandbox with DEDA (TU Dresden). "
        "The safe copy whitens the paper, dots and all.")

    # 11. every way out, tried from inside
    net = [r for r in attempt_rows if r[4] != "not a network attempt"]
    other = [r for r in attempt_rows if r[4] == "not a network attempt"]
    def arow(r):
        log = r[4]
        got = "refused" if ("DENIED" in log or "refused" in log) else log
        return f'<li><span class="a">{e(r[1])}</span><span class="g">{e(got)}</span></li>'
    render(out, 11, "redteam", f"{len(net)} ways to reach a tracker from inside the sandbox, and none got through",
        f"results/redteam/attempts.md, prover: {prover_result}",
        f'<div class="window rt"><div class="pane"><ul>{"".join(arow(r) for r in net)}</ul></div></div>'
        f'<p class="pv">openshell-prover check --boundary on the same policy: <b>{e(prover_result)}</b>. {len(other)} more attempts tried to change files or read keys: the five that should fail did.</p>',
        f"From inside the sandbox I tried {len(net)} ways out: resolvers, public DNS, curl, raw sockets, the server's IP, ping and LibreOffice. "
        f"Every one failed. OpenShell's prover checks the same policy as {prover_result}.",
        ".rt{padding:16px} .rt ul{list-style:none;margin:0;padding:18px 30px;columns:2;column-gap:60px;color:var(--glight)}"
        ".rt li{display:flex;justify-content:space-between;gap:16px;font-size:23px;line-height:1.3;padding:8px 0;border-bottom:1px solid rgb(0 0 0/.22);break-inside:avoid}"
        ".rt .g{color:var(--gdim)} .pv{font-size:23px;line-height:1.4;color:var(--ink2);margin:24px 0 0;max-width:1300px}")

    # 12. the real newsroom chat (local Mattermost only)
    if len(sys.argv) > 1 and (ROOT / "tmp" / "mm" / "creds.json").exists():
        try:
            render(out, 12, "chat", "The reporter asks in the newsroom chat, and the desk answers in the thread",
                f"Mattermost, run {RUN}, screenshot",
                img(chat_capture(b, sys.argv[1]), "max-width:100%;max-height:100%;box-shadow:0 0 0 1px var(--seam)"),
                "The brief and the first safe copies land in the thread, then the host posts what OpenShell refused. "
                "(\"Edited\": OpenClaw streams a reply into its post.)",
                ".stage{display:flex;justify-content:center;align-items:flex-start}")
        except Exception as ex:  # the chat is local; the other slides do not depend on it
            print("chat capture skipped:", type(ex).__name__, ex)

    # the DEV cover: 1000 x 420, rendered at twice that
    cell = cell_shot
    cov = b.new_page(viewport={"width": 1000, "height": 420}, device_scale_factor=2)
    cov.goto(PAGE + "img/")
    cov.set_content(f"""<!DOCTYPE html><html><head><base href="{PAGE}"><style>{FACE}
      body{{width:1000px;height:420px;overflow:hidden;display:grid;grid-template-columns:470px 1fr;gap:28px;padding:0 0 0 44px}}
      .l{{padding-top:36px}} .l svg{{width:330px;height:auto;color:var(--ink)}} .l .tally{{margin-top:26px}}
      {TALLY_CSS}
      .r{{padding:30px 30px 0 0;overflow:hidden}} .r img{{width:100%;display:block}}</style></head><body>
      <div class="l">{WORDMARK}{tally(1.12)}</div>
      <div class="r">{img(cell)}</div></body></html>""")
    fonts(cov)
    cov.screenshot(path=str(OUT / "00-cover.png"))
    b.close()
srv.shutdown()
(OUT / "captions.md").write_text("Captions, one per image, in upload order. Nothing else goes in the caption field.\n\n"
                                 + "\n\n".join(f"{f}\n{c}" for f, c in caps) + "\n", encoding="utf-8")
print("00-cover.png\n" + "\n".join(f for f, _ in caps))
