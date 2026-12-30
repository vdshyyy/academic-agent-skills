#!/usr/bin/env python3
"""
ml10_shap_interaction_matrix.py — SHAP Feature Interaction Matrix Heatmap + Top Pairwise Ranking Combo.
Left: Lower-triangle SHAP interaction strength matrix (diagonal = main effect, off-diagonal = pairwise interaction).
Right: Top-K pairwise interactions ranked with locked single gradient (blue_teal). Native shap_interaction_values compatible.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.gridspec as gridspec
import matplotlib.pyplot as plt
import numpy as np
import viz_core as vc

PALETTE = "contrast_vivid"
GRADIENT = "blue_teal"
SKIN = "white"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.6)
    tok = ctx["tokens"]

    features = ["研发强度", "数字化率", "供应链韧性", "碳排放强度", "融资成本", "人才密度", "市场集中度"]
    k = len(features)

    # Synthetic realistic mean |SHAP interaction| matrix (replace directly with np.abs(shap_interaction_values).mean(axis=0))
    mat = np.array([
        [0.42, 0.19, 0.08, 0.05, 0.11, 0.16, 0.04],
        [0.19, 0.36, 0.14, 0.06, 0.05, 0.13, 0.07],
        [0.08, 0.14, 0.28, 0.09, 0.12, 0.04, 0.06],
        [0.05, 0.06, 0.09, 0.25, 0.10, 0.03, 0.05],
        [0.11, 0.05, 0.12, 0.10, 0.22, 0.04, 0.08],
        [0.16, 0.13, 0.04, 0.03, 0.04, 0.29, 0.03],
        [0.04, 0.07, 0.06, 0.05, 0.08, 0.03, 0.17],
    ], dtype=float)

    # Extract all off-diagonal pairs and rank Top 8
    pairs = []
    for i in range(k):
        for j in range(i + 1, k):
            pairs.append((f"{features[i]} × {features[j]}", float(mat[i, j])))
    pairs.sort(key=lambda x: x[1], reverse=True)
    top_pairs = pairs[:8][::-1]  # ascending for horizontal bar (top = strongest)

    fig = plt.figure(figsize=vc.journal_figsize("nature", "double", height_ratio=0.54, scale=1.22))
    gs = gridspec.GridSpec(1, 2, figure=fig, width_ratios=[1.15, 1.05], wspace=0.52)
    ax_hm = fig.add_subplot(gs[0, 0])
    ax_bar = fig.add_subplot(gs[0, 1])

    # Panel a: Lower-triangle SHAP interaction matrix
    cmap = vc.get_gradient_cmap(GRADIENT)
    masked = np.ma.masked_where(np.triu(np.ones((k, k), dtype=bool), k=1), mat)
    im = ax_hm.imshow(masked, cmap=cmap, vmin=0.0, vmax=mat.max(), aspect="equal")
    ax_hm.spines["top"].set_visible(False)
    ax_hm.spines["right"].set_visible(False)
    ax_hm.set_xticks(np.arange(k) - 0.5, minor=True)
    ax_hm.set_yticks(np.arange(k) - 0.5, minor=True)
    ax_hm.grid(which="minor", color=tok["bg"], lw=1.8)
    ax_hm.tick_params(which="minor", bottom=False, left=False)

    for i in range(k):
        for j in range(i + 1):
            v = mat[i, j]
            rgba = cmap(v / mat.max())
            lum = 0.299 * rgba[0] + 0.587 * rgba[1] + 0.114 * rgba[2]
            fg = "#FFFFFF" if lum < 0.58 else tok["ink_primary"]
            ax_hm.text(
                j, i, f"{v:.2f}", ha="center", va="center",
                fontsize=7.6, fontweight="bold" if (i == j or v >= 0.12) else "normal",
                color=fg, fontfamily="monospace",
            )

    ax_hm.set_xticks(range(k))
    ax_hm.set_xticklabels(features, rotation=38, ha="right", fontsize=7.6)
    ax_hm.set_yticks(range(k))
    ax_hm.set_yticklabels(features, fontsize=7.8, fontweight="bold")
    ax_hm.tick_params(length=0, pad=4)
    ax_hm.set_title("SHAP 主效应（对角）与交互强度矩阵", loc="left", fontsize=9.2, pad=8)
    vc.add_panel_label(ax_hm, "a", ctx, x=-0.22, y=1.04)

    # Nest horizontal colorbar cleanly inside the empty upper-right triangle (zero Panel b collision!)
    cax = ax_hm.inset_axes([0.52, 0.78, 0.44, 0.055])
    cb = fig.colorbar(im, cax=cax, orientation="horizontal")
    cb.outline.set_visible(False)
    cb.set_ticks([0.0, 0.2, 0.4])
    cb.ax.tick_params(labelsize=7.0, length=2, pad=2)
    cb.ax.set_title("Mean |SHAP|", fontsize=7.4, pad=4, color=tok["ink_secondary"])

    # Panel b: Top-8 pairwise interaction bar chart (same unified blue_teal gradient!)
    vc.style_sci_axes(ax_bar, ctx, grid_axis="x")
    y_pos = np.arange(len(top_pairs))
    p_vals = np.array([v for _, v in top_pairs])
    p_names = [nm for nm, _ in top_pairs]
    b_cols = vc.sequential_bar_colors(p_vals, ctx, gradient=GRADIENT, low=0.18, high=0.98)
    ax_bar.barh(y_pos, p_vals, height=0.62, color=b_cols, edgecolor="none", zorder=3)
    for yi, v in zip(y_pos, p_vals):
        ax_bar.text(v + 0.005, yi, f"{v:.2f}", va="center", ha="left", fontsize=7.8, fontweight="bold" if v >= 0.13 else "normal", color=tok["ink_primary"])
    ax_bar.set_yticks(y_pos)
    ax_bar.set_yticklabels(p_names, fontsize=7.8)
    ax_bar.set_xlim(0, p_vals.max() * 1.22)
    ax_bar.set_xlabel("成对交互贡献 Mean |SHAP$_{ij}$|")
    ax_bar.set_title("Top 8 强交互特征对排序", loc="left", fontsize=9.2, pad=8)
    vc.add_panel_label(ax_bar, "b", ctx, x=-0.34, y=1.04)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "ml10_shap_interaction_matrix"
    print(build_figure(out))
