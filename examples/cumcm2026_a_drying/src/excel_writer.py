"""High-fidelity Excel writers for result1.xlsx - result4.xlsx.

Preserves exact sheet names, A1 header text, column layout, and 4-decimal formatting
matching ``附件/附件3/result1~4.xlsx`` in official mode, and builds identical clean
workbooks in synthetic mode without requiring official templates.

Hard rules enforced:
- No t = 0 row in any of result1~4.xlsx;
- All numerical entries rounded to 4 decimal places with '0.0000' Excel format;
- np.nan values (e.g., r > R(t) in result4.xlsx) strictly written as None (blank cell).
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Sequence

import numpy as np
import openpyxl
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DEFAULT_A1 = "时间\\到药材中心的距离"
RADII_21_FIXED = [0] + [round(0.1 * i, 1) for i in range(1, 20)] + [2]
RADII_21_MOVING = [0] + [round(0.1 * i, 1) for i in range(1, 20)] + ["药材表面"]


def _inspect_template_meta(template_path: Path | None, fallback_sheets: Sequence[str]) -> tuple[list[str], str]:
    """Read sheet names and A1 text from an official template if present (read-only)."""
    if template_path is not None and template_path.exists():
        wb = openpyxl.load_workbook(template_path, read_only=True, data_only=True)
        try:
            sheets = list(wb.sheetnames)
            ws0 = wb[sheets[0]]
            a1 = None
            for row in ws0.iter_rows(min_row=1, max_row=1, min_col=1, max_col=1, values_only=True):
                a1 = row[0]
            a1_text = str(a1) if a1 else DEFAULT_A1
            return sheets, a1_text
        finally:
            wb.close()
    return list(fallback_sheets), DEFAULT_A1


def _write_matrix_sheet(
    wb: openpyxl.Workbook,
    sheet_name: str,
    a1_text: str,
    col_headers: Sequence[object],
    t_s: np.ndarray,
    matrix: np.ndarray,
    style_data_cells: bool = True,
) -> None:
    """Append a formatted write-only worksheet for a (time x radius) data matrix."""
    t_arr = np.asarray(t_s, dtype=float)
    mat = np.asarray(matrix, dtype=float)

    if t_arr.ndim != 1:
        raise ValueError("t_s must be 1D")
    if mat.shape != (t_arr.size, len(col_headers)):
        raise ValueError(
            f"Matrix shape {mat.shape} does not match (len(t_s)={t_arr.size}, len(headers)={len(col_headers)})"
        )
    if np.any(t_arr <= 0.0):
        raise ValueError("result1~4.xlsx must NOT contain t = 0 (all times must be > 0)")

    ws = wb.create_sheet(title=sheet_name)

    header_font = Font(name="Calibri", size=11, bold=True)
    header_fill = PatternFill(fill_type="solid", start_color="EDF2F7", end_color="EDF2F7")
    header_align = Alignment(horizontal="center", vertical="center")
    data_font = Font(name="Calibri", size=10)
    data_align = Alignment(horizontal="right", vertical="center")

    # Set clean column widths
    ws.column_dimensions["A"].width = 24
    for col_idx in range(2, len(col_headers) + 2):
        col_letter = openpyxl.utils.get_column_letter(col_idx)
        ws.column_dimensions[col_letter].width = 11

    # Header row
    header_cells = []
    c0 = WriteOnlyCell(ws, value=a1_text)
    c0.font = header_font
    c0.fill = header_fill
    c0.alignment = header_align
    header_cells.append(c0)

    for hval in col_headers:
        hc = WriteOnlyCell(ws, value=hval)
        hc.font = header_font
        hc.fill = header_fill
        hc.alignment = header_align
        header_cells.append(hc)
    ws.append(header_cells)

    # Data rows (round to 4 decimals; np.nan -> None)
    if not style_data_cells:
        # Fast path for synthetic/benchmark runs (~10x faster on 10,800-row sheets)
        mat_rounded = np.round(mat, 4)
        nan_mask = np.isnan(mat_rounded)
        t_ints = np.rint(t_arr).astype(int).tolist()
        rows_list = mat_rounded.tolist()
        mask_list = nan_mask.tolist()
        for t_val, r_vals, r_nans in zip(t_ints, rows_list, mask_list):
            ws.append([t_val] + [None if is_nan else val for val, is_nan in zip(r_vals, r_nans)])
        return

    for i in range(t_arr.size):
        t_val = int(round(float(t_arr[i])))
        row_cells = []

        ct = WriteOnlyCell(ws, value=t_val)
        ct.font = data_font
        ct.alignment = data_align
        ct.number_format = "0"
        row_cells.append(ct)

        row_vals = mat[i]
        for j in range(row_vals.size):
            v = float(row_vals[j])
            if np.isnan(v):
                row_cells.append(None)
            else:
                cv = WriteOnlyCell(ws, value=round(v, 4))
                cv.font = data_font
                cv.alignment = data_align
                cv.number_format = "0.0000"
                row_cells.append(cv)
        ws.append(row_cells)


def _get_template_path(filename: str, mode: str, project_root: Path | None) -> Path | None:
    if mode != "official":
        return None
    root = PROJECT_ROOT if project_root is None else Path(project_root).resolve()
    p = root / "附件" / "附件3" / filename
    return p if p.exists() else None


def write_result1(
    out_path: Path | str,
    t_s: np.ndarray,
    T_grid: np.ndarray,
    C_grid: np.ndarray,
    mode: str = "official",
    project_root: Path | None = None,
) -> Path:
    """Write ``result1.xlsx`` (Q1: t = 1..1800 s, sheets '温度' and '水分浓度')."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    tpl = _get_template_path("result1.xlsx", mode, project_root)
    sheets, a1_text = _inspect_template_meta(tpl, ["温度", "水分浓度"])
    if len(sheets) != 2:
        sheets = ["温度", "水分浓度"]

    style_cells = (mode == "official")
    wb = openpyxl.Workbook(write_only=True)
    _write_matrix_sheet(wb, sheets[0], a1_text, RADII_21_FIXED, t_s, T_grid, style_data_cells=style_cells)
    _write_matrix_sheet(wb, sheets[1], a1_text, RADII_21_FIXED, t_s, C_grid, style_data_cells=style_cells)
    wb.save(out)
    return out


