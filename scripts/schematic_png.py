#!/usr/bin/env python3
"""Export a .CKT schematic as a cropped, high-resolution PNG (no simulation).

    python schematic_png.py FILE.CKT [OUT.png] [--dpi 450]

Pipeline: CircuitMaker draws the sheet itself (File > Export > Schematic Graphic
File -> WMF), LibreOffice converts the WMF to PDF (vector), and PyMuPDF renders
the drawing's bounding box to PNG.  Unlike ``cm_verify.py shot`` (a screen grab
of the visible canvas) this works when CM is covered by another window and for
sheets larger than the screen, and the lines stay sharp at report size.

Needs LibreOffice (``soffice``; set SOFFICE if it is not in the default place)
and PyMuPDF (``pip install pymupdf``).  Without them the WMF is kept and the
script says what is missing.  Never point it at files under Program Files
(VirtualStore redirection).
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from cmgui import CM

SOFFICE_CANDIDATES = [
    os.environ.get("SOFFICE", ""),
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    shutil.which("soffice") or "",
]


def find_soffice() -> str | None:
    for c in SOFFICE_CANDIDATES:
        if c and Path(c).is_file():
            return c
    return None


def wmf_to_png(wmf: Path, png: Path, dpi: int = 450) -> Path:
    soffice = find_soffice()
    if not soffice:
        raise RuntimeError("LibreOffice (soffice) not found; set SOFFICE to soffice.exe")
    try:
        import pymupdf
    except ImportError:
        raise RuntimeError("PyMuPDF missing: pip install pymupdf")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", tmp, str(wmf)],
                       check=True, capture_output=True, timeout=180)
        doc = pymupdf.open(Path(tmp) / (wmf.stem + ".pdf"))
        page = doc[0]
        full = page.rect
        # LibreOffice puts the drawing on an A4 page: crop to what was drawn,
        # ignoring page-sized background rectangles.
        rects = [d["rect"] for d in page.get_drawings()
                 if d["rect"].width < full.width * 0.95 or d["rect"].height < full.height * 0.95]
        rects += [pymupdf.Rect(b[:4]) for b in page.get_text("blocks")]
        if not rects:
            raise RuntimeError("the exported drawing is empty")
        box = rects[0]
        for r in rects[1:]:
            box |= r
        box = pymupdf.Rect(box.x0 - 6, box.y0 - 6, box.x1 + 6, box.y1 + 6)
        page.get_pixmap(dpi=dpi, clip=box).save(png)
        doc.close()                     # release the PDF before the temp dir is removed
    return png


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file")
    ap.add_argument("png", nargs="?")
    ap.add_argument("--dpi", type=int, default=450)
    a = ap.parse_args(argv)
    f = Path(a.file).resolve()
    if "program files" in str(f).lower():
        print("refusing: copy the file out of Program Files first (VirtualStore)")
        return 2
    png = Path(a.png).resolve() if a.png else f.with_suffix(".png")
    wmf = png.with_suffix(".wmf")
    cm = CM.attach() if CM.running_pids() else CM.start()
    pops = cm.open(f)
    if pops:
        print("popups while opening:", [(p["title"], p["texts"][:4]) for p in pops], file=sys.stderr)
    cm.export_schematic(wmf)
    if not wmf.exists():
        print("CircuitMaker did not write the WMF")
        return 1
    try:
        wmf_to_png(wmf, png, a.dpi)
    except Exception as e:  # noqa: BLE001
        print(f"kept {wmf}; PNG not made: {e}")
        return 1
    wmf.unlink(missing_ok=True)
    print(png)
    return 0


if __name__ == "__main__":
    sys.exit(main())
