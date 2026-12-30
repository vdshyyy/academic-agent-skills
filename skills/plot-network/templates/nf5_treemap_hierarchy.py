#!/usr/bin/env python3
"""
nf5_treemap_hierarchy.py — Pure-Python Squarified Nested Treemap (Zero squarify dependency).
Top-level categories colored by active palette A; child tiles step lighter by descending share with auto-contrast labels.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.colors as mcolors
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import viz_core as vc

PALETTE = "contrast_vivid"
SKIN = "white"


def _slice_layout(values: list[float], x: float, y: float, w: float, h: float) -> list[tuple[float, float, float, float]]:
    """Recursive binary-split balanced treemap layout producing near-square rectangles."""
    if not values:
        return []
    if len(values) == 1:
        return [(x, y, w, h)]
    total = sum(values)
    # Find balanced split point closest to half total area
    acc = 0.0
    split = 1
    best_diff = float("inf")
    for i in range(1, len(values)):
        acc += values[i - 1]
        diff = abs(acc - total / 2.0)
        if diff < best_diff:
            best_diff = diff
            split = i
    left_vals, right_vals = values[:split], values[split:]
    ratio = sum(left_vals) / total
    if w >= h:
        w1 = w * ratio
        return _slice_layout(left_vals, x, y, w1, h) + _slice_layout(right_vals, x + w1, y, w - w1, h)
    else:
        h1 = h * ratio
        # Put larger group on top (higher y)
        return _slice_layout(left_vals, x, y + (h - h1), w, h1) + _slice_layout(right_vals, x, y, w, h - h1)


def _tint_hex(hex_col: str, white_mix: float) -> tuple[float, float, float]:
    rgb = np.array(mcolors.to_rgb(hex_col))
    return tuple((1.0 - white_mix) * rgb + white_mix * np.ones(3))


def _text_color_for_rgb(rgb: tuple[float, float, float]) -> str:
    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    return "#FFFFFF" if lum < 0.60 else "#161B22"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.8)
    C = ctx["colors"]
    tok = ctx["tokens"]

    # 2-level hierarchy: {category: [(item_name, value), ...]}
    hierarchy = [
        ("算力与云基建", [("GPU 集群", 21.5), ("分布式存储", 11.0), ("高速互联", 7.5), ("液冷运维", 4.0)]),
        ("研发与算法",   [("核心模型", 15.0), ("数据治理", 9.5), ("评测安全", 5.5)]),
        ("应用生态",     [("行业方案", 8.5), ("开发工具", 6.0), ("客户成功", 3.5)]),
        ("合规与运营",   [("合规审计", 4.5), ("市场推广", 3.5)]),
    ]
    cat_totals = [sum(v for _, v in items) for _, items in hierarchy]
    grand_total = sum(cat_totals)

    fig, ax = plt.subplots(figsize=vc.journal_figsize("nature", "double", height_ratio=0.56, scale=1.20))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 60)
    ax.axis("off")

    outer_rects = _slice_layout(cat_totals, 0.5, 0.5, 99.0, 59.0)
    header_h = 3.8
    pad = 0.75

    for ci, ((cat_name, items), (ox, oy, ow, oh)) in enumerate(zip(hierarchy, outer_rects)):
        base_col = C[ci % len(C)]
        cat_pct = cat_totals[ci] / grand_total * 100
        # Outer category frame
        ax.add_patch(mpatches.Rectangle((ox + pad / 2, oy + pad / 2), ow - pad, oh - pad, facecolor=tok["bg"], edgecolor=base_col, lw=1.3, zorder=1))
        # Category top header strip (auto-truncate header if box is narrow)
        hx, hy, hw = ox + pad / 2, oy + oh - pad / 2 - header_h, ow - pad
        ax.add_patch(mpatches.Rectangle((hx, hy), hw, header_h, facecolor=base_col, edgecolor="none", zorder=2))
        hdr_full = f"{cat_name} ({cat_pct:.1f}%)"
        hdr_short = f"{cat_name[:4]} {cat_pct:.0f}%"
        if hw >= 15.5:
            ax.text(hx + 1.0, hy + header_h / 2, hdr_full, ha="left", va="center", fontsize=8.2, fontweight="bold", color="#FFFFFF", zorder=3)
        elif hw >= 8.0:
            ax.text(hx + 0.7, hy + header_h / 2, hdr_short, ha="left", va="center", fontsize=7.2, fontweight="bold", color="#FFFFFF", zorder=3)

        # Layout children inside remaining body (guard tiny cells against text overflow!)
        items_sorted = sorted(items, key=lambda kv: kv[1], reverse=True)
        child_vals = [v for _, v in items_sorted]
        inner_rects = _slice_layout(child_vals, hx + 0.35, oy + pad / 2 + 0.35, hw - 0.7, oh - pad - header_h - 0.7)
        mix_levels = np.linspace(0.10, 0.62, max(len(items_sorted), 2))

        for ii, ((iname, val), (rx, ry, rw, rh)) in enumerate(zip(items_sorted, inner_rects)):
            rgb = _tint_hex(base_col, float(mix_levels[ii]))
            ax.add_patch(mpatches.Rectangle((rx + 0.25, ry + 0.25), rw - 0.5, rh - 0.5, facecolor=rgb, edgecolor="#FFFFFF", lw=1.1, zorder=2))
            fg = _text_color_for_rgb(rgb)
            pct = val / grand_total * 100
            if rw >= 11.5 and rh >= 7.0:
                fs = 8.4 if (rw > 16 and rh > 10) else 7.3
                disp = iname if len(iname) <= max(4, int(rw / 1.9)) else iname[:max(3, int(rw / 2.0))] + "…"
                ax.text(rx + rw / 2, ry + rh / 2, f"{disp}\n{pct:.1f}%", ha="center", va="center", fontsize=fs, fontweight="bold" if ii == 0 else "normal", color=fg, zorder=4)
            elif rw >= 6.5 and rh >= 4.2:
                ax.text(rx + rw / 2, ry + rh / 2, f"{pct:.1f}%", ha="center", va="center", fontsize=6.6, color=fg, zorder=4)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "nf5_treemap_hierarchy"
    print(build_figure(out))
