#!/usr/bin/env python3
"""
ml3_regression_parity_residual.py — Observed vs Predicted Density Parity Plot with Top/Right Marginals & Residual Inset.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.gridspec as gridspec
import matplotlib.pyplot as plt
import numpy as np
from scipy import stats
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import viz_core as vc

PALETTE = "contrast_vivid"
SKIN = "white"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=9.0)
    C = ctx["colors"]
    tok = ctx["tokens"]
    rng = np.random.default_rng(2026)

    n = 260
    y_true = np.clip(rng.normal(58, 14, n), 18, 96)
    y_pred = 0.96 * y_true + 2.1 + rng.normal(0, 4.1, n)
    resid = y_pred - y_true

    r2 = r2_score(y_true, y_pred)
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    mae = float(mean_absolute_error(y_true, y_pred))
    mape = float(np.mean(np.abs(resid / y_true)) * 100)

    # Point KDE density coloring
    xy = np.vstack([y_true, y_pred])
    dens = stats.gaussian_kde(xy)(xy)
    order = np.argsort(dens)
    yt_s, yp_s, d_s = y_true[order], y_pred[order], dens[order]

    fig = plt.figure(figsize=vc.journal_figsize("nature", "1.5col", height_ratio=0.86, scale=1.22))
    gs = gridspec.GridSpec(2, 2, figure=fig, width_ratios=[4.2, 1.05], height_ratios=[1.05, 4.2], hspace=0.06, wspace=0.06)
    ax_top = fig.add_subplot(gs[0, 0])
    ax_main = fig.add_subplot(gs[1, 0], sharex=ax_top)
    ax_right = fig.add_subplot(gs[1, 1], sharey=ax_main)

    vc.style_sci_axes(ax_main, ctx, grid_axis="both")
    lo, hi = 12, 102
    x_line = np.linspace(lo, hi, 200)

    # ±10% error corridor + 1:1 line + OLS fit line
    ax_main.fill_between(x_line, x_line * 0.90, x_line * 1.10, color=tok["ghost"], alpha=0.28, lw=0, label="±10% 误差带")
    ax_main.plot([lo, hi], [lo, hi], color=tok["ink_secondary"], ls="--", lw=1.15, label="1:1 理想线")
    slope, intercept = np.polyfit(y_true, y_pred, 1)
    ax_main.plot(x_line, slope * x_line + intercept, color=C[1], lw=1.8, label=f"拟合线 (k={slope:.2f})")

    sc = ax_main.scatter(yt_s, yp_s, c=d_s, cmap=ctx["seq_cmap"], s=24, edgecolors="white", lw=0.25, zorder=3)
    ax_main.text(
        0.04, 0.95,
        f"$R^2 = {r2:.3f}$\nRMSE = {rmse:.2f}\nMAE = {mae:.2f}\nMAPE = {mape:.1f}%",
        transform=ax_main.transAxes, fontsize=8.3, color=tok["ink_primary"], va="top",
        bbox=dict(boxstyle="round,pad=0.35", facecolor=tok["bg"], edgecolor=tok["grid"], alpha=0.92, lw=0.8),
    )
    ax_main.set_xlim(lo, hi)
    ax_main.set_ylim(lo, hi)
    ax_main.set_xlabel("实测真实值 $y$")
    ax_main.set_ylabel("模型预测值 $\\hat{y}$")
    ax_main.legend(loc="lower right", frameon=False, fontsize=7.9)

    # Top marginal (true distribution)
    vc.style_sci_axes(ax_top, ctx, grid_axis=None)
    ax_top.spines["left"].set_visible(False)
    ax_top.spines["bottom"].set_visible(False)
    ax_top.tick_params(left=False, labelleft=False, bottom=False, labelbottom=False)
    ax_top.hist(y_true, bins=20, density=True, color=C[0], alpha=0.28, edgecolor="white", lw=0.4)
    gx = np.linspace(lo, hi, 180)
    ax_top.plot(gx, stats.gaussian_kde(y_true)(gx), color=C[0], lw=1.4)

    # Right marginal (predicted distribution)
    vc.style_sci_axes(ax_right, ctx, grid_axis=None)
    ax_right.spines["left"].set_visible(False)
    ax_right.spines["bottom"].set_visible(False)
    ax_right.tick_params(left=False, labelleft=False, bottom=False, labelbottom=False)
    ax_right.hist(y_pred, bins=20, density=True, orientation="horizontal", color=C[1], alpha=0.28, edgecolor="white", lw=0.4)
    ax_right.plot(stats.gaussian_kde(y_pred)(gx), gx, color=C[1], lw=1.4)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "ml3_regression_parity_residual"
    print(build_figure(out))
