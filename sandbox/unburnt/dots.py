"""Printer tracking dots: find them, decode them with DEDA (TU Dresden), and mask them.

Decoding needs the scan's real resolution: the 2017 Intercept scan decodes at its native
128 ppi and is missed at an assumed 300 dpi, so the native resolution is always tried first.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

DEDA = shutil.which("deda_parse_print") or str(Path(sys.executable).parent / "deda_parse_print")


def yellow_score(rgb: np.ndarray) -> np.ndarray:
    """How much a pixel looks like yellow toner: light, with blue well below red and green.
    (R + G) // 2 - B, clipped to 0..255, in one int16 array (a 600 dpi page is 34 million pixels)."""
    y = rgb[..., 0].astype(np.int16)
    y += rgb[..., 1]
    y //= 2
    y -= rgb[..., 2]
    return np.clip(y, 0, 255, out=y)


def dot_mask(rgb: np.ndarray, ys: np.ndarray | None = None) -> np.ndarray:
    """Light pixels yellower than the page's own paper: a yellow score over 25 on white paper, and
    over the paper's own score plus 12 on cream or aged paper. (With a fixed 25, cream paper
    scoring 26 or more passed too, and its dots merged with it into one big area: no grid was
    found.) The scan's noise is judged speck by speck in specks(), not here: a bar raised for the
    noise broke pale yellow lines on cream paper into thousands of specks, a grid that is not
    there."""
    ys = yellow_score(rgb) if ys is None else ys
    py, _ = _paper_yellow(rgb, ys)
    bar = max(25, int(py) + 12)
    return (ys > bar) & (np.minimum(rgb[..., 0], rgb[..., 1]) > 140)


PAPER = 215  # brightness at or above which a pixel on a white page is paper, a dot, or a dot's halo


def _paper_yellow(rgb: np.ndarray, ys: np.ndarray) -> tuple[float, float]:
    """The paper's yellow score and the scan's noise in it (a standard deviation), from the page's
    light pixels, one pixel in nine.
    The noise is read from the differences between light pixels three apart in a row: a gradient
    across the page cancels out of them, and the largest tenth (the edges of dots and letters) is
    left out. For Gaussian noise the mean of the rest is 0.657 of the differences' deviation, which
    is 1.414 of the pixels'. A JPEG's colour subsampling smooths the noise away, and it reads near 0.
    The score is the median: the dots are too few to move it. When more than half of the light
    pixels are another colour (a white scanner margin around a cream page, a pale panel over most
    of the page), the median is that colour, and a grid on the rest can be missed. A lower
    percentile fixed that and broke worse cases: a cream page with a white margin over a quarter of
    the scan was judged against the margin and its grid missed, and a grainy beige photo read as
    dotted."""
    sub = rgb[::3, ::3]
    b = brightness(sub)
    if not b.size:
        return 0.0, 1.0
    light = b >= min(PAPER, max(160, np.percentile(b, 95) - 25))
    y = ys[::3, ::3][light]
    if not y.size:
        return 0.0, 1.0
    yf = sub[..., 0].astype(np.float32)
    yf += sub[..., 1]
    yf /= 2
    yf -= sub[..., 2]
    d = np.abs(yf[:, 1:] - yf[:, :-1])[light[:, 1:] & light[:, :-1]]
    k = int(0.9 * d.size)
    sd = float(np.partition(d, k)[:k].mean()) / 0.6574 / 1.4142 if k else 0.0
    return float(np.median(y)), max(1.0, sd)


