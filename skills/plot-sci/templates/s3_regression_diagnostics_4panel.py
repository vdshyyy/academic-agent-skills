#!/usr/bin/env python3
"""
s3_regression_diagnostics_4panel.py — Classical 4-Panel OLS Regression Diagnostics.
(a) Residuals vs Fitted + LOWESS smooth
(b) Normal Q-Q Plot with 95% confidence envelope
(c) Scale-Location (Homoscedasticity check)
(d) Residuals vs Leverage with Cook's Distance contours (D = 0.5, 1.0)
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.pyplot as plt
import numpy as np
import statsmodels.api as sm
from statsmodels.nonparametric.smoothers_lowess import lowess
from scipy import stats
import viz_core as vc

PALETTE = "contrast_vivid"
SKIN = "white"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.8)
    C = ctx["colors"]
    tok = ctx["tokens"]
    rng = np.random.default_rng(108)

    n = 90
    x1 = rng.normal(10, 2.5, n)
    x2 = rng.uniform(0, 5, n)
    y = 3.5 + 1.8 * x1 - 0.9 * x2 + rng.normal(0, 2.1, n)
    # Inject 2 clear influential observations to showcase Cook's D detection
    x1[12], y[12] = 18.8, 25.5
    x1[57], y[57] = 17.9, 44.2

    X = sm.add_constant(np.column_stack([x1, x2]))
    model = sm.OLS(y, X).fit()
    infl = model.get_influence()

    fitted = model.fittedvalues
    resid = model.resid
    std_resid = infl.resid_studentized_internal
    leverage = infl.hat_matrix_diag
    cooks_d = infl.cooks_distance[0]
    p_params = X.shape[1]
    top_idx = np.argsort(cooks_d)[-3:][::-1]

    fig, axes = plt.subplots(2, 2, figsize=vc.journal_figsize("nature", "double", height_ratio=0.78, scale=1.18))
    fig.subplots_adjust(hspace=0.36, wspace=0.28)

    # ---- a: Residuals vs Fitted ----
    ax = axes[0, 0]
    vc.style_sci_axes(ax, ctx, grid_axis="both")
    ax.axhline(0, color=tok["ink_muted"], ls="--", lw=0.9)
    ax.scatter(fitted, resid, s=22, color=C[0], alpha=0.72, edgecolors="white", lw=0.35)
    sm_curve = lowess(resid, fitted, frac=0.65)
    ax.plot(sm_curve[:, 0], sm_curve[:, 1], color=C[1], lw=1.7, label="LOWESS 平滑")
    for idx in top_idx[:2]:
        ax.annotate(f"#{idx}", (fitted[idx], resid[idx]), xytext=(5, 4), textcoords="offset points", fontsize=7.6, color=C[3], fontweight="bold")
    ax.set_xlabel("拟合值 $\\hat{y}$")
    ax.set_ylabel("残差 $e_i$")
    ax.legend(loc="lower left", frameon=False)
    vc.add_panel_label(ax, "a", ctx, x=-0.14, y=1.05)

    # ---- b: Normal Q-Q Plot ----
    ax = axes[0, 1]
    vc.style_sci_axes(ax, ctx, grid_axis="both")
    order = np.argsort(std_resid)
    sr_sorted = std_resid[order]
    theo_q = stats.norm.ppf((np.arange(1, n + 1) - 0.5) / n)
    # 95% pointwise envelope
    se_q = np.sqrt((stats.norm.cdf(theo_q) * (1 - stats.norm.cdf(theo_q))) / n) / stats.norm.pdf(theo_q)
    ax.fill_between(theo_q, theo_q - 1.96 * se_q, theo_q + 1.96 * se_q, color=C[0], alpha=0.12, lw=0)
    ax.plot([theo_q.min(), theo_q.max()], [theo_q.min(), theo_q.max()], color=C[1], ls="--", lw=1.2)
    ax.scatter(theo_q, sr_sorted, s=22, color=C[0], alpha=0.76, edgecolors="white", lw=0.35)
    sw_stat, sw_p = stats.shapiro(resid)
    sw_p_txt = "$p < 0.001$" if sw_p < 0.001 else f"$p = {sw_p:.3f}$"
    ax.text(0.05, 0.93, f"Shapiro-Wilk $W = {sw_stat:.3f}$\n{sw_p_txt}", transform=ax.transAxes, fontsize=7.8, color=tok["ink_secondary"], va="top")
    ax.set_xlabel("理论正态分位数")
    ax.set_ylabel("标准化残差")
    vc.add_panel_label(ax, "b", ctx, x=-0.14, y=1.05)

    # ---- c: Scale-Location ----
    ax = axes[1, 0]
    vc.style_sci_axes(ax, ctx, grid_axis="both")
    sqrt_sr = np.sqrt(np.abs(std_resid))
    ax.scatter(fitted, sqrt_sr, s=22, color=C[2], alpha=0.74, edgecolors="white", lw=0.35)
    sm_sl = lowess(sqrt_sr, fitted, frac=0.65)
    ax.plot(sm_sl[:, 0], sm_sl[:, 1], color=C[1], lw=1.7, label="方差趋势线")
    ax.set_xlabel("拟合值 $\\hat{y}$")
    ax.set_ylabel("标准化残差平方根 $\\sqrt{|e_{\\mathrm{std}}|}$")
    ax.legend(loc="upper left", frameon=False)
    vc.add_panel_label(ax, "c", ctx, x=-0.14, y=1.05)

    # ---- d: Residuals vs Leverage + Cook's D ----
    ax = axes[1, 1]
    vc.style_sci_axes(ax, ctx, grid_axis="both")
    ax.axhline(0, color=tok["ink_muted"], ls=":", lw=0.85)
    ax.axvline(2 * p_params / n, color=tok["ink_muted"], ls=":", lw=0.85)
    hi_mask = cooks_d > 0.5
    ax.scatter(leverage[~hi_mask], std_resid[~hi_mask], s=22, color=C[0], alpha=0.72, edgecolors="white", lw=0.35, label="常规样本")
    if hi_mask.any():
        ax.scatter(leverage[hi_mask], std_resid[hi_mask], s=36, color=C[3], marker="D", edgecolors="white", lw=0.5, zorder=4, label="强影响点 ($D > 0.5$)")

    # Cook's D contour curves
    h_grid = np.linspace(0.015, max(leverage.max() * 1.12, 0.22), 200)
    ylim_cur = max(abs(std_resid.min()), abs(std_resid.max())) * 1.18
    for d_val, ls_style, y_nudge in [(0.5, "--", -0.52), (1.0, "-.", 0.25)]:
        pos_c = np.sqrt(d_val * p_params * (1 - h_grid) / h_grid)
        ax.plot(h_grid, pos_c, color=C[3], ls=ls_style, lw=1.0, alpha=0.75)
        ax.plot(h_grid, -pos_c, color=C[3], ls=ls_style, lw=1.0, alpha=0.75)
        # Label contour cleanly at right edge if inside ylim
        y_end = np.sqrt(d_val * p_params * (1 - h_grid[-1]) / h_grid[-1])
        if y_end < ylim_cur * 0.92:
            ax.text(h_grid[-1] * 0.98, y_end + y_nudge, f"Cook's D={d_val}", fontsize=7.0, color=C[3], ha="right", va="center")

    for idx in top_idx[:2]:
        dy_off = -2 if std_resid[idx] > 0 else 6
        dx_off = 8 if std_resid[idx] > 0 else 6
        ax.annotate(f"#{idx} (D={cooks_d[idx]:.2f})", (leverage[idx], std_resid[idx]), xytext=(dx_off, dy_off), textcoords="offset points", fontsize=7.4, color=C[3], fontweight="bold")

    ax.set_xlim(0, h_grid[-1])
    ax.set_ylim(-ylim_cur, ylim_cur)
    ax.set_xlabel("杠杆值 (Leverage $h_{ii}$)")
    ax.set_ylabel("标准化残差")
    ax.legend(loc="upper left", frameon=False)
    vc.add_panel_label(ax, "d", ctx, x=-0.14, y=1.05)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "s3_regression_diagnostics_4panel"
    print(build_figure(out))
