#!/usr/bin/env python3
"""
T2 · 柔性基准线与正负分面面积图（Faceted Area Chart over Flexible Baseline）
适用场景：展示多个区域/指标相对长期均值或动态基准线的正向超额与负向缺口。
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
    tok, sem = ctx["tokens"], ctx["semantic"]

    rng = np.random.default_rng(202)
    x = np.linspace(2016.0, 2025.75, 40)
    # 柔性缓慢抬升的历史基准曲线
    baseline_curve = 0.0 + 0.12 * (x - 2016.0)

    regions = [
        ("华东地区",  1.6 * np.sin((x - 2016) * 0.9) + 0.35 * (x - 2020.5)),
        ("华南地区",  1.4 * np.cos((x - 2016) * 0.85) + 0.28 * (x - 2020.0)),
        ("华北地区", -1.2 * np.sin((x - 2016) * 0.8) + 0.15 * (x - 2021.0)),
        ("西部地区",  1.1 * np.sin((x - 2017) * 1.05) + 0.42 * (x - 2021.5)),
    ]

    fig, axes = plt.subplots(2, 2, figsize=(10.2, 6.8), sharex=True, sharey=True)
    fig.subplots_adjust(left=0.075, right=0.955, top=0.805, bottom=0.105, wspace=0.14, hspace=0.30)

    for idx, (ax, (rname, signal)) in enumerate(zip(axes.flat, regions)):
        ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="y", bottom_spine=True)
        y = baseline_curve + signal + rng.normal(0, 0.22, len(x))

        ev.fill_over_baseline(
            ax, x, y, baseline=baseline_curve, theme_ctx=ctx,
            pos_color=sem["positive"], neg_color=sem["negative"],
            line_color=tok["ink_primary"], alpha=0.30, lw=1.65,
        )

        # 标出面板内的峰值偏离
        diff = y - baseline_curve
        i_max = int(np.argmax(diff))
        ax.scatter([x[i_max]], [y[i_max]], color=sem["positive"], s=28, edgecolors=tok["bg"], lw=0.9, zorder=6)
        ax.text(
            x[i_max], y[i_max] + 0.32, f"+{diff[i_max]:.1f}pp",
            fontsize=8.0, fontweight="bold", color=sem["positive"], ha="center", va="bottom",
        )

        ax.set_title(rname, fontsize=10.8, fontweight="bold", color=tok["ink_primary"], loc="left", pad=6)
        ax.set_ylim(-3.4, 4.4)
        ax.set_xlim(2015.8, 2026.0)
        ax.set_yticks([-2, 0, 2, 4])
        ax.set_xticks([2016, 2019, 2022, 2025])
        ax.tick_params(axis="y", labelsize=8.3, colors=tok["ink_muted"], length=0)
        ax.tick_params(axis="x", labelsize=8.3, colors=tok["ink_muted"])
        if idx % 2 == 1:
            ax.tick_params(axis="y", labelleft=False)
        if idx < 2:
            ax.tick_params(axis="x", labelbottom=False, length=0)

    # 首个面板在右侧空白区标明虚线含义（避开折线穿越区）
    axes.flat[0].text(2025.8, 0.90, "趋势基准线", fontsize=7.8, color=tok["ink_muted"], va="top", ha="right")

    ev.add_editorial_header(
        fig,
        title="四大区域工业用电增速相对柔性基准线的<正向扩张>与<负向回调>",
        subtitle="季度增速偏离度（百分点 pp，2016–2025） | 虚线代表区域长期趋势基准，顶部数字标出最大正向超额",
        highlights=[{"color": sem["positive"]}, {"color": sem["negative"]}],
        theme_ctx=ctx,
        accent_bar=True,
        title_size=15.2,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟区域工业季度高频指标（n=40 季度/区）",
        note="T2 · 柔性基准线分面面积图（Flexible Baseline Area）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "t2_faceted_baseline_area"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[T2] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
