#!/usr/bin/env python3
"""
word_render.py — Cross-platform Word (.docx/.doc) renderer & converter (Windows Word COM primary + LibreOffice fallback) + PyMuPDF bridge.

Rendering engine selection (`--engine auto|com|libreoffice`):
  1. Primary (Windows with Microsoft Word installed): Native late-bound Word COM (`cscript //NoLogo //U`)
     - Refreshes all dynamic fields (TOC, page numbers, SEQ figure/table numbers, cross-refs)
     - Exports 100% faithful native PDF (pagination & OMML math identical to desktop Word)
     - Supports `--save-updated`, `--to-docx`, and `--accept-changes`
  2. Cross-platform fallback (macOS / Linux, or Windows without Word): LibreOffice (`soffice --headless`)
     - Exports `.docx` -> `.pdf` (and `.doc` -> `.docx` via `--to-docx`)
  3. PDF -> per-page PNGs via PyMuPDF (`pymupdf`) for mandatory visual QA.

Usage:
  python scripts/word_render.py report.docx --out-dir preview/ --dpi 150 --save-updated
  python scripts/word_render.py report.docx --out-dir preview/ --engine libreoffice
  python scripts/word_render.py legacy.doc  --to-docx converted.docx
  python scripts/word_render.py redlined.docx --accept-changes clean.docx
"""
from __future__ import annotations

import argparse
import json
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List


def _vbs_str(s: str) -> str:
    return '"' + s.replace('"', '""') + '"'


def _has_windows_word_com() -> bool:
    if platform.system() != "Windows" or not shutil.which("cscript"):
        return False
    try:
        res = subprocess.run(
            ["reg", "query", r"HKCR\Word.Application"],
            capture_output=True,
            timeout=5,
        )
        return res.returncode == 0
    except Exception:
        return False


def _find_soffice() -> str | None:
    return shutil.which("soffice") or shutil.which("libreoffice")


def _resolve_engine(requested: str) -> str:
    if requested == "com":
        if not _has_windows_word_com():
            raise RuntimeError("Requested --engine com, but Microsoft Word COM is unavailable on this host.")
        return "com"
    if requested == "libreoffice":
        if not _find_soffice():
            raise RuntimeError("Requested --engine libreoffice, but `soffice`/`libreoffice` was not found on PATH.")
        return "libreoffice"
    # auto
    if _has_windows_word_com():
        return "com"
    if _find_soffice():
        return "libreoffice"
    raise RuntimeError(
        "No Word renderer found: neither Microsoft Word COM (Windows) nor LibreOffice (`soffice`) is available. "
        "Install Microsoft Office (Windows) or LibreOffice (`soffice`) to enable PDF/PNG visual QA."
    )


def _run_vbs(script: str, timeout: int = 120) -> str:
    with tempfile.NamedTemporaryFile(
        mode="wb", suffix=".vbs", prefix="docx_word_", delete=False
    ) as tf:
        vbs_path = Path(tf.name)
        # UTF-16LE with BOM so cscript handles Chinese/Unicode paths natively
        tf.write(script.encode("utf-16"))
    try:
        res = subprocess.run(
            ["cscript", "//NoLogo", "//U", str(vbs_path)],
            capture_output=True,
            timeout=timeout,
        )
        try:
            stdout = res.stdout.decode("utf-16-le", errors="replace").strip()
            stderr = res.stderr.decode("utf-16-le", errors="replace").strip()
        except Exception:
            stdout = res.stdout.decode("utf-8", errors="replace").strip()
            stderr = res.stderr.decode("utf-8", errors="replace").strip()
        if res.returncode != 0 or "VBS_ERROR=" in stdout:
            raise RuntimeError(f"Word COM automation failed (exit {res.returncode}):\n{stdout}\n{stderr}".strip())
        return stdout
    finally:
        try:
            vbs_path.unlink(missing_ok=True)
        except Exception:
            pass


