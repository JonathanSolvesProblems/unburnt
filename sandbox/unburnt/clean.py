"""Make a copy that is safe to open and to publish.

pixels: render every page to an image and rebuild a PDF from the images only (the method of
        Freedom of the Press Foundation's Dangerzone). Links, scripts, fields, metadata and
        hidden text do not survive; optionally paint printer tracking dots white first.
strip:  keep the file's own format and layout and remove metadata with MAT2. Only for files
        with nothing active in them: remote references survive this mode.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pymupdf as fitz
from PIL import Image

from . import dots

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif", ".webp"}


def _soffice_pdf(src: Path, work: Path) -> Path:
    profile = work / "lo-profile"
    env = dict(os.environ, HOME=str(work))
    subprocess.run(
        ["soffice", f"-env:UserInstallation=file://{profile}", "--headless", "--norestore",
         "--convert-to", "pdf", "--outdir", str(work), str(src)],
        capture_output=True, timeout=240, env=env, check=False)
    out = work / (src.stem + ".pdf")
    if not out.exists():
        raise RuntimeError(f"could not render {src.name} to PDF")
    return out


def to_pdf(src: Path, work: Path) -> Path:
    if src.suffix.lower() == ".pdf":
        return src
    if src.suffix.lower() in IMAGE_SUFFIXES:
        out = work / (src.stem + ".pdf")
        Image.open(src).convert("RGB").save(out)
        return out
    return _soffice_pdf(src, work)


def pixels(src: Path, out_dir: Path, mask_dots: bool = True, grayscale: bool = False, dpi: int = 150) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        pdf = to_pdf(src, work)
        subprocess.run(["pdftoppm", "-r", str(dpi), "-png", str(pdf), str(work / "pg")],
                       capture_output=True, timeout=600, check=True)
        pages = sorted(work.glob("pg-*.png"))
        if not pages:
            raise RuntimeError("no pages rendered")
        masked = 0
        doc = fitz.open()
        for pg in pages:
            if mask_dots:
                masked += dots.mask(pg, pg)
            im = Image.open(pg)
            if grayscale:
                im.convert("L").save(pg)
            w, h = im.size
            page = doc.new_page(width=w * 72 / dpi, height=h * 72 / dpi)
            # PNG goes in losslessly (Flate); JPEG would bring yellow specks back as noise.
            page.insert_image(page.rect, filename=str(pg))
        doc.set_metadata({})
        doc.del_xml_metadata()
        out = out_dir / f"{src.stem}.unburnt.pdf"
        doc.save(out, garbage=4, deflate=True)
        doc.close()
    return {"mode": "pixels", "output": str(out), "pages": len(pages), "dpi": dpi,
            "dot_pixels_masked": masked, "grayscale": grayscale,
            "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}


def strip(src: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / src.name
        shutil.copy2(src, tmp)
        res = subprocess.run(["mat2", "--lightweight", str(tmp)], capture_output=True, timeout=300)
        cleaned = tmp.with_name(f"{tmp.stem}.cleaned{tmp.suffix}")
        if not cleaned.exists():
            raise RuntimeError("mat2 could not clean this file: " + res.stderr.decode("utf-8", "replace")[:200])
        out = out_dir / f"{src.stem}.unburnt{src.suffix}"
        shutil.move(cleaned, out)
    return {"mode": "strip", "output": str(out), "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}
