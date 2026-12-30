#!/usr/bin/env python3
"""
D4 · 多层级不确定性扇形预测带（Uncertainty Fan Ribbon Plot）
适用场景：时间序列预测、贝叶斯后验轨迹或蒙特卡洛情景推演，
同时展示历史实测、预测分割线、50%/80%/95% 嵌套置信扇形带与若干抽样路径。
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
    tok, sem, cat = ctx["tokens"], ctx["semantic"], ctx["cat6"]

    rng = np.random.default_rng(704)

    # 历史实测期：2016–2024（季度频率）
    t_hist = np.linspace(2016.0, 2024.75, 36)
    y_hist = (
        18.0
        + 2.4 * (t_hist - 2016.0)
        + 0.24 * (t_hist - 2016.0) ** 2
        + 1.3 * np.sin((t_hist - 2016.0) * 1.4)
        + rng.normal(0, 0.75, len(t_hist))
    )

    # 预测期：2024.75–2032.0（起点与历史末值无缝拼接）
    t_fc = np.linspace(2024.75, 2032.0, 30)
    dt = t_fc - t_fc[0]
    y0 = y_hist[-1]

    # 生成 600 条带饱和上限（≤98%）的蒙特卡洛预测路径（符合占比物理边界）
    n_sim = 600
    cap = 98.5
    paths = np.zeros((n_sim, len(t_fc)))
    paths[:, 0] = y0
    for k in range(1, len(t_fc)):
        step_dt = t_fc[k] - t_fc[k - 1]
        # 接近饱和上限时增速自然收敛（Logistic 递减斜率）
        headroom = np.clip((cap - paths[:, k - 1]) / (cap - y0), 0.05, 1.35)
        mu_step = (5.4 * headroom) * step_dt
        shock = rng.normal(0.0, 1.85 * np.sqrt(step_dt) * (1.0 + 0.05 * dt[k]) * np.sqrt(headroom), n_sim)
        paths[:, k] = np.clip(paths[:, k - 1] + mu_step + shock, 45.0, cap)

    q025, q10, q25, q50, q75, q90, q975 = np.percentile(paths, [2.5, 10, 25, 50, 75, 90, 97.5], axis=0)
    # 对比基准情景（未加速转型线性外推）
    y_bau = y0 + 2.55 * dt

    fig, ax = plt.subplots(figsize=(10.4, 6.2))
    fig.subplots_adjust(left=0.085, right=0.835, top=0.79, bottom=0.13)
    ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="y", bottom_spine=True)

    # 预测区浅色背景面板
    ax.axvspan(t_fc[0], t_fc[-1], color=tok["panel"], alpha=0.72, zorder=0)
    ax.axvline(t_fc[0], color=tok["baseline"], lw=1.1, ls="--", alpha=0.75, zorder=3)

    # 1. 嵌套 95% / 80% / 50% 不确定性扇形带
    fan_col = sem["positive"]
    ax.fill_between(t_fc, q025, q975, color=fan_col, alpha=0.13, edgecolor="none", zorder=2)
    ax.fill_between(t_fc, q10, q90, color=fan_col, alpha=0.22, edgecolor="none", zorder=2.5)
    ax.fill_between(t_fc, q25, q75, color=fan_col, alpha=0.34, edgecolor="none", zorder=3)

    # 2. 14 条极淡的蒙特卡洛抽样轨迹（保留“分布由模拟路径构成”的质感）
    for sim_i in range(14):
        ax.plot(t_fc, paths[sim_i], color=fan_col, lw=0.65, alpha=0.20, zorder=3.2)

    # 3. 历史实测主线 + 基准外推虚线 + 中位预测实线
    ax.plot(t_hist, y_hist, color=tok["ink_primary"], lw=2.3, zorder=5)
    ax.plot(t_fc, y_bau, color=cat[5], lw=1.45, ls="--", zorder=4.5)
    ax.plot(t_fc, q50, color=sem["accent"], lw=2.4, zorder=6)
    ax.scatter([t_fc[0]], [y0], s=42, color=tok["ink_primary"], edgecolors=tok["bg"], linewidths=1.1, zorder=7)
    ax.scatter([t_fc[-1]], [q50[-1]], s=46, color=sem["accent"], edgecolors=tok["bg"], linewidths=1.1, zorder=7)

    # 分区文字标注
    y_hi_axis = 108.0
    ax.set_xlim(2015.8, 2032.3)
    ax.set_ylim(10.0, y_hi_axis)

    ax.text(2020.2, y_hi_axis - 4.0, "历史实测期", ha="center", va="top",
            fontsize=8.8, fontweight="bold", color=tok["ink_secondary"])
    ax.text(2028.4, y_hi_axis - 4.0, "蒙特卡洛情景预测区（n = 600 次模拟）", ha="center", va="top",
            fontsize=8.8, fontweight="bold", color=fan_col)
    ax.text(t_fc[0] - 0.18, 13.0, "预测起点\n2024 Q4", ha="right", va="bottom",
            fontsize=8.0, color=tok["ink_muted"], linespacing=1.25)

    # 右端防重叠直标（彻底替代传统图例框）
    ev.add_direct_end_labels(
        ax,
        items=[
            (f"95% 上界 ({q975[-1]:.0f}%)", q975[-1], tok["ink_muted"]),
            (f"80% 区间", 0.5 * (q90[-1] + q75[-1]), fan_col),
            (f"中位预测 ({q50[-1]:.0f}%)", q50[-1], sem["accent"]),
            (f"50% 下界", q25[-1], fan_col),
            (f"95% 下界 ({q025[-1]:.0f}%)", q025[-1], tok["ink_muted"]),
            (f"线性基准 ({y_bau[-1]:.0f}%)", y_bau[-1], cat[5]),
        ],
        x_end=t_fc[-1],
        x_offset_frac=0.015,
        min_sep_frac=0.072,
        fontsize=8.2,
        fontweight="bold",
        connector=True,
    )

    # 弧线编辑注释
    ev.add_curved_callout(
        ax,
        text="2028 年后不确定性\n扇面明显扩张",
        xy=(2029.5, q90[20]),
        xytext=(2025.4, y_hi_axis - 15.0),
        rad=-0.20,
        theme_ctx=ctx,
        color=tok["ink_secondary"],
        fontsize=8.3,
        ha="left",
        va="center",
    )

    ax.set_xticks([2016, 2018, 2020, 2022, 2024, 2026, 2028, 2030, 2032])
    ax.set_yticks([20, 40, 60, 80, 100])
    ax.set_ylabel("清洁电力装机占比（%）", fontsize=9.8, color=tok["ink_secondary"], labelpad=8)
    ax.tick_params(axis="x", labelsize=8.6, colors=tok["ink_muted"])
    ax.tick_params(axis="y", length=0, labelsize=8.6, colors=tok["ink_muted"])

    ev.add_editorial_header(
        fig,
        title="<中位预测>显示 2032 年清洁电力占比将突破八成，但远期尾部风险扩大",
        subtitle="历史实测与蒙特卡洛路径推演（2016–2032） | 三层<置信扇形带>分别对应 50%、80% 与 95% 预测区间",
        highlights=[{"color": sem["accent"]}],
        subtitle_highlights=[{"color": fan_col, "weight": "bold"}],
        theme_ctx=ctx,
        accent_bar=True,
        title_size=14.6,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟能源转型时间序列与 600 次随机过程推演；淡细线展示前 14 条独立抽样路径",
        note="D4 · 不确定性扇形预测带（Uncertainty Fan Ribbon）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "d4_uncertainty_fan_ribbon"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[D4] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
