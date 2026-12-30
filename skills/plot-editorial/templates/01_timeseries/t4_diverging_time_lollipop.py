#!/usr/bin/env python3
"""
T4 · 发散色阶时间棒棒糖 + 弧形拐点注释（Diverging Colormap Temporal Lollipop）
致敬标杆图 6（Global Land-Ocean Temperature Index）：
去坐标轴边框，以发散色卡映射每根棒棒糖的冷暖偏移，配彩色参考水平线与弧线历史拐点注释。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
import editorial_viz as ev

# === 一键换肤配置 ===
THEME = "editorial_white"   # "editorial_white" | "editorial_warm" | "editorial_dark"
CARD_BORDER = False


def build_figure(theme: str = THEME, card_border: bool = CARD_BORDER):
    ctx = ev.apply_theme(theme, lang="zh", card_border=card_border)
    tok = ctx["tokens"]
    div_cmap = ctx["div_cmap"]

    rng = np.random.default_rng(404)
    years = np.arange(1890, 2026)
    t = (years - 1890) / (2025 - 1890)
    # 模拟 1890–2025 全球地表温度距平（相对 1951–1980 均值，℃）
    trend = -0.32 + 0.30 * np.clip(t / 0.55, 0, 1) + 1.25 * (np.maximum(0, t - 0.58) / 0.42) ** 1.55
    bump_1940 = 0.24 * np.exp(-((years - 1942) / 5.5) ** 2)
    anomalies = trend + bump_1940 + rng.normal(0, 0.095, len(years))
    anomalies[years >= 1978] = np.maximum(anomalies[years >= 1978], 0.04)
    anomalies[-1] = 1.26

    norm = mcolors.TwoSlopeNorm(vmin=-0.55, vcenter=0.0, vmax=1.25)

    fig, ax = plt.subplots(figsize=(10.6, 5.9))
    fig.subplots_adjust(left=0.070, right=0.960, top=0.800, bottom=0.125)
    ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="none", bottom_spine=False)

    # 彩色水平参考线（与发散色阶呼应）
    ref_levels = [-0.4, 0.0, 0.4, 0.8, 1.2]
    for lv in ref_levels:
        lcol = tok["baseline"] if lv == 0.0 else div_cmap(norm(lv))
        alpha_l = 0.72 if lv == 0.0 else 0.42
        lw_l = 1.05 if lv == 0.0 else 0.85
        ax.axhline(lv, color=lcol, lw=lw_l, alpha=alpha_l, zorder=1)
        ax.text(
            1888.2, lv, f"{lv:+.1f}℃" if lv != 0 else "0.0℃",
            fontsize=8.0, fontweight="bold" if lv == 0 else "normal",
            color=tok["ink_muted"] if lv == 0 else lcol,
            ha="right", va="center",
        )

    # 逐年绘制发散色棒棒糖
    for yr, val in zip(years, anomalies):
        col = div_cmap(norm(val))
        ax.plot([yr, yr], [0.0, val], color=col, lw=1.25, alpha=0.88, zorder=2)
        ax.scatter([yr], [val], color=col, s=22, edgecolors="none", zorder=3)

    # 两条杂志风弧形历史注释
    ev.add_curved_callout(
        ax, "1940 年代阶段性暖峰\n（欧洲异常热浪期）",
        xy=(1942, anomalies[years == 1942][0] + 0.04),
        xytext=(1915, 0.58),
        rad=-0.20, theme_ctx=ctx, fontsize=8.4, fontweight="bold",
    )
    ev.add_curved_callout(
        ax, "1978 年后连续正距平\n再未低于长期基线",
        xy=(1978, -0.04),
        xytext=(1998, -0.34),
        rad=0.22, theme_ctx=ctx, fontsize=8.4, fontweight="bold",
    )

    ax.text(2025.0, anomalies[-1] + 0.06, "+1.26℃", fontsize=8.8, fontweight="bold",
            color=div_cmap(norm(1.25)), ha="center", va="bottom")

    ax.set_xlim(1889, 2028)
    ax.set_ylim(-0.56, 1.42)
    ax.set_yticks([])
    ax.set_xticks(range(1900, 2026, 20))
    ax.tick_params(axis="x", length=0, labelsize=9.0, colors=tok["ink_muted"], pad=6)

    ev.add_editorial_header(
        fig,
        title="全球地表温度距平在近四十年加速攀升，近期突破 +1.2℃ 关口",
        subtitle="年度地表平均气温相对 1951–1980 长期均值的偏离（℃，1890–2025） | 颜色由冷蓝偏冷渐变至暖红偏暖",
        theme_ctx=ctx,
        accent_bar=True,
        title_size=15.4,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟 NASA GISTEMP 长期气温距平序列（n=136 年）",
        note="T4 · 发散色阶时间棒棒糖（Diverging Lollipop）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "t4_diverging_time_lollipop"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[T4] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
