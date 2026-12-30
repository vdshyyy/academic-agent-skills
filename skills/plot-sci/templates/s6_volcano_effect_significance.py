#!/usr/bin/env python3
"""
s6_volcano_effect_significance.py — Effect-Size vs Statistical Significance Volcano Plot.
Dual cutoffs (|effect| >= 1.0, p < 0.05), semantic 3-way split, and non-overlapping top-hit labels.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.pyplot as plt
import numpy as np
import viz_core as vc

PALETTE = "contrast_vivid"
SKIN = "white"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=9.2)
    C = ctx["colors"]
    tok = ctx["tokens"]
    rng = np.random.default_rng(314)

    n = 360
    effect = rng.normal(0.0, 0.85, n)
    neg_log_p = rng.exponential(scale=1.1, size=n) + 0.35 * np.abs(effect) ** 1.6
    # Inject clear top positive & negative hits
    named_hits = [
        ("指标_F12", 2.45, 5.8),
        ("指标_A04", 2.05, 4.6),
        ("指标_C19", 1.62, 3.9),
        ("指标_M07", -2.38, 5.4),
        ("指标_K02", -1.92, 4.3),
        ("指标_R15", -1.55, 3.6),
    ]
    labels = [f"V{i:03d}" for i in range(n)]
    for i, (nm, ef, nlp) in enumerate(named_hits):
        labels[i], effect[i], neg_log_p[i] = nm, ef, nlp

    ef_thr = 1.0
    p_thr = -np.log10(0.05)  # ~1.301

    up = (effect >= ef_thr) & (neg_log_p >= p_thr)
    down = (effect <= -ef_thr) & (neg_log_p >= p_thr)
    ns = ~(up | down)

    fig, ax = plt.subplots(figsize=vc.journal_figsize("nature", "1.5col", height_ratio=0.72, scale=1.22))
    vc.style_sci_axes(ax, ctx, grid_axis="both")

    ax.scatter(effect[ns], neg_log_p[ns], s=18, color=tok["ghost"], alpha=0.65, edgecolors="none", label=f"不显著 ({ns.sum()})")
    ax.scatter(effect[down], neg_log_p[down], s=26, color=C[0], alpha=0.84, edgecolors="white", lw=0.35, zorder=3, label=f"显著负向 ({down.sum()})")
    ax.scatter(effect[up], neg_log_p[up], s=26, color=C[1], alpha=0.86, edgecolors="white", lw=0.35, zorder=3, label=f"显著正向 ({up.sum()})")

    ax.axhline(p_thr, color=tok["ink_muted"], ls="--", lw=0.95)
    ax.axvline(ef_thr, color=tok["ink_muted"], ls="--", lw=0.95)
    ax.axvline(-ef_thr, color=tok["ink_muted"], ls="--", lw=0.95)
    ax.text(3.05, p_thr + 0.12, "$p = 0.05$", fontsize=7.6, color=tok["ink_secondary"], ha="right")

    # Annotate the 6 named top hits with carefully staggered offsets + halo
    offsets = [
        (-12, 8), (8, 7), (10, -10),
        (10, 8), (-10, 7), (-12, -11),
    ]
    texts = []
    for i, ((nm, ef, nlp), (dx, dy)) in enumerate(zip(named_hits, offsets)):
        col = C[1] if ef > 0 else C[0]
        ha = "left" if dx >= 0 else "right"
        t = ax.annotate(
            nm, xy=(ef, nlp), xytext=(dx, dy), textcoords="offset points",
            fontsize=8.0, fontweight="bold", color=col, ha=ha, va="center",
            arrowprops=dict(arrowstyle="-", color=tok["ink_muted"], lw=0.7, shrinkA=1, shrinkB=3),
            zorder=5,
        )
        texts.append(t)
    vc.apply_text_halo(texts, ctx, linewidth=2.2)

    ax.set_xlim(-3.2, 3.2)
    ax.set_ylim(-0.15, 6.7)
    ax.set_xlabel("标准化效应量 / $\\log_2(\\mathrm{Fold\\ Change})$")
    ax.set_ylabel("$-\\log_{10}(p)$")
    ax.legend(loc="upper center", ncol=3, frameon=False, bbox_to_anchor=(0.5, 1.09))

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "s6_volcano_effect_significance"
    print(build_figure(out))
