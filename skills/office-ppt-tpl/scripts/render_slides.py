#!/usr/bin/env python3
"""Render every slide of a .pptx to crisp PNG files for visual QA.

Windows primary engine: Native Microsoft PowerPoint COM (silent headless via late-bound
`cscript //NoLogo //U`, avoiding .NET PIA TypeLib errors) -> PDF -> PyMuPDF (`pymupdf`) PNG.
Cross-platform fallback: LibreOffice (`soffice`) + `pdftoppm`.

Usage:
    python scripts/render_slides.py <input.pptx> <out_dir> [--dpi 144] [--keep-pdf]

Output:
    <out_dir>/slide-01.png, slide-02.png, ...
"""
from __future__ import annotations

import argparse
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List


def _vbs_str(s: str) -> str:
    return '"' + s.replace('"', '""') + '"'


def _ppt_com_to_pdf(pptx: Path, pdf_out: Path, timeout: int = 120) -> None:
    """Export .pptx to .pdf silently via native Windows PowerPoint COM (WithWindow=False)."""
    in_abs = str(pptx.resolve())
    pdf_abs = str(pdf_out.resolve())
    pdf_out.parent.mkdir(parents=True, exist_ok=True)

    # Open(FileName, ReadOnly:=-1, Untitled:=0, WithWindow:=0) -> completely silent headless!
    # SaveAs(Path, ppSaveAsPDF=32) -> native PowerPoint PDF export
    vbs = f"""
Option Explicit
On Error Resume Next
Dim pptApp, pres, cnt
Set pptApp = CreateObject("PowerPoint.Application")
If Err.Number <> 0 Then
    WScript.Echo "VBS_ERROR=CreateObject:" & Err.Number & ":" & Err.Description
    WScript.Quit 1
End If
Err.Clear
Set pres = pptApp.Presentations.Open({_vbs_str(in_abs)}, -1, 0, 0)
If Err.Number <> 0 Then
    WScript.Echo "VBS_ERROR=Open:" & Err.Number & ":" & Err.Description
    If pptApp.Presentations.Count = 0 Then pptApp.Quit
    WScript.Quit 1
End If
Err.Clear
pres.SaveAs {_vbs_str(pdf_abs)}, 32
If Err.Number <> 0 Then
    WScript.Echo "VBS_ERROR=SaveAsPDF:" & Err.Number & ":" & Err.Description
    pres.Close
    If pptApp.Presentations.Count = 0 Then pptApp.Quit
    WScript.Quit 1
End If
cnt = pres.Slides.Count
pres.Close
If pptApp.Presentations.Count = 0 Then pptApp.Quit
WScript.Echo "SLIDES=" & cnt
"""
    with tempfile.NamedTemporaryFile(mode="wb", suffix=".vbs", prefix="ppt_render_", delete=False) as tf:
        vbs_path = Path(tf.name)
        tf.write(vbs.encode("utf-16"))
    try:
        res = subprocess.run(
            ["cscript", "//NoLogo", "//U", str(vbs_path)],
            capture_output=True,
            timeout=timeout,
        )
        stdout = res.stdout.decode("utf-16-le", errors="replace").strip()
        stderr = res.stderr.decode("mbcs", errors="replace").strip() if platform.system() == "Windows" else res.stderr.decode("utf-8", errors="replace").strip()
        if res.returncode != 0 or "VBS_ERROR=" in stdout:
            raise RuntimeError(f"PowerPoint COM export failed (rc={res.returncode}):\n{stdout}\n{stderr}".strip())
        if not pdf_out.is_file():
            raise RuntimeError(f"PowerPoint exited cleanly but PDF was not created: {pdf_out}")
    finally:
        try:
            vbs_path.unlink(missing_ok=True)
        except Exception:
            pass


def _pdf_to_pngs(pdf_path: Path, out_dir: Path, dpi: int = 144) -> List[Path]:
    import pymupdf

    out_dir.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(str(pdf_path))
    pngs: List[Path] = []
    zoom = dpi / 72.0
    mat = pymupdf.Matrix(zoom, zoom)
    try:
        pad = max(2, len(str(len(doc))))
        for idx, page in enumerate(doc, start=1):
            pix = page.get_pixmap(matrix=mat, alpha=False)
            out_png = out_dir / f"slide-{idx:0{pad}d}.png"
            pix.save(str(out_png))
            pngs.append(out_png)
    finally:
        doc.close()
    return pngs


def render(pptx: Path, out_dir: Path, dpi: int = 144, keep_pdf: bool = False) -> List[Path]:
    pptx = pptx.resolve()
    if not pptx.is_file():
        raise FileNotFoundError(f"PPTX not found: {pptx}")
    out_dir.mkdir(parents=True, exist_ok=True)

    # Primary path on Windows: Microsoft PowerPoint COM + PyMuPDF
    if platform.system() == "Windows":
        if keep_pdf:
            pdf_path = out_dir / f"{pptx.stem}.pdf"
            _ppt_com_to_pdf(pptx, pdf_path)
            return _pdf_to_pngs(pdf_path, out_dir, dpi=dpi)
        with tempfile.TemporaryDirectory(prefix="pptrender_") as td:
            pdf_path = Path(td) / f"{pptx.stem}.pdf"
            _ppt_com_to_pdf(pptx, pdf_path)
            return _pdf_to_pngs(pdf_path, out_dir, dpi=dpi)

    # Non-Windows fallback: LibreOffice + pdftoppm / PyMuPDF
    soffice = shutil.which("soffice")
    if not soffice:
        raise RuntimeError("Neither PowerPoint COM (Windows) nor LibreOffice (`soffice`) is available.")
    with tempfile.TemporaryDirectory(prefix="pptrender_") as td:
        td_path = Path(td)
        subprocess.run(
            [soffice, "--headless", "--norestore", "--nologo", "--nofirststartwizard",
             "--convert-to", "pdf", "--outdir", str(td_path), str(pptx)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        pdfs = list(td_path.glob("*.pdf"))
        if not pdfs:
            raise RuntimeError("soffice did not produce a PDF")
        return _pdf_to_pngs(pdfs[0], out_dir, dpi=dpi)


def main() -> int:
    ap = argparse.ArgumentParser(description="Render every slide of a .pptx to PNG via PowerPoint COM + PyMuPDF.")
    ap.add_argument("pptx", type=Path)
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--dpi", type=int, default=144, help="Render DPI (144 DPI = 1920x1080 on 16:9 slides)")
    ap.add_argument("--keep-pdf", action="store_true", help="Also keep exported PDF inside out_dir")
    args = ap.parse_args()
    pngs = render(args.pptx, args.out_dir, args.dpi, keep_pdf=args.keep_pdf)
    print(f"Rendered {len(pngs)} slides -> {args.out_dir}")
    for p in pngs:
        print(f"  {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
