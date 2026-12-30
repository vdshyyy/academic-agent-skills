#!/usr/bin/env python3
"""
R3 · 经济学人风排序横向条形图（Editorial Ranked Horizontal Barplot）
致敬《经济学人》标志性排榜图：
严格从 0 开始、降序排列、长条内嵌反白名称、短条自动外置深色名称，仅保留极淡竖向刻度网格。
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

# === 一键换肤与渐变配置 ===
THEME = "editorial_white"   # "editorial_white" | "editorial_warm" | "editorial_dark"
PALETTE = "contrast_vivid"  # A: contrast_vivid(默认) | B: editorial | C..F
GRADIENT = "blue_teal"      # 锁定 4 套单向渐变: blue_teal | pomegranate | ink_gray | forest_gold
CARD_BORDER = False


def build_figure(
    theme: str = THEME,
    palette: str = PALETTE,
    gradient: str = GRADIENT,
    card_border: bool = CARD_BORDER,
):
    ctx = ev.apply_theme(theme, palette=palette, lang="zh", card_border=card_border)
    tok = ctx["tokens"]

    data = [
        ("电网储能与特高压",   54.2),
        ("人工智能算力基建",   38.6),
        ("生物制造与合成生物", 24.5),
        ("工业母机与机器人",   21.8),
        ("商业航天与低空",     17.4),
        ("新一代半导体材料",   14.9),
        ("海洋工程装备",       11.2),
        ("精密科学仪器",        8.6),
        ("氢能制储运装备",      6.4),
    ]
    data.sort(key=lambda x: x[1])  # 升序以便最大项置顶

    names = [d[0] for d in data]
    vals = np.array([d[1] for d in data])
    # 单指标排序条形图统一采用锁定单向渐变（数值越大颜色越深）
    colors = ev.sequential_bar_colors(vals, ctx, gradient=gradient, low=0.14, high=0.98)
    y_pos = np.arange(len(data))

    # 按条目数自适应撑高画布，防止 20–34 项排榜压扁条形导致文字溢框
    fig_size = ev.adaptive_figsize(len(data), base_width=9.6, row_height=0.40, min_height=5.8, max_height=13.5, overhead=2.2)
    fig, ax = plt.subplots(figsize=fig_size)
    top_margin = max(0.770, 1.0 - 1.35 / fig_size[1])
    bot_margin = min(0.115, 0.68 / fig_size[1])
    fig.subplots_adjust(left=0.055, right=0.955, top=top_margin, bottom=bot_margin)
    ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="x", bottom_spine=False, left_spine=True)
    ax.spines["left"].set_color(tok["baseline"])
    ax.spines["left"].set_linewidth(1.1)

    ax.barh(y_pos, vals, height=0.64, color=colors, alpha=0.96, edgecolor="none", zorder=3)

    # 经济学人经典规则：按峰值比例动态判定长短条（适配任意量纲），长条内嵌反白/深墨字，短条外置深墨字
    vmax = float(vals.max()) if len(vals) else 1.0
    threshold = vmax * 0.34
    pad_in = vmax * 0.020
    pad_out = vmax * 0.016
    for yi, name, val, col in zip(y_pos, names, vals, colors):
        if val >= threshold:
            txt_col = ev.contrast_text_color(col, light="#FFFFFF", dark=tok["ink_primary"])
            ax.text(pad_in, yi, name, fontsize=9.0, fontweight="bold",
                    color=txt_col, ha="left", va="center", zorder=5)
            ax.text(val - pad_in * 0.85, yi, f"{val:.1f}%", fontsize=8.6, fontweight="bold",
                    color=txt_col, ha="right", va="center", zorder=5)
        else:
            ax.text(val + pad_out, yi, f"{name}  {val:.1f}%", fontsize=8.8, fontweight="bold",
                    color=tok["ink_primary"], ha="left", va="center", zorder=5)

    # 顶部 X 轴刻度（贴近经济学人杂志排榜习惯）
    ax.xaxis.tick_top()
    ax.set_xlim(0, 60)
    ax.set_ylim(-0.65, len(data) - 0.35)
    ax.set_xticks([0, 10, 20, 30, 40, 50, 60])
    ax.set_xticklabels(["0%", "10%", "20%", "30%", "40%", "50%", "60%"])
    ax.set_yticks([])
    ax.tick_params(axis="x", length=0, labelsize=8.6, colors=tok["ink_muted"], pad=5)

    ev.add_editorial_header(
        fig,
        title="<储能特高压>与<AI 算力>领跑年度资本开支增速，远超传统高端制造",
        subtitle="2025 年重点新兴产业固定资产投资同比增速（%） | 单向蓝青渐变编码位次强弱，长条内嵌名称避免视觉往返",
        highlights=[{"color": colors[-1]}, {"color": colors[-2]}],
        theme_ctx=ctx,
        accent_bar=True,
        title_size=14.8,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟产业投资年度监测统计（9 个重点行业）",
        note="R3 · 经济学人风排序横条图（Editorial Ranked Bar · Blue-Teal Gradient）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--palette", default=PALETTE)
    p.add_argument("--gradient", default=GRADIENT)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "r3_editorial_ranked_barh"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(
        theme=args.theme, palette=args.palette, gradient=args.gradient, card_border=args.card_border,
    )
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[R3] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