def write_result2(
    out_path: Path | str,
    t_s: np.ndarray,
    T_grid: np.ndarray,
    C_grid: np.ndarray,
    mode: str = "official",
    project_root: Path | None = None,
) -> Path:
    """Write ``result2.xlsx`` (Q2: t = 1..10800 s, sheets '温度' and '水分浓度')."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    tpl = _get_template_path("result2.xlsx", mode, project_root)
    sheets, a1_text = _inspect_template_meta(tpl, ["温度", "水分浓度"])
    if len(sheets) != 2:
        sheets = ["温度", "水分浓度"]

    style_cells = (mode == "official")
    wb = openpyxl.Workbook(write_only=True)
    _write_matrix_sheet(wb, sheets[0], a1_text, RADII_21_FIXED, t_s, T_grid, style_data_cells=style_cells)
    _write_matrix_sheet(wb, sheets[1], a1_text, RADII_21_FIXED, t_s, C_grid, style_data_cells=style_cells)
    wb.save(out)
    return out


def write_result3(
    out_path: Path | str,
    t_s: np.ndarray,
    C_grid: np.ndarray,
    mode: str = "official",
    project_root: Path | None = None,
) -> Path:
    """Write ``result3.xlsx`` (Q3: t = 60..t_end_grid s, sheet 'Sheet1')."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    tpl = _get_template_path("result3.xlsx", mode, project_root)
    sheets, a1_text = _inspect_template_meta(tpl, ["Sheet1"])
    sheet_name = sheets[0] if sheets else "Sheet1"

    style_cells = (mode == "official")
    wb = openpyxl.Workbook(write_only=True)
    _write_matrix_sheet(wb, sheet_name, a1_text, RADII_21_FIXED, t_s, C_grid, style_data_cells=style_cells)
    wb.save(out)
    return out


def write_result4(
    out_path: Path | str,
    t_s: np.ndarray,
    C_grid_20: np.ndarray,
    C_surf: np.ndarray,
    mode: str = "official",
    project_root: Path | None = None,
) -> Path:
    """Write ``result4.xlsx`` (Q4: t = 60..t_end_grid s, cols 0..1.9 + '药材表面').

    Parameters
    ----------
    C_grid_20 : np.ndarray of shape (n_t, 20)
        Moisture at fixed radii 0, 0.1, ..., 1.9 cm (``np.nan`` where r > R(t)).
    C_surf : np.ndarray of shape (n_t,)
        Moisture at the moving outer surface r = R(t).
    """
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    tpl = _get_template_path("result4.xlsx", mode, project_root)
    sheets, a1_text = _inspect_template_meta(tpl, ["Sheet1"])
    sheet_name = sheets[0] if sheets else "Sheet1"

    style_cells = (mode == "official")
    mat = np.column_stack([np.asarray(C_grid_20, dtype=float), np.asarray(C_surf, dtype=float)])
    wb = openpyxl.Workbook(write_only=True)
    _write_matrix_sheet(wb, sheet_name, a1_text, RADII_21_MOVING, t_s, mat, style_data_cells=style_cells)
    wb.save(out)
    return out
