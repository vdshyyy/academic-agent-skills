#!/usr/bin/env python3
"""
compose_panels.py — Lightweight publication multi-panel composer for Archify (+ plot-* charts).
Supports mixing Archify delivered HTML files (auto-captured cleanly via headless Chrome in ?embed=1&theme=light mode)
and/or pre-rendered PNG files into a single 183 mm double-column figure with bold a/b/c panel headers.

Usage:
  python scripts/compose_panels.py \
    --panels panel_a.html panel_b.html \
    --titles "端到端总体求解框架" "核心求解与独立质检闭环" \
    --layout vertical --out outputs/fig1_composite
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

import matplotlib as mpl
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageChops


def find_chrome() -> str:
    candidates = [
        os.environ.get("ARCHIFY_CHROME", ""),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    for cmd in ("google-chrome", "chromium", "chrome", "msedge"):
        found = shutil.which(cmd)
        if found:
            return found
    raise FileNotFoundError("Chrome/Edge executable not found for HTML panel capture.")


def trim_whitespace(img: Image.Image, pad_px: int = 10, bg_tol: int = 10) -> Image.Image:
    """Auto-trim outer uniform background margins (both pure white and off-white embed bg)."""
    rgb = img.convert("RGB")
    arr = np.asarray(rgb, dtype=np.int16)
    corner = arr[-1, -1]
    white = np.array([255, 255, 255], dtype=np.int16)
    diff_corner = np.max(np.abs(arr - corner), axis=2)
    diff_white = np.max(np.abs(arr - white), axis=2)
    mask = (diff_corner > bg_tol) & (diff_white > bg_tol)
    if not mask.any():
        return rgb
    ys, xs = np.where(mask)
    y0, y1 = max(int(ys.min()) - pad_px, 0), min(int(ys.max()) + pad_px + 1, arr.shape[0])
    x0, x1 = max(int(xs.min()) - pad_px, 0), min(int(xs.max()) + pad_px + 1, arr.shape[1])
    return rgb.crop((x0, y0, x1, y1))


def capture_html_panel(html_path: Path, out_png: Path, theme: str = "light", dpr: int = 3) -> Image.Image:
    """Render an Archify HTML in clean ?embed=1 mode via headless Chrome and trim outer whitespace."""
    chrome = find_chrome()
    url = html_path.resolve().as_uri() + f"?embed=1&theme={theme}"
    cmd = [
        chrome,
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        f"--force-device-scale-factor={dpr}",
        "--window-size=1600,1000",
        "--virtual-time-budget=2500",
        f"--screenshot={str(out_png.resolve())}",
        url,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if res.returncode != 0 or not out_png.is_file():
        raise RuntimeError(f"Headless capture failed for {html_path}: {res.stderr.strip()}")
    with Image.open(out_png) as im:
        return trim_whitespace(im.copy(), pad_px=14)


def load_panel(path: Path, tmp_dir: Path, theme: str = "light") -> Image.Image:
    if path.suffix.lower() in (".html", ".htm"):
        return capture_html_panel(path, tmp_dir / f"{path.stem}.png", theme=theme)
    with Image.open(path) as im:
        return trim_whitespace(im.copy(), pad_px=10)


def compose_panels(
    panel_paths: Sequence[Path],
    out_stem: Path,
    *,
    titles: Optional[Sequence[str]] = None,
    layout: str = "vertical",
    width_mm: float = 183.0,
    dpi: int = 300,
    theme: str = "light",
    gap_in: float = 0.22,
    header_in: float = 0.26,
    divider: bool = True,
) -> dict:
    """Compose 2+ panels (HTML or PNG) into a single publication figure (PNG + PDF)."""
    mpl.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Microsoft YaHei", "PingFang SC", "Segoe UI", "Arial", "DejaVu Sans"],
        "axes.unicode_minus": False,
        "pdf.fonttype": 42,
    })

    with tempfile.TemporaryDirectory(prefix="archify_compose_") as tmp:
        imgs = [load_panel(Path(p), Path(tmp), theme=theme) for p in panel_paths]

    n = len(imgs)
    labels = [chr(ord("a") + i) for i in range(n)]
    panel_titles = list(titles) if titles else [""] * n
    while len(panel_titles) < n:
        panel_titles.append("")

    fig_w = width_mm / 25.4
    margin_x = 0.14
    margin_y = 0.14
    usable_w = fig_w - 2 * margin_x

    if layout == "single":
        # Standalone compact 1-2 lane flowchart: full usable_w, optional clean title, zero a/b badge
        im = imgs[0]
        ptitle = panel_titles[0]
        top_pad = header_in if ptitle else 0.0
        h_in = usable_w * (im.height / max(im.width, 1))
        fig_h = 2 * margin_y + top_pad + h_in
        fig = plt.figure(figsize=(fig_w, fig_h), facecolor="#FFFFFF")
        if ptitle:
            tag_y = (fig_h - margin_y - header_in * 0.55) / fig_h
            fig.text(margin_x / fig_w, tag_y, ptitle, fontsize=9.4, fontweight="bold", color="#264653", va="center", ha="left")
        ax = fig.add_axes([margin_x / fig_w, margin_y / fig_h, usable_w / fig_w, h_in / fig_h])
        ax.imshow(np.asarray(im), interpolation="lanczos")
        ax.axis("off")
    elif layout == "vertical":
        # Each panel spans usable_w cleanly; height derived from each panel's true aspect ratio
        heights_in = [usable_w * (im.height / max(im.width, 1)) for im in imgs]
        fig_h = 2 * margin_y + sum(heights_in) + n * header_in + (n - 1) * gap_in

        fig = plt.figure(figsize=(fig_w, fig_h), facecolor="#FFFFFF")
        cur_y = fig_h - margin_y

        for i, (im, h_in, tag, ptitle) in enumerate(zip(imgs, heights_in, labels, panel_titles)):
            # Bold lowercase panel label + crisp title
            tag_y = (cur_y - header_in * 0.65) / fig_h
            fig.text(margin_x / fig_w, tag_y, tag, fontsize=11.0, fontweight="bold", color="#1A1F1C", va="center", ha="left")
            if ptitle:
                fig.text((margin_x + 0.22) / fig_w, tag_y, ptitle, fontsize=9.2, fontweight="bold", color="#264653", va="center", ha="left")

            cur_y -= header_in
            ax_box = [margin_x / fig_w, (cur_y - h_in) / fig_h, usable_w / fig_w, h_in / fig_h]
            ax = fig.add_axes(ax_box)
            ax.imshow(np.asarray(im), interpolation="lanczos")
            ax.axis("off")

            cur_y -= h_in
            if divider and i < n - 1:
                line_y = (cur_y - gap_in * 0.5) / fig_h
                fig.lines.append(
                    mpl.lines.Line2D(
                        [margin_x / fig_w, (fig_w - margin_x) / fig_w],
                        [line_y, line_y],
                        transform=fig.transFigure,
                        color="#DDE2E6",
                        linewidth=0.85,
                    )
                )
            cur_y -= gap_in
    elif layout == "grid2x2":
        # 2x2 Quadrant Grid: reading order 01 -> 02 (top), 03 -> 04 (bottom) conveys macro sequence without cross-stage arrows!
        col_gap = gap_in * 0.9
        row_gap = gap_in * 0.95
        card_pad = 0.08
        col_w = (usable_w - col_gap) / 2.0
        inner_col_w = col_w - 2 * card_pad

        # Compute clean uniform row heights preserving aspect ratios inside each quadrant card
        row_hs = []
        for r in range(2):
            row_imgs = imgs[r * 2 : r * 2 + 2]
            if not row_imgs:
                continue
            hs = [inner_col_w * (im.height / max(im.width, 1)) for im in row_imgs]
            row_hs.append(max(hs))
        n_rows = len(row_hs)
        card_hs = [h + header_in + 2 * card_pad for h in row_hs]
        fig_h = 2 * margin_y + sum(card_hs) + max(n_rows - 1, 0) * row_gap

        fig = plt.figure(figsize=(fig_w, fig_h), facecolor="#FFFFFF")
        cur_top = fig_h - margin_y
        for r in range(n_rows):
            ch = card_hs[r]
            img_area_h = row_hs[r]
            card_bot = cur_top - ch
            for c in range(2):
                idx = r * 2 + c
                if idx >= n:
                    break
                im = imgs[idx]
                ptitle = panel_titles[idx]
                card_left = margin_x + c * (col_w + col_gap)

                # Clean flat editorial quadrant border (B 杂志陶青 restrained style)
                rect = mpatches.FancyBboxPatch(
                    (card_left / fig_w, card_bot / fig_h),
                    col_w / fig_w, ch / fig_h,
                    boxstyle="round,pad=0.0,rounding_size=0.010",
                    transform=fig.transFigure,
                    facecolor="#FFFFFF",
                    edgecolor="#D5DCE0",
                    linewidth=0.95,
                    zorder=1,
                )
                fig.patches.append(rect)

                # Step badge (01..04) + panel title in top header band of card
                hy = (cur_top - card_pad - header_in * 0.52) / fig_h
                badge_x = (card_left + card_pad) / fig_w
                fig.text(
                    badge_x, hy, f"{idx + 1:02d}",
                    fontsize=8.2, fontweight="bold", color="#FFFFFF", va="center", ha="left", zorder=4,
                    bbox=dict(boxstyle="round,pad=0.22", facecolor="#264653", edgecolor="none"),
                )
                if ptitle:
                    fig.text(
                        (card_left + card_pad + 0.30) / fig_w, hy, ptitle,
                        fontsize=8.8, fontweight="bold", color="#1A1F1C", va="center", ha="left", zorder=4,
                    )
                # Subtle hairline under quadrant header
                h_line_y = (cur_top - card_pad - header_in) / fig_h
                fig.lines.append(
                    mpl.lines.Line2D(
                        [(card_left + card_pad * 0.6) / fig_w, (card_left + col_w - card_pad * 0.6) / fig_w],
                        [h_line_y, h_line_y],
                        transform=fig.transFigure, color="#EAECEF", linewidth=0.75, zorder=2,
                    )
                )

                # Center image cleanly inside quadrant body preserving aspect ratio
                im_asp = im.width / max(im.height, 1)
                draw_w = inner_col_w
                draw_h = draw_w / im_asp
                if draw_h > img_area_h:
                    draw_h = img_area_h
                    draw_w = draw_h * im_asp
                ax_l = (card_left + card_pad + (inner_col_w - draw_w) / 2.0) / fig_w
                ax_b = (card_bot + card_pad + (img_area_h - draw_h) / 2.0) / fig_h
                ax = fig.add_axes([ax_l, ax_b, draw_w / fig_w, draw_h / fig_h], zorder=3)
                ax.imshow(np.asarray(im), interpolation="lanczos")
                ax.axis("off")

            cur_top = card_bot - row_gap
    else:
        # Horizontal side-by-side equal-height scaling
        aspects = [im.width / max(im.height, 1) for im in imgs]
        sum_asp = sum(aspects)
        inner_w = usable_w - (n - 1) * gap_in
        panel_h = inner_w / max(sum_asp, 1e-6)
        panel_ws = [panel_h * a for a in aspects]
        fig_h = 2 * margin_y + header_in + panel_h

        fig = plt.figure(figsize=(fig_w, fig_h), facecolor="#FFFFFF")
        cur_x = margin_x
        tag_y = (fig_h - margin_y - header_in * 0.58) / fig_h
        for i, (im, pw, tag, ptitle) in enumerate(zip(imgs, panel_ws, labels, panel_titles)):
            fig.text(cur_x / fig_w, tag_y, tag, fontsize=11.0, fontweight="bold", color="#1A1F1C", va="center", ha="left")
            if ptitle:
                fig.text((cur_x + 0.20) / fig_w, tag_y, ptitle, fontsize=9.0, fontweight="bold", color="#264653", va="center", ha="left")
            ax = fig.add_axes([cur_x / fig_w, margin_y / fig_h, pw / fig_w, panel_h / fig_h])
            ax.imshow(np.asarray(im), interpolation="lanczos")
            ax.axis("off")
            cur_x += pw + gap_in

    out_stem = Path(out_stem)
    out_stem.parent.mkdir(parents=True, exist_ok=True)
    png_path = out_stem.with_suffix(".png")
    pdf_path = out_stem.with_suffix(".pdf")
    fig.savefig(png_path, dpi=dpi, facecolor="#FFFFFF", edgecolor="none")
    fig.savefig(pdf_path, dpi=dpi, facecolor="#FFFFFF", edgecolor="none")
    plt.close(fig)
    return {
        "png": str(png_path),
        "pdf": str(pdf_path),
        "width_mm": width_mm,
        "height_mm": round(fig_h * 25.4, 1),
        "panels": n,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Compose Archify HTML / PNG panels into a 183mm publication figure.")
    ap.add_argument("--panels", nargs="+", required=True, help="Ordered list of .html or .png panel paths")
    ap.add_argument("--titles", nargs="*", default=None, help="Optional panel titles matching --panels")
    ap.add_argument("--layout", choices=("single", "vertical", "horizontal", "grid2x2"), default="vertical")
    ap.add_argument("--width-mm", type=float, default=183.0)
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--theme", choices=("light", "dark"), default="light")
    ap.add_argument("--out", required=True, help="Output path stem (writes .png and .pdf)")
    args = ap.parse_args()

    res = compose_panels(
        [Path(p) for p in args.panels],
        Path(args.out),
        titles=args.titles,
        layout=args.layout,
        width_mm=args.width_mm,
        dpi=args.dpi,
        theme=args.theme,
    )
    print(res)


if __name__ == "__main__":
    main()
