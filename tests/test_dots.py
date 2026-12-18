"""Checks for dots.mask on synthetic pages (the code reviews' cases) and, when README step 2 has
downloaded it, on the real 2017 scan. Needs numpy, opencv-python, pillow and pymupdf.
Usage: python tests/test_dots.py   (one line per case; exits 1 if any fails)"""
import sys
import tempfile
from pathlib import Path

import fitz
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sandbox"))
from unburnt import dots  # noqa: E402

W, H = 1275, 1650  # letter at 150 dpi
DOT, HALO = (250, 238, 150), (250, 247, 225)
tmp = Path(tempfile.mkdtemp())
fails = 0


def grid(im, x0=0, x1=W, y0=0, y1=H, step=12, halo=HALO, on=None):
    for y in range(y0 + 6, y1 - 6, step):
        for x in range(x0 + 6 + (y // step % 2) * 6, x1 - 6, step):
            if on is not None:
                base = on.astype(int)
                im[y - 1:y + 3, x - 1:x + 3] = (base * 0.7 + np.array(DOT) * 0.3).astype(np.uint8)  # halo tinted by the dot
            else:
                im[y - 1:y + 3, x - 1:x + 3] = halo
            im[y:y + 2, x:x + 2] = DOT


def run(im):
    a, b = tmp / "a.png", tmp / "b.png"
    Image.fromarray(im).save(a)
    n = dots.mask(a, b)
    return n, np.asarray(Image.open(b).convert("RGB"))


def check(name, ok, detail):
    global fails
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}: {detail}")


# 1. a full grid plus one highlighter stroke: the share falls, the grid must still go
im = np.full((H, W, 3), 255, np.uint8)
grid(im)
im[400:470, 150:1100] = (255, 240, 60)  # big enough to pull the share under 0.6
c, s = dots.specks(dots.dot_mask(im))
n, out = run(im)
c2, _ = dots.specks(dots.dot_mask(out))
check("grid + highlighter", s <= 0.6 and dots.dotted(c, s) and c2 == 0, f"{c} specks, share {s:.2f}, dotted {dots.dotted(c, s)}, specks left {c2}")

# 2. 100 specks and a light tint: not a dotted page, nothing changes
im = np.full((H, W, 3), 255, np.uint8)
im[200:700, 200:900] = (232, 232, 242)
for i in range(100):
    y, x = 900 + (i // 10) * 30, 200 + (i % 10) * 30
    im[y:y + 2, x:x + 2] = DOT
n, out = run(im)
check("100 specks + tint", n == 0, f"{n} pixels changed")

# 3. a grid over a grey shade: no yellow left on the shade, the shade kept
im = np.full((H, W, 3), 255, np.uint8)
im[:, : W // 2] = 160
grid(im, 0, W // 2, on=np.array([160, 160, 160]))
grid(im, W // 2, W)
n, out = run(im)
ys = dots.yellow_score(out[:, : W // 2])
check("grid on grey", int((ys > 10).sum()) == 0 and abs(float(out[:, : W // 2].mean()) - 160) < 2,
      f"yellow>10 on the shade: {int((ys > 10).sum())}, shade mean {out[:, : W // 2].mean():.1f}")

# 4. a dot in a 3-pixel gap between two black areas: the gap stays paper
im = np.full((H, W, 3), 255, np.uint8)
grid(im)
im[1000:1100, 300:600] = 0
im[1000:1100, 603:900] = 0
im[1000:1100, 600:603] = 255
im[1040:1042, 600:602] = DOT
n, out = run(im)
gap = out[1000:1100, 600:603]
check("dot in a black gap", int((gap.mean(axis=2) < 100).sum()) == 0, f"dark gap pixels: {int((gap.mean(axis=2) < 100).sum())} of {gap.shape[0] * gap.shape[1]}")

# 5. black text on a dotted page is untouched
im = np.full((H, W, 3), 255, np.uint8)
grid(im)
for k in range(30):
    im[200 + k * 40: 212 + k * 40, 150:1100:3] = 0
before = (im.mean(axis=2) < 60).sum()
n, out = run(im)
after = (out.mean(axis=2) < 60).sum()
check("black text kept", after == before, f"dark pixels before {before}, after {after}")

# 6. yellow print without a grid: unchanged
im = np.full((H, W, 3), 255, np.uint8)
for k in range(20):
    im[300 + k * 50: 318 + k * 50, 150:1000] = (250, 230, 60)
n, out = run(im)
check("yellow print, no grid", n == 0, f"{n} pixels changed")

# 7. the real 2017 scan, pages 1 and 5, at the cleaner's 150 dpi (README step 2 downloads it)
SCAN = Path(__file__).resolve().parent.parent / "data" / "public" / "intercept-2017-nsa-report.pdf"
doc = fitz.open(SCAN) if SCAN.exists() else None
if doc is None:
    print("skip 2017 scan: data/public/intercept-2017-nsa-report.pdf not downloaded")
for p in ((0, 4) if doc is not None else ()):
    pix = doc[p].get_pixmap(dpi=150, colorspace=fitz.csRGB, alpha=False)
    im = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3).copy()
    n, out = run(im)
    c2, _ = dots.specks(dots.dot_mask(out))
    check(f"2017 page {p + 1}", c2 == 0 and n > 0, f"{n} pixels changed, specks left {c2}")

print("failures:", fails)
sys.exit(1 if fails else 0)
