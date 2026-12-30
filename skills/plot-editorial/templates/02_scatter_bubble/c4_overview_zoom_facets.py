#!/usr/bin/env python3
"""
C4 · 全局总览 + 局部放大联动画布（Overview + Zoom Insets via GridSpec & ConnectionPatch）
融合标杆图 4（亿万富豪放大分面）与 Rougier《Scientific Visualization》annotation-zoom 范式：
左栏全景散点带半透明编号框，右栏 3 个局部放大子图精细展示密集簇内个体标签，并用虚线跨面板相连。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import matplotlib.gridspec as gridspec
import matplotlib.pyplot as plt
import numpy as np
import editorial_viz as ev

# === 一键换肤配置 ===
THEME = "editorial_white"   # "editorial_white" | "editorial_warm" | "editorial_dark"
CARD_BORDER = False


def build_figure(theme: str = THEME, card_border: bool = CARD_BORDER):
    ctx = ev.apply_theme(theme, lang="zh", card_border=card_border)
    tok, cat = ctx["tokens"], ctx["cat6"]

    rng = np.random.default_rng(707)
    # 全局背景散点 + 3 个重点放大簇
    bg_x = rng.uniform(25, 88, 95)
    bg_y = rng.uniform(12, 160, 95)

    clusters = [
        {
            "num": "1", "name": "科技与AI", "color": cat[0],
            "bbox": (36, 155, 62, 235),
            "pts": [
                ("A. 创始人", 42, 218), ("B. 架构师", 48, 195),
                ("C. 联合人", 54, 178), ("D. 科学家", 58, 210), ("E. 总裁", 45, 166),
            ],
        },
        {
            "num": "2", "name": "消费与零售", "color": cat[1],
            "bbox": (62, 95, 86, 168),
            "pts": [
                ("F. 集团", 67, 154), ("G. 品牌", 73, 134),
                ("H. 零售", 79, 118), ("I. 服饰", 82, 146), ("J. 奢侈品", 71, 108),
            ],
        },
        {
            "num": "3", "name": "生物医药", "color": cat[2],
            "bbox": (44, 42, 68, 105),
            "pts": [
                ("K. 创新药", 49, 89), ("L. 基因", 55, 76),
                ("M. 器械", 62, 94), ("N. 疫苗", 59, 58), ("O. 诊断", 48, 54),
            ],
        },
    ]

    fig = plt.figure(figsize=(10.8, 6.8))
    gs = gridspec.GridSpec(
        3, 2, figure=fig,
        width_ratios=[1.45, 1.0],
        left=0.075, right=0.955, top=0.805, bottom=0.110,
        wspace=0.22, hspace=0.38,
    )

    ax_main = fig.add_subplot(gs[:, 0])
    ev.style_minimal_axes(ax_main, theme_ctx=ctx, grid_axis="both", bottom_spine=True, left_spine=False)
    ax_main.scatter(bg_x, bg_y, s=26, color=tok["ghost"], alpha=0.55, edgecolors="none", zorder=2)

    for cl in clusters:
        cx = [p[1] for p in cl["pts"]]
        cy = [p[2] for p in cl["pts"]]
        ax_main.scatter(cx, cy, s=52, color=cl["color"], edgecolors=tok["bg"], lw=0.8, zorder=5)
        x0, y0, x1, y1 = cl["bbox"]
        ax_main.text(
            x1 - 1.2, y1 - 3.5, cl["num"],
            fontsize=8.5, fontweight="bold", color="#FFFFFF",
            ha="right", va="top", zorder=9,
            bbox=dict(boxstyle="circle,pad=0.22", facecolor=cl["color"], edgecolor="none"),
        )

    ax_main.set_xlim(22, 91)
    ax_main.set_ylim(0, 250)
    ax_main.set_xlabel("企业创始人年龄（岁）", fontsize=9.5, color=tok["ink_secondary"], labelpad=6)
    ax_main.set_ylabel("企业核心估值（十亿美元）", fontsize=9.5, color=tok["ink_secondary"], labelpad=7)
    ax_main.set_title("全景分布与 3 个焦点行业簇", fontsize=10.5, fontweight="bold", color=tok["ink_primary"], loc="left", pad=8)
    ax_main.tick_params(axis="y", length=0, labelsize=8.4, colors=tok["ink_muted"])
    ax_main.tick_params(axis="x", labelsize=8.4, colors=tok["ink_muted"])

    # 右侧 3 个局部放大面板 + ConnectionPatch 联动连线
    for row_i, cl in enumerate(clusters):
        ax_z = fig.add_subplot(gs[row_i, 1])
        ev.style_minimal_axes(ax_z, theme_ctx=ctx, grid_axis="both", bottom_spine=True, left_spine=True)
        ax_z.set_facecolor(tok["panel"])
        for sp in ("top", "right", "bottom", "left"):
            ax_z.spines[sp].set_visible(True)
            ax_z.spines[sp].set_color(cl["color"])
            ax_z.spines[sp].set_linewidth(0.85)

        x0, y0, x1, y1 = cl["bbox"]
        cx = [p[1] for p in cl["pts"]]
        cy = [p[2] for p in cl["pts"]]
        ax_z.scatter(cx, cy, s=46, color=cl["color"], edgecolors=tok["bg"], lw=0.8, zorder=5)

        z_texts = []
        for pname, px, py in cl["pts"]:
            z_texts.append(
                ax_z.text(px, py, pname, fontsize=8.0, fontweight="bold", color=tok["ink_primary"], zorder=10)
            )
        ax_z.set_xlim(x0, x1)
        ax_z.set_ylim(y0, y1)
        ax_z.set_title(
            f"簇 {cl['num']} · {cl['name']}（局部放大）",
            fontsize=9.6, fontweight="bold", color=cl["color"], loc="left", pad=4,
        )
        ax_z.tick_params(labelsize=7.6, colors=tok["ink_muted"], length=2)
        ev.repel_labels(ax_z, z_texts, x=cx, y=cy, theme_ctx=ctx, expand=(1.2, 1.3))
        ev.add_zoom_connector(fig, ax_main, ax_z, cl["bbox"], color=cl["color"], lw=0.9)

    ev.add_editorial_header(
        fig,
        title="高估值企业呈现明显的行业年龄分层：科技偏年轻高估值、消费偏成熟稳健",
        subtitle="全球头部企业估值与创始人年龄全景（左）及三大焦点集群局部放大（右，n=110）",
        theme_ctx=ctx,
        accent_bar=True,
        title_size=14.8,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟全球头部企业估值截面数据（n=110）",
        note="C4 · 总览 + 局部放大联动画布（Overview + Zoom Insets）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "c4_overview_zoom_facets"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[C4] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
