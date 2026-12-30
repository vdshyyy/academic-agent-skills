#!/usr/bin/env python3
"""
D2 · 分组重叠山脊密度图（Editorial Ridgeline Plot）
适用场景：6–10 个有序分组（如年份、月份、年龄段或行业）的连续分布纵向对比，
利用背景色描边叠加出清晰山脊层次，直观呈现分布整体漂移与尾部分化。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import matplotlib.pyplot as plt
import numpy as np
from scipy import stats
import editorial_viz as ev

# === 一键换肤配置 ===
THEME = "editorial_white"   # "editorial_white" | "editorial_warm" | "editorial_dark"
CARD_BORDER = False


def build_figure(theme: str = THEME, card_border: bool = CARD_BORDER):
    ctx = ev.apply_theme(theme, lang="zh", card_border=card_border)
    tok = ctx["tokens"]
    seq_cmap = ctx["seq_cmap"]

    rng = np.random.default_rng(702)
    years = [2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025]

    # 内置模拟数据：2018–2025 年夏季日最高气温分布（呈现均值缓慢右移 + 高温极端尾部抬升）
    samples = {}
    for i, yr in enumerate(years):
        base_mu = 31.4 + 0.34 * i + (0.55 if yr >= 2022 else 0.0)
        sigma = 2.65 + 0.08 * i
        core = rng.normal(base_mu, sigma, 320)
        # 2022 年后高温热浪尾峰增强
        n_tail = 18 + 9 * i
        tail = rng.normal(37.8 + 0.25 * i, 1.35, n_tail)
        samples[yr] = np.clip(np.concatenate([core, tail]), 22.0, 44.5)

    x_grid = np.linspace(22.0, 44.5, 360)
    base_median_2018 = float(np.median(samples[years[0]]))

    fig, ax = plt.subplots(figsize=(10.4, 6.8))
    fig.subplots_adjust(left=0.095, right=0.795, top=0.805, bottom=0.13)
    ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="x", bottom_spine=True, left_spine=False)

    step = 0.62
    ridge_scale = 1.05
    n_yr = len(years)

    # 先画全局参照线（2018 中位数与 35°C 高温警戒线）
    top_y = (n_yr - 1) * step + ridge_scale * 1.02
    ax.axvline(base_median_2018, color=tok["ink_muted"], lw=0.95, ls=":", alpha=0.8, zorder=1)
    ax.axvline(35.0, color=tok["accent"], lw=1.15, ls="--", alpha=0.85, zorder=2)
    ax.text(
        base_median_2018 - 0.15, top_y + 0.06,
        f"2018 中位数 {base_median_2018:.1f}°C",
        ha="right", va="bottom", fontsize=8.0, color=tok["ink_muted"], zorder=20,
    )
    ax.text(
        35.15, top_y + 0.06,
        "35°C 高温预警阈值",
        ha="left", va="bottom", fontsize=8.2, fontweight="bold", color=tok["accent"], zorder=20,
    )

    # 从上往下绘制（旧年份在上，最近年份在最下且 zorder 最高，形成优雅层叠）
    for idx, yr in enumerate(years):
        # y_base 从高到低排列，使 2018 在顶、2025 在底
        row_from_bottom = (n_yr - 1) - idx
        y_base = row_from_bottom * step
        z_base = 3 + idx * 3

        vals = samples[yr]
        kde = stats.gaussian_kde(vals, bw_method=0.28)
        dens = kde(x_grid)
        dens_norm = (dens / dens.max()) * ridge_scale

        # 按年份从浅到深映射连续色卡（保留高对比度区间 0.18..0.95）
        t_col = 0.22 + 0.72 * (idx / max(n_yr - 1, 1))
        col = seq_cmap(t_col)

        # 填充山脊
        ax.fill_between(
            x_grid, y_base, y_base + dens_norm,
            facecolor=col, alpha=0.82, edgecolor="none", zorder=z_base,
        )
        # 用画布背景色描粗外轮廓，让前后山脊干净分离
        ax.plot(x_grid, y_base + dens_norm, color=tok["bg"], lw=2.3, zorder=z_base + 1)
        ax.plot(x_grid, y_base + dens_norm, color=tok["ink_primary"], lw=0.75, alpha=0.45, zorder=z_base + 1.5)
        ax.plot([x_grid[0], x_grid[-1]], [y_base, y_base], color=tok["grid"], lw=0.6, zorder=z_base + 1)

        # 各年中位数竖短线
        med = float(np.median(vals))
        med_h = float(kde(med)[0] / dens.max()) * ridge_scale
        ax.plot([med, med], [y_base, y_base + med_h], color=tok["bg"], lw=1.9, zorder=z_base + 2)
        ax.plot([med, med], [y_base, y_base + med_h], color=tok["ink_primary"], lw=0.9, ls="-", zorder=z_base + 2.2)

        # 左侧年份直标 + 右侧中位数 & ≥35°C 占比
        hot_pct = float(np.mean(vals >= 35.0) * 100.0)
        is_latest = (idx == n_yr - 1)
        ax.text(
            x_grid[0] - 0.35, y_base + 0.12, f"{yr}",
            ha="right", va="bottom",
            fontsize=9.4, fontweight="bold" if is_latest else "normal",
            color=tok["accent"] if is_latest else tok["ink_primary"],
            zorder=25,
        )
        ax.text(
            x_grid[-1] + 0.30, y_base + 0.12,
            f"中位 {med:.1f}°C | 高温 {hot_pct:.0f}%",
            ha="left", va="bottom",
            fontsize=8.0, fontweight="bold" if is_latest else "normal",
            color=tok["accent"] if is_latest else tok["ink_secondary"],
            clip_on=False, zorder=25,
        )

    ax.set_xlim(22.0, 44.5)
    ax.set_ylim(-0.18, top_y + 0.42)
    ax.set_yticks([])
    ax.set_xticks([24, 28, 32, 35, 38, 42])
    ax.set_xticklabels(["24°C", "28°C", "32°C", "35°C", "38°C", "42°C"], fontsize=8.8, color=tok["ink_muted"])
    ax.set_xlabel("夏季日最高气温观测值（°C）", fontsize=9.8, color=tok["ink_secondary"], labelpad=8)
    ax.tick_params(axis="x", length=3, color=tok["ink_muted"])

    ev.add_editorial_header(
        fig,
        title="2018–2025 年夏季高温分布持续右移，35°C 以上极端高温尾部显著加厚",
        subtitle="重点城市群夏季日最高气温核密度山脊图 | 竖线为当年中位数，右侧标注中位数与 ≥35°C 日数占比",
        theme_ctx=ctx,
        accent_bar=True,
        title_size=14.8,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟区域气象站夏季日最高温序列（每年约 350–400 观测日）",
        note="D2 · 分组重叠山脊密度图（Editorial Ridgeline）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "d2_editorial_ridgeline"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[D2] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
