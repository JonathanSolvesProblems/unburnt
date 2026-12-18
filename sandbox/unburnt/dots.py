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
    ys = yellow_score(rgb) if ys is None else ys
    return (ys > 25) & (np.minimum(rgb[..., 0], rgb[..., 1]) > 140)


PAPER = 215  # brightness at or above which a pixel on a white page is paper, a dot, or a dot's halo


def brightness(rgb: np.ndarray) -> np.ndarray:
    """Mean of R, G and B, rounded down, as uint8 (a float copy of a 600 dpi page is 270 MB)."""
    s = rgb[..., 0].astype(np.uint16)
    s += rgb[..., 1]
    s += rgb[..., 2]
    return (s // 3).astype(np.uint8)


def paper(rgb: np.ndarray, mask: np.ndarray, bright: np.ndarray, ys: np.ndarray | None = None) -> tuple[int, float]:
    """The page's own paper: the brightness at or above which a pixel counts as paper, and the
    paper's usual yellow score. The level is the light end of the page's non-yellow pixels (95th
    percentile) less 25, at most PAPER and at least 160: a white page gives PAPER, and a scan of
    grey or recycled paper, or one scanned dark, gives less, so its paper still counts (the 2017
    scan darkened to 0.84 has paper at 214, under a fixed 215, and its grid went unseen)."""
    light = bright[~mask][::7]
    if light.size == 0:
        return PAPER, 0.0
    level = int(min(PAPER, max(160, np.percentile(light, 95) - 25)))
    ys = (yellow_score(rgb) if ys is None else ys)[(bright >= level) & ~mask][::7]
    return level, float(np.median(ys)) if ys.size else 0.0


def specks(mask: np.ndarray, rgb: np.ndarray) -> tuple[int, float]:
    """Count tiny separate yellow specks that sit on paper, and the share of the yellow on paper
    that sits in them. Tracking dots are hundreds of specks of a few pixels on paper; a highlight
    or a logo is a few big blobs.
    A speck is on paper when most of the 9x9 square around it, the speck aside, is paper (see
    paper()) and not yellow, and its yellowest pixel stands at least 12 above the paper's own
    yellow. On cream or aged paper the paper itself passes dot_mask, and the holes inside letters
    ("o", "e") are yellow specks ringed by ink; scanner noise on cream paper makes specks barely
    yellower than the paper (4 above it, against 26 or more for the 2017 scan's dots); in a scanned
    slide, light text on a dark ground has yellow colour fringes. None of these counts.
    A bigger yellow area is on paper when half the ring of pixels just outside it is. A
    highlighter stroke on the page counts against the grid; a yellow arrow inside a dark slide does
    not (the 2017 scan's page 5)."""
    n, lab, stats, cent = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    if n <= 1:
        return 0, 0.0
    areas = stats[1:, cv2.CC_STAT_AREA]
    bright = brightness(rgb)
    ys = yellow_score(rgb)
    level, paper_y = paper(rgb, mask, bright, ys)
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
    del ys, bright, on_tiny
    small = tiny[1:] & (around[cy, cx] >= 0.6 * (81 - areas)) & (peak[1:] >= paper_y + 12)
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


def dotted(count: int, share: float) -> bool:
    """The one test for "this page carries a tracking-dot grid", used by the detector and the mask
    alike: at least 150 tiny separate yellow specks on paper, and either most of the page's yellow
    sits in them or there are over 1,000 of them. A full grid on a letter page at 150 dpi is
    thousands of specks (the 2017 scan: about 5,900 and 6,400 a page), so a highlighter stroke or a
    yellow logo beside it, which drags the share down, cannot hide it."""
    return count >= 150 and (share > 0.6 or count > 1000)


def analyse(img: Path, ppi: int | None = None) -> dict:
    im = np.asarray(Image.open(img).convert("RGB"))
    m = dot_mask(im)
    n = int(m.sum())
    count, share = specks(m, im)
    out = {"yellow_pixels": n, "specks": count, "likely": False, "decoded": None, "dpi": None}
    if count < 150:
        return out
    out["likely"] = dotted(count, share)
    candidates = [d for d in (ppi, 300, 600, 150) if d]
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


def mask(img_in: Path, img_out: Path) -> int:
    """Remove printer dots from a page that has them. Every pixel as light as the page's paper
    (paper(): the paper, the dots and their halos) and every yellow-dot pixel becomes pure white, except a dot on a neutral grey
    shade, which takes the shade's colour; darker print is left alone. Painting only the dot pixels
    white (the first version) left a faint yellow halo and, on off-white paper, a white spot per
    dot, and either shows the grid again when enhanced. A page counts as dotted on the detector's
    own test (dotted()), so yellow print or a photo without a grid is not touched. On a dotted page,
    light tints and light yellow print are whitened along with the paper. A dot on a grey shade is
    filled with the shade, and so is the yellow tint around it; a dot whose surroundings are mostly
    dark print sits in a gap of paper, and turns white. Returns how many pixels were changed."""
    im = np.asarray(Image.open(img_in).convert("RGB")).copy()
    m = dot_mask(im)
    count, share = specks(m, im)
    if not dotted(count, share):
        Image.fromarray(im).save(img_out)
        return 0
    before = im.copy()
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    small = np.nonzero(stats[:, cv2.CC_STAT_AREA] <= 30)[0]
    speck = np.isin(lab, small[small != 0]) & m
    level, _ = paper(im, m, brightness(im))
    bg = cv2.medianBlur(im, 9)  # what lies under a speck of a few pixels, without the speck
    bgb = brightness(bg)
    shade = (bgb >= 100) & (bgb < level) & (yellow_score(bg) < 15)
    # a speck on a neutral grey shade takes the shade's colour (turned white, it would keep the
    # grid), and so does its halo: the pixels next to it that are the shade with a little yellow in
    # them (red and green no darker than the shade's, blue not far below). Coloured print beside a
    # dot (green, orange, red) fails that test and is left alone.
    near = cv2.dilate(speck.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    c, cb = im.astype(np.int16), bg.astype(np.int16)
    tint = (c[..., 0] >= cb[..., 0] - 12) & (c[..., 1] >= cb[..., 1] - 12) & (c[..., 2] >= cb[..., 2] - 90)
    grey = shade & (speck | (near & tint & (yellow_score(im) > yellow_score(bg) + 4)))
    im[((brightness(im) >= level) | m) & ~grey] = 255
    im[grey] = bg[grey]
    Image.fromarray(im).save(img_out)
    return int((im != before).any(axis=2).sum())
