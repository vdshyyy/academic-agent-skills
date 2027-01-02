#!/usr/bin/env python3
"""
mv7_sem_path_effects.py — Structural Equation Model (SEM) Path Diagram + Direct/Indirect/Total Effect Decomposition.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.gridspec as gridspec
import matplotlib.lines as mlines
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import viz_core as vc

PALETTE = "contrast_vivid"
GRADIENT = "blue_teal"
SKIN = "white"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.8)
    C = ctx["colors"]
    tok = ctx["tokens"]

    fig = plt.figure(figsize=vc.journal_figsize("nature", "double", height_ratio=0.47, scale=1.24))
    gs = gridspec.GridSpec(1, 2, figure=fig, width_ratios=[1.38, 1.0], wspace=0.34)
    ax_p = fig.add_subplot(gs[0])
    ax_e = fig.add_subplot(gs[1])

    # ---- Panel a: SEM Path Topology ----
    ax_p.set_xlim(0, 10)
    ax_p.set_ylim(-0.65, 6.55)
    ax_p.axis("off")

    nodes = {
        "X":  (1.55, 3.20, "数字基建\n(外生潜变量)", C[0], None),
        "M1": (5.05, 5.05, "技术创新\n(中介 M1)", C[2], "R² = 0.46"),
        "M2": (5.05, 1.35, "能耗强度\n(中介 M2)", C[1], "R² = 0.38"),
        "Y":  (8.45, 3.20, "高质量发展\n(结果潜变量)", C[0], "R² = 0.74"),
    }

    box_w, box_h = 2.25, 1.25
    for nid, (cx, cy, label, col, r2_txt) in nodes.items():
        is_end = nid in ("X", "Y")
        fc = col if is_end else tok["bg"]
        fg = "#FFFFFF" if is_end else tok["ink_primary"]
        rect = mpatches.FancyBboxPatch(
            (cx - box_w / 2, cy - box_h / 2), box_w, box_h,
            boxstyle="round,pad=0.05,rounding_size=0.22",
            facecolor=fc, edgecolor=col, lw=1.6, zorder=4,
        )
        ax_p.add_patch(rect)
        ax_p.text(cx, cy, label, ha="center", va="center", fontsize=8.2, fontweight="bold", color=fg, zorder=5)
        if r2_txt:
            y_r2 = cy + box_h / 2 + 0.24 if cy >= 3.0 else cy - box_h / 2 - 0.28
            ax_p.text(cx, y_r2, r2_txt, ha="center", va="center", fontsize=7.4, color=tok["ink_secondary"], fontweight="bold")

    # Paths: (start_xy, end_xy, beta, stars, label_xy, rad)
    paths = [
        ((2.72, 3.65), (3.88, 4.82), +0.68, "***", (2.30, 4.95), 0.10),
        ((2.72, 2.75), (3.88, 1.58), -0.62, "***", (2.30, 1.42), -0.10),
        ((6.22, 4.82), (7.28, 3.65), +0.44, "***", (7.80, 4.95), -0.10),
        ((6.22, 1.58), (7.28, 2.75), -0.35, "**",  (7.80, 1.42), 0.10),
        ((2.75, 3.20), (7.25, 3.20), +0.28, "**",  (5.05, 3.52), 0.0),
    ]
    for p1, p2, beta, stars, lxy, rad in paths:
        is_pos = beta >= 0
        col = C[0] if is_pos else C[3]
        ls = "-" if is_pos else "--"
        lw = 1.1 + 2.2 * abs(beta)
        ax_p.annotate(
            "", xy=p2, xytext=p1,
            arrowprops=dict(
                arrowstyle="-|>,head_length=0.55,head_width=0.28",
                color=col, lw=lw, ls=ls,
                connectionstyle=f"arc3,rad={rad}",
            ),
            zorder=3,
        )
        t = ax_p.text(lxy[0], lxy[1], f"$\\beta = {beta:+.2f}${stars}", ha="center", va="center", fontsize=8.0, fontweight="bold", color=col, zorder=6)
        vc.apply_text_halo([t], ctx, linewidth=2.4)

    # Fit indices footer + top-left legend (zero collision)
    leg = [
        mlines.Line2D([], [], color=C[0], lw=1.8, ls="-", label="正向路径"),
        mlines.Line2D([], [], color=C[3], lw=1.8, ls="--", label="负向路径"),
    ]
    ax_p.legend(handles=leg, loc="upper left", bbox_to_anchor=(0.0, 1.02), ncol=1, frameon=False, fontsize=7.6)
    ax_p.text(5.05, -0.45, "模型拟合：CFI = 0.962 · TLI = 0.948 · RMSEA = 0.041", ha="center", va="center", fontsize=7.5, color=tok["ink_secondary"])
    vc.add_panel_label(ax_p, "a", ctx, x=-0.04, y=1.03)

    # ---- Panel b: Standardized Effect Decomposition Ranked Bars (unified single gradient) ----
    vc.style_sci_axes(ax_e, ctx, grid_axis="x")
    eff_names = ["总效应 (Total)", "中介路径 M1\n(技术创新)", "直接效应 (Direct)", "中介路径 M2\n(降耗传导)"]
    eff_vals = np.array([0.80, 0.30, 0.28, 0.22])
    eff_pct = eff_vals / eff_vals[0] * 100
    y_pos = np.arange(len(eff_names))[::-1]
    bar_cols = vc.sequential_bar_colors(eff_vals, ctx, gradient=GRADIENT, low=0.22, high=0.98)

    ax_e.barh(y_pos, eff_vals, height=0.54, color=bar_cols, edgecolor="none")
    for i, (yp, v, pct) in enumerate(zip(y_pos, eff_vals, eff_pct)):
        lbl = f"{v:.2f} (100%)" if i == 0 else f"{v:.2f} ({pct:.1f}%)"
        ax_e.text(v + 0.02, yp, lbl, va="center", ha="left", fontsize=7.9, fontweight="bold" if i == 0 else "normal", color=tok["ink_primary"])

    ax_e.set_yticks(y_pos)
    ax_e.set_yticklabels(eff_names, fontsize=8.0)
    ax_e.set_xlim(0, 1.08)
    ax_e.set_xlabel("对高质量发展的标准化效应值")
    vc.add_panel_label(ax_e, "b", ctx, x=-0.28, y=1.03)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "mv7_sem_path_effects"
    print(build_figure(out))
