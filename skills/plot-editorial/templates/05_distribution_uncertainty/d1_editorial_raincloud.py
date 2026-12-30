#!/usr/bin/env python3
"""
D1 · 杂志风云雨图（Editorial Raincloud Plot）
适用场景：3–6 组连续观测分布对比，同时呈现核密度轮廓（半小提琴）、分位数箱线与原始样本散点，
并附带 SciPy 非参数 Mann-Whitney U 显著性检验括号。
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


def _p_to_stars(p: float) -> str:
    if p < 0.001:
        return f"*** (p < 0.001)"
    if p < 0.01:
        return f"** (p = {p:.3f})"
    if p < 0.05:
        return f"* (p = {p:.3f})"
    return f"n.s. (p = {p:.2f})"


def build_figure(theme: str = THEME, card_border: bool = CARD_BORDER):
    ctx = ev.apply_theme(theme, lang="zh", card_border=card_border)
    tok, cat = ctx["tokens"], ctx["cat6"]

    rng = np.random.default_rng(701)
    n_per_group = 68

    # 内置模拟数据：4 种干预方案下受试者综合表现提升得分（含轻微偏态/双峰，凸显云雨图优势）
    g_ctrl = rng.normal(61.5, 8.2, n_per_group)
    g_self = rng.normal(66.0, 7.6, n_per_group) + rng.exponential(2.0, n_per_group) - 2.0
    g_peer = np.concatenate([
        rng.normal(70.5, 5.2, int(n_per_group * 0.65)),
        rng.normal(81.5, 4.4, n_per_group - int(n_per_group * 0.65)),
    ])
    g_adapt = rng.normal(81.2, 6.4, n_per_group)

    groups = [
        ("对照组\n常规练习",   g_ctrl,  cat[5]),
        ("方案 A\n自主复习",   g_self,  cat[0]),
        ("方案 B\n同伴互评",   g_peer,  cat[3]),
        ("方案 C\n自适应反馈", g_adapt, cat[2]),
    ]

    fig, ax = plt.subplots(figsize=(10.2, 6.4))
    fig.subplots_adjust(left=0.085, right=0.955, top=0.775, bottom=0.145)
    ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="y", bottom_spine=True)

    positions = np.arange(len(groups), dtype=float)
    all_vals = np.concatenate([g[1] for g in groups])
    y_min = float(np.floor(all_vals.min() / 5.0) * 5.0 - 4.0)
    y_max_data = float(np.ceil(all_vals.max() / 5.0) * 5.0)

    for idx, (label, vals, col) in enumerate(groups):
        pos = positions[idx]

        # 1. 右侧半小提琴 KDE 密度云
        kde = stats.gaussian_kde(vals, bw_method="scott")
        y_grid = np.linspace(vals.min() - 4.5, vals.max() + 4.5, 220)
        dens = kde(y_grid)
        dens_scaled = (dens / dens.max()) * 0.34
        ax.fill_betweenx(
            y_grid, pos + 0.05, pos + 0.05 + dens_scaled,
            facecolor=col, alpha=0.38, edgecolor="none", zorder=2,
        )
        ax.plot(pos + 0.05 + dens_scaled, y_grid, color=col, lw=1.35, zorder=3)
        ax.plot([pos + 0.05, pos + 0.05], [y_grid[0], y_grid[-1]], color=col, lw=0.7, alpha=0.5, zorder=2)

        # 2. 中央精简箱线图（IQR + 中位数 + 须线）
        q1, med, q3 = np.percentile(vals, [25, 50, 75])
        iqr = q3 - q1
        w_lo = vals[vals >= q1 - 1.5 * iqr].min()
        w_hi = vals[vals <= q3 + 1.5 * iqr].max()
        bx = pos - 0.025
        bw = 0.075
        ax.plot([bx, bx], [w_lo, w_hi], color=tok["ink_secondary"], lw=1.15, zorder=4)
        ax.add_patch(
            plt.Rectangle(
                (bx - bw / 2, q1), bw, q3 - q1,
                facecolor=tok["bg"], edgecolor=col, linewidth=1.35, zorder=5,
            )
        )
        ax.plot([bx - bw / 2, bx + bw / 2], [med, med], color=col, lw=2.2, zorder=6)

        # 均值菱形标记 + 均值数值标签
        mean_v = float(np.mean(vals))
        ax.scatter(
            [bx], [mean_v], marker="D", s=34, color=col,
            edgecolors=tok["bg"], linewidths=1.0, zorder=8,
        )
        ax.text(
            pos + 0.09, mean_v, f"μ={mean_v:.1f}",
            fontsize=7.9, fontweight="bold", color=col, va="center", ha="left", zorder=9,
        )

        # 3. 左侧抖动原始样本雨滴点
        jitter = rng.uniform(-0.27, -0.105, size=len(vals))
        ax.scatter(
            pos + jitter, vals,
            s=17, color=col, alpha=0.52, edgecolors="none", zorder=4,
        )

    # 4. 顶部 Mann-Whitney U 显著性检验括号
    pairs = [
        (0, 1, y_max_data + 3.0),
        (1, 3, y_max_data + 9.2),
        (0, 3, y_max_data + 15.8),
    ]
    for i, j, y_br in pairs:
        _, p_val = stats.mannwhitneyu(groups[i][1], groups[j][1], alternative="two-sided")
        h = 1.6
        ax.plot(
            [positions[i], positions[i], positions[j], positions[j]],
            [y_br - h, y_br, y_br, y_br - h],
            color=tok["ink_secondary"], lw=0.95, zorder=7,
        )
        ax.text(
            0.5 * (positions[i] + positions[j]), y_br + 0.65,
            _p_to_stars(p_val),
            ha="center", va="bottom", fontsize=8.1, fontweight="bold",
            color=tok["ink_primary"], zorder=8,
        )

    # 5. 对双峰分布（方案 B）加一句编辑部注释，展示云雨图比传统柱状图更诚实的地方
    ev.add_curved_callout(
        ax,
        text="同伴互评呈明显双峰：\n部分高基础组跃升至 82+",
        xy=(2.32, 82.0),
        xytext=(2.42, 48.0),
        rad=-0.20,
        theme_ctx=ctx,
        color=cat[3],
        fontsize=8.2,
        fontweight="bold",
        ha="left",
        va="center",
    )

    ax.set_xticks(positions)
    ax.set_xticklabels([g[0] for g in groups], fontsize=9.2, fontweight="bold", color=tok["ink_primary"])
    ax.set_xlim(-0.55, len(groups) - 0.30)
    # 保留顶部 ylim 留白以安放显著性检验括号，但严格截断 yticks 不超过百分制理论上限 100
    ax.set_ylim(y_min, y_max_data + 22.5)
    ax.set_yticks([40, 50, 60, 70, 80, 90, 100])
    ax.set_ylabel("综合能力评估得分（百分制）", fontsize=9.8, color=tok["ink_secondary"], labelpad=8)
    ax.tick_params(axis="x", length=0, pad=8)
    ax.tick_params(axis="y", length=0, labelsize=8.6, colors=tok["ink_muted"])

    ev.add_editorial_header(
        fig,
        title="<自适应反馈>显著拉高整体表现，而<同伴互评>暴露出隐性双峰分化",
        subtitle=f"4 组干预实验得分云雨图（每组 n = {n_per_group}） | 左侧原始样本、中央 IQR 箱线与均值菱形（μ）、右侧核密度轮廓",
        highlights=[{"color": cat[2]}, {"color": cat[3]}],
        theme_ctx=ctx,
        accent_bar=True,
        title_size=14.8,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟教育干预随机对照实验数据（总样本 N = 272）；显著性检验采用双侧 Mann-Whitney U 检验",
        note="D1 · 杂志风云雨图（Editorial Raincloud）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "d1_editorial_raincloud"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[D1] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
