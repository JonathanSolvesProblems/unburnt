"""Make a copy that is safe to open and to publish.

pixels: render every page to an image and rebuild a PDF from the images only (the method of
        Freedom of the Press Foundation's Dangerzone). Links, scripts, fields, metadata and
        hidden text do not survive. On a page with printer tracking dots the paper is whitened
        first, which removes the dots and their halos; QR codes are covered. An email or a zip
        archive becomes one PDF: the message, then every file that came in it.
strip:  keep the file's own format and layout and remove metadata with MAT2. Only for files
        with nothing active in them: remote references survive this mode.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

import pymupdf as fitz
from PIL import Image, ImageOps, ImageSequence

from . import contents, dots, inspect_file

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif", ".webp"}


def activity(event: str, src: Path, **kw) -> None:
    """One line per step in .unburnt/activity.jsonl under the working folder. OpenShell's own
    log names the process it stopped, not the file; these timestamps let the desk match a
    blocked connection to the file that was being rendered at that moment."""
    try:
        p = Path(os.environ.get("UNBURNT_ACTIVITY", ".unburnt/activity.jsonl"))
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"t": round(time.time(), 3), "event": event, "file": src.name, **kw}) + "\n")
    except OSError:
        pass


LO_PIDS: set[int] = set()  # LibreOffice's processes during the current render, for the activity log


def _pids_with(marker: bytes) -> set[int]:
    """Processes whose command line holds marker (this render's own LibreOffice profile)."""
    found = set()
    for d in Path("/proc").glob("[0-9]*"):
        try:
            if marker in (d / "cmdline").read_bytes():
                found.add(int(d.name))
        except (OSError, ValueError):
            continue
    return found


def _soffice_pdf(src: Path, work: Path) -> Path:
    """Render with LibreOffice, noting its process IDs as it runs: OpenShell's log names the
    process it refused by ID, and its time stamps can trail the attempt by a second or more under
    load (C19), long enough to fall inside the next file's render.
    When the render ends, however it ends (done, 240-second timeout, an error, or this process
    told to stop), every process that holds this render's own profile path is killed, not only
    the launcher script: a hung soffice.bin must not keep rendering, and trying the network, into
    the next file's window. LibreOffice stays in this process's group, so a signal to the group
    reaches it too."""
    profile = work / "lo-profile"
    env = dict(os.environ, HOME=str(work))
    marker = str(profile).encode()

    def stop(signum, _frame):
        raise SystemExit(128 + signum)  # so that the finally below runs

    held: list[int] = []

    def hold(signum, _frame):
        held.append(signum)

    old: dict = {}
    proc = None
    try:
        for sig in (signal.SIGTERM, signal.SIGHUP):
            try:
                h = signal.getsignal(sig)
                if h is not signal.SIG_IGN:  # under nohup a hangup stays ignored
                    old[sig] = signal.signal(sig, stop)
            except ValueError:  # not the main thread
                pass
        proc = subprocess.Popen(
            ["soffice", f"-env:UserInstallation=file://{profile}", "--headless", "--norestore",
             "--convert-to", "pdf", "--outdir", str(work), str(src)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
        end = time.time() + 240
        while proc.poll() is None and time.time() < end:
            LO_PIDS.update(_pids_with(marker))
            time.sleep(0.05)
    finally:
        # A signal that arrives during the clean-up must not cut it short, and must not be lost
        # either: it is noted, and raised again once the old handlers are back. (Blocking it does
        # not work here: OpenCV and NumPy start threads that would take it instead, and ignoring
        # it would throw it away.)
        for sig in old:
            signal.signal(sig, hold)
        left = _pids_with(marker)
        LO_PIDS.update(left)
        if proc is not None and proc.poll() is None:
            left.add(proc.pid)
        for p in left:
            try:
                os.kill(p, signal.SIGKILL)
            except OSError:
                pass
        if proc is not None:
            proc.wait()
        for sig, h in old.items():
            signal.signal(sig, h)
        if held:
            signal.raise_signal(held[0])
    out = work / (src.stem + ".pdf")
    if not out.exists():
        raise RuntimeError(f"could not render {src.name} to PDF")
    return out


OFFICE = {".docx", ".docm", ".doc", ".dotx", ".rtf", ".odt", ".xlsx", ".xlsm", ".xls", ".ods", ".csv", ".pptx", ".pptm", ".ppt", ".odp"}


def _image_pdf(src: Path, out: Path) -> Path:
    """Every page of a scan, the right way up, one page dot per image dot unless the scan says it is finer."""
    with Image.open(src) as im:
        pages = [ImageOps.exif_transpose(f.convert("RGB")) for f in (ImageSequence.Iterator(im) if im.format == "TIFF" else [im])]
        said = im.info.get("dpi", (0,))[0]
    pages[0].save(out, save_all=True, append_images=pages[1:], resolution=float(said) if 150 <= said <= 2400 else 150.0)
    return out


def to_pdf(src: Path, work: Path) -> Path:
    mime = inspect_file.mime_of(src)
    if src.suffix.lower() == ".pdf" or mime == "application/pdf":
        return src
    if src.suffix.lower() in IMAGE_SUFFIXES:
        return _image_pdf(src, work / (src.stem + ".pdf"))
    if src.suffix.lower() not in OFFICE and (mime.startswith(("audio/", "video/")) or mime in (
            "application/octet-stream", "application/x-dosexec", "application/x-executable", "application/x-sharedlib", "application/x-pie-executable")):
        raise RuntimeError(f"{src.name} is not something that can be shown as pages ({mime})")  # LibreOffice would print its bytes as text
    return _soffice_pdf(src, work)


def _label(name: str, how: str, out: Path) -> Path:
    """A strip that says which file the next pages are."""
    with fitz.open() as d:
        page = d.new_page(width=612, height=64)
        page.insert_htmlbox(page.rect + (24, 14, -24, -8), f'<p style="font-family:sans-serif;font-size:13px;color:#444">{how}: <b>{html.escape(name)}</b></p>')
        d.save(out)
    return out


def _pdfs(src: Path, work: Path, depth: int = 0) -> list[Path]:
    """What to turn into pixels, in order. One PDF, or for an email or an archive one per file in it."""
    pieces = contents.opened(src, inspect_file.mime_of(src))
    if pieces is None:
        return [to_pdf(src, work)]
    if depth >= contents.DEEPEST:
        raise RuntimeError(f"{src.name}: files packed more than {contents.DEEPEST} deep are not opened")
    if not pieces:
        raise RuntimeError(f"{src.name} is empty")
    out = []
    mail = contents.kind(src, "") == "email"
    for i, piece in enumerate(pieces):
        f = work / f"{depth}-{len(list(work.iterdir())):04d}-{contents.safe_name(piece.name)}"
        f.write_bytes(piece.data)
        if i or not mail:
            out.append(_label(piece.name, "Attached to the message" if mail else "In the archive", f.with_name(f.name + ".label.pdf")))
        try:
            out += _pdfs(f, work, depth + 1)
        except RuntimeError as e:
            raise RuntimeError(str(e).replace(f.name, piece.name)) from None
    return out


def _qr_boxes(pg: Path) -> list[tuple[int, int, int, int]]:
    """Every QR code on a rendered page that a phone could read, as boxes. Only codes a decoder
    actually reads are kept: OpenCV's bare detector also fires on blocks of text."""
    import cv2  # in the sandbox venv
    import re
    boxes: list[tuple[int, int, int, int]] = []
    im = cv2.imread(str(pg))
    det = cv2.QRCodeDetector()
    found = []
    try:
        ok, texts, pts, _ = det.detectAndDecodeMulti(im)
        if ok and pts is not None:
            found = [p for t, p in zip(texts, pts) if t]
    except cv2.error:
        pass
    for p in found:
        p = p.reshape(-1, 2)
        w, h = p[:, 0].max() - p[:, 0].min(), p[:, 1].max() - p[:, 1].min()
        if h and 0.7 <= w / h <= 1.4:
            boxes.append((int(p[:, 0].min()), int(p[:, 1].min()), int(p[:, 0].max()), int(p[:, 1].max())))
    res = subprocess.run(["zbarimg", "--quiet", "--xml", str(pg)], capture_output=True, timeout=60, check=False)
    for poly in re.findall(r"points='([^']+)'", res.stdout.decode("utf-8", "replace")):
        xy = [tuple(int(v) for v in pt.lstrip("+").split(",")) for pt in poly.split()]
        if xy:
            xs, ys = [x for x, _ in xy], [y for _, y in xy]
            boxes.append((min(xs), min(ys), max(xs), max(ys)))
    # Both detectors usually find the same code: keep one box per code.
    merged: list[tuple[int, int, int, int]] = []
    for b in boxes:
        for i, m in enumerate(merged):
            if b[0] < m[2] and m[0] < b[2] and b[1] < m[3] and m[1] < b[3]:
                merged[i] = (min(b[0], m[0]), min(b[1], m[1]), max(b[2], m[2]), max(b[3], m[3]))
                break
        else:
            merged.append(b)
    return merged


def mask_qr(pg: Path) -> int:
    """Cover each QR code with a labelled grey box. The code is a link the reader's phone
    would open; the label tells them one was there."""
    from PIL import ImageDraw, ImageFont
    boxes = _qr_boxes(pg)
    if not boxes:
        return 0
    im = Image.open(pg).convert("RGB")
    d = ImageDraw.Draw(im)
    for x0, y0, x1, y1 in boxes:
        m = max(8, (x1 - x0) // 6)  # the quiet zone around the code
        box = (max(0, x0 - m), max(0, y0 - m), min(im.width, x1 + m), min(im.height, y1 + m))
        d.rectangle(box, fill=(232, 232, 232), outline=(150, 150, 150), width=2)
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", max(12, (box[2] - box[0]) // 11))
        except OSError:
            font = ImageFont.load_default()
        d.multiline_text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), "QR code\nremoved by\nUnburnt",
                         fill=(90, 90, 90), font=font, anchor="mm", align="center")
    im.save(pg)
    return len(boxes)


def pixels(src: Path, out_dir: Path, mask_dots: bool = True, grayscale: bool = False, dpi: int = 150,
           keep_qr: bool = False) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    LO_PIDS.clear()
    activity("render_start", src, mode="pixels")
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        try:
            pdfs = _pdfs(src, work)
        finally:
            activity("render_end", src, mode="pixels", pids=sorted(LO_PIDS))
        for i, pdf in enumerate(pdfs):
            subprocess.run(["pdftoppm", "-r", str(dpi), "-png", str(pdf), str(work / f"pg-{i:04d}")],
                           capture_output=True, timeout=600, check=True)
        pages = sorted(work.glob("pg-*.png"))
        if not pages:
            raise RuntimeError("no pages rendered")
        whitened, dot_pages = 0, 0
        qr = 0
        doc = fitz.open()
        for pg in pages:
            if mask_dots:
                n = dots.mask(pg, pg)
                whitened += n
                dot_pages += n > 0
            if not keep_qr:
                qr += mask_qr(pg)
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
            "pages_with_printer_dots_removed": dot_pages, "pixels_whitened_on_those_pages": whitened,
            "qr_codes_masked": qr, "grayscale": grayscale,
            "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}


def strip(src: Path, out_dir: Path) -> dict:
    """MAT2's library, in this process. The mat2 command starts a process pool, which needs
    POSIX semaphores, and OpenShell's sandbox refuses them (PermissionError on SemLock)."""
    from libmat2 import parser_factory

    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{src.stem}.unburnt{src.suffix}"
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / src.name
        shutil.copyfile(src, tmp)  # contents only: no timestamps or owner carried over
        activity("render_start", src, mode="strip")
        try:
            parser, mime = parser_factory.get_parser(str(tmp))
            if parser is None:
                if not (mime or "").startswith("text/"):
                    raise RuntimeError(f"mat2 has no cleaner for this file type ({mime})")
                shutil.copyfile(tmp, out)  # plain text has no metadata container to strip
                how = f"plain text ({mime}): no metadata container, contents copied"
            else:
                parser.lightweight_cleaning = True
                if not parser.remove_all() or not Path(parser.output_filename).exists():
                    raise RuntimeError(f"mat2 could not clean this file ({mime})")
                shutil.move(parser.output_filename, out)
                how = f"mat2 {type(parser).__name__}"
        finally:
            activity("render_end", src, mode="strip", pids=[os.getpid()])
    return {"mode": "strip", "output": str(out), "cleaner": how,
            "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}
