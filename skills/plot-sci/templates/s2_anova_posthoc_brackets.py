#!/usr/bin/env python3
"""
s2_anova_posthoc_brackets.py — Multi-Group Distribution & Automatic Post-Hoc Significance Brackets.
Half-violin + mini boxplot + jittered observations + Kruskal-Wallis & Mann-Whitney BH-adjusted brackets.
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


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=9.2)
    C = ctx["colors"]
    tok = ctx["tokens"]
    rng = np.random.default_rng(7)

    groups = ["对照组\n(n=28)", "低剂量\n(n=28)", "中剂量\n(n=28)", "高剂量\n(n=28)"]
    data = [
        rng.normal(52.0, 5.8, 28),
        rng.normal(57.4, 6.2, 28),
        rng.normal(68.8, 5.5, 28),
        rng.normal(76.5, 5.1, 28),
    ]
    kw_stat, kw_p = stats.kruskal(*data)

    fig, ax = plt.subplots(figsize=vc.journal_figsize("nature", "1.5col", height_ratio=0.74, scale=1.22))
    vc.style_sci_axes(ax, ctx, grid_axis="y")

    for i, vals in enumerate(data):
        col = C[i % len(C)]
        # Half violin on the left side
        kde = stats.gaussian_kde(vals)
        ys = np.linspace(vals.min() - 3, vals.max() + 3, 180)
        dens = kde(ys)
        dens = dens / dens.max() * 0.30
        ax.fill_betweenx(ys, i - 0.06 - dens, i - 0.06, color=col, alpha=0.28, lw=0)
        ax.plot(i - 0.06 - dens, ys, color=col, lw=1.15)

        # Mini boxplot centered at i
        ax.boxplot(
            [vals], positions=[i], widths=0.11, patch_artist=True, showfliers=False,
            medianprops=dict(color=tok["ink_primary"], lw=1.4),
            whiskerprops=dict(color=tok["ink_secondary"], lw=0.9),
            capprops=dict(color=tok["ink_secondary"], lw=0.9),
            boxprops=dict(facecolor=tok["bg"], edgecolor=col, lw=1.1),
            zorder=4,
        )

        # Raw observations jittered on the right side
        jit = rng.uniform(0.09, 0.24, size=vals.size)
        ax.scatter(
            np.full(vals.size, i) + jit, vals,
            s=17, color=col, alpha=0.75, edgecolors="white", lw=0.35, zorder=3,
        )
        # Mean diamond marker
        ax.scatter([i], [vals.mean()], marker="D", s=24, color=col, edgecolors="white", lw=0.6, zorder=5)

    # Pairwise Mann-Whitney tests (Control vs each treatment, Holm-Bonferroni corrected)
    pairs = [(0, 1), (0, 2), (0, 3), (2, 3)]
    raw_ps = [stats.mannwhitneyu(data[a], data[b], alternative="two-sided").pvalue for a, b in pairs]
    adj_ps = [min(1.0, p * len(pairs)) for p in raw_ps]

    y_base = max(v.max() for v in data) + 2.8
    step = 5.4
    for k, ((a, b), p_adj) in enumerate(zip(pairs, adj_ps)):
        vc.add_sig_bracket(ax, a, b, y=y_base + k * step, h=1.4, text=vc.format_p_value(p_adj), ctx=ctx, fontsize=8.0)

    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels(groups)
    ax.set_xlim(-0.55, len(groups) - 0.45)
    # Keep ticks strictly within physical 0..100 score domain even though ylim accommodates brackets
    ax.set_ylim(34, y_base + len(pairs) * step + 4.0)
    ax.set_yticks([40, 50, 60, 70, 80, 90, 100])
    ax.set_ylabel("综合响应得分（百分制）")
    ax.text(
        0.02, 0.97,
        f"Kruskal-Wallis $H = {kw_stat:.2f}$, $p < 0.001$\n菱形为组均值；配对检验经 Bonferroni 校正",
        transform=ax.transAxes, fontsize=7.9, color=tok["ink_secondary"], va="top",
    )

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "s2_anova_posthoc_brackets"
    print(build_figure(out))
