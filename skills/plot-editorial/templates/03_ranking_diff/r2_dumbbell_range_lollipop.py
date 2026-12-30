#!/usr/bin/env python3
"""
R2 · 区间哑铃 / 记录演变棒棒糖图（Dumbbell Range & Gap Lollipop）
致敬图.txt #14（Mario Kart World Records）与哑铃对比图：
双色端点 + 灰阶跨度连线 + 右侧直标降幅/增幅 Δ + 全局均值竖线参考。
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

    # 内置模拟数据：10 项核心任务在模型优化前（基线耗时 ms）与优化后（新版耗时 ms）的对比
    records = [
        ("高频订单撮合",     148,  62),
        ("多因子风控评分",   132,  58),
        ("实时图像质检",     165,  84),
        ("千万行聚合查询",   124,  52),
        ("长文档向量检索",   112,  49),
        ("路径动态重规划",   138,  76),
        ("语音端点检测",      88,  38),
        ("推荐粗排打分",      96,  48),
        ("时序异常诊断",     104,  61),
        ("报表并发渲染",      82,  51),
    ]
    # 按优化后降幅从大到小排序
    records.sort(key=lambda r: (r[1] - r[2]), reverse=False)

    names = [r[0] for r in records]
    before = np.array([r[1] for r in records], dtype=float)
    after = np.array([r[2] for r in records], dtype=float)
    y_pos = np.arange(len(records))

    mean_after = float(np.mean(after))
    mean_before = float(np.mean(before))

    fig, ax = plt.subplots(figsize=(10.2, 6.2))
    fig.subplots_adjust(left=0.165, right=0.885, top=0.790, bottom=0.125)
    ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="x", bottom_spine=True)

    # 均值参考虚线
    ax.axvline(mean_after, color=sem["positive"], lw=1.0, ls="--", alpha=0.65, zorder=1)
    ax.axvline(mean_before, color=sem["accent"], lw=1.0, ls="--", alpha=0.55, zorder=1)
    ax.text(mean_after, len(records) - 0.35, f"优化后均值 {mean_after:.0f}ms",
            fontsize=7.8, fontweight="bold", color=sem["positive"], ha="center", va="bottom")
    ax.text(mean_before, len(records) - 0.35, f"基线均值 {mean_before:.0f}ms",
            fontsize=7.8, fontweight="bold", color=sem["accent"], ha="center", va="bottom")

    # 哑铃连线与双色端点
    for yi, b, a in zip(y_pos, before, after):
        ax.plot([a, b], [yi, yi], color=tok["ghost"], lw=2.8, solid_capstyle="round", zorder=2)
        ax.scatter([a], [yi], color=sem["positive"], s=68, edgecolors=tok["bg"], lw=1.1, zorder=4)
        ax.scatter([b], [yi], color=sem["accent"], s=68, edgecolors=tok["bg"], lw=1.1, zorder=4)

        # 端点数值小标（附加背景同色细描边，避免跨越均值参考虚线时粘连）
        t_a = ax.text(a - 3.5, yi, f"{a:.0f}", fontsize=7.8, fontweight="bold",
                      color=sem["positive"], ha="right", va="center", zorder=6)
        t_b = ax.text(b + 3.5, yi, f"{b:.0f}", fontsize=7.8,
                      color=sem["accent"], ha="left", va="center", zorder=6)
        ev.apply_text_halo([t_a, t_b], theme_ctx=ctx, linewidth=2.2)

        # 右侧对齐的绝对降幅 Δ 列
        pct = (b - a) / b * 100.0
        ax.text(182.0, yi, f"-{b - a:.0f} ms (-{pct:.0f}%)",
                fontsize=8.1, fontfamily="monospace", fontweight="bold",
                color=tok["ink_secondary"], ha="left", va="center", clip_on=False)

    ax.text(182.0, len(records) - 0.35, "降幅 Δ (%)", fontsize=8.0, fontweight="bold",
            color=tok["ink_muted"], ha="left", va="bottom", clip_on=False)

    ax.set_yticks(y_pos)
    ax.set_yticklabels(names, fontsize=9.2, fontweight="bold", color=tok["ink_primary"])
    ax.set_xlim(18, 178)
    ax.set_ylim(-0.7, len(records) - 0.1)
    ax.set_xticks([40, 80, 120, 160])
    ax.set_xlabel("P95 端到端推理延迟（毫秒 ms，越低越好）", fontsize=9.5, color=tok["ink_secondary"], labelpad=6)
    ax.tick_params(axis="y", length=0, pad=8)
    ax.tick_params(axis="x", labelsize=8.6, colors=tok["ink_muted"])

    ev.add_editorial_header(
        fig,
        title="架构重构将 10 项核心任务延迟从<基线均值 119ms>压降至<新版 58ms>",
        subtitle="按绝对降幅从高到低排序 | 彩色圆点分别标示优化前后 P95 延迟，右侧列给出精确降幅与百分比",
        highlights=[{"color": sem["accent"]}, {"color": sem["positive"]}],
        theme_ctx=ctx,
        accent_bar=True,
        title_size=14.8,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟系统压测基准报告（每项任务 10,000 次请求 P95）",
        note="R2 · 区间哑铃对比图（Dumbbell Gap Plot）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "r2_dumbbell_range_lollipop"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[R2] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
