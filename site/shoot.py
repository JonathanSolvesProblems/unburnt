"""Serve docs/ locally and take screenshots of the replay page with Playwright (Chromium).
Usage: python site/shoot.py OUT_DIR [--width 1280]. Writes full.png plus one PNG per section,
and fails if the page logs a console error or the data did not load."""
import functools
import http.server
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
width = int(sys.argv[sys.argv.index("--width") + 1]) if "--width" in sys.argv else 1280

handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "docs"))
handler.log_message = lambda *a, **k: None
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}/"

errors = []
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": width, "height": 900}, device_scale_factor=2 if width <= 800 else 1)
    pg.on("console", lambda m: m.type == "error" and errors.append(m.text))
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(url)
    pg.wait_for_selector("#cards .card")
    pg.click("#finder-run")
    pg.wait_for_timeout(400)
    pg.screenshot(path=str(out / "full.png"), full_page=True)
    for sec in ("header.mast", ".score", ".replay-sec", "#files-h", ".dots-sec", ".check"):
        el = pg.locator(sec).first
        if sec == "#files-h":
            el = pg.locator("section", has=pg.locator("#files-h"))
        el.screenshot(path=str(out / (sec.strip(".#").replace(" ", "_").replace(".", "_") + ".png")))
    b.close()
srv.shutdown()
print(f"shots in {out}; console errors: {errors or 'none'}")
sys.exit(1 if errors else 0)
