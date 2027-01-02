#!/usr/bin/env python3
"""
ml8_ablation_tornado_sensitivity.py — Ablation Study Drop Comparison + Parameter Sensitivity Tornado Plot.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import viz_core as vc

PALETTE = "contrast_vivid"
GRADIENT = "blue_teal"  # Single unified gradient across both panels: blue_teal / pomegranate / ink_gray / forest_gold
SKIN = "white"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.9)
    C = ctx["colors"]
    tok = ctx["tokens"]

    fig, (ax_ab, ax_tor) = plt.subplots(1, 2, figsize=vc.journal_figsize("nature", "double", height_ratio=0.47, scale=1.22))
    fig.subplots_adjust(wspace=0.40)

    # ---- Panel a: Ablation study lollipops with delta labels ----
    vc.style_sci_axes(ax_ab, ctx, grid_axis="x")
    variants = ["完整模型 (Full)", "去时空注意力", "去多尺度融合", "去特征交叉", "去残差校准", "基础基线"]
    scores = np.array([0.938, 0.901, 0.884, 0.869, 0.918, 0.832])
    # Sort descending while keeping Full Model at top
    full_s = scores[0]
    sub_order = np.argsort(scores[1:])[::-1] + 1
    ord_idx = np.concatenate([[0], sub_order])
    variants = [variants[i] for i in ord_idx]
    scores = scores[ord_idx]

    y_pos = np.arange(len(variants))[::-1]
    # Unified single gradient across both panels (highest score = deepest -> fading smoothly)
    bar_cols = vc.sequential_bar_colors(scores, ctx, gradient=GRADIENT, low=0.16, high=0.98)
    # Lollipop stem + dot avoids truncated-bar baseline distortion on narrow [0.75, 1.0] F1 range
    ax_ab.hlines(y_pos, 0.75, scores, color=bar_cols, lw=2.4, zorder=3)
    ax_ab.scatter(scores, y_pos, s=56, color=bar_cols, edgecolors="#FFFFFF", linewidths=0.7, zorder=4)
    ax_ab.axvline(full_s, color=bar_cols[0], ls="--", lw=1.0, alpha=0.7)

    ab_texts = []
    for i, (yp, s) in enumerate(zip(y_pos, scores)):
        lbl = f"{s:.3f}" if i == 0 else f"{s:.3f} ({s - full_s:+.3f})"
        t = ax_ab.annotate(lbl, (s, yp), xytext=(6, 0), textcoords="offset points",
                           va="center", ha="left", fontsize=7.6, fontweight="bold" if i == 0 else "normal",
                           color=C[0] if i == 0 else tok["ink_primary"], zorder=5)
        ab_texts.append(t)
    vc.apply_text_halo(ab_texts, ctx, linewidth=2.2)

    ax_ab.set_yticks(y_pos)
    ax_ab.set_yticklabels(variants)
    ax_ab.set_xlim(0.75, 1.015)
    ax_ab.set_xticks([0.75, 0.80, 0.85, 0.90, 0.95, 1.00])
    ax_ab.set_xlabel("测试集 F1 得分（相对完整模型变化量）")
    vc.add_panel_label(ax_ab, "a", ctx, x=-0.30, y=1.05)

    # ---- Panel b: Bidirectional Parameter Sensitivity Tornado Plot ----
    vc.style_sci_axes(ax_tor, ctx, grid_axis="x")
    params = ["学习率 η", "正则权重 λ", "时间窗长度", "采样比例", "衰减因子 γ", "阈值边界 τ"]
    low_delta = np.array([-8.4, -6.1, -5.2, -3.5, -2.4, -1.6])   # -20% perturbation
    high_delta = np.array([+6.9, +4.8, +5.6, +2.9, +2.1, +1.2])  # +20% perturbation
    total_span = np.abs(low_delta) + np.abs(high_delta)
    t_ord = np.argsort(total_span)  # ascending so widest bar is at top

    y_t = np.arange(len(params))
    lo_ord = low_delta[t_ord]
    hi_ord = high_delta[t_ord]
    # Same single gradient as Panel a; distinguish -20% (tinted + crisp edge) vs +20% (solid)
    span_cols = vc.sequential_bar_colors(total_span[t_ord], ctx, gradient=GRADIENT, low=0.22, high=0.98)
    ax_tor.axvline(0, color=tok["ink_primary"], lw=0.95, zorder=3)
    for yp, lo_v, hi_v, col in zip(y_t, lo_ord, hi_ord, span_cols):
        r, g, b, _ = col
        ax_tor.barh(yp, lo_v, height=0.56, facecolor=(r, g, b, 0.34), edgecolor=(r, g, b, 0.95), lw=1.05)
        ax_tor.barh(yp, hi_v, height=0.56, facecolor=(r, g, b, 0.96), edgecolor="none")
        ax_tor.text(lo_v - 0.35, yp, f"{lo_v:+.1f}%", va="center", ha="right", fontsize=7.4, color=tok["ink_secondary"])
        ax_tor.text(hi_v + 0.35, yp, f"{hi_v:+.1f}%", va="center", ha="left", fontsize=7.4, color=tok["ink_primary"])

    top_c = span_cols[-1]
    leg_l = mpatches.Patch(facecolor=(top_c[0], top_c[1], top_c[2], 0.34), edgecolor=(top_c[0], top_c[1], top_c[2], 0.95), lw=1.05, label="参数 -20% 扰动")
    leg_r = mpatches.Patch(facecolor=(top_c[0], top_c[1], top_c[2], 0.96), edgecolor="none", label="参数 +20% 扰动")

    ax_tor.set_yticks(y_t)
    ax_tor.set_yticklabels([params[i] for i in t_ord])
    ax_tor.set_xlim(-11.5, 10.5)
    ax_tor.set_xlabel("目标输出相对变化率 (%)")
    ax_tor.legend(handles=[leg_l, leg_r], loc="upper center", ncol=2, frameon=False, fontsize=7.6, bbox_to_anchor=(0.5, 1.12))
    vc.add_panel_label(ax_tor, "b", ctx, x=-0.26, y=1.05)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "ml8_ablation_tornado_sensitivity"
    print(build_figure(out))
