#!/usr/bin/env python3
"""
ml9_2d_pdp_interaction_contour.py — 2D Partial Dependence (PDP) Interaction Contour & Marginal Rugs.
Pure Scikit-Learn + Matplotlib (zero exotic deps). Shows joint nonlinear threshold effects of two features.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.gridspec as gridspec
import matplotlib.pyplot as plt
import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.inspection import partial_dependence
import viz_core as vc

PALETTE = "contrast_vivid"
GRADIENT = "blue_teal"
SKIN = "white"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.8)
    C, tok = ctx["colors"], ctx["tokens"]

    rng = np.random.default_rng(2026)
    n = 900
    x1 = rng.uniform(1.0, 10.0, n)   # 研发投入强度 (%)
    x2 = rng.uniform(15.0, 85.0, n)  # 数字化渗透率 (%)
    x3 = rng.normal(0, 1, n)
    # Nonlinear synergy interaction: strong boost when x1 > 4.5 AND x2 > 50
    y = (
        42.0
        + 3.2 * np.log1p(x1)
        + 0.22 * x2
        + 18.5 / (1.0 + np.exp(-1.1 * (x1 - 4.8))) * (1.0 / (1.0 + np.exp(-0.12 * (x2 - 52.0))))
        - 1.8 * x3
        + rng.normal(0, 2.2, n)
    )
    X = np.column_stack([x1, x2, x3])
    model = GradientBoostingRegressor(n_estimators=140, max_depth=3, learning_rate=0.07, random_state=42)
    model.fit(X, y)

    pd_res = partial_dependence(model, X, features=[(0, 1)], grid_resolution=36, kind="average")
    Z = pd_res["average"][0].T  # shape (len(g1), len(g0)) -> meshgrid(g0, g1)
    g0, g1 = pd_res["grid_values"][0], pd_res["grid_values"][1]
    XX, YY = np.meshgrid(g0, g1)

    fig = plt.figure(figsize=vc.journal_figsize("nature", "double", height_ratio=0.58, scale=1.12))
    gs = gridspec.GridSpec(
        2, 3, figure=fig,
        width_ratios=[4.2, 0.85, 0.24],
        height_ratios=[0.85, 4.2],
        wspace=0.08, hspace=0.08,
    )
    ax_top = fig.add_subplot(gs[0, 0])
    ax_main = fig.add_subplot(gs[1, 0], sharex=ax_top)
    ax_right = fig.add_subplot(gs[1, 1], sharey=ax_main)
    cax = fig.add_subplot(gs[1, 2])

    cmap = vc.get_gradient_cmap(GRADIENT)
    levels = np.linspace(Z.min(), Z.max(), 13)
    cf = ax_main.contourf(XX, YY, Z, levels=levels, cmap=cmap, alpha=0.92, zorder=1)
    cs = ax_main.contour(XX, YY, Z, levels=levels[::2], colors="#FFFFFF", linewidths=0.85, alpha=0.75, zorder=2)
    clbls = ax_main.clabel(cs, inline=True, fmt="%.1f", fontsize=7.4, inline_spacing=4)
    for t in clbls:
        t.set_fontweight("bold")
        t.set_color("#161B22")
    vc.apply_text_halo(clbls, ctx, linewidth=2.2)

    # Mark nonlinear synergy threshold crosshair
    ax_main.axvline(4.8, color=C[1], lw=1.1, ls="--", alpha=0.9, zorder=3)
    ax_main.axhline(52.0, color=C[1], lw=1.1, ls="--", alpha=0.9, zorder=3)
    ax_main.scatter([4.8], [52.0], s=48, color=C[1], edgecolors="white", lw=1.1, zorder=5)
    t_note = ax_main.text(
        5.15, 55.5, "协同跃升阈值\n(4.8%, 52%)",
        fontsize=7.8, fontweight="bold", color=tok["ink_primary"], ha="left", va="bottom", zorder=6,
    )
    vc.apply_text_halo([t_note], ctx, linewidth=2.6)

    # Subtle sample decile rugs along bottom & left edges
    ax_main.plot(np.percentile(x1, np.linspace(5, 95, 19)), np.full(19, g1.min() + 0.8),
                 "|", color=tok["ink_primary"], markersize=4.5, alpha=0.55, zorder=4)
    ax_main.plot(np.full(19, g0.min() + 0.12), np.percentile(x2, np.linspace(5, 95, 19)),
                 "_", color=tok["ink_primary"], markersize=4.5, alpha=0.55, zorder=4)

    vc.style_sci_axes(ax_main, ctx, grid_axis="none")
    ax_main.set_xlabel("研发投入强度 (%)")
    ax_main.set_ylabel("数字化渗透率 (%)")

    # Top marginal 1D PDP for x1
    p1 = partial_dependence(model, X, features=[0], grid_resolution=40)["average"][0]
    g1_1d = partial_dependence(model, X, features=[0], grid_resolution=40)["grid_values"][0]
    vc.style_sci_axes(ax_top, ctx, grid_axis="y")
    ax_top.plot(g1_1d, p1, color=C[0], lw=1.8)
    ax_top.fill_between(g1_1d, p1.min() - 0.5, p1, color=C[0], alpha=0.14)
    ax_top.tick_params(axis="x", labelbottom=False, length=0)
    ax_top.set_ylabel("边际效应", fontsize=7.6)
    ax_top.set_title("双变量二维偏依赖交互曲面（2D PDP + 边际主效应）", loc="left", fontsize=9.8, pad=6)

    # Right marginal 1D PDP for x2
    p2 = partial_dependence(model, X, features=[1], grid_resolution=40)["average"][0]
    g2_1d = partial_dependence(model, X, features=[1], grid_resolution=40)["grid_values"][0]
    vc.style_sci_axes(ax_right, ctx, grid_axis="x")
    ax_right.plot(p2, g2_1d, color=C[2], lw=1.8)
    ax_right.fill_betweenx(g2_1d, p2.min() - 0.5, p2, color=C[2], alpha=0.14)
    ax_right.tick_params(axis="y", labelleft=False, length=0)
    ax_right.set_xlabel("边际效应", fontsize=7.6)

    cb = fig.colorbar(cf, cax=cax)
    cb.outline.set_visible(False)
    cb.set_label("预测综合绩效得分 (PDP)", fontsize=8.2, color=tok["ink_primary"])

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "ml9_2d_pdp_interaction_contour"
    print(build_figure(out))