def word_export_pdf_com(
    docx_path: Path,
    pdf_path: Path,
    *,
    update_fields: bool = True,
    save_updated: bool = False,
) -> dict:
    """Open docx in an isolated headless Word instance, update TOC/SEQ/Page fields, export PDF."""
    docx_abs = str(docx_path.resolve())
    pdf_abs = str(pdf_path.resolve())
    pdf_path.parent.mkdir(parents=True, exist_ok=True)

    ro_flag = "False" if save_updated else "True"
    upd_lines = ""
    if update_fields:
        upd_lines = """
    doc.Fields.Update
    Dim toc
    For Each toc In doc.TablesOfContents
        toc.Update
    Next
    Dim sec
    For Each sec In doc.Sections
        On Error Resume Next
        sec.Headers(1).Range.Fields.Update
        sec.Footers(1).Range.Fields.Update
        On Error GoTo 0
    Next
    doc.Repaginate
    For Each toc In doc.TablesOfContents
        toc.UpdatePageNumbers
    Next
"""
    save_line = "    doc.Save" if save_updated else ""

    vbs = f"""
Option Explicit
On Error Resume Next
Dim wordApp, doc, pages
Set wordApp = CreateObject("Word.Application")
If Err.Number <> 0 Then
    WScript.Echo "VBS_ERROR=CreateObject:" & Err.Number & ":" & Err.Description
    WScript.Quit 1
End If
wordApp.Visible = False
wordApp.DisplayAlerts = 0

Set doc = wordApp.Documents.Open({_vbs_str(docx_abs)}, False, {ro_flag})
If Err.Number <> 0 Then
    WScript.Echo "VBS_ERROR=Open:" & Err.Number & ":" & Err.Description
    wordApp.Quit 0
    WScript.Quit 1
End If
{upd_lines}
{save_line}
' 17 = wdExportFormatPDF
doc.ExportAsFixedFormat {_vbs_str(pdf_abs)}, 17, False, 0, 0, 1, 1, 0, True, True, 1, True, True, False
If Err.Number <> 0 Then
    WScript.Echo "VBS_ERROR=ExportPDF:" & Err.Number & ":" & Err.Description
    doc.Close 0
    wordApp.Quit 0
    WScript.Quit 1
End If
pages = doc.ComputeStatistics(2)
doc.Close 0
wordApp.Quit 0
WScript.Echo "PAGES=" & pages
"""
    out = _run_vbs(vbs)
    pages = None
    for line in out.splitlines():
        if line.startswith("PAGES="):
            try:
                pages = int(line.split("=", 1)[1].strip())
            except ValueError:
                pass
    if not pdf_path.is_file():
        raise RuntimeError(f"Word exited cleanly but PDF was not created: {pdf_path}\nOutput: {out}")
    return {"pdf": str(pdf_path), "word_pages": pages, "engine": "com"}


