#!/usr/bin/env python3
"""
M1 · 点阵热图 + 极坐标径向组合图（Dot Matrix Heatmap + Radial Barplot Combo）
致敬图.txt #1（web-heatmap-and-radial-barchart-plastics）：
左栏以有序点阵热图展示 12 个主体在 6 类细分维度上的占比结构，右栏极坐标环形柱展示总量排行，共享连续色条。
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
    tok = ctx["tokens"]
    seq_cmap = ctx["seq_cmap"]

    rng = np.random.default_rng(909)
    entities = [
        "品牌 A", "品牌 B", "品牌 C", "品牌 D", "品牌 E", "品牌 F",
        "品牌 G", "品牌 H", "品牌 I", "品牌 J", "品牌 K", "品牌 L",
    ]
    materials = ["PET", "HDPE", "PP", "LDPE", "PS", "其他"]

    # 生成占比矩阵（每行和为 1）及总量
    raw = rng.gamma(1.3, 1.0, (len(entities), len(materials)))
    raw[:, 0] += np.linspace(2.6, 0.4, len(entities))
    raw[:, 2] += rng.uniform(0.2, 1.5, len(entities))
    props = raw / raw.sum(axis=1, keepdims=True)
    totals = np.linspace(860, 140, len(entities)) + rng.normal(0, 18, len(entities))
    totals = np.clip(totals, 120, 920)

    fig = plt.figure(figsize=(11.0, 6.5))
    gs = gridspec.GridSpec(
        1, 2, figure=fig,
        width_ratios=[1.15, 1.0],
        left=0.090, right=0.955, top=0.785, bottom=0.180, wspace=0.22,
    )

    # 左栏：点阵比例热图
    ax_hm = fig.add_subplot(gs[0, 0])
    ev.style_minimal_axes(ax_hm, theme_ctx=ctx, grid_axis="none", bottom_spine=False)
    for r in range(len(entities)):
        ax_hm.axhline(r, color=tok["grid"], lw=0.55, zorder=0)
        for c in range(len(materials)):
            val = props[r, c]
            ax_hm.scatter(
                c, r,
                s=90 + val * 260,
                color=seq_cmap(min(val * 1.35, 1.0)),
                edgecolors=tok["bg"], lw=0.7, zorder=4,
            )

    ax_hm.invert_yaxis()
    ax_hm.set_xlim(-0.6, len(materials) - 0.4)
    ax_hm.set_ylim(len(entities) - 0.4, -0.7)
    ax_hm.set_xticks(range(len(materials)))
    ax_hm.set_xticklabels(materials, fontsize=8.8, fontweight="bold", color=tok["ink_secondary"])
    ax_hm.xaxis.tick_top()
    ax_hm.set_yticks(range(len(entities)))
    ax_hm.set_yticklabels(entities, fontsize=8.8, fontweight="bold", color=tok["ink_primary"])
    ax_hm.tick_params(length=0, pad=6)
    ax_hm.set_title("各品牌内部包装材质占比（点阵热图）", fontsize=10.2, fontweight="bold",
                    color=tok["ink_primary"], loc="left", pad=22)

    # 底部细长水平 colorbar（与底部分割线留足安全间距）
    cax = fig.add_axes([0.11, 0.116, 0.36, 0.017])
    sm_obj = plt.cm.ScalarMappable(cmap=seq_cmap, norm=plt.Normalize(0.0, 0.75))
    cb = fig.colorbar(sm_obj, cax=cax, orientation="horizontal")
    cb.outline.set_visible(False)
    cb.set_ticks([0.0, 0.25, 0.50, 0.75])
    cb.set_ticklabels(["0%", "25%", "50%", "75%"])
    cb.ax.tick_params(labelsize=7.8, colors=tok["ink_muted"], length=2)
    cb.set_label("单类材质占该品牌回收总量比重", fontsize=8.0, color=tok["ink_secondary"], labelpad=3)

    # 右栏：极坐标径向总量柱图
    ax_rad = fig.add_subplot(gs[0, 1], projection="polar")
    ax_rad.set_facecolor(tok["bg"])
    ax_rad.set_theta_offset(np.pi / 2.0)
    ax_rad.set_theta_direction(-1)

    n = len(entities)
    angles = np.linspace(0, 2 * np.pi * 0.86, n, endpoint=False)
    width = (2 * np.pi * 0.86) / n * 0.72
    inner_r = 220.0

    bar_cols = [seq_cmap(0.25 + 0.72 * (t / totals.max())) for t in totals]
    ax_rad.bar(angles, totals, width=width, bottom=inner_r, color=bar_cols,
               alpha=0.92, edgecolor=tok["bg"], linewidth=0.9, zorder=3)

    # 同心虚线参考环
    for rv in (300, 600, 900):
        ax_rad.plot(np.linspace(0, 2 * np.pi, 180), np.full(180, inner_r + rv),
                    color=tok["grid"], lw=0.7, ls="--", zorder=1)
        ax_rad.text(2 * np.pi * 0.93, inner_r + rv, f"{rv}", fontsize=7.4,
                    color=tok["ink_muted"], ha="center", va="center")

    ev.place_polar_labels(
        ax_rad, angles, inner_r + totals, entities,
        theme_ctx=ctx, fontsize=8.0, pad=55, fontweight="bold",
    )
    ax_rad.set_ylim(0, inner_r + 1080)
    ax_rad.set_xticks([])
    ax_rad.set_yticks([])
    ax_rad.spines["polar"].set_visible(False)
    ax_rad.grid(False)
    ax_rad.set_title("回收总量径向排序（吨）", fontsize=10.2, fontweight="bold",
                     color=tok["ink_primary"], loc="left", pad=16)

    ev.add_editorial_header(
        fig,
        title="头部品牌包装回收高度集中于 PET 材质，尾部品牌材质结构更分散",
        subtitle="12 家消费品企业包装回收材质占比矩阵（左）与年度回收总量径向对比（右）",
        theme_ctx=ctx,
        accent_bar=True,
        title_size=14.8,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟包装环保审计数据集（n=12 品牌 × 6 材质）",
        note="M1 · 点阵热图 + 极坐标径向组合（Heatmap & Radial Combo）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "m1_heatmap_radial_combo"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[M1] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
