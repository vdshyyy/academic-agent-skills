#!/usr/bin/env python3
"""
C3 · 多维气泡四象限图（Annotated Bubble Plot with Quadrant References）
致敬图.txt #10（web-bubble-plot-with-annotations-and-custom-features）：
4 维同时编码（X、Y、气泡面积、分类色），内置均值十字虚线划分四象限，并直标象限诊断结论。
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
    tok, cat = ctx["tokens"], ctx["cat6"]

    # 模拟 18 个城市群：人均研发支出（千元）、高新产值增速（%）、经济体量（万亿，映射面积）、区域组
    cities = [
        ("深圳",   18.4, 11.8, 3.6, 0),
        ("上海",   16.2,  8.6, 4.9, 1),
        ("北京",   19.6,  8.1, 4.5, 2),
        ("苏州",   14.8, 10.4, 2.6, 1),
        ("杭州",   15.5, 11.2, 2.1, 1),
        ("合肥",   12.6, 12.9, 1.3, 1),
        ("成都",   10.2,  9.8, 2.3, 3),
        ("武汉",   11.5,  9.1, 2.0, 3),
        ("广州",   11.8,  7.2, 3.1, 0),
        ("南京",   13.4,  7.9, 1.8, 1),
        ("西安",   11.2,  8.4, 1.2, 3),
        ("重庆",    7.8,  8.9, 3.1, 3),
        ("天津",    9.6,  5.6, 1.7, 2),
        ("青岛",    8.9,  6.8, 1.6, 2),
        ("宁波",   10.8,  7.4, 1.7, 1),
        ("长沙",    9.4,  9.2, 1.5, 3),
        ("郑州",    7.2,  6.4, 1.4, 2),
        ("沈阳",    6.5,  5.2, 0.9, 2),
    ]
    group_names = ["珠三角", "长三角", "环渤海", "中西部"]
    group_cols = [cat[1], cat[2], cat[0], cat[3]]

    xs = np.array([c[1] for c in cities])
    ys = np.array([c[2] for c in cities])
    vols = np.array([c[3] for c in cities])
    grps = np.array([c[4] for c in cities])
    # 面积与数值严格成正比（而非半径）
    sizes = vols * 145.0

    xm, ym = float(np.mean(xs)), float(np.mean(ys))

    fig, ax = plt.subplots(figsize=(10.0, 6.4))
    fig.subplots_adjust(left=0.085, right=0.955, top=0.765, bottom=0.130)
    ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="both", bottom_spine=True, left_spine=False)

    # 四象限参考十字虚线
    ax.axvline(xm, color=tok["baseline"], lw=1.0, ls="--", alpha=0.65, zorder=2)
    ax.axhline(ym, color=tok["baseline"], lw=1.0, ls="--", alpha=0.65, zorder=2)

    # 象限角标（克制半透明提示）
    ax.text(20.6, 13.7, "高投入 · 高增长\n（领跑象限）", fontsize=8.5, fontweight="bold",
            color=cat[2], ha="right", va="top", alpha=0.85)
    ax.text(5.4, 13.7, "低投入 · 高追赶\n（潜力象限）", fontsize=8.3,
            color=tok["ink_muted"], ha="left", va="top")
    ax.text(20.6, 4.4, "高投入 · 稳态成熟", fontsize=8.3,
            color=tok["ink_muted"], ha="right", va="bottom")
    ax.text(5.4, 4.4, "转型承压象限", fontsize=8.3,
            color=tok["ink_muted"], ha="left", va="bottom")

    for gi, (gname, gcol) in enumerate(zip(group_names, group_cols)):
        m = grps == gi
        ax.scatter(
            xs[m], ys[m], s=sizes[m], color=gcol, alpha=0.68,
            edgecolors=gcol, linewidths=1.2, label=gname, zorder=5,
        )

    ax.set_xlim(5.0, 21.0)
    ax.set_ylim(4.0, 14.2)
    ax.set_xlabel("人均研发支出（千元 / 人）", fontsize=9.6, color=tok["ink_secondary"], labelpad=6)
    ax.set_ylabel("高新技术产值年增速（%）", fontsize=9.6, color=tok["ink_secondary"], labelpad=7)
    ax.tick_params(axis="y", length=0, labelsize=8.6, colors=tok["ink_muted"])
    ax.tick_params(axis="x", labelsize=8.6, colors=tok["ink_muted"])

    # 顶部无框分组图例 + 气泡面积标尺说明
    ax.legend(
        loc="lower left", bbox_to_anchor=(0.0, 1.015),
        ncol=4, frameon=False, fontsize=8.5, markerscale=0.45,
        handletextpad=0.35, columnspacing=1.2,
    )
    ax.text(
        1.0, 1.032, f"气泡面积 ∝ 经济体量（1–5 万亿元） | 虚线为均值（{xm:.1f}千元, {ym:.1f}%）",
        transform=ax.transAxes, fontsize=8.0, color=tok["ink_muted"], ha="right", va="bottom",
    )

    # 按气泡半径 sqrt(size) 动态计算标注偏移，避开气泡边缘、均值虚线与画布边界，并附加背景同色文字描边
    ev.place_bubble_labels(
        ax, xs, ys, sizes, [c[0] for c in cities],
        theme_ctx=ctx,
        fontsize=8.5,
        fontweight="bold",
        pad_px=5.5,
        avoid_hlines=[ym],
        avoid_vlines=[xm],
        preferred_angles={"重庆": 90.0, "上海": 90.0, "北京": 135.0, "深圳": 90.0, "杭州": 90.0},
        halo=True,
        halo_lw=2.2,
    )

    ev.add_editorial_header(
        fig,
        title="研发密度与高新增速呈四象限分化：深圳、杭州与合肥领跑高增长区",
        subtitle="18 个重点城市创新投入、产值增速与经济体量四维评估 | 气泡面积按 GDP 严格线性缩放",
        theme_ctx=ctx,
        accent_bar=True,
        title_size=14.8,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟重点城市创新统计截面（n=18）",
        note="C3 · 多维气泡四象限图（Quadrant Bubble）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "c3_annotated_bubble_quadrant"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[C3] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
