#!/usr/bin/env python3
"""
mv2_clustermap_annotated.py — Publication Hierarchical Clustermap with Row/Col Dendrograms & Top Group Annotation Strip.
Pure SciPy + Matplotlib implementation (PyComplexHeatmap aesthetic, zero extra packages).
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
from scipy.cluster.hierarchy import dendrogram, linkage
import viz_core as vc

PALETTE = "contrast_vivid"
SKIN = "white"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.6)
    C = ctx["colors"]
    tok = ctx["tokens"]
    rng = np.random.default_rng(2026)

    # 10 features (rows) x 18 samples (cols) across 3 latent clusters
    row_names = ["特征 F1", "特征 F2", "特征 F3", "特征 F4", "特征 F5", "特征 F6", "特征 F7", "特征 F8", "特征 F9", "特征 F10"]
    n_r, n_c = len(row_names), 18
    sample_groups = np.array([0] * 6 + [1] * 6 + [2] * 6)
    group_names = ["集群 A", "集群 B", "集群 C"]
    col_names = [f"S{i+1:02d}" for i in range(n_c)]

    mat = rng.normal(0, 0.55, size=(n_r, n_c))
    mat[0:3, 0:6] += 1.6
    mat[0:3, 12:18] -= 1.2
    mat[3:6, 6:12] += 1.5
    mat[6:10, 12:18] += 1.6
    mat[6:10, 0:6] -= 1.3
    # Row-wise Z-score standardization
    mat = (mat - mat.mean(axis=1, keepdims=True)) / mat.std(axis=1, keepdims=True)

    row_link = linkage(mat, method="ward")
    col_link = linkage(mat.T, method="ward")

    fig = plt.figure(figsize=vc.journal_figsize("nature", "double", height_ratio=0.60, scale=1.18))
    gs = gridspec.GridSpec(
        3, 3, figure=fig,
        width_ratios=[1.1, 6.2, 0.28],
        height_ratios=[1.15, 0.34, 4.6],
        hspace=0.05, wspace=0.05,
    )
    ax_col_den = fig.add_subplot(gs[0, 1])
    ax_grp_bar = fig.add_subplot(gs[1, 1])
    ax_row_den = fig.add_subplot(gs[2, 0])
    ax_heat = fig.add_subplot(gs[2, 1])
    ax_cbar = fig.add_subplot(gs[2, 2])

    # Compute & plot dendrograms with clean monochrome ink
    col_d = dendrogram(col_link, ax=ax_col_den, orientation="top", no_labels=True, link_color_func=lambda k: tok["ink_secondary"])
    row_d = dendrogram(row_link, ax=ax_row_den, orientation="left", no_labels=True, link_color_func=lambda k: tok["ink_secondary"])
    for ad in (ax_col_den, ax_row_den):
        ad.axis("off")

    col_ord = col_d["leaves"]
    row_ord = row_d["leaves"][::-1]  # align top-down with left dendrogram
    mat_ord = mat[np.ix_(row_ord, col_ord)]
    grp_ord = sample_groups[col_ord]

    # Top sample group color annotation bar
    for j, g in enumerate(grp_ord):
        ax_grp_bar.add_patch(mpatches.Rectangle((j, 0), 1, 1, facecolor=C[g], edgecolor="white", lw=0.7))
    ax_grp_bar.set_xlim(0, n_c)
    ax_grp_bar.set_ylim(0, 1)
    ax_grp_bar.axis("off")

    # Main diverging heatmap
    vmax = float(np.percentile(np.abs(mat_ord), 98))
    vmax = max(2.0, round(vmax, 1))
    im = ax_heat.imshow(mat_ord, cmap=ctx["div_cmap"], vmin=-vmax, vmax=vmax, aspect="auto")
    ax_heat.set_xticks(np.arange(n_c))
    ax_heat.set_xticklabels([col_names[j] for j in col_ord], rotation=45, ha="right", fontsize=7.6)
    ax_heat.set_yticks(np.arange(n_r))
    ax_heat.set_yticklabels([row_names[i] for i in row_ord], fontsize=8.0)
    ax_heat.yaxis.tick_right()
    ax_heat.tick_params(top=False, left=False, right=False)
    for sp in ax_heat.spines.values():
        sp.set_visible(True)
        sp.set_color(tok["grid"])
        sp.set_linewidth(0.7)

    # Subtle cell gridlines
    ax_heat.set_xticks(np.arange(-0.5, n_c, 1), minor=True)
    ax_heat.set_yticks(np.arange(-0.5, n_r, 1), minor=True)
    ax_heat.grid(which="minor", color="white", lw=0.65)
    ax_heat.tick_params(which="minor", bottom=False, left=False, right=False)

    # Move colorbar slightly right to leave room for right y-tick labels
    pos_cb = ax_cbar.get_position()
    ax_cbar.set_position([pos_cb.x0 + 0.085, pos_cb.y0, pos_cb.width, pos_cb.height])
    cbar = fig.colorbar(im, cax=ax_cbar)
    cbar.ax.tick_params(labelsize=7.6)
    cbar.set_label("行标准化 Z-score", fontsize=8.2)

    # Group legend cleanly placed in top-left blank corner
    handles = [mpatches.Patch(facecolor=C[i], label=group_names[i]) for i in range(len(group_names))]
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.06, 0.91), frameon=False, fontsize=8.0, title="样本分组", title_fontsize=8.2)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "mv2_clustermap_annotated"
    print(build_figure(out))
