#!/usr/bin/env python3
"""
nf3_upset_intersections.py — Pure-Matplotlib Publication UpSet Plot (Alternative to 3–8 Set Venn Diagrams).
Uses ONE unified locked gradient (blue_teal) across both the top intersection bars and left set-size bars.
Zero external dependency (no upsetplot required).
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.gridspec as gridspec
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import viz_core as vc

PALETTE = "contrast_vivid"
GRADIENT = "blue_teal"  # Single unified gradient across top & left bars
SKIN = "white"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.8)
    tok = ctx["tokens"]

    # 5 methods / feature sets and their exact disjoint intersection counts
    set_names = ["随机森林 RF", "梯度提升 GBDT", "Lasso 回归", "互信息筛选", "SHAP 归因"]
    # Each entry: (tuple of participating set indices, intersection count)
    intersections = [
        ((0, 1, 2, 3, 4), 48),
        ((0, 1, 4),       36),
        ((0, 1, 2, 4),    29),
        ((1, 4),          22),
        ((0, 3, 4),       18),
        ((2, 3),          15),
        ((0, 1),          13),
        ((0,),            11),
        ((3,),             9),
        ((2,),             7),
    ]
    intersections.sort(key=lambda x: x[1], reverse=True)
    # Cap at Top-20 intersections for high-dimensional set counts (e.g. 6-8 sets)
    intersections = intersections[:20]
    n_sets = len(set_names)
    n_int = len(intersections)
    int_counts = np.array([c for _, c in intersections], dtype=float)

    # Compute exact marginal set sizes from intersections
    set_totals = np.zeros(n_sets, dtype=float)
    for idxs, cnt in intersections:
        for i in idxs:
            set_totals[i] += cnt
    # Sort sets descending (largest set at top of matrix)
    set_order = np.argsort(set_totals)[::-1]
    inv_order = {orig: new_i for new_i, orig in enumerate(set_order)}
    ordered_names = [set_names[i] for i in set_order]
    ordered_totals = set_totals[set_order]

    fig = plt.figure(figsize=vc.journal_figsize("nature", "double", height_ratio=0.56, scale=1.20))
    gs = gridspec.GridSpec(
        2, 2, figure=fig,
        width_ratios=[1.35, 3.4],
        height_ratios=[2.35, 1.45],
        hspace=0.06, wspace=0.06,
    )
    ax_bar = fig.add_subplot(gs[0, 1])
    ax_mat = fig.add_subplot(gs[1, 1], sharex=ax_bar)
    ax_left = fig.add_subplot(gs[1, 0], sharey=ax_mat)

    # ---- Top-Right: Intersection Size Ranked Bars (unified gradient) ----
    vc.style_sci_axes(ax_bar, ctx, grid_axis="y")
    xs = np.arange(n_int)
    top_cols = vc.sequential_bar_colors(int_counts, ctx, gradient=GRADIENT, low=0.18, high=0.98)
    ax_bar.bar(xs, int_counts, width=0.56, color=top_cols, edgecolor="none", zorder=3)
    for x, c in zip(xs, int_counts):
        ax_bar.text(x, c + 1.2, f"{int(c)}", ha="center", va="bottom", fontsize=7.8, fontweight="bold" if c == int_counts.max() else "normal", color=tok["ink_primary"])
    ax_bar.set_ylim(0, int_counts.max() * 1.20)
    ax_bar.set_ylabel("交集特征数 (Intersection Size)")
    ax_bar.tick_params(bottom=False, labelbottom=False)
    ax_bar.spines["bottom"].set_visible(False)

    # ---- Bottom-Right: Membership Dot Matrix ----
    ax_mat.set_xlim(-0.6, n_int - 0.4)
    ax_mat.set_ylim(-0.6, n_sets - 0.4)
    ax_mat.invert_yaxis()
    ax_mat.axis("off")

    # Alternating subtle row shading
    for r in range(n_sets):
        if r % 2 == 0:
            ax_mat.add_patch(mpatches.Rectangle((-0.6, r - 0.48), n_int + 0.2, 0.96, facecolor=tok["panel"], edgecolor="none", zorder=0))

    deep_dot = top_cols[0]
    for col_i, (orig_idxs, _) in enumerate(intersections):
        mapped = sorted(inv_order[idx] for idx in orig_idxs)
        # Background inactive dots
        for r in range(n_sets):
            ax_mat.scatter([col_i], [r], s=52, color=tok["ghost"], alpha=0.55, edgecolors="none", zorder=2)
        # Active connecting line + deep dots
        if len(mapped) > 1:
            ax_mat.plot([col_i, col_i], [mapped[0], mapped[-1]], color=deep_dot, lw=2.0, zorder=3)
        ax_mat.scatter(np.full(len(mapped), col_i), mapped, s=64, color=deep_dot, edgecolors="white", lw=0.6, zorder=4)

    # ---- Bottom-Left: Marginal Set Size Horizontal Bars (same unified gradient, pointing left) ----
    vc.style_sci_axes(ax_left, ctx, grid_axis="x")
    ax_left.spines["left"].set_visible(False)
    ax_left.spines["right"].set_visible(True)
    ax_left.spines["right"].set_color(tok["spine"])
    ax_left.spines["right"].set_linewidth(0.85)

    y_rows = np.arange(n_sets)
    left_cols = vc.sequential_bar_colors(ordered_totals, ctx, gradient=GRADIENT, low=0.22, high=0.96)
    ax_left.barh(y_rows, ordered_totals, height=0.56, color=left_cols, edgecolor="none", zorder=3)
    for yr, tot in zip(y_rows, ordered_totals):
        ax_left.text(tot + 3.5, yr, f"{int(tot)}", ha="right", va="center", fontsize=7.6, color=tok["ink_secondary"])

    ax_left.set_xlim(ordered_totals.max() * 1.24, 0)  # reversed x-axis pointing left
    ax_left.yaxis.tick_right()
    ax_left.set_yticks(y_rows)
    ax_left.set_yticklabels(ordered_names, fontsize=8.2, fontweight="bold", color=tok["ink_primary"])
    ax_left.tick_params(axis="y", length=0, pad=5)
    ax_left.set_xlabel("单集合规模 (Set Size)")

    # Dynamically size the gutter between left bars and dot matrix from longest set name
    max_lbl_len = max((len(s) for s in ordered_names), default=6)
    gutter_shift = min(0.16, max(0.085, 0.013 * max_lbl_len))
    pos_l = ax_left.get_position()
    ax_left.set_position([pos_l.x0 - gutter_shift, pos_l.y0, pos_l.width, pos_l.height])

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "nf3_upset_intersections"
    print(build_figure(out))
