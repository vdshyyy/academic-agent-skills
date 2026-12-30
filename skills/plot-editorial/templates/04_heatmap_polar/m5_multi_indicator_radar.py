#!/usr/bin/env python3
"""
M5 · 多指标综合评价雷达对比图（Multi-Indicator Radar Chart）
适用于 TOPSIS / 熵权法 / AHP / 多方案综合能力评估（建议 3–4 方案 × 6–8 标准化指标），
采用纯净同心蛛网、半透明填充 + 实线轮廓 + 顶点标记 + 杂志风版头脚注，零标签裁切。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import matplotlib.pyplot as plt
import numpy as np
import editorial_viz as ev

# === 一键换肤与配色配置 ===
THEME = "editorial_white"
PALETTE = "contrast_vivid"
CARD_BORDER = False


def build_figure(theme: str = THEME, palette: str = PALETTE, card_border: bool = CARD_BORDER):
    ctx = ev.apply_theme(theme, palette=palette, lang="zh", card_border=card_border)
    tok, cat = ctx["tokens"], ctx["cat6"]

    metrics = ["预测精度", "运行效率", "抗噪稳健性", "可解释性", "部署成本", "泛化能力"]
    schemes = [
        ("融合优化方案（推荐）", [92, 84, 90, 82, 78, 91], cat[0], "-"),
        ("深度集成基线",        [89, 58, 76, 52, 60, 84], cat[1], "--"),
        ("轻量规则模型",        [68, 95, 70, 94, 92, 64], cat[2], "-."),
    ]
    n_m = len(metrics)
    angles = np.linspace(0, 2 * np.pi, n_m, endpoint=False)
    angles_closed = np.concatenate([angles, [angles[0]]])

    fig = plt.figure(figsize=(9.2, 6.8))
    ax = fig.add_axes([0.12, 0.10, 0.76, 0.66], projection="polar")
    ax.set_facecolor(tok["bg"])
    ax.set_theta_offset(np.pi / 2.0)
    ax.set_theta_direction(-1)

    # Crisp polygonal spider grid rings (20, 40, 60, 80, 100)
    for r in (20, 40, 60, 80, 100):
        ax.plot(angles_closed, np.full_like(angles_closed, r), color=tok["grid"], lw=0.85, ls="-" if r == 100 else "--", zorder=1)
    for ang in angles:
        ax.plot([ang, ang], [0, 100], color=tok["grid"], lw=0.75, zorder=1)

    for r in (40, 60, 80, 100):
        ax.text(angles[0] + 0.14, r, f"{r}", fontsize=7.5, color=tok["ink_muted"], ha="left", va="center", zorder=2)

    for name, vals, col, ls in schemes:
        v_closed = np.concatenate([vals, [vals[0]]])
        ax.plot(angles_closed, v_closed, color=col, lw=2.1, ls=ls, label=name, zorder=4)
        ax.fill(angles_closed, v_closed, color=col, alpha=0.13, zorder=3)
        ax.scatter(angles, vals, s=36, color=col, edgecolors=tok["bg"], lw=0.9, zorder=5)

    # Place outer metric labels with clean quadrant alignment (zero clipping)
    for ang, lbl in zip(angles, metrics):
        deg = np.degrees(ang) % 360
        if abs(deg) < 12 or abs(deg - 360) < 12:
            ha, va = "center", "bottom"
        elif abs(deg - 180) < 12:
            ha, va = "center", "top"
        elif 0 < deg < 180:
            ha, va = "left", "center"
        else:
            ha, va = "right", "center"
        ax.text(ang, 112.0, lbl, fontsize=9.4, fontweight="bold", color=tok["ink_primary"], ha=ha, va=va, zorder=6)

    ax.set_ylim(0, 118)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.spines["polar"].set_visible(False)
    ax.grid(False)

    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.02), ncol=3, frameon=False, fontsize=8.8, handlelength=2.2)

    ev.add_editorial_header(
        fig,
        title="<融合优化方案>在精度、稳健与泛化维度全面领先，综合评价最优",
        subtitle="三大候选模型六维标准化综合评估得分（0–100 分，TOPSIS 熵权口径）",
        highlights=[{"color": cat[0]}],
        theme_ctx=ctx,
        accent_bar=True,
        title_size=14.6,
        y_top=0.965,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟多方案综合评价指标体系（6 维标准化得分）",
        note="M5 · 多指标综合评价雷达对比图（Multi-Indicator Radar）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--palette", default=PALETTE)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "m5_multi_indicator_radar"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, palette=args.palette, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[M5] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
