#!/usr/bin/env python3
"""
C2 · 高叙事定制标注散点（Editorial Callout Scatter with Reference Bands）
致敬图.txt #8（web-scatterplot-astronaut）：
以水平色带划分历史阶段/阈值区间，零图例，改用彩色标题与弧形箭头讲清离群极值与演进故事。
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

# === 一键换肤配置 ===
THEME = "editorial_white"   # "editorial_white" | "editorial_warm" | "editorial_dark"
CARD_BORDER = False


def build_figure(theme: str = THEME, card_border: bool = CARD_BORDER):
    ctx = ev.apply_theme(theme, lang="zh", card_border=card_border)
    tok, cat, sem = ctx["tokens"], ctx["cat6"], ctx["semantic"]

    rng = np.random.default_rng(606)
    n = 150
    years = rng.uniform(1975, 2025, n)
    # 模拟航天员/科研任务单次驻留时长（天）随年代的变化，分长期站轨与短期任务
    is_long = (years > 1998) & (rng.random(n) < 0.48)
    days = np.where(
        is_long,
        rng.normal(175, 42, n) + 1.2 * (years - 1998),
        rng.gamma(2.2, 8.5, n) + 3.0,
    )
    days = np.clip(days, 2, 390)

    # 3 个里程碑离群点
    milestones = [
        (1995.2, 437.0, "1995 历史峰值\n单次驻留 437 天", (1980.0, 410.0), -0.18),
        (2015.8, 340.0, "2015 一年期实验\n（340 天在轨医学）", (2000.5, 355.0), 0.16),
        (2023.4, 371.0, "2023 新常态延长\n（371 天超长驻留）", (2009.0, 422.0), -0.15),
    ]

    fig, ax = plt.subplots(figsize=(10.0, 6.2))
    fig.subplots_adjust(left=0.085, right=0.955, top=0.790, bottom=0.130)
    ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="y", bottom_spine=True)

    # 内置背景参照色带（短期 < 30天 vs 常规空间站轮换 150-210天）
    ax.axhspan(150, 215, color=tok["panel"], alpha=0.85, zorder=0)
    ax.text(1975.8, 182.5, "空间站常规半年轮换带\n（150–215 天）",
            fontsize=8.0, color=tok["ink_muted"], va="center", ha="left", zorder=2)

    ax.scatter(years[~is_long], days[~is_long], s=32, color=cat[0], alpha=0.52, edgecolors="none", zorder=3)
    ax.scatter(years[is_long], days[is_long], s=42, color=sem["accent"], alpha=0.68, edgecolors=tok["bg"], lw=0.6, zorder=4)

    # 绘制里程碑金色菱点（与副标题“金色菱点”严格一致）+ 弧线叙事标注
    for mx, my, mtxt, mpos, rad in milestones:
        ax.scatter([mx], [my], marker="D", s=76, color=sem["highlight"], edgecolors=tok["ink_primary"], lw=1.15, zorder=7)
        ev.add_curved_callout(
            ax, mtxt, xy=(mx - 0.55, my), xytext=mpos,
            rad=rad, theme_ctx=ctx, fontsize=8.3, fontweight="bold",
        )

    ax.set_xlim(1974, 2026.8)
    ax.set_ylim(-10, 470)
    ax.set_yticks([0, 100, 200, 300, 400])
    ax.set_xticks([1980, 1990, 2000, 2010, 2020])
    ax.set_xlabel("任务发射年份", fontsize=9.6, color=tok["ink_secondary"], labelpad=6)
    ax.set_ylabel("单次任务在轨天数（天）", fontsize=9.6, color=tok["ink_secondary"], labelpad=7)
    ax.tick_params(axis="y", length=0, labelsize=8.6, colors=tok["ink_muted"])
    ax.tick_params(axis="x", labelsize=8.6, colors=tok["ink_muted"])

    ev.add_editorial_header(
        fig,
        title="2000 年后<长期空间站轮换>成为主流，但<短期专项任务>仍保持高频",
        subtitle="1975–2025 载人任务单次在轨时长分布（天，n=153） | 金色菱点标出 3 次突破性超长驻留纪录",
        highlights=[{"color": sem["accent"]}, {"color": cat[0]}],
        theme_ctx=ctx,
        accent_bar=True,
        title_size=15.0,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟载人航天任务驻留记录（n=153）",
        note="C2 · 高叙事标注散点（Editorial Callout Scatter）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "c2_editorial_callout_scatter"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[C2] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
