#!/usr/bin/env python3
"""
s7_paired_estimation_plot.py — Gardner-Altman Paired Estimation Plot.
Left: paired before/after slope observations + mean ± SD.
Right: Bootstrap sampling distribution of paired mean difference (Delta) + 95% CI.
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
    rng = np.random.default_rng(99)

    n = 26
    before = rng.normal(61.0, 6.2, n)
    delta_true = rng.normal(8.4, 3.9, n)
    after = before + delta_true
    diffs = after - before

    mean_diff = float(diffs.mean())
    t_stat, p_val = stats.ttest_rel(after, before)
    cohens_dz = mean_diff / float(diffs.std(ddof=1))

    # 5,000 bootstrap resamples of paired mean difference
    boot_idx = rng.integers(0, n, size=(5000, n))
    boot_means = diffs[boot_idx].mean(axis=1)
    ci_lo, ci_hi = np.percentile(boot_means, [2.5, 97.5])

    fig = plt.figure(figsize=vc.journal_figsize("nature", "1.5col", height_ratio=0.68, scale=1.22))
    gs = gridspec.GridSpec(1, 2, figure=fig, width_ratios=[1.45, 1.0], wspace=0.28)
    ax_l = fig.add_subplot(gs[0])
    ax_r = fig.add_subplot(gs[1])

    # ---- Left: Paired before/after observations ----
    vc.style_sci_axes(ax_l, ctx, grid_axis="y")
    for b, a in zip(before, after):
        line_col = C[0] if a >= b else C[3]
        ax_l.plot([0, 1], [b, a], color=line_col, alpha=0.35, lw=1.0, zorder=2)

    ax_l.scatter(np.zeros(n), before, s=28, color=tok["ink_secondary"], edgecolors="white", lw=0.45, zorder=3)
    ax_l.scatter(np.ones(n), after, s=28, color=C[0], edgecolors="white", lw=0.45, zorder=3)

    # Offset summary mean ± SD bars cleanly outside observations
    ax_l.errorbar([-0.24], [before.mean()], yerr=[before.std(ddof=1)], fmt="o", color=tok["ink_primary"], lw=1.4, capsize=3, ms=5.2, zorder=4)
    ax_l.errorbar([1.24], [after.mean()], yerr=[after.std(ddof=1)], fmt="o", color=C[0], lw=1.4, capsize=3, ms=5.2, zorder=4)
    ax_l.axhline(before.mean(), color=tok["ink_muted"], ls=":", lw=0.85)

    ax_l.set_xticks([0, 1])
    ax_l.set_xticklabels([f"干预前\n(n={n})", f"干预后\n(n={n})"])
    ax_l.set_xlim(-0.48, 1.48)
    ax_l.set_ylabel("指标实测值")
    vc.add_panel_label(ax_l, "a", ctx, x=-0.16, y=1.05)

    # ---- Right: Bootstrap mean difference estimation ----
    vc.style_sci_axes(ax_r, ctx, grid_axis="y")
    kde = stats.gaussian_kde(boot_means)
    ys = np.linspace(boot_means.min() - 0.8, boot_means.max() + 0.8, 200)
    ds = kde(ys)
    ds = ds / ds.max() * 0.62

    ax_r.axhline(0, color=tok["ink_muted"], ls="--", lw=1.0)
    ax_r.fill_betweenx(ys, 0, ds, color=C[1], alpha=0.28, lw=0)
    ax_r.plot(ds, ys, color=C[1], lw=1.5)
    ax_r.plot([0, 0], [ci_lo, ci_hi], color=tok["ink_primary"], lw=2.4, zorder=4)
    ax_r.scatter([0], [mean_diff], s=46, color=C[1], edgecolors=tok["ink_primary"], lw=1.0, zorder=5)

    ax_r.text(
        0.04, ci_hi + 1.3,
        f"均值差 $\\Delta = {mean_diff:+.2f}$\n95% CI [{ci_lo:+.2f}, {ci_hi:+.2f}]\n$d_z = {cohens_dz:.2f}$, {vc.format_p_value(p_val, stars_only=False)}",
        fontsize=7.9, color=tok["ink_primary"], va="bottom",
    )
    ax_r.set_xlim(-0.18, 0.95)
    ax_r.set_ylim(min(-1.5, ci_lo - 2.0), max(ci_hi + 5.8, mean_diff + 6.5))
    ax_r.set_xticks([0])
    ax_r.set_xticklabels(["干预后 - 干预前\n(Bootstrap 5000次)"])
    ax_r.set_ylabel("配对均值差 $\\Delta$")
    vc.add_panel_label(ax_r, "b", ctx, x=-0.22, y=1.05)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "s7_paired_estimation_plot"
    print(build_figure(out))
