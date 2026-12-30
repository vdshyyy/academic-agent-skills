#!/usr/bin/env python3
"""
mv5_ternary_composition.py — Pure-Matplotlib Publication Ternary Composition Plot with 2D KDE Contours.
Zero external dependency (no mpltern required).
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.pyplot as plt
import numpy as np
from scipy import stats
import viz_core as vc

PALETTE = "contrast_vivid"
SKIN = "white"
H_TRI = np.sqrt(3.0) / 2.0


def ternary_to_xy(a: np.ndarray, b: np.ndarray, c: np.ndarray):
    """Map barycentric (a=bottom-left, b=bottom-right, c=top) summing to 1 into Cartesian (x, y)."""
    s = a + b + c
    b_n, c_n = b / s, c / s
    return b_n + 0.5 * c_n, H_TRI * c_n


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=9.0)
    C = ctx["colors"]
    mk = ctx["markers"]
    tok = ctx["tokens"]
    rng = np.random.default_rng(2026)

    # 3 regional clusters sampled from Dirichlet distributions (a=化石能源, b=储能调峰, c=清洁能源)
    clusters = [
        ("东部转型区", (2.5, 4.5, 11.0), 42),
        ("中部均衡区", (6.5, 5.5, 6.0), 42),
        ("西部传统区", (11.5, 3.0, 3.5), 42),
    ]

    fig, ax = plt.subplots(figsize=vc.journal_figsize("nature", "1.5col", height_ratio=0.88, scale=1.24))
    ax.set_aspect("equal")
    ax.axis("off")

    # Outer equilateral triangle
    tri_x = [0.0, 1.0, 0.5, 0.0]
    tri_y = [0.0, 0.0, H_TRI, 0.0]
    ax.fill(tri_x, tri_y, facecolor=tok["panel"], alpha=0.45, zorder=0)
    ax.plot(tri_x, tri_y, color=tok["spine"], lw=1.2, zorder=4)

    # 20%, 40%, 60%, 80% ternary gridlines & clean tick labels
    for frac in (0.2, 0.4, 0.6, 0.8):
        # Constant c (horizontal)
        x1, y1 = ternary_to_xy(1 - frac, 0, frac)
        x2, y2 = ternary_to_xy(0, 1 - frac, frac)
        ax.plot([x1, x2], [y1, y2], color=tok["grid"], ls="--", lw=0.75, zorder=1)
        ax.text(x1 - 0.025, y1, f"{int(frac * 100)}%", ha="right", va="center", fontsize=7.4, color=tok["ink_secondary"])

        # Constant b (parallel to left edge)
        x1, y1 = ternary_to_xy(1 - frac, frac, 0)
        x2, y2 = ternary_to_xy(0, frac, 1 - frac)
        ax.plot([x1, x2], [y1, y2], color=tok["grid"], ls="--", lw=0.75, zorder=1)
        ax.text(x1, y1 - 0.025, f"{int(frac * 100)}%", ha="center", va="top", fontsize=7.4, color=tok["ink_secondary"])

        # Constant a (parallel to right edge); put tick labels cleanly OUTSIDE the right edge (a=0)
        x1, y1 = ternary_to_xy(frac, 1 - frac, 0)
        x2, y2 = ternary_to_xy(frac, 0, 1 - frac)
        ax.plot([x1, x2], [y1, y2], color=tok["grid"], ls="--", lw=0.75, zorder=1)
        xr, yr = ternary_to_xy(0, frac, 1 - frac)
        ax.text(xr + 0.028, yr, f"{int(frac * 100)}%", ha="left", va="center", fontsize=7.4, color=tok["ink_secondary"])

    # Grid for inside-triangle KDE contour masking
    gx = np.linspace(0, 1, 140)
    gy = np.linspace(0, H_TRI, 140)
    XX, YY = np.meshgrid(gx, gy)
    inside_tri = (YY >= 0) & (YY <= H_TRI * 2 * XX) & (YY <= H_TRI * 2 * (1 - XX))

    for idx, (lbl, alpha_vec, n_pts) in enumerate(clusters):
        comp = rng.dirichlet(alpha_vec, size=n_pts)
        xs, ys = ternary_to_xy(comp[:, 0], comp[:, 1], comp[:, 2])
        col = C[idx]

        # 2D KDE 50% & 80% density contour inside triangle
        kde = stats.gaussian_kde(np.vstack([xs, ys]))
        zz = kde(np.vstack([XX.ravel(), YY.ravel()])).reshape(XX.shape)
        zz = np.where(inside_tri, zz, np.nan)
        z_max = float(np.nanmax(zz))
        ax.contour(XX, YY, zz, levels=[z_max * 0.28, z_max * 0.58], colors=[col], linewidths=[0.95, 1.35], linestyles=["--", "-"], alpha=0.82, zorder=3)
        ax.scatter(xs, ys, s=26, color=col, marker=mk[idx], alpha=0.82, edgecolors="white", lw=0.4, zorder=5, label=f"{lbl} (n={n_pts})")

    # Vertex axis labels
    ax.text(0.50, H_TRI + 0.055, "清洁能源占比 (%)", ha="center", va="bottom", fontsize=9.2, fontweight="bold", color=tok["ink_primary"])
    ax.text(-0.04, -0.065, "化石能源占比 (%)", ha="left", va="top", fontsize=9.2, fontweight="bold", color=tok["ink_primary"])
    ax.text(1.04, -0.065, "储能调峰占比 (%)", ha="right", va="top", fontsize=9.2, fontweight="bold", color=tok["ink_primary"])

    ax.set_xlim(-0.14, 1.14)
    ax.set_ylim(-0.14, H_TRI + 0.14)
    ax.legend(loc="upper left", bbox_to_anchor=(-0.02, 1.02), frameon=False, fontsize=8.0)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "mv5_ternary_composition"
    print(build_figure(out))
