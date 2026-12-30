#!/usr/bin/env python3
"""
s4_bland_altman_agreement.py — Bland-Altman Method Agreement Plot with 95% CI Bands & Marginal Density.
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
import viz_core as vc

PALETTE = "contrast_vivid"
SKIN = "white"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=9.2)
    C = ctx["colors"]
    tok = ctx["tokens"]
    rng = np.random.default_rng(42)

    n = 85
    m_ref = rng.uniform(60, 140, n)
    m_new = m_ref + rng.normal(1.25, 3.8, n)
    mean_vals = 0.5 * (m_ref + m_new)
    diff_vals = m_new - m_ref

    bias = float(np.mean(diff_vals))
    sd = float(np.std(diff_vals, ddof=1))
    upper_loa = bias + 1.96 * sd
    lower_loa = bias - 1.96 * sd
    t_crit = float(stats.t.ppf(0.975, df=n - 1))
    ci_bias = t_crit * sd / np.sqrt(n)
    ci_loa = t_crit * np.sqrt(3.0 * sd**2 / n)

    fig = plt.figure(figsize=vc.journal_figsize("nature", "1.5col", height_ratio=0.66, scale=1.25))
    gs = gridspec.GridSpec(1, 5, figure=fig, width_ratios=[4.2, 0.05, 0.05, 0.05, 1.0], wspace=0.08)
    ax = fig.add_subplot(gs[0, 0])
    ax_marg = fig.add_subplot(gs[0, 4], sharey=ax)

    vc.style_sci_axes(ax, ctx, grid_axis="both")
    x_min, x_max = mean_vals.min() - 4, mean_vals.max() + 18

    # 95% CI shaded bands for Bias and ±1.96 SD LoA
    ax.axhspan(bias - ci_bias, bias + ci_bias, color=C[0], alpha=0.12, lw=0)
    ax.axhspan(upper_loa - ci_loa, upper_loa + ci_loa, color=C[1], alpha=0.12, lw=0)
    ax.axhspan(lower_loa - ci_loa, lower_loa + ci_loa, color=C[1], alpha=0.12, lw=0)

    ax.axhline(0, color=tok["ink_muted"], ls=":", lw=0.9)
    ax.axhline(bias, color=C[0], lw=1.6)
    ax.axhline(upper_loa, color=C[1], ls="--", lw=1.4)
    ax.axhline(lower_loa, color=C[1], ls="--", lw=1.4)

    outside = (diff_vals > upper_loa) | (diff_vals < lower_loa)
    ax.scatter(mean_vals[~outside], diff_vals[~outside], s=26, color=C[0], alpha=0.78, edgecolors="white", lw=0.4, zorder=3)
    if outside.any():
        ax.scatter(mean_vals[outside], diff_vals[outside], s=32, color=C[3], marker="D", edgecolors="white", lw=0.45, zorder=4, label=f"界外点 ({outside.sum()}/{n})")

    # Direct right-aligned annotations
    ax.text(x_max - 1.0, upper_loa + 0.55, f"+1.96 SD: {upper_loa:+.2f}", ha="right", va="bottom", fontsize=8.0, color=C[1], fontweight="bold")
    ax.text(x_max - 1.0, bias + 0.55, f"均值差: {bias:+.2f}", ha="right", va="bottom", fontsize=8.0, color=C[0], fontweight="bold")
    ax.text(x_max - 1.0, lower_loa - 0.65, f"-1.96 SD: {lower_loa:+.2f}", ha="right", va="top", fontsize=8.0, color=C[1], fontweight="bold")

    ax.set_xlim(x_min, x_max)
    y_span = max(abs(upper_loa + ci_loa), abs(lower_loa - ci_loa), np.max(np.abs(diff_vals))) + 3.0
    ax.set_ylim(-y_span, y_span)
    ax.set_xlabel("两种方法测量均值 $(M_{\\mathrm{new}} + M_{\\mathrm{ref}}) / 2$")
    ax.set_ylabel("差值 $(M_{\\mathrm{new}} - M_{\\mathrm{ref}})$")
    if outside.any():
        ax.legend(loc="lower left", frameon=False)

    # Marginal density on right
    vc.style_sci_axes(ax_marg, ctx, grid_axis=None)
    ax_marg.spines["left"].set_visible(False)
    ax_marg.spines["bottom"].set_visible(False)
    ax_marg.tick_params(left=False, labelleft=False, bottom=False, labelbottom=False)
    kde = stats.gaussian_kde(diff_vals)
    ys = np.linspace(-y_span * 0.95, y_span * 0.95, 200)
    ds = kde(ys)
    ax_marg.fill_betweenx(ys, 0, ds, color=C[0], alpha=0.22, lw=0)
    ax_marg.plot(ds, ys, color=C[0], lw=1.3)
    ax_marg.axhline(bias, color=C[0], lw=1.2, alpha=0.8)
    ax_marg.axhline(upper_loa, color=C[1], ls="--", lw=1.0, alpha=0.8)
    ax_marg.axhline(lower_loa, color=C[1], ls="--", lw=1.0, alpha=0.8)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "s4_bland_altman_agreement"
    print(build_figure(out))
