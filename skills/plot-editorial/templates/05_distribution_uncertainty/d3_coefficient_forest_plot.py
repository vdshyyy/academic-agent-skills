#!/usr/bin/env python3
"""
D3 · 回归系数森林图（Editorial Coefficient Forest Plot）
适用场景：多变量线性/Logistic/Cox 回归系数或 Meta 分析效应量展示，
采用 50% 粗条 + 95% 细线双层置信区间、零效应虚线、斑马行底纹与右侧等宽数值表。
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

    # 内置模拟多变量回归结果：(变量名, 所属分组, 点估计 beta, 标准误 SE)
    records = [
        ("补贴激励力度（+1 SD）",     "政策干预",  0.34, 0.055),
        ("碳足迹透明标签曝光",         "政策干预",  0.24, 0.048),
        ("绿色通道便捷度评分",         "政策干预",  0.19, 0.052),
        ("社区环保规范认同感",         "社会心理",  0.28, 0.058),
        ("家庭可支配收入（对数）",     "个体特征",  0.13, 0.046),
        ("高等教育学历（本科+）",      "个体特征",  0.07, 0.051),
        ("年龄（每增加 10 岁）",       "个体特征", -0.04, 0.044),
        ("城市通勤距离（+10 km）",     "结构约束", -0.17, 0.049),
        ("替代品溢价感知指数",         "结构约束", -0.29, 0.053),
        ("消费习惯转换摩擦成本",       "结构约束", -0.36, 0.057),
    ]

    n = len(records)
    ys = np.arange(n - 1, -1, -1, dtype=float)

    fig, ax = plt.subplots(figsize=(10.6, 6.6))
    fig.subplots_adjust(left=0.235, right=0.755, top=0.79, bottom=0.135)
    ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="x", bottom_spine=True, left_spine=False)

    # 交替斑马底纹（增强横向视觉对齐）
    for i, y in enumerate(ys):
        if i % 2 == 0:
            ax.axhspan(y - 0.44, y + 0.44, color=tok["panel"], alpha=0.85, zorder=0)

    # 分组之间的轻细水平分割线
    prev_grp = records[0][1]
    for i in range(1, n):
        if records[i][1] != prev_grp:
            sep_y = 0.5 * (ys[i - 1] + ys[i])
            ax.axhline(sep_y, color=tok["grid"], lw=0.9, ls="-", zorder=1)
            prev_grp = records[i][1]

    # 零效应基准竖线
    ax.axvline(0.0, color=tok["baseline"], lw=1.25, ls="--", alpha=0.85, zorder=2)

    # 绘制双层置信区间（95% 细线 + 50% 粗线）与中心点估计
    x_table = 0.57
    for y, (name, grp, beta, se) in zip(ys, records):
        ci95_lo, ci95_hi = beta - 1.96 * se, beta + 1.96 * se
        ci50_lo, ci50_hi = beta - 0.674 * se, beta + 0.674 * se

        if ci95_lo > 0:
            col = sem["positive"]
            sig_tag = "*"
        elif ci95_hi < 0:
            col = sem["negative"]
            sig_tag = "*"
        else:
            col = sem["neutral"]
            sig_tag = ""

        # 95% CI 细线
        ax.plot([ci95_lo, ci95_hi], [y, y], color=col, lw=1.5, alpha=0.72, solid_capstyle="round", zorder=4)
        # 50% CI 粗条
        ax.plot([ci50_lo, ci50_hi], [y, y], color=col, lw=4.6, alpha=0.92, solid_capstyle="round", zorder=5)
        # 点估计实心圆点
        ax.scatter(
            [beta], [y], s=58, color=col,
            edgecolors=tok["bg"], linewidths=1.2, zorder=6,
        )

        # 右侧等宽对齐数值表：beta [95% CI]
        val_txt = f"{beta:+.2f}  [{ci95_lo:+.2f}, {ci95_hi:+.2f}]{sig_tag}"
        ax.text(
            x_table, y, val_txt,
            ha="left", va="center",
            fontsize=8.3, fontfamily="monospace",
            fontweight="bold" if sig_tag else "normal",
            color=col if sig_tag else tok["ink_muted"],
            clip_on=False, zorder=10,
        )

    # 右侧表格列头与顶部分区提示
    ax.text(
        x_table, ys[0] + 0.72, "β 估计  [95% 置信区间]",
        ha="left", va="bottom",
        fontsize=8.4, fontweight="bold", color=tok["ink_secondary"],
        clip_on=False, zorder=10,
    )
    ax.text(
        -0.50, ys[0] + 0.72, "← 抑制可持续消费",
        ha="left", va="bottom", fontsize=8.2, fontweight="bold", color=sem["negative"],
    )
    ax.text(
        0.50, ys[0] + 0.72, "促进可持续消费 →",
        ha="right", va="bottom", fontsize=8.2, fontweight="bold", color=sem["positive"],
    )

    ax.set_yticks(ys)
    ax.set_yticklabels([r[0] for r in records], fontsize=9.0, color=tok["ink_primary"])
    ax.tick_params(axis="y", length=0, pad=8)
    ax.set_xlim(-0.54, 0.54)
    ax.set_ylim(-0.65, n - 0.15)
    ax.set_xticks([-0.4, -0.2, 0.0, 0.2, 0.4])
    ax.set_xticklabels(["-0.4", "-0.2", "0.0", "+0.2", "+0.4"], fontsize=8.6, color=tok["ink_muted"])
    ax.set_xlabel("标准化回归系数 β（控制地区与时间固定效应）", fontsize=9.6, color=tok["ink_secondary"], labelpad=8)

    ev.add_editorial_header(
        fig,
        title="激励与透明标签呈<正向显著>效应，溢价与转换成本则呈<负向显著>阻碍",
        subtitle="多变量 OLS 回归标准化效应森林图 | 粗条 = 50% CI，细线 = 95% CI，<灰点>表示 95% CI 跨越零线（不显著）",
        highlights=[{"color": sem["positive"]}, {"color": sem["negative"]}],
        subtitle_highlights=[{"color": sem["neutral"], "weight": "bold"}],
        theme_ctx=ctx,
        accent_bar=True,
        title_size=14.6,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟居民消费行为调查多元回归结果（N = 2,480，调整后 R² = 0.41）；* 表示 p < 0.05",
        note="D3 · 回归系数森林图（Editorial Forest Plot）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "d3_coefficient_forest_plot"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[D3] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