def brightness(rgb: np.ndarray) -> np.ndarray:
    """Mean of R, G and B, rounded down, as uint8 (a float copy of a 600 dpi page is 270 MB)."""
    s = rgb[..., 0].astype(np.uint16)
    s += rgb[..., 1]
    s += rgb[..., 2]
    return (s // 3).astype(np.uint8)


def paper(mask: np.ndarray, bright: np.ndarray) -> int:
    """The brightness at or above which a pixel counts as the page's own paper: the light end of
    the page's non-yellow pixels (95th percentile) less 25, at most PAPER and at least 160. A white
    page gives PAPER, and a scan of grey or recycled paper, or one scanned dark, gives less, so its
    paper still counts (the 2017 scan darkened to 0.84 has paper at 214, under a fixed 215, and its
    grid went unseen)."""
    light = bright[~mask][::7]
    if light.size == 0:
        return PAPER
    return int(min(PAPER, max(160, np.percentile(light, 95) - 25)))


def specks(mask: np.ndarray, rgb: np.ndarray) -> tuple[int, float]:
    """Count tiny separate yellow specks that sit on paper, and the share of the yellow on paper
    that sits in them. Tracking dots are hundreds of specks of a few pixels on paper; a highlight
    or a logo is a few big blobs.
    A speck is on paper when most of the 9x9 square around it, the speck aside, is paper (see
    paper()) and not yellow, and its yellowest pixel stands at least 12 above the page's paper, and
    above the paper around it (_local_paper()) by 12, or by five times the scan's noise when that
    is more. On cream or aged paper the paper itself passes dot_mask, and the holes inside letters
    ("o", "e") are yellow specks ringed by ink; scanner noise makes specks a little yellower than
    the paper (the 2017 scan's dots stand 26 or more above it); a beige photo lit unevenly is
    yellower on one side; in a scanned slide, light text on a dark ground has yellow colour
    fringes. None of these counts. Only this test changed after C20: the mask, the areas and the
    paper are as they were then, so the specks are a subset of that build's and a page it did not
    call dotted cannot be called dotted now.
    A bigger yellow area is on paper when half the ring of pixels just outside it is. A
    highlighter stroke on the page counts against the grid; a yellow arrow inside a dark slide does
    not (the 2017 scan's page 5)."""
    n, lab, stats, cent = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    if n <= 1:
        return 0, 0.0
    areas = stats[1:, cv2.CC_STAT_AREA]
    bright = brightness(rgb)
    ys = yellow_score(rgb)
    level = paper(mask, bright)
    ground = ((bright >= level) & ~mask).astype(np.uint8)
    around = cv2.boxFilter(ground, -1, (9, 9), normalize=False, borderType=cv2.BORDER_CONSTANT)  # at most 81
    h, w = mask.shape
    cx = cent[1:, 0].round().astype(int).clip(0, w - 1)
    cy = cent[1:, 1].round().astype(int).clip(0, h - 1)
    tiny = np.zeros(n, bool)
    tiny[1:] = areas <= 30
    on_tiny = mask & tiny[lab]
    peak = np.zeros(n, np.int16)
    np.maximum.at(peak, lab[on_tiny], ys[on_tiny])
    del on_tiny
    gy = ys[ground.astype(bool)][::7]
    paper_y = float(np.median(gy)) if gy.size else 0.0
    del gy
    local, s, sd = _local_paper(rgb, ys, ground)
    del ys
    need = np.maximum(local[cy // s, cx // s].astype(np.float32) + round(max(12.0, 5 * sd)), paper_y + 12)
    small = tiny[1:] & (around[cy, cx] >= 0.6 * (81 - areas)) & (peak[1:] >= need)
    small &= ~_fringe(small, cx, cy, bright, level)
    big = np.nonzero(areas > 30)[0] + 1
    big_on_paper = 0
    if big.size:  # each big area's ring: the 2 pixels around it, labelled by the area they touch
        rel = np.zeros(n, np.uint16 if big.size < 65535 else np.float32)
        rel[big] = np.arange(1, big.size + 1)
        near = cv2.dilate(rel[lab], np.ones((5, 5), np.uint8))
        ring = (near > 0) & ~mask
        k = near[ring].astype(np.int64)
        on = np.bincount(k, weights=ground[ring], minlength=big.size + 1) >= 0.5 * np.bincount(k, minlength=big.size + 1).clip(1)
        big_on_paper = int(areas[big - 1][on[1:]].sum())
    dots_area = int(areas[small].sum())
    return int(small.sum()), float(dots_area / max(1, dots_area + big_on_paper))


def _fringe(small: np.ndarray, cx: np.ndarray, cy: np.ndarray, bright: np.ndarray, level: int) -> np.ndarray:
    """The specks that are the coloured edge of letters, when most of them are. Windows smooths screen text with
    colour, so a screenshot has a yellow speck beside many strokes. A printer puts its grid over the whole page:
    most of its dots have no ink within 3 pixels."""
    if not small.any():
        return np.zeros_like(small)
    near = cv2.dilate((bright < level - 60).astype(np.uint8), np.ones((7, 7), np.uint8))
    beside = small & near[cy, cx].astype(bool)
    return beside if beside.sum() > 0.6 * small.sum() else np.zeros_like(small)


def _local_paper(rgb: np.ndarray, ys: np.ndarray, ground: np.ndarray) -> tuple[np.ndarray, int, float]:
    """The paper's yellow score around each spot of the page, on a grid of one pixel in s each way
    (about 400 across the page's short side), and the scan's noise. Each grid cell is the median of
    the paper pixels in a window 31 cells wide (about 8% of the page's width, 16 mm on a letter
    page), with print and dots standing in as the paper's overall score. A scan lit unevenly, or a
    photo of a beige wall, is yellower on one side than the other: against one score for the whole
    page, the noise on its yellow side reads as specks."""
    c, sd = _paper_yellow(rgb, ys)
    s = max(1, min(ys.shape) // 400)
    sub = ys[::s, ::s].astype(np.uint8)  # yellow_score() is already 0..255
    sub[~ground[::s, ::s].astype(bool)] = int(round(min(255.0, c)))
    return cv2.medianBlur(sub, 31), s, sd


def dotted(count: int, share: float) -> bool:
    """The one test for "this page carries a tracking-dot grid", used by the detector and the mask
    alike: at least 150 tiny separate yellow specks on paper, and either most of the page's yellow
    sits in them or there are over 1,000 of them. A full grid on a letter page at 150 dpi is
    thousands of specks (the 2017 scan: about 5,900 and 6,400 a page), so a highlighter stroke or a
    yellow logo beside it, which drags the share down, cannot hide it."""
    return count >= 150 and (share > 0.6 or count > 1000)


def as_a_page(w: int, h: int) -> int | None:
    """Dots an inch, if a picture of this shape is a whole letter or A4 page. A picture pasted into Word, or saved as
    a PNG, has often lost its resolution, and DEDA needs it: the 2017 page, pasted, was found and not read."""
    for wide, high in ((8.5, 11), (8.27, 11.69)):
        if min(w, h) and abs(max(w, h) / min(w, h) - high / wide) < 0.02:
            return round(min(w, h) / wide)
    return None


def analyse(img: Path, ppi: int | None = None, read: bool = True) -> dict:
    """read=False: only whether there is a grid. Reading what it says takes DEDA seconds for each resolution it tries."""
    im = np.asarray(Image.open(img).convert("RGB"))
    m = dot_mask(im)
    n = int(m.sum())
    count, share = specks(m, im)
    out = {"yellow_pixels": n, "specks": count, "likely": False, "decoded": None, "dpi": None}
    if count < 150:
        return out
    out["likely"] = dotted(count, share)
    if out["likely"] and not read:
        return out
    candidates = [d for d in (ppi, as_a_page(*im.shape[:2]), 300, 600, 150) if d]
    for d in dict.fromkeys(candidates):
        dec = decode(img, d)
        if dec:
            out.update(decoded=dec, dpi=d, likely=True)
            break
    return out


def decode(img: Path, dpi: int) -> dict | None:
    try:
        res = subprocess.run([DEDA, "-d", str(dpi), str(img)], capture_output=True, timeout=180)
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return None
    text = res.stdout.decode("utf-8", "replace")
    if "Decoded:" not in text:
        return None
    body = text.split("Decoded:", 1)[1]
    fields = dict(re.findall(r"^\s*([a-z0-9_]+):\s*(.+?)\s*$", body, re.M))
    return fields or None


def mask(img_in: Path, img_out: Path, sure: bool = False) -> int:
    """Remove printer dots from a page that has them. Every pixel as light as the page's paper
    (paper(): the paper, the dots and their halos) and every yellow-dot pixel becomes pure white, except a dot on a neutral grey
    shade, which takes the shade's colour; darker print is left alone. Painting only the dot pixels
    white (the first version) left a faint yellow halo and, on off-white paper, a white spot per
    dot, and either shows the grid again when enhanced. A page counts as dotted on the detector's
    own test (dotted()), so yellow print or a photo without a grid is not touched. On a dotted page,
    light tints and light yellow print are whitened along with the paper. A dot on a grey shade is
    filled with the shade, and so is the yellow tint around it; a dot whose surroundings are mostly
    dark print sits in a gap of paper, and turns white. On cream or yellowed paper the whole page
    is first white-balanced to the paper (_balance()), and all of the above runs on the balanced
    page. `sure`: the grid was seen in the scan itself, at more dots an inch than this page has, so no
    test is needed here. Returns how many pixels were changed."""
    im = np.asarray(Image.open(img_in).convert("RGB")).copy()
    m = dot_mask(im)
    if not sure and not dotted(*specks(m, im)):
        Image.fromarray(im).save(img_out)
        return 0
    balanced = _balance(im, m)
    if balanced is not None:
        m = dot_mask(im)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    small = np.nonzero(stats[:, cv2.CC_STAT_AREA] <= 30)[0]
    speck = np.isin(lab, small[small != 0]) & m
    del lab
    level = paper(m, brightness(im))
    bg = cv2.medianBlur(im, 9)  # what lies under a speck of a few pixels, without the speck
    bgb = brightness(bg)
    shade = (bgb >= 100) & (bgb < level) & (yellow_score(bg) < 15)
    del bgb
    # a speck on a neutral grey shade takes the shade's colour (turned white, it would keep the
    # grid), and so does its halo: the pixels next to it that are the shade with a little yellow in
    # them (red and green no darker than the shade's, blue not far below). Coloured print beside a
    # dot (green, orange, red) fails that test and is left alone. One channel at a time: a 600 dpi
    # page is 34 million pixels.
    near = cv2.dilate(speck.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    tint = np.ones(m.shape, bool)
    for ch, slack in ((0, 12), (1, 12), (2, 90)):
        tint &= im[..., ch].astype(np.int16) >= bg[..., ch].astype(np.int16) - slack
    grey = shade & (speck | (near & tint & (yellow_score(im) > yellow_score(bg) + 4)))
    del tint, near, shade, speck
    white = ((brightness(im) >= level) | m) & ~grey
    diff = (white & (im != 255).any(axis=2)) | (grey & (im != bg).any(axis=2))
    if balanced is not None:
        diff |= balanced
    im[white] = 255
    im[grey] = bg[grey]
    Image.fromarray(im).save(img_out)
    return int(diff.sum())


def _balance(im: np.ndarray, m: np.ndarray) -> np.ndarray | None:
    """On cream or yellowed paper, white-balance the whole page to the paper's colour, in place, and
    return which pixels changed (None on white paper, where nothing is done). Without it the edges
    of the letters keep the paper's yellow, and once the paper is white they read as hundreds of
    specks, a grid that is not there; and a grey shade carries the paper's tint, so it fails the
    neutral-shade test and its dots turn white, or the dots filled from it stay yellower than the
    balanced shade around them. The paper's colour is the median of the paper's own pixels (light,
    not a dot, and no yellower than the paper's score plus its noise: a pale panel is not paper),
    from one pixel in 49."""
    bright = brightness(im)
    level = paper(m, bright)
    ys = yellow_score(im)
    py, sd = _paper_yellow(im, ys)
    own = (bright[::7, ::7] >= level) & ~m[::7, ::7] & (ys[::7, ::7] <= py + max(3, 2 * sd))
    del bright, ys
    pr = np.median(im[::7, ::7][own], axis=0) if own.any() else np.full(3, 255.0)
    if (pr[0] + pr[1]) // 2 - pr[2] < 14:
        return None
    changed = np.zeros(m.shape, bool)
    for ch in range(3):  # one channel at a time: a 600 dpi page is 34 million pixels
        v = im[..., ch]
        sc = np.minimum(v.astype(np.uint16) * 255 // max(1, int(pr[ch])), 255).astype(np.uint8)
        changed |= sc != v
        v[...] = sc
    return changed
