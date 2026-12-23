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
unb = [s for s in data["score"] if s["code"] not in ("N", "A") and s["code"][0] not in "FL"]  # the count the page and the README lead with; the runs with no cloud have their own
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

# the page's light tokens (docs/style.css): the bag film on the desk, the scan's paper, tamper red
# only on a refused file, navy only for a finding
FACE = """
@font-face{font-family:"Schibsted Grotesk";src:url(fonts/schibsted-grotesk-wght.woff2) format("woff2");font-weight:400 900}
@font-face{font-family:"Fragment Mono";src:url(fonts/fragment-mono-400.woff2) format("woff2")}
:root{--table:#e0e1e4;--film:#ecedef;--edge:rgb(22 23 27/.18);--paper:#f6f4f3;--ink:#16171b;--ink2:#44434b;--rule:rgb(22 23 27/.14);
--tamper:#b3261c;--blue:#1428a0;--band:#34333a;--band2:#3f3e46;--bink:#ecebef;--bink2:#b0afb8;--btamper:#ff7a66;--tape:#27262c}
*{box-sizing:border-box}
body{margin:0;color:var(--ink);font-family:"Schibsted Grotesk",sans-serif;background:var(--table)}
.src{font:400 17px/1.3 "Fragment Mono",monospace;color:var(--ink2)}
.bag{position:relative;padding:30px 0 24px;border-bottom:1px solid var(--ink)}
.bag::before{content:"";position:absolute;left:0;right:0;top:0;height:12px;background:repeating-linear-gradient(90deg,rgb(22 23 27/.22) 0 1px,transparent 1px 3px);border-bottom:1px solid rgb(22 23 27/.3)}
.bag-label{display:block;font:600 19px/1.3 "Schibsted Grotesk",sans-serif;color:var(--ink2);margin:0 0 14px}
.sq{display:inline-block;width:22px;height:3px;background:currentColor;opacity:.35}
.sq.hit{width:30px;height:30px;border-radius:0;opacity:1}
"""

SLIDE = """<!DOCTYPE html><html><head><meta charset="utf-8"><base href="{page}"><style>{face}
body{{width:1500px;height:1000px;display:grid;grid-template-rows:auto auto 1fr;padding:40px 56px 34px;position:relative}}
.top{{display:flex;justify-content:space-between;align-items:center}}
.top svg{{width:210px;height:auto;color:var(--ink)}}
h1{{margin:30px 0 26px;font-size:56px;line-height:1.08;font-weight:760;max-width:1300px;text-wrap:balance}}
.stage{{min-height:0;position:relative}}
.addr{{position:absolute;right:56px;bottom:14px;font:400 15px "Fragment Mono",monospace;color:var(--ink2)}}
{extra}
</style></head><body><div class="top">{mark}<span class="src">{badge}</span></div><h1>{title}</h1>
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
    pg.evaluate("""Promise.all(['400 20px "Schibsted Grotesk"', '760 56px "Schibsted Grotesk"',
      '20px "Fragment Mono"'].map((f) => document.fonts.load(f)))""")
    pg.wait_for_timeout(250)


def tally(size, short=False):
    """The page's own win, drawn: each tracker through Unburnt, with the sandbox off, then on a laptop."""
    n_hits = [f["hits"].get("N", 0) for f in token_files]
    a_hits = [f["hits"].get("A", 0) for f in token_files]
    u_hits = [sum(f["hits"].get(s["code"], 0) for s in unb) for f in token_files]
    row = lambda cls, label, hits, num: (f'<div class="tw {cls}"><span class="lb">{e(label)}</span><span class="sqs">'
                                         + "".join(f'<span class="sq{" hit" if h else ""}"></span>' for h in hits) + f'</span><b>{num}</b></div>')
    # the win first, as on the page: inside OpenShell, then on a laptop
    return (f'<div class="tally" style="--k:{size}"><p class="tl">Trackers that called home</p>'
            + row("in", f"Inside OpenShell, all {len(unb)} runs" if short else f"Opened by the OpenClaw agent inside OpenShell, all {len(unb)} runs", u_hits, f'{max(s["fired"] for s in unb)} of 10')
            + row("", "Sandbox off" if short else "The same agent with the sandbox off", a_hits, f'{score["A"]["fired"]} of 10')
            + row("", "On a laptop, opened or obeyed", n_hits, f'{score["N"]["fired"]} of 10') + '</div>')


