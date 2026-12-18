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
    """How much a pixel looks like yellow toner: light, with blue well below red and green."""
    r, g, b = (rgb[..., i].astype(np.int16) for i in range(3))
    return ((r + g) // 2 - b).clip(0, 255)


def dot_mask(rgb: np.ndarray) -> np.ndarray:
    r, g = rgb[..., 0].astype(np.int16), rgb[..., 1].astype(np.int16)
    return (yellow_score(rgb) > 25) & (np.minimum(r, g) > 140)


def specks(mask: np.ndarray) -> tuple[int, float]:
    """Count tiny separate yellow specks, and the share of yellow pixels that sit in them.
    Tracking dots are hundreds of specks of a few pixels; a highlight or a logo is a few big blobs."""
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    if n <= 1:
        return 0, 0.0
    areas = stats[1:, cv2.CC_STAT_AREA]
    small = areas <= 30
    return int(small.sum()), float(areas[small].sum() / max(1, areas.sum()))


def dotted(count: int, share: float) -> bool:
    """The one test for "this page carries a tracking-dot grid", used by the detector and the mask
    alike: at least 150 tiny separate yellow specks, and either most of the page's yellow sits in
    them or there are over 1,000 of them. A full grid on a letter page at 150 dpi is thousands of
    specks (the 2017 scan: about 5,900 and 6,400 a page), so a highlighter stroke or a yellow logo
    beside it, which drags the share down, cannot hide it."""
    return count >= 150 and (share > 0.6 or count > 1000)


def analyse(img: Path, ppi: int | None = None) -> dict:
    im = np.asarray(Image.open(img).convert("RGB"))
    m = dot_mask(im)
    n = int(m.sum())
    count, share = specks(m)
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


PAPER = 215  # brightness at or above which a pixel on a dotted page is paper, a dot, or a dot's halo


def mask(img_in: Path, img_out: Path) -> int:
    """Remove printer dots from a page that has them. Every near-white pixel (paper, the dots and
    their halos) and every yellow-dot pixel becomes pure white, except a dot on a neutral grey
    shade, which takes the shade's colour; darker print is left alone. Painting only the dot pixels
    white (the first version) left a faint yellow halo and, on off-white paper, a white spot per
    dot, and either shows the grid again when enhanced. A page counts as dotted on the detector's
    own test (dotted()), so yellow print or a photo without a grid is not touched. On a dotted page,
    light tints and light yellow print are whitened along with the paper. A dot on a grey shade is
    filled with the shade, and so is the yellow tint around it; a dot whose surroundings are mostly
    dark print sits in a gap of paper, and turns white. Returns how many pixels were changed."""
    im = np.asarray(Image.open(img_in).convert("RGB")).copy()
    m = dot_mask(im)
    count, share = specks(m)
    if not dotted(count, share):
        Image.fromarray(im).save(img_out)
        return 0
    before = im.copy()
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    small = np.nonzero(stats[:, cv2.CC_STAT_AREA] <= 30)[0]
    speck = np.isin(lab, small[small != 0]) & m
    bg = cv2.medianBlur(im, 9)  # what lies under a speck of a few pixels, without the speck
    shade = (bg.mean(axis=2) >= 100) & (bg.mean(axis=2) < PAPER) & (yellow_score(bg) < 15)
    # a speck on a neutral grey shade takes the shade's colour (turned white, it would keep the
    # grid), and so does its halo: the pixels next to it that are yellower than the shade
    near = cv2.dilate(speck.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    grey = shade & (speck | (near & (yellow_score(im) > yellow_score(bg) + 4)))
    im[((im.mean(axis=2) >= PAPER) | m) & ~grey] = 255
    im[grey] = bg[grey]
    Image.fromarray(im).save(img_out)
    return int((im != before).any(axis=2).sum())
