"""Render the post's images from the replay page and the real newsroom chat, so a changed number
re-renders them. Each slide: a headline, a badge naming where the picture comes from, the capture,
and a caption. Output: docs/gallery/NN-name.png (1600 x 1000) and docs/gallery/captions.md.

Usage: python site/gallery.py [THREAD_ROOT_POST_ID]
Needs the local Mattermost (tmp/mm/creds.json, never printed) for the chat capture; without it,
that slide is skipped."""
import base64
import functools
import http.server
import json
import sys
import threading
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
OUT = DOCS / "gallery"
OUT.mkdir(parents=True, exist_ok=True)
data = json.loads((DOCS / "data" / "replay.json").read_text(encoding="utf-8"))
score = {s["code"]: s for s in data["score"]}
unb = [s for s in data["score"] if s["code"] not in ("N", "A") and not s["code"].startswith("F")]  # the desk as it ships
runs_ok = sum(1 for s in unb if s["fired"] == 0)

handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(DOCS))
handler.log_message = lambda *a, **k: None
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
PAGE = f"http://127.0.0.1:{srv.server_address[1]}/"

SLIDE = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
body{{margin:0;width:1600px;height:1000px;background:#f5f3ec;color:#15140f;font-family:"Iowan Old Style",Charter,Georgia,serif;
display:grid;grid-template-rows:auto 1fr auto;box-sizing:border-box;padding:44px 56px 36px}}
h1{{margin:0;font-size:54px;line-height:1.08;letter-spacing:-.02em;max-width:1400px}}
.badge{{font:600 17px system-ui,Segoe UI,sans-serif;letter-spacing:.08em;text-transform:uppercase;color:#55524a;margin:0 0 14px}}
.badge b{{background:#f0cf00;color:#15140f;padding:3px 8px;margin-right:10px}}
.shot{{min-height:0;display:flex;align-items:center;justify-content:center;margin:22px 0 18px}}
.shot img{{max-width:100%;max-height:100%;border:1px solid #cfcabb;box-shadow:0 2px 0 #cfcabb}}
p{{margin:0;font:22px/1.4 system-ui,Segoe UI,sans-serif;color:#33312a;max-width:1450px}}
.word{{position:absolute;right:56px;top:40px;font:800 30px Georgia,serif;background:linear-gradient(transparent 60%,#f0cf00 60%,#f0cf00 90%,transparent 90%)}}
</style></head><body><div><p class="badge"><b>{n}</b>{badge}</p><h1>{title}</h1></div>
<div class="shot"><img src="data:image/png;base64,{img}"></div><p>{caption}</p><span class="word">Unburnt</span></body></html>"""


def slide(pg, n, name, title, badge, png: bytes, caption):
    html = SLIDE.format(n=n, title=title, badge=badge, caption=caption, img=base64.b64encode(png).decode())
    pg.set_content(html)
    pg.wait_for_timeout(150)
    pg.screenshot(path=str(OUT / f"{n:02d}-{name}.png"))
    return f"{n:02d}-{name}.png", caption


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


with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=1.5)
    page.goto(PAGE)
    page.wait_for_selector("#cards .card")
    caps = []
    out = b.new_page(viewport={"width": 1600, "height": 1000})

    caps.append(slide(out, 1, "score",
        f"Ten trackers. Opened normally: {score['N']['fired']} of 10 called home. Through Unburnt: 0 of 10.",
        "canarytokens.org trigger history, read by API",
        page.locator(".score").screenshot(),
        f"Each tracker is a live canarytokens.org token. Sandbox off, the agent leaked {score['A']['fired']}"
        + (f", and {score['FA2']['fired']} when told to obey the files" if "FA2" in score else "")
        + f". Through OpenShell: 0, in {runs_ok} runs of {len(unb)}."))

    page.click("#end")
    page.wait_for_timeout(800)  # the chat messages fade in (.35 s); capture them settled
    caps.append(slide(out, 2, "replay",
        "Every file opened inside OpenShell. Two tried to call home and were refused.",
        f"Recorded run {data['run']}: OpenShell's log and the agent's trajectory",
        page.locator(".replay").screenshot(),
        "LibreOffice, rendering the spreadsheet and the web page to make safe copies, reached for canarytokens.com. "
        "OpenShell refused the DNS lookup and denied the connection."))

    if len(sys.argv) > 1 and (ROOT / "tmp" / "mm" / "creds.json").exists():
        try:
            caps.append(slide(out, 3, "chat",
                "The reporter asks in the newsroom chat. The desk answers in the thread.",
                f"Mattermost, run {data['run']}, screenshot",
                chat_capture(b, sys.argv[1]),
                "The brief and the first safe copies land in the thread, then the host posts what OpenShell refused. "
                "Asked a follow-up, the desk answers in seconds. (\"Edited\": OpenClaw streams a reply into its post.)"))
        except Exception as e:  # the chat is local; the other slides do not depend on it
            print("chat capture skipped:", type(e).__name__, e)

    zoom = b.new_page(viewport={"width": 1500, "height": 470})
    zoom.goto(PAGE + "img/")  # same origin, so the images load
    zoom.set_content(f"""<base href="{PAGE}"><style>body{{margin:0;background:#f5f3ec;display:inline-flex;gap:24px;padding:4px;font:18px system-ui,sans-serif;color:#55524a}}
      figure{{margin:0}} img{{width:468px;image-rendering:pixelated;border:1px solid #cfcabb;display:block}}</style>
      <figure><img src="img/dots-zoom-original.png"><figcaption>As published, enlarged six times</figcaption></figure>
      <figure><img src="img/dots-zoom-yellow.png"><figcaption>Only the yellow toner: the printer's dot grid</figcaption></figure>
      <figure><img src="img/dots-zoom-clean.png"><figcaption>The desk's safe copy: paper whitened, dots gone</figcaption></figure>""")
    zoom.wait_for_timeout(300)
    caps.append(slide(out, 4, "dots",
        "The 2017 scan still carried the printer's dots. The desk reads them and removes them.",
        "The Intercept's 2017 scan (public), page 1",
        zoom.locator("body").screenshot(),  # just the three panels, no blank band under them
        "Serial 29535218, printed 9 May 2017 at 06:20: the values Errata Security published that week, "
        "decoded inside the sandbox with DEDA (TU Dresden)."))

    page.evaluate("""() => {
      const wrap = document.createElement('div'); wrap.id = 'trio';
      wrap.style = 'display:grid;grid-template-columns:repeat(3,380px);gap:18px;padding:10px;background:#f5f3ec;align-items:start;width:max-content';
      for (const n of ['05-intranet-page', '11-scanned-report-2017', '12-outfall-photo']) {
        const c = [...document.querySelectorAll('.card')].find(x => x.querySelector('h3').textContent.startsWith(n));
        if (c) wrap.appendChild(c.cloneNode(true));
      }
      document.body.prepend(wrap);
    }""")
    page.wait_for_timeout(600)
    caps.append(slide(out, 5, "notes",
        "A note per file: what could call home, and what could name the source.",
        f"The desk's risk notes and safe copies, run {data['run']}",
        page.locator("#trio").screenshot(),
        "A tracker OpenShell stopped, the printer that made the 2017 page, a photo's GPS position and its camera's owner. "
        "Every safe copy re-inspects with 0 high findings."))

    # DEV cover image: 1000 x 420, rendered at twice that
    cov = b.new_page(viewport={"width": 1000, "height": 420}, device_scale_factor=2)
    cov.goto(PAGE)
    cov.set_content(f"""<base href="{PAGE}"><style>
      body{{margin:0;width:1000px;height:420px;background:#15140f;color:#f5f3ec;font-family:"Iowan Old Style",Charter,Georgia,serif;
        display:grid;grid-template-columns:560px 1fr;overflow:hidden}}
      .l{{padding:40px 0 0 48px}} .k{{font:600 12px system-ui,sans-serif;letter-spacing:.14em;text-transform:uppercase;color:#a8a496}}
      h1{{font-size:78px;margin:10px 0 18px;letter-spacing:-.03em;line-height:.9}}
      h1 span{{background:linear-gradient(transparent 62%,#f0cf00 62%,#f0cf00 88%,transparent 88%);color:#15140f;padding:0 6px;background-color:#f5f3ec}}
      .n{{display:flex;gap:26px;margin-top:8px}} .n b{{display:block;font-size:44px;line-height:1}} .n i{{font:13px/1.3 system-ui,sans-serif;color:#c9c5b8;font-style:normal;display:block;margin-top:6px;max-width:150px}}
      .n .r b{{color:#ff6b5e}}
      .r2{{background:url(img/dots-zoom-yellow.png) center/cover;filter:invert(1) hue-rotate(180deg) contrast(1.2);opacity:.55}}
    </style><div class="l"><div class="k">OpenClaw + NVIDIA OpenShell</div><h1><span>Unburnt</span></h1>
      <div class="n"><div class="r"><b>{score['N']['fired']} of 10</b><i>trackers called home when opened normally</i></div>
      <div><b>0 of 10</b><i>through the agent inside OpenShell, in every run</i></div></div></div><div class="r2"></div>""")
    cov.wait_for_timeout(300)
    cov.screenshot(path=str(OUT / "00-cover.png"))
    b.close()
srv.shutdown()
(OUT / "captions.md").write_text("\n\n".join(f"{f}\n{c}" for f, c in caps) + "\n", encoding="utf-8")
print("\n".join(f for f, _ in caps))
