#!/usr/bin/env python3
"""
mv4_split_diagonal_corrmat.py — Dual-Encoding Split-Diagonal Correlation Matrix.
Upper triangle: diverging colored tiles with exact correlation coefficients.
Lower triangle: proportional bubbles with BH-FDR adjusted significance stars.
Diagonal: clean variable names.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
from scipy import stats
import viz_core as vc

PALETTE = "contrast_vivid"
SKIN = "white"


def bh_fdr(pvals: np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg FDR adjustment for a 1D array of p-values."""
    n = len(pvals)
    order = np.argsort(pvals)
    ranked = pvals[order]
    adj = np.minimum.accumulate((ranked * n / np.arange(1, n + 1))[::-1])[::-1]
    adj = np.clip(adj, 0.0, 1.0)
    out = np.empty_like(adj)
    out[order] = adj
    return out


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.8)
    tok = ctx["tokens"]
    rng = np.random.default_rng(88)

    names = ["经济增长", "研发强度", "数字基建", "人力资本", "能源效率", "碳排放率", "金融深度"]
    k = len(names)
    n = 110
    f1 = rng.normal(0, 1, n)
    f2 = rng.normal(0, 1, n)
    data = np.column_stack([
        f1 + rng.normal(0, 0.45, n),
        0.82 * f1 + 0.35 * f2 + rng.normal(0, 0.45, n),
        0.75 * f1 + 0.55 * f2 + rng.normal(0, 0.45, n),
        0.65 * f1 - 0.25 * f2 + rng.normal(0, 0.55, n),
        0.52 * f2 + 0.35 * f1 + rng.normal(0, 0.55, n),
        -0.78 * f1 - 0.30 * f2 + rng.normal(0, 0.50, n),
        0.48 * f1 + 0.62 * f2 + rng.normal(0, 0.55, n),
    ])

    r_mat = np.eye(k)
    p_raw, pairs = [], []
    for i in range(k):
        for j in range(i + 1, k):
            r, pv = stats.spearmanr(data[:, i], data[:, j])
            r_mat[i, j] = r_mat[j, i] = r
            p_raw.append(pv)
            pairs.append((i, j))
    p_adj_arr = bh_fdr(np.array(p_raw))
    p_adj = np.ones((k, k))
    for (i, j), pa in zip(pairs, p_adj_arr):
        p_adj[i, j] = p_adj[j, i] = pa

    fig, ax = plt.subplots(figsize=vc.journal_figsize("nature", "1.5col", height_ratio=0.92, scale=1.22))
    ax.set_aspect("equal")
    cmap = ctx["div_cmap"]

    for i in range(k):
        y = k - 1 - i
        for j in range(k):
            x = j
            ax.add_patch(mpatches.Rectangle((x - 0.5, y - 0.5), 1.0, 1.0, facecolor=tok["bg"], edgecolor=tok["grid"], lw=0.7))
            if i == j:
                ax.add_patch(mpatches.Rectangle((x - 0.5, y - 0.5), 1.0, 1.0, facecolor=tok["panel"], edgecolor=tok["grid"], lw=0.7))
                ax.text(x, y, names[i], ha="center", va="center", fontsize=8.0, fontweight="bold", color=tok["ink_primary"])
            elif j > i:
                # Upper triangle: tile + numeric r
                rv = r_mat[i, j]
                col = cmap((rv + 1.0) / 2.0)
                ax.add_patch(mpatches.Rectangle((x - 0.48, y - 0.48), 0.96, 0.96, facecolor=col, edgecolor="none"))
                fg = "#FFFFFF" if abs(rv) > 0.56 else tok["ink_primary"]
                ax.text(x, y, f"{rv:+.2f}", ha="center", va="center", fontsize=7.8, fontweight="bold" if abs(rv) > 0.5 else "normal", color=fg)
            else:
                # Lower triangle: bubble size = |r| + BH-FDR stars
                rv = r_mat[i, j]
                pa = p_adj[i, j]
                col = cmap((rv + 1.0) / 2.0)
                rad = 0.14 + 0.30 * abs(rv)
                ax.add_patch(mpatches.Circle((x, y), radius=rad, facecolor=col, edgecolor="white", lw=0.6))
                stars = "***" if pa < 0.001 else ("**" if pa < 0.01 else ("*" if pa < 0.05 else ""))
                if stars:
                    fg = "#FFFFFF" if abs(rv) > 0.56 else tok["ink_primary"]
                    ax.text(x, y - 0.02, stars, ha="center", va="center", fontsize=7.4, fontweight="bold", color=fg)

    ax.set_xlim(-0.52, k - 0.48)
    ax.set_ylim(-0.52, k - 0.48)
    ax.axis("off")

    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(vmin=-1.0, vmax=1.0))
    cbar = fig.colorbar(sm, ax=ax, fraction=0.042, pad=0.03)
    cbar.set_ticks([-1.0, -0.5, 0.0, 0.5, 1.0])
    cbar.ax.tick_params(labelsize=7.8)
    cbar.set_label("Spearman 相关系数 $\\rho$", fontsize=8.4)
    fig.text(0.14, 0.04, "上三角：相关系数色块与数值  |  下三角：气泡面积映射 |ρ|，星号为 BH-FDR 校正显著性 (* p<0.05, ** p<0.01, *** p<0.001)", fontsize=7.6, color=tok["ink_secondary"])

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "mv4_split_diagonal_corrmat"
    print(build_figure(out))