def word_export_pdf_libreoffice(docx_path: Path, pdf_path: Path, timeout: int = 120) -> dict:
    """Fallback cross-platform export via LibreOffice headless (`soffice --headless --convert-to pdf`)."""
    soffice = _find_soffice()
    if not soffice:
        raise RuntimeError("LibreOffice (`soffice`) not found on PATH.")
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lo_word_") as tmp_dir:
        res = subprocess.run(
            [
                soffice,
                "--headless",
                "--nologo",
                "--nofirststartwizard",
                "--convert-to",
                "pdf",
                "--outdir",
                tmp_dir,
                str(docx_path.resolve()),
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if res.returncode != 0:
            raise RuntimeError(f"LibreOffice PDF conversion failed (exit {res.returncode}):\n{res.stdout}\n{res.stderr}".strip())
        produced = Path(tmp_dir) / f"{docx_path.stem}.pdf"
        if not produced.is_file():
            pdfs = list(Path(tmp_dir).glob("*.pdf"))
            if not pdfs:
                raise RuntimeError(f"LibreOffice produced no PDF for {docx_path}")
            produced = pdfs[0]
        shutil.copy2(produced, pdf_path)

    pages = None
    try:
        import pymupdf

        with pymupdf.open(str(pdf_path)) as doc:
            pages = len(doc)
    except Exception:
        pass
    return {"pdf": str(pdf_path), "word_pages": pages, "engine": "libreoffice"}


def word_export_pdf(
    docx_path: Path,
    pdf_path: Path,
    *,
    update_fields: bool = True,
    save_updated: bool = False,
    engine: str = "auto",
) -> dict:
    resolved = _resolve_engine(engine)
    if resolved == "com":
        return word_export_pdf_com(
            docx_path,
            pdf_path,
            update_fields=update_fields,
            save_updated=save_updated,
        )
    return word_export_pdf_libreoffice(docx_path, pdf_path)


def word_convert_doc_to_docx(doc_path: Path, out_docx: Path, engine: str = "auto") -> str:
    """Convert legacy .doc to .docx via native Word COM or LibreOffice fallback."""
    resolved = _resolve_engine(engine)
    out_docx.parent.mkdir(parents=True, exist_ok=True)
    if resolved == "libreoffice":
        soffice = _find_soffice()
        with tempfile.TemporaryDirectory(prefix="lo_doc2docx_") as tmp_dir:
            res = subprocess.run(
                [soffice, "--headless", "--nologo", "--convert-to", "docx", "--outdir", tmp_dir, str(doc_path.resolve())],
                capture_output=True,
                text=True,
                timeout=120,
            )
            if res.returncode != 0:
                raise RuntimeError(f"LibreOffice .doc -> .docx failed: {res.stderr or res.stdout}")
            produced = Path(tmp_dir) / f"{doc_path.stem}.docx"
            if not produced.is_file():
                candidates = list(Path(tmp_dir).glob("*.docx"))
                if not candidates:
                    raise RuntimeError(f"LibreOffice produced no .docx for {doc_path}")
                produced = candidates[0]
            shutil.copy2(produced, out_docx)
        return str(out_docx)

    in_abs = str(doc_path.resolve())
    out_abs = str(out_docx.resolve())
    vbs = f"""
Option Explicit
On Error Resume Next
Dim wordApp, doc
Set wordApp = CreateObject("Word.Application")
wordApp.Visible = False
wordApp.DisplayAlerts = 0
Set doc = wordApp.Documents.Open({_vbs_str(in_abs)}, False, True)
If Err.Number <> 0 Then
    WScript.Echo "VBS_ERROR=Open:" & Err.Number & ":" & Err.Description
    wordApp.Quit 0
    WScript.Quit 1
End If
doc.SaveAs2 {_vbs_str(out_abs)}, 16
If Err.Number <> 0 Then
    WScript.Echo "VBS_ERROR=SaveAs2:" & Err.Number & ":" & Err.Description
    doc.Close 0
    wordApp.Quit 0
    WScript.Quit 1
End If
doc.Close 0
wordApp.Quit 0
WScript.Echo "OK"
"""
    _run_vbs(vbs)
    return str(out_docx)


def word_accept_changes(in_docx: Path, out_docx: Path) -> str:
    """Accept all tracked changes via native Windows Word COM and save clean copy."""
    if not _has_windows_word_com():
        raise RuntimeError("--accept-changes requires Microsoft Word COM on Windows.")
    in_abs = str(in_docx.resolve())
    out_abs = str(out_docx.resolve())
    out_docx.parent.mkdir(parents=True, exist_ok=True)
    vbs = f"""
Option Explicit
On Error Resume Next
Dim wordApp, doc
Set wordApp = CreateObject("Word.Application")
wordApp.Visible = False
wordApp.DisplayAlerts = 0
Set doc = wordApp.Documents.Open({_vbs_str(in_abs)}, False, True)
If Err.Number <> 0 Then
    WScript.Echo "VBS_ERROR=Open:" & Err.Number & ":" & Err.Description
    wordApp.Quit 0
    WScript.Quit 1
End If
doc.TrackRevisions = False
doc.AcceptAllRevisions
doc.SaveAs2 {_vbs_str(out_abs)}, 16
If Err.Number <> 0 Then
    WScript.Echo "VBS_ERROR=SaveAs2:" & Err.Number & ":" & Err.Description
    doc.Close 0
    wordApp.Quit 0
    WScript.Quit 1
End If
doc.Close 0
wordApp.Quit 0
WScript.Echo "OK"
"""
    _run_vbs(vbs)
    return str(out_docx)


def pdf_to_pngs(pdf_path: Path, out_dir: Path, dpi: int = 150) -> List[str]:
    """Render every page of pdf_path to page_01.png, page_02.png, ... using PyMuPDF."""
    import pymupdf

    out_dir.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(str(pdf_path))
    pngs: List[str] = []
    zoom = dpi / 72.0
    mat = pymupdf.Matrix(zoom, zoom)
    try:
        for idx, page in enumerate(doc, start=1):
            pix = page.get_pixmap(matrix=mat, alpha=False)
            out_png = out_dir / f"page_{idx:02d}.png"
            pix.save(str(out_png))
            pngs.append(str(out_png))
    finally:
        doc.close()
    return pngs


def main() -> None:
    ap = argparse.ArgumentParser(description="Cross-platform Word COM / LibreOffice + PyMuPDF renderer & converter.")
    ap.add_argument("input", help="Input .docx (or .doc with --to-docx)")
    ap.add_argument("--out-dir", default=None, help="Output directory for PDF and page_XX.png previews")
    ap.add_argument("--pdf", default=None, help="Optional explicit PDF output path")
    ap.add_argument("--dpi", type=int, default=150, help="PNG render DPI (default 150)")
    ap.add_argument("--engine", choices=["auto", "com", "libreoffice"], default="auto",
                    help="Rendering backend: auto (Windows Word COM -> LibreOffice fallback), com, or libreoffice")
    ap.add_argument("--no-png", action="store_true", help="Export PDF only, skip PNG rendering")
    ap.add_argument("--no-update-fields", action="store_true", help="Skip TOC/SEQ/field refresh before export (COM only)")
    ap.add_argument("--save-updated", action="store_true", help="Save refreshed TOC/page fields back into the .docx (COM only)")
    ap.add_argument("--to-docx", default=None, help="Convert legacy .doc to this .docx path and exit")
    ap.add_argument("--accept-changes", default=None, help="Accept all tracked changes and save to this .docx path (COM only)")
    args = ap.parse_args()

    in_path = Path(args.input).resolve()
    if not in_path.is_file():
        print(f"Error: input file not found: {in_path}", file=sys.stderr)
        sys.exit(1)

    if args.to_docx:
        out = word_convert_doc_to_docx(in_path, Path(args.to_docx), engine=args.engine)
        print(json.dumps({"ok": True, "action": "to_docx", "output": out}, ensure_ascii=False))
        return

    if args.accept_changes:
        out = word_accept_changes(in_path, Path(args.accept_changes))
        print(json.dumps({"ok": True, "action": "accept_changes", "output": out}, ensure_ascii=False))
        return

    out_dir = Path(args.out_dir).resolve() if args.out_dir else in_path.parent / f"{in_path.stem}_preview"
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = Path(args.pdf).resolve() if args.pdf else out_dir / f"{in_path.stem}.pdf"

    res = word_export_pdf(
        in_path,
        pdf_path,
        update_fields=not args.no_update_fields,
        save_updated=args.save_updated,
        engine=args.engine,
    )
    pngs = [] if args.no_png else pdf_to_pngs(pdf_path, out_dir, dpi=args.dpi)
    print(json.dumps({
        "ok": True,
        "engine": res["engine"],
        "docx": str(in_path),
        "pdf": res["pdf"],
        "pages": len(pngs) if pngs else res["word_pages"],
        "pngs": pngs,
        "fields_saved": bool(args.save_updated and res["engine"] == "com"),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
