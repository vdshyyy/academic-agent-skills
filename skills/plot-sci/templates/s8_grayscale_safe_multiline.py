#!/usr/bin/env python3
"""
s8_grayscale_safe_multiline.py — Grayscale-Print-Safe Multi-Curve Comparison with 95% CI Bands.
Triple encoding (Color + Linestyle + Marker) + direct right-end labels + automatic grayscale QA export.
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
    ls_list = ctx["linestyles"]
    mk_list = ctx["markers"]
    tok = ctx["tokens"]

    noise_levels = np.array([0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30])
    methods = [
        ("本文模型", np.array([0.942, 0.935, 0.924, 0.909, 0.892, 0.871, 0.848]), np.array([0.008, 0.009, 0.011, 0.012, 0.014, 0.016, 0.018])),
        ("对比方法 A", np.array([0.931, 0.916, 0.895, 0.868, 0.836, 0.798, 0.755]), np.array([0.010, 0.012, 0.014, 0.016, 0.018, 0.020, 0.022])),
        ("对比方法 B", np.array([0.918, 0.899, 0.872, 0.838, 0.798, 0.751, 0.698]), np.array([0.011, 0.013, 0.015, 0.017, 0.020, 0.022, 0.025])),
        ("传统基线", np.array([0.895, 0.868, 0.831, 0.786, 0.735, 0.678, 0.618]), np.array([0.013, 0.015, 0.018, 0.021, 0.023, 0.026, 0.028])),
    ]

    fig, ax = plt.subplots(figsize=vc.journal_figsize("nature", "1.5col", height_ratio=0.66, scale=1.22))
    vc.style_sci_axes(ax, ctx, grid_axis="y")

    for i, (name, mean_y, sd_y) in enumerate(methods):
        col = C[i]
        ls = ls_list[i]
        mk = mk_list[i]
        lw = 2.1 if i == 0 else 1.55
        ax.fill_between(noise_levels, mean_y - 1.96 * sd_y, mean_y + 1.96 * sd_y, color=col, alpha=0.11, lw=0)
        ax.plot(
            noise_levels, mean_y,
            color=col, linestyle=ls, marker=mk, markersize=5.0,
            markerfacecolor=col if i == 0 else tok["bg"],
            markeredgewidth=1.2, linewidth=lw, label=name, zorder=4 - i * 0.2,
        )
        ax.text(
            noise_levels[-1] + 0.008, mean_y[-1],
            f"{name} ({mean_y[-1]:.3f})",
            fontsize=8.0, fontweight="bold" if i == 0 else "normal",
            color=col, va="center", ha="left",
        )

    ax.set_xlim(-0.01, 0.395)
    ax.set_xticks(noise_levels)
    ax.set_xticklabels([f"{int(x * 100)}%" for x in noise_levels])
    ax.set_ylim(0.56, 0.99)
    ax.set_yticks([0.60, 0.70, 0.80, 0.90, 1.00])
    ax.set_xlabel("输入观测噪声比例")
    ax.set_ylabel("测试集准确率 (Mean ± 95% CI)")
    ax.legend(loc="lower left", frameon=False, ncol=2)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, grayscale_preview=True, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "s8_grayscale_safe_multiline"
    print(build_figure(out))
