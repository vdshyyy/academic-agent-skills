#!/usr/bin/env python3
"""
mv9_pairs_corr_combo.py — Grouped Pairplot + Seamless Upper-Triangle Correlation Heatmap Combo.
Lower triangle: grouped scatter + OLS linear trend; Diagonal: grouped KDE; Upper triangle: correlation tiles + p stars.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
from scipy import stats
import viz_core as vc

PALETTE = "contrast_vivid"
SKIN = "white"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.4)
    C, tok, div_cmap = ctx["colors"], ctx["tokens"], ctx["div_cmap"]
    rng = np.random.default_rng(108)

    vars_cn = ["研发强度", "毛利率", "全要素生产率", "资产负债率", "出口占比"]
    groups = ["高技术制造", "中游装备", "传统基础"]
    k = len(vars_cn)

    # Generate correlated 3-group multivariate data (n=150)
    frames, g_arr = [], []
    shifts = [[0.9, 0.8, 0.8, -0.7, 0.6], [0.0, 0.0, 0.0, 0.0, 0.0], [-0.8, -0.7, -0.7, 0.8, -0.5]]
    for gi, sh in enumerate(shifts):
        m = 50
        z = rng.normal(0, 1, m)
        w = rng.normal(0, 1, m)
        blk = np.column_stack([
            sh[0] + 0.85 * z + rng.normal(0, 0.55, m),
            sh[1] + 0.72 * z + 0.25 * w + rng.normal(0, 0.55, m),
            sh[2] + 0.78 * z - 0.15 * w + rng.normal(0, 0.50, m),
            sh[3] - 0.65 * z + 0.35 * w + rng.normal(0, 0.60, m),
            sh[4] + 0.40 * z + 0.60 * w + rng.normal(0, 0.65, m),
        ])
        frames.append(blk)
        g_arr.extend([gi] * m)
    X = np.vstack(frames)
    g_arr = np.array(g_arr)

    fig, axes = plt.subplots(k, k, figsize=vc.journal_figsize("nature", "double", height_ratio=0.90, scale=1.15))
    fig.subplots_adjust(wspace=0.08, hspace=0.08, top=0.91, bottom=0.11)
    norm = mcolors.TwoSlopeNorm(vmin=-1.0, vcenter=0.0, vmax=1.0)

    # Precompute upper-triangle Pearson correlations and apply BH-FDR across unique pairs
    upper_pairs = [(i, j) for i in range(k) for j in range(i + 1, k)]
    raw_rp = {pair: stats.pearsonr(X[:, pair[1]], X[:, pair[0]]) for pair in upper_pairs}
    m_tests = len(upper_pairs)
    order_p = sorted(upper_pairs, key=lambda pr: float(raw_rp[pr][1]))
    p_adj_map: dict[tuple[int, int], float] = {}
    running_min = 1.0
    for rank_idx in range(m_tests - 1, -1, -1):
        pr = order_p[rank_idx]
        p_raw = float(raw_rp[pr][1])
        running_min = min(running_min, min(1.0, p_raw * m_tests / (rank_idx + 1)))
        p_adj_map[pr] = running_min

    for i in range(k):
        for j in range(k):
            ax = axes[i, j]
            if i == j:
                # Diagonal: grouped KDE density
                vc.style_sci_axes(ax, ctx, grid_axis="none")
                x_all = X[:, i]
                xg = np.linspace(x_all.min() - 0.4, x_all.max() + 0.4, 120)
                max_y = 0.0
                for gi in range(3):
                    vals = x_all[g_arr == gi]
                    kde = stats.gaussian_kde(vals, bw_method=0.45)
                    yg = kde(xg)
                    max_y = max(max_y, float(yg.max()))
                    ax.plot(xg, yg, color=C[gi], lw=1.35)
                    ax.fill_between(xg, 0, yg, color=C[gi], alpha=0.18)
                ax.set_ylim(0, max_y * 1.35)
                ax.set_yticks([])
                ax.spines["left"].set_visible(False)
                ax.text(0.5, 0.94, vars_cn[i], transform=ax.transAxes, ha="center", va="top",
                        fontsize=7.8, fontweight="bold", color=tok["ink_primary"])
            elif i > j:
                # Lower triangle: grouped scatter + overall OLS fit line
                vc.style_sci_axes(ax, ctx, grid_axis="none")
                xj, xi = X[:, j], X[:, i]
                for gi in range(3):
                    m = g_arr == gi
                    ax.scatter(xj[m], xi[m], s=11, color=C[gi], alpha=0.58, edgecolors="none", zorder=2)
                slope, intercept = np.polyfit(xj, xi, 1)
                xline = np.linspace(xj.min(), xj.max(), 40)
                ax.plot(xline, slope * xline + intercept, color=tok["ink_primary"], lw=1.1, ls="-", alpha=0.82, zorder=4)
            else:
                # Upper triangle: seamless correlation heatmap tile + BH-FDR adjusted stars
                r = float(raw_rp[(i, j)][0])
                p_adj = p_adj_map[(i, j)]
                rgba = div_cmap(norm(r))
                ax.set_facecolor(rgba)
                for sp in ax.spines.values():
                    sp.set_visible(True)
                    sp.set_color("#FFFFFF")
                    sp.set_linewidth(1.2)
                ax.set_xticks([]); ax.set_yticks([])
                lum = 0.299 * rgba[0] + 0.587 * rgba[1] + 0.114 * rgba[2]
                fg = "#FFFFFF" if lum < 0.56 else tok["ink_primary"]
                stars = "***" if p_adj < 0.001 else ("**" if p_adj < 0.01 else ("*" if p_adj < 0.05 else ""))
                ax.text(0.5, 0.56, f"{r:+.2f}", transform=ax.transAxes, ha="center", va="center",
                        fontsize=9.6, fontweight="bold", fontfamily="monospace", color=fg)
                if stars:
                    ax.text(0.5, 0.27, stars, transform=ax.transAxes, ha="center", va="center",
                            fontsize=8.4, fontweight="bold", color=fg)

            # Outer labels only (clean matrix edges)
            if i == k - 1:
                ax.set_xlabel(vars_cn[j], fontsize=8.0, fontweight="bold", labelpad=4)
                ax.tick_params(axis="x", labelsize=6.8)
            else:
                ax.tick_params(axis="x", labelbottom=False, length=0)
            if j == 0 and i > 0:
                ax.set_ylabel(vars_cn[i], fontsize=8.0, fontweight="bold", labelpad=4)
                ax.tick_params(axis="y", labelsize=6.8)
            elif j == 0 and i == 0:
                ax.set_ylabel(vars_cn[0], fontsize=8.0, fontweight="bold", labelpad=4)
            else:
                ax.tick_params(axis="y", labelleft=False, length=0)

    # Top centered legend + BH-FDR footnote
    handles = [plt.Line2D([0], [0], marker="o", color="none", markerfacecolor=C[gi], markersize=6.5, label=g) for gi, g in enumerate(groups)]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.985), ncol=3, frameon=False, fontsize=8.4)
    fig.text(
        0.5, 0.016,
        f"注：上三角为 Pearson r；显著性星号经 BH-FDR 多重检验校正（m = {m_tests} 组独立配对，* q<0.05, ** q<0.01, *** q<0.001）",
        ha="center", va="bottom", fontsize=7.6, color=tok["ink_secondary"],
    )

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "mv9_pairs_corr_combo"
    print(build_figure(out))