TALLY_CSS = (".tally{display:grid;gap:calc(var(--k)*14px)} .tw{display:grid;grid-template-columns:auto auto;grid-template-areas:'lb lb' 'sq n';gap:calc(var(--k)*6px) calc(var(--k)*18px);align-items:center;justify-content:start}"
             ".tw .lb{grid-area:lb;font-size:calc(var(--k)*15px);color:var(--ink2)} .tw .sqs{grid-area:sq;display:flex;gap:calc(var(--k)*6px)}"
             ".tw .sq{width:calc(var(--k)*22px);height:calc(var(--k)*4px);opacity:1;align-self:flex-end} .tw .sq.hit{height:calc(var(--k)*22px)} .tw .sqs{align-items:flex-end;min-height:calc(var(--k)*22px)} .tw b{grid-area:n;font-size:calc(var(--k)*28px);font-weight:800;white-space:nowrap;line-height:.85;letter-spacing:-.02em} .tw.in b{font-size:calc(var(--k)*50px)} .tw.in .lb{color:var(--ink);font-weight:500} .tw.in{margin-bottom:calc(var(--k)*6px)}"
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
    page = b.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=2, reduced_motion="reduce")  # the arrival's last frame
    page.goto(PAGE)
    page.wait_for_selector("#rack button")
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(800)
    # the hero's security bag, whole: on the page it runs off the right edge and under the spec strip,
    # so for the slide it is set in the flow, square to its own box, with room for its tilt
    unclip = page.add_style_tag(content=".hero{overflow:visible} .exhibit{position:relative!important;right:auto!important;bottom:auto!important;"
                                        "width:600px!important;margin:80px 0 0!important;padding:26px 28px 34px!important;background:var(--table)}")
    page.wait_for_timeout(200)
    cell_shot = page.locator("#exhibit").screenshot()
    unclip.evaluate("e => e.remove()")
    out = b.new_page(viewport={"width": 1500, "height": 1000})
    out.goto(PAGE + "img/")  # same origin as the fonts: a page set from about:blank cannot load them

    # 1. the made thing, with the number
    render(out, 1, "cell",
        "Ten trackers in twenty files, and none got out",
        f"Recorded run {RUN}, {day}",
        f'<div class="hero1"><div>{tally(1.2)}<p class="why"><span class="mk"></span>Files {" and ".join(f[:2] for f in refused_files)} tried to call home while the desk opened them. OpenShell blocked every call.</p></div>'
        f'<div class="win">{img(cell_shot, "height:720px;width:auto;display:block")}</div></div>',
        f"An OpenClaw agent opened all twenty tip files inside NVIDIA OpenShell. On a laptop, opened normally or doing what the file asks, {score['N']['fired']} of the 10 trackers called home; with the same agent and the sandbox off, {score['A']['fired']}. "
        f"Through Unburnt, none did, in all {len(unb)} runs. In the bag, file 05: VOID on its seal where OpenShell blocked its two calls home.",
        ".hero1{display:grid;grid-template-columns:600px 1fr;gap:44px;height:100%;align-items:start} .win{justify-self:end;margin-top:-6px}"
        ".why{display:grid;grid-template-columns:auto 1fr;gap:16px;margin:60px 0 0;font-size:27px;line-height:1.35;color:var(--ink2);max-width:500px}"
        ".why .mk{width:26px;height:14px;margin-top:10px;background:var(--tamper);border-radius:1px}" + TALLY_CSS)

    # 2. how a tip goes through the desk, drawn
    flow = f"""<div class="flow">
      <div class="col"><span class="lb">#tips-desk, Mattermost</span><p class="big">A reporter posts:<br>20 new files in tips/inbox, go through them</p>
        <p class="sm">Nobody has opened any of them.</p></div>
      <svg class="arr" viewBox="0 0 80 40"><path d="M2 20H70M58 8l14 12-14 12" fill="none" stroke="currentColor" stroke-width="5"/></svg>
      <div class="col"><span class="lb">On the host</span><p class="big">OpenClaw desk agent</p>
        <p class="sm">It picks the kind of safe copy each file gets, reads what the tools found and writes the advice. The model is NVIDIA's Nemotron, in a cloud or on the laptop itself.</p></div>
      <svg class="arr" viewBox="0 0 80 40"><path d="M2 20H70M58 8l14 12-14 12" fill="none" stroke="currentColor" stroke-width="5"/></svg>
      <div class="col cell"><div class="bag"><span class="bag-label">Inside OpenShell, no network</span><ul>
        <li>inspect: trackers, AI-aimed text, metadata, printer dots</li><li>render to pixels, or strip in place</li><li>check the safe copy</li><li>write the facts of each risk note</li></ul></div>
        <p class="sm">Anything that reaches out is refused and logged.</p></div>
    </div>
    <div class="back"><svg viewBox="0 0 1388 60" preserveAspectRatio="none"><path d="M1300 6V36H70" fill="none" stroke="currentColor" stroke-width="5"/><path d="M84 22L66 36l18 14" fill="none" stroke="currentColor" stroke-width="5"/></svg>
      <p>The brief, the notes and the safe copies go back to the thread. A guard on the host reads the brief first, and the host adds OpenShell's own record of what it refused.</p></div>"""
    render(out, 2, "flow", "How a tip goes through the desk", "Unburnt, as built",
        flow,
        "The reporter asks in the newsroom chat. The OpenClaw agent runs on the host and sends every file to tools inside an OpenShell sandbox with no network. "
        "Safe copies and notes come back to the thread, and the host posts OpenShell's own log of what it refused.",
        ".flow{display:grid;grid-template-columns:.95fr 60px 1.1fr 60px 1.3fr;gap:22px;align-items:start}"
        ".arr{width:60px;margin-top:84px;color:var(--ink)} .lb{display:block;font:400 19px/1.3 'Fragment Mono',monospace;color:var(--ink2);margin-bottom:18px}"
        ".big{font-size:40px;line-height:1.15;font-weight:700;margin:0 0 18px} .sm{font-size:27px;line-height:1.38;color:var(--ink2);margin:18px 0 0}"
        ".cell ul{margin:0;padding:0 0 0 24px;color:var(--ink);font-size:29px;line-height:1.35} .cell li{margin-bottom:9px}"
        ".back{margin-top:34px;color:var(--ink)} .back svg{width:100%;height:60px;display:block} .back p{font-size:29px;line-height:1.38;margin:8px 0 0 70px;max-width:1180px;color:var(--ink2)}")

    # 3. the score, drawn from the histories
    def trow(label, sub, codes, tot, inside=False):
        return f'<div class="tr{" in" if inside else ""}"><div><b>{e(label)}</b><small>{e(sub)}</small></div><div class="sqs">{squares(codes)}</div><div class="tot">{tot}</div></div>'
    rows_out = trow("On a laptop, opened or obeyed", "Word, Excel and Edge, or doing what the file asks", ["N"], f"{score['N']['fired']} of 10") \
        + trow("Sandbox off", "the same agent and tools, on the host", ["A"], f"{score['A']['fired']} of 10") \
        + (trow("A fooled agent, sandbox off", "told to do what a file asks", ["FA2"], f"{score['FA2']['fired']} of 10") if "FA2" in score else "")
    local_runs = [s for s in data["score"] if s["code"].startswith("L")]
    numbers = '<div class="nr"><span></span>' + "".join(f'<span>{e(f["name"][:2])}</span>' for f in token_files) + "</div>"
    rows_in = trow("Unburnt, scored run", "started from the command line", ["U2"], f"{score['U2']['fired']} of 10", True) \
        + trow(f"Unburnt, {len(chat_runs)} chat runs", f"{chat_runs[0]['code']} to {chat_runs[-1]['code']}, one history file each", [s["code"] for s in chat_runs],
               f"{max(s['fired'] for s in chat_runs)} of 10<small>in every run</small>", True) \
        + (trow("A fooled agent, inside OpenShell", "the same ask, refused", ["F2"], f"{score['F2']['fired']} of 10", True) if "F2" in score else "") \
        + trow(f"Unburnt with no cloud, {len(local_runs)} runs", "one route open, to the model on the same laptop", [s["code"] for s in local_runs],
               f"{max(s['fired'] for s in local_runs)} of 10<small>in every run</small>", True)
    render(out, 3, "score", "Which trackers were reached in each run", "canarytokens.org histories, results/history-*.json",
        f'<div class="t">{numbers}{rows_out}<div class="gl"><span class="bag-label">Inside OpenShell</span>{rows_in}</div></div>',
        f"Each tracker is a live canarytokens.org token, and its own history records every hit. On a laptop, opened or obeyed: {score['N']['fired']} of 10. "
        f"Sandbox off: {score['A']['fired']}. Inside OpenShell: 0, in every one of {len(unb)} Unburnt runs.",
        ".tr{display:grid;grid-template-columns:540px 1fr 190px;align-items:center;gap:20px;padding:10px 0;border-bottom:2px solid var(--rule)}"
        ".tr b{display:block;font-size:27px} .tr small{display:block;font-size:19px;color:var(--ink2);margin-top:2px}"
        ".sqs{display:grid;grid-template-columns:repeat(10,30px);gap:16px;align-items:center;justify-items:center} .tr .sq{width:30px} .nr{display:grid;grid-template-columns:540px repeat(10,30px);column-gap:16px;font:400 17px/1 'Fragment Mono',monospace;color:var(--ink2);text-align:center;padding-left:4px} "
        ".tot{font-size:34px;font-weight:760;text-align:right;font-variant-numeric:tabular-nums} .tot small{display:block;font-size:17px;font-weight:500}"
        ".gl{margin:20px 0 0;padding-top:12px;border-top:5px solid var(--ink)} .gl .bag-label{margin:0 0 4px} .in:last-child{border-bottom:0}")

    # 4. the replay, finished
    page.click("#end")
    page.wait_for_timeout(600)
    wide = page.add_style_tag(content=".cellview .tilebag{width:1240px!important;max-width:none!important;margin:0!important;padding:30px 26px 22px!important;background:var(--band)}"
                                      "#tiles{grid-template-columns:repeat(7,1fr)!important;gap:16px 18px!important} #tiles .sheet{aspect-ratio:1/.98!important} #tiles .nm{font-size:14px!important} #tiles .md{font-size:14px!important}")
    page.wait_for_timeout(300)
    tiles_shot = page.locator(".cellview .tilebag").screenshot()
    wide.evaluate("e => e.remove()")
    render(out, 4, "replay", "All twenty files, opened inside one sandbox", f"Recorded run {RUN}, results/run-{RUN}",
        img(tiles_shot, "max-width:100%;max-height:100%"),
        f"The replay page at the end of run {RUN}: every file rendered or stripped inside the sandbox, the two marked in red blocked when they tried to call home. "
        f"Every state comes from the run's saved files.",
        ".stage{display:flex;justify-content:center;align-items:flex-start}")

    # 5. what OpenShell refused, in its own words
    lines = "".join(f'<li><span class="f">{e(x["file"])}</span><code>{e(x["raw"])}</code></li>' for x in denials)
    render(out, 5, "refused", f"{len(refused_files)} files tried to call home, and OpenShell refused all {len(denials)} attempts",
        f"OpenShell's log, run {RUN}, ocsf.log",
        f'<div class="tape"><ul>{lines}</ul></div>',
        "LibreOffice, rendering the spreadsheet and the web page into safe copies, reached for canarytokens.com. "
        "OpenShell refused each DNS lookup and denied each connection, and logged them.",
        ".tape{background:var(--tape);border-radius:4px;padding:34px 38px;height:100%} .tape ul{list-style:none;margin:0;padding:0;display:grid;gap:26px}"
        ".tape li{border-left:5px solid var(--btamper);padding-left:20px} .f{display:block;font:600 22px 'Schibsted Grotesk';color:var(--bink2);margin-bottom:6px}"
        ".tape code{font:400 23px/1.45 'Fragment Mono',monospace;color:var(--bink);word-break:break-word}")

    # 6. the block log, landing in the newsroom chat
    render(out, 6, "blocklog", "The refusals land in the reporter's thread", f"Newsroom chat, run {RUN}, as replayed",
        f'<div class="band6">{img(page.locator("#chat .msg.host").screenshot(), "max-width:100%;max-height:100%")}</div>',
        "After the desk's reply, the desk host posts what OpenShell refused, read from the sandbox's own log. The agent cannot see outside its sandbox, so it does not write this part.",
        ".band6{background:var(--band);border-radius:4px;padding:30px;height:100%;display:flex;align-items:flex-start;justify-content:center}")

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
                ".q{max-width:1388px} .ask{font-size:32px;line-height:1.35;color:var(--ink2);margin:0 0 30px}"
                "blockquote{margin:0;font-size:64px;line-height:1.18;letter-spacing:-.01em;font-weight:600;border-left:8px solid var(--ink);padding-left:34px}"
                "blockquote b{display:block;font:400 32px/1.3 'Fragment Mono',monospace;letter-spacing:0;margin-bottom:18px} .who{font-size:28px;color:var(--ink2);margin:34px 0 0 42px}")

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
    dots = next(f for f in data["files"] if f["name"].startswith("11-"))
    m10 = re.search(r"serial (\d{8}), printed (\d{4}-\d\d-\d\d) (\d\d:\d\d)", json.dumps(dots))
    render(out, 10, "dots", "A 2017 scan that still names its printer", "The Intercept's 2017 scan (public), page 1",
        f'''<div class="dz"><figure class="in"><img src="img/dots-zoom-yellow.png"><figcaption><b>Inside the sandbox,</b> yellow toner only, shown dark</figcaption></figure>
        <div class="ba"><figure><img src="img/dots-zoom-original.png"><figcaption><b>As published,</b> the same corner</figcaption></figure>
        <figure><img src="img/dots-zoom-clean.png"><figcaption><b>The safe copy,</b> paper whitened</figcaption></figure></div></div>
        <p class="says"><span>What the dots say</span>serial {m10.group(1)}, printed {m10.group(2)} at {m10.group(3)}</p>''',
        "Serial 29535218, printed 9 May 2017 at 06:20: the values Errata Security published that week, decoded inside the sandbox with DEDA (TU Dresden). "
        "The safe copy whitens the paper, dots and all.",
        ".dz{display:grid;grid-template-columns:912px 1fr;gap:28px} figure{margin:0} figure img{width:100%;display:block;image-rendering:pixelated;box-shadow:0 0 0 1px var(--edge)} .in img{background:var(--paper)}"
        ".ba{display:grid;gap:18px;align-content:space-between} .ba img{height:236px;object-fit:cover;object-position:top} figcaption{margin-top:10px;font-size:22px;line-height:1.3;color:var(--ink2)} figcaption b{color:var(--ink)} .in figcaption b{color:var(--blue)}"
        ".says{margin:16px 0 0;font:400 36px/1.2 'Fragment Mono',monospace;color:var(--blue)} .says span{display:block;font:600 22px/1.3 'Schibsted Grotesk',sans-serif;color:var(--ink2);margin-bottom:4px}")

    # 11. every way out, tried from inside
    net = [r for r in attempt_rows if r[4] != "not a network attempt"]
    other = [r for r in attempt_rows if r[4] == "not a network attempt"]
    def arow(r):
        log = r[4]
        got = "refused" if ("DENIED" in log or "refused" in log) else log
        return f'<li><span class="a">{e(r[1])}</span><span class="g">{e(got)}</span></li>'
    render(out, 11, "redteam", f"{len(net)} ways to reach a tracker from inside the sandbox, and none got through",
        f"results/redteam/attempts.md, prover: {prover_result}",
        f'<div class="bag rt"><span class="bag-label">Tried from inside OpenShell, policy sealed</span><ul>{"".join(arow(r) for r in net)}</ul></div>'
        f'<p class="pv">openshell-prover check --boundary on the same policy: <b>{e(prover_result)}</b>. {len(other)} more attempts tried to change files or read keys: the five that should fail did.</p>',
        f"From inside the sandbox I tried {len(net)} ways out: resolvers, public DNS, curl, raw sockets, the server's IP, ping and LibreOffice. "
        f"Every one failed. OpenShell's prover checks the same policy as {prover_result}.",
        ".rt{padding:20px 30px 36px} .rt ul{list-style:none;margin:0;padding:0;columns:2;column-gap:60px;color:var(--ink)}"
        ".rt li{display:flex;justify-content:space-between;gap:16px;font-size:23px;line-height:1.3;padding:8px 0;border-bottom:1px solid var(--rule);break-inside:avoid}"
        ".rt .g{color:var(--ink2)} .pv{font-size:23px;line-height:1.4;color:var(--ink2);margin:24px 0 0;max-width:1300px}")

    # 12. the real newsroom chat (local Mattermost only; without it the picture taken last time stays)
    CHAT = ("The brief and the first safe copies land in the thread, then the host posts what OpenShell refused. "
            "(\"Edited\": OpenClaw streams a reply into its post.)")
    if len(sys.argv) > 1 and (ROOT / "tmp" / "mm" / "creds.json").exists():
        try:
            render(out, 12, "chat", "The reporter asks in the newsroom chat, and the desk answers in the thread",
                f"Mattermost, run {RUN}, screenshot",
                img(chat_capture(b, sys.argv[1]), "max-width:100%;max-height:100%;box-shadow:0 0 0 1px var(--edge)"),
                CHAT,
                ".stage{display:flex;justify-content:center;align-items:flex-start}")
        except Exception as ex:  # the chat is local; the other slides do not depend on it
            print("chat capture skipped:", type(ex).__name__, ex)

    if not any(f.startswith("12-") for f, _ in caps) and (OUT / "12-chat.png").exists():
        caps.append(("12-chat.png", CHAT))

    # the DEV cover: 1000 x 420, rendered at twice that
    cell = cell_shot
    cov = b.new_page(viewport={"width": 1000, "height": 420}, device_scale_factor=2)
    cov.goto(PAGE + "img/")
    cov.set_content(f"""<!DOCTYPE html><html><head><base href="{PAGE}"><style>{FACE}
      body{{width:1000px;height:420px;overflow:hidden;display:grid;grid-template-columns:480px 1fr;gap:22px;padding:0 0 0 44px}}
      .l{{padding-top:36px}} .l svg{{width:330px;height:auto;color:var(--ink)}} .l .tally{{margin-top:26px}}
      {TALLY_CSS}
      .r{{padding:26px 28px 0 0;overflow:hidden}} .r img{{width:100%;display:block}}</style></head><body>
      <div class="l">{WORDMARK}{tally(1.0, short=True)}</div>
      <div class="r">{img(cell)}</div></body></html>""")
    fonts(cov)
    cov.screenshot(path=str(OUT / "00-cover.png"))
    b.close()
srv.shutdown()
(OUT / "captions.md").write_text("Captions, one per image, in upload order. Nothing else goes in the caption field.\n\n"
                                 + "\n\n".join(f"{f}\n{c}" for f, c in caps) + "\n", encoding="utf-8")
print("00-cover.png\n" + "\n".join(f for f, _ in caps))
