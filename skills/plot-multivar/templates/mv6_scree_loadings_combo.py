#!/usr/bin/env python3
"""
mv6_scree_loadings_combo.py — Factor / PCA Scree Plot (with blue_teal Gradient Bars + Kaiser Rule)
paired with Component Loadings Diverging Heatmap.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.gridspec as gridspec
import matplotlib.pyplot as plt
import numpy as np
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler
import viz_core as vc

PALETTE = "contrast_vivid"
GRADIENT = "blue_teal"  # Locked single gradient: blue_teal / pomegranate / ink_gray / forest_gold
SKIN = "white"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.8)
    C = ctx["colors"]
    tok = ctx["tokens"]
    rng = np.random.default_rng(123)

    # 8 observed variables driven by 3 latent factors (n=180)
    var_names = ["研发投入", "专利产出", "数字基建", "绿电占比", "碳排强度", "单位能耗", "金融深度", "外贸开放"]
    n = 180
    f_tech = rng.normal(0, 1, n)
    f_green = rng.normal(0, 1, n)
    f_open = rng.normal(0, 1, n)
    X = np.column_stack([
        0.90 * f_tech + rng.normal(0, 0.35, n),
        0.86 * f_tech + 0.15 * f_open + rng.normal(0, 0.38, n),
        0.78 * f_tech + 0.32 * f_open + rng.normal(0, 0.42, n),
        0.88 * f_green + 0.18 * f_tech + rng.normal(0, 0.36, n),
        -0.85 * f_green + rng.normal(0, 0.38, n),
        -0.80 * f_green - 0.15 * f_tech + rng.normal(0, 0.44, n),
        0.84 * f_open + 0.20 * f_tech + rng.normal(0, 0.40, n),
        0.82 * f_open + rng.normal(0, 0.42, n),
    ])

    X_std = StandardScaler().fit_transform(X)
    pca = PCA().fit(X_std)
    eigvals = pca.explained_variance_
    evr = pca.explained_variance_ratio_ * 100
    cum_evr = np.cumsum(evr)
    n_comp = len(eigvals)
    pcs = np.arange(1, n_comp + 1)

    # Loadings for top 4 PCs: components_.T * sqrt(eigenvalues)
    k_show = 4
    loadings = pca.components_[:k_show].T * np.sqrt(eigvals[:k_show])

    fig = plt.figure(figsize=vc.journal_figsize("nature", "double", height_ratio=0.49, scale=1.22))
    gs = gridspec.GridSpec(1, 2, figure=fig, width_ratios=[1.15, 1.0], wspace=0.34)
    ax_sc = fig.add_subplot(gs[0])
    ax_ld = fig.add_subplot(gs[1])

    # ---- Panel a: Scree Plot (gradient bars + Kaiser=1 line + cumulative % labels) ----
    vc.style_sci_axes(ax_sc, ctx, grid_axis="y")
    bar_cols = vc.sequential_bar_colors(eigvals, ctx, gradient=GRADIENT, low=0.16, high=0.98)
    ax_sc.bar(pcs, eigvals, width=0.58, color=bar_cols, edgecolor="none", zorder=3)
    ax_sc.plot(pcs, eigvals, color=tok["ink_primary"], marker="o", ms=4.2, lw=1.3, zorder=4)
    ax_sc.axhline(1.0, color=C[3], ls="--", lw=1.1, zorder=2)
    ax_sc.text(n_comp + 0.35, 1.07, "Kaiser 阈值 (λ=1)", fontsize=7.6, color=C[3], ha="right", va="bottom")

    sc_texts = []
    for x, ev, ce in zip(pcs, eigvals, cum_evr):
        dx = 0.22 if x in (2, 3, 4) else 0.0
        dy = 0.16 if x not in (2, 3) else 0.22
        t = ax_sc.text(x + dx, ev + dy, f"{ev:.2f}\n({ce:.0f}%)", ha="center", va="bottom", fontsize=6.9, color=tok["ink_secondary"], zorder=6)
        sc_texts.append(t)
    vc.apply_text_halo(sc_texts, ctx, linewidth=2.4)

    ax_sc.set_xticks(pcs)
    ax_sc.set_xticklabels([f"PC{i}" for i in pcs])
    ax_sc.set_xlim(0.35, n_comp + 0.65)
    ax_sc.set_ylim(0, eigvals.max() * 1.28)
    ax_sc.set_xlabel("主成分序号（括号内为累计方差解释率）")
    ax_sc.set_ylabel("特征值 (Eigenvalue $\\lambda$)")
    vc.add_panel_label(ax_sc, "a", ctx, x=-0.14, y=1.05)

    # ---- Panel b: Top-4 PC Loadings Diverging Heatmap ----
    im = ax_ld.imshow(loadings, cmap=ctx["div_cmap"], vmin=-1.0, vmax=1.0, aspect="auto")
    for r in range(len(var_names)):
        for c_idx in range(k_show):
            lv = loadings[r, c_idx]
            fg = "#FFFFFF" if abs(lv) > 0.56 else tok["ink_primary"]
            ax_ld.text(c_idx, r, f"{lv:+.2f}", ha="center", va="center", fontsize=7.7, fontweight="bold" if abs(lv) >= 0.5 else "normal", color=fg)

    ax_ld.set_xticks(range(k_show))
    ax_ld.set_xticklabels([f"PC{i+1}\n({evr[i]:.1f}%)" for i in range(k_show)], fontsize=7.8)
    ax_ld.set_yticks(range(len(var_names)))
    ax_ld.set_yticklabels(var_names, fontsize=8.2)
    for sp in ax_ld.spines.values():
        sp.set_visible(True)
        sp.set_color(tok["grid"])
        sp.set_linewidth(0.75)
    cbar = fig.colorbar(im, ax=ax_ld, fraction=0.046, pad=0.04)
    cbar.set_ticks([-1.0, -0.5, 0.0, 0.5, 1.0])
    cbar.ax.tick_params(labelsize=7.5)
    cbar.set_label("主成分载荷系数", fontsize=8.0)
    vc.add_panel_label(ax_ld, "b", ctx, x=-0.22, y=1.05)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "mv6_scree_loadings_combo"
    print(build_figure(out))
