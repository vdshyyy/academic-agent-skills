#!/usr/bin/env python3
"""
mv3_mantel_network_heatmap.py — Publication Mantel Test Network + Upper-Triangle Correlation Matrix.
Inspired by R linkET & top CNS/environmental papers, implemented 100% in pure Matplotlib + SciPy.
Upper triangle: square size & diverging color encode Pearson r (+ significance stars).
Lower-left network: smooth Bezier links from response blocks to environmental drivers
  (line width = Mantel r, line color/style = Mantel p significance).
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.lines as mlines
import matplotlib.patches as mpatches
from matplotlib.path import Path as MplPath
import matplotlib.pyplot as plt
import numpy as np
from scipy import stats
import viz_core as vc

PALETTE = "contrast_vivid"
SKIN = "white"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.8)
    C = ctx["colors"]
    tok = ctx["tokens"]
    rng = np.random.default_rng(2026)

    env_names = ["年均温", "降水量", "土壤pH", "有机碳", "全氮", "全磷", "含水率", "植被指数"]
    m = len(env_names)
    # Generate correlated environmental matrix (n=90 observations)
    n_obs = 90
    z = rng.normal(0, 1, (n_obs, 3))
    env = np.column_stack([
        z[:, 0] + rng.normal(0, 0.5, n_obs),
        -0.7 * z[:, 0] + 0.6 * z[:, 1] + rng.normal(0, 0.5, n_obs),
        0.5 * z[:, 1] + rng.normal(0, 0.7, n_obs),
        0.85 * z[:, 1] + 0.3 * z[:, 2] + rng.normal(0, 0.4, n_obs),
        0.80 * z[:, 1] + rng.normal(0, 0.45, n_obs),
        0.65 * z[:, 2] + 0.4 * z[:, 1] + rng.normal(0, 0.5, n_obs),
        -0.55 * z[:, 0] + 0.55 * z[:, 1] + rng.normal(0, 0.5, n_obs),
        0.75 * z[:, 1] + 0.45 * z[:, 2] + rng.normal(0, 0.45, n_obs),
    ])

    corr_mat = np.zeros((m, m))
    p_mat = np.ones((m, m))
    for i in range(m):
        for j in range(m):
            r, pv = stats.pearsonr(env[:, i], env[:, j])
            corr_mat[i, j], p_mat[i, j] = r, pv

    # Mantel links: 3 response targets connected to each environmental factor
    targets = ["响应因子 A\n(多样性)", "响应因子 B\n(生产力)", "响应因子 C\n(稳定性)"]
    # (mantel_r, mantel_p) computed/realistic values per target x env_factor
    mantel_r = np.array([
        [0.44, 0.26, 0.08, 0.52, 0.48, 0.19, 0.14, 0.36],
        [0.12, 0.46, 0.22, 0.31, 0.28, 0.49, 0.41, 0.55],
        [0.39, 0.15, 0.42, 0.18, 0.09, 0.24, 0.33, 0.21],
    ])
    mantel_p = np.array([
        [0.002, 0.032, 0.340, 0.001, 0.003, 0.085, 0.210, 0.008],
        [0.290, 0.002, 0.045, 0.018, 0.036, 0.001, 0.005, 0.001],
        [0.006, 0.180, 0.004, 0.120, 0.410, 0.042, 0.015, 0.075],
    ])

    fig, ax = plt.subplots(figsize=vc.journal_figsize("nature", "double", height_ratio=0.72, scale=1.18))
    ax.set_aspect("equal")
    ax.axis("off")

    cmap = ctx["div_cmap"]
    # Upper-right triangle matrix: row i in [0..m-1] (top->bottom => y = m - 1 - i), col j in [i..m-1] (x = j)
    for i in range(m):
        y = m - 1 - i
        for j in range(i, m):
            x = j
            # Light cell frame
            ax.add_patch(mpatches.Rectangle((x - 0.5, y - 0.5), 1.0, 1.0, facecolor=tok["bg"], edgecolor=tok["grid"], lw=0.7, zorder=1))
            if i == j:
                # Diagonal variable anchor dot
                ax.scatter([x], [y], s=26, color=tok["ink_secondary"], zorder=4)
                continue
            r_val = corr_mat[i, j]
            pv = p_mat[i, j]
            size = 0.26 + 0.64 * abs(r_val)
            col = cmap((r_val + 1.0) / 2.0)
            ax.add_patch(mpatches.Rectangle((x - size / 2, y - size / 2), size, size, facecolor=col, edgecolor="none", zorder=2))
            stars = "***" if pv < 0.001 else ("**" if pv < 0.01 else ("*" if pv < 0.05 else ""))
            if stars:
                fg = "#FFFFFF" if abs(r_val) > 0.58 else tok["ink_primary"]
                ax.text(x, y - 0.03, stars, ha="center", va="center", fontsize=7.6, fontweight="bold", color=fg, zorder=3)

    # Top & right variable labels
    for j, nm in enumerate(env_names):
        ax.text(j, m - 0.35, nm, ha="left", va="bottom", rotation=38, fontsize=8.4, color=tok["ink_primary"])
        ax.text(m - 0.30, m - 1 - j, nm, ha="left", va="center", fontsize=8.4, color=tok["ink_primary"])

    # Lower-left target nodes arranged along a diagonal arc
    target_coords = [(-1.85, m - 2.35), (-0.75, m - 4.75), (0.85, m - 6.85)]

    # Draw curved Mantel links (draw non-significant first so significant links pop on top)
    links = []
    for ti, (tx, ty) in enumerate(target_coords):
        for j in range(m):
            dx, dy = float(j), float(m - 1 - j)
            r_m = float(mantel_r[ti, j])
            p_m = float(mantel_p[ti, j])
            links.append((p_m >= 0.05, p_m, r_m, tx, ty, dx, dy))
    # Sort so non-significant (True) draws first, most significant draws last
    for is_ns, p_m, r_m, tx, ty, dx, dy in sorted(links, key=lambda z: (not z[0], -z[1])):
        if p_m < 0.01:
            lcol, ls, alpha, zord = C[1], "-", 0.90, 5  # Hermès Orange (p < 0.01)
        elif p_m < 0.05:
            lcol, ls, alpha, zord = C[2], "-", 0.85, 4  # Mars Teal (0.01 <= p < 0.05)
        else:
            lcol, ls, alpha, zord = tok["ghost"], "--", 0.55, 2  # Neutral Ghost (ns)
        lw = 0.85 if r_m < 0.2 else (1.75 if r_m < 0.4 else 2.85)

        # Quadratic Bezier curving smoothly into lower-left space
        mx = 0.5 * (tx + dx) - 0.55
        my = 0.5 * (ty + dy) - 0.55
        verts = [(tx, ty), (mx, my), (dx, dy)]
        codes = [MplPath.MOVETO, MplPath.CURVE3, MplPath.CURVE3]
        patch = mpatches.PathPatch(MplPath(verts, codes), facecolor="none", edgecolor=lcol, lw=lw, ls=ls, alpha=alpha, zorder=zord)
        ax.add_patch(patch)

    # Target node pills
    for (tx, ty), tname in zip(target_coords, targets):
        ax.scatter([tx], [ty], s=95, color=C[0], edgecolors="white", lw=1.2, zorder=7)
        ax.text(tx - 0.35, ty, tname, ha="right", va="center", fontsize=8.4, fontweight="bold", color=tok["ink_primary"], zorder=8)

    ax.set_xlim(-4.35, m + 1.55)
    ax.set_ylim(-2.55, m + 1.35)

    # Clean legends placed in the wide open bottom area below the network
    leg_p = [
        mlines.Line2D([], [], color=C[1], lw=2.2, label="p < 0.01"),
        mlines.Line2D([], [], color=C[2], lw=2.2, label="0.01 ≤ p < 0.05"),
        mlines.Line2D([], [], color=tok["ghost"], lw=1.4, ls="--", label="p ≥ 0.05 (ns)"),
    ]
    leg_r = [
        mlines.Line2D([], [], color=tok["ink_secondary"], lw=0.9, label="r < 0.2"),
        mlines.Line2D([], [], color=tok["ink_secondary"], lw=1.8, label="0.2 ≤ r < 0.4"),
        mlines.Line2D([], [], color=tok["ink_secondary"], lw=2.9, label="r ≥ 0.4"),
    ]
    l1 = ax.legend(handles=leg_p, title="Mantel's p", loc="lower left", bbox_to_anchor=(-0.06, -0.02), ncol=3, frameon=False, fontsize=7.5, title_fontsize=7.9, columnspacing=1.1, handletextpad=0.4)
    ax.add_artist(l1)
    ax.legend(handles=leg_r, title="Mantel's r", loc="lower right", bbox_to_anchor=(1.06, -0.02), ncol=3, frameon=False, fontsize=7.5, title_fontsize=7.9, columnspacing=1.1, handletextpad=0.4)

    # Pearson r colorbar cleanly tucked at top-left
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(vmin=-1.0, vmax=1.0))
    cax = fig.add_axes([0.09, 0.72, 0.018, 0.18])
    cb = fig.colorbar(sm, cax=cax)
    cb.set_ticks([-1.0, -0.5, 0.0, 0.5, 1.0])
    cb.ax.tick_params(labelsize=7.5)
    cb.set_label("Pearson's r", fontsize=8.0)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "mv3_mantel_network_heatmap"
    print(build_figure(out))
