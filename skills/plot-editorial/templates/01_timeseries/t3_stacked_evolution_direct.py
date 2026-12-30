#!/usr/bin/env python3
"""
T3 · 直标堆叠结构演变 + 背景剪影对照（Stacked Evolution & Silhouette Facets）
灵感源自 Cédric Scherer 星椋鸟经典作品与图.txt #6：
左侧展示堆叠总量演变并末端直标，右侧分面把主导品类作为暗影轮廓置底对照各细分品类增长。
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

    years = np.arange(2000, 2026)
    t = (years - 2000) / 25.0

    # 内置模拟数据：电力装机容量结构演变（GW）
    coal = 420 + 780 * (1 / (1 + np.exp(-6.5 * (t - 0.42)))) - 80 * np.maximum(0, t - 0.78) * 3.0
    hydro = 110 + 270 * (t ** 0.85)
    wind = 5 + 520 * (t ** 2.35)
    solar = 2 + 860 * (np.maximum(0, t - 0.30) ** 2.65)
    nuclear = 18 + 75 * (t ** 1.15)

    stacks = [
        ("煤电（参照主力）", coal, tok["baseline"]),
        ("光伏发电", solar, cat[1]),
        ("风力发电", wind, cat[2]),
        ("水力发电", hydro, cat[0]),
        ("核电", nuclear, cat[4]),
    ]

    fig = plt.figure(figsize=(11.2, 6.2))
    gs = gridspec.GridSpec(
        2, 3, figure=fig,
        width_ratios=[1.45, 1.0, 1.0],
        left=0.070, right=0.960, top=0.795, bottom=0.115,
        wspace=0.26, hspace=0.34,
    )

    # 左侧总览：堆叠面积 + 末端直标
    ax_left = fig.add_subplot(gs[:, 0])
    ev.style_minimal_axes(ax_left, theme_ctx=ctx, grid_axis="y", bottom_spine=True)
    ys_list = [s[1] for s in stacks]
    cols_left = [tok["ghost"], cat[1], cat[2], cat[0], cat[4]]
    ax_left.stackplot(years, ys_list, colors=cols_left, alpha=0.86, edgecolor=tok["bg"], linewidth=0.7)
    ax_left.set_title("总装机结构堆叠（GW）", fontsize=10.5, fontweight="bold", color=tok["ink_primary"], loc="left", pad=8)
    ax_left.set_xlim(2000, 2029.8)
    ax_left.set_ylim(0, 3150)
    ax_left.set_xticks([2000, 2010, 2020, 2025])
    ax_left.set_yticks([0, 1000, 2000, 3000])
    ax_left.tick_params(axis="y", labelsize=8.3, colors=tok["ink_muted"], length=0)
    ax_left.tick_params(axis="x", labelsize=8.3, colors=tok["ink_muted"])

    # 计算堆叠末端中心位置并做防碰撞直标
    cum = np.cumsum([s[-1] for s in ys_list])
    mids = np.concatenate([[cum[0] / 2], 0.5 * (cum[:-1] + cum[1:])])
    end_items = [
        (f"{name.split('（')[0]} {val[-1]:.0f}", float(mid), col if i > 0 else tok["ink_secondary"])
        for i, ((name, val, _), mid, col) in enumerate(zip(stacks, mids, cols_left))
    ]
    ev.add_direct_end_labels(ax_left, end_items, x_end=2025.0, x_offset_frac=0.015, min_sep_frac=0.068, fontsize=8.0)

    # 右侧 2×2 分面：以煤电轮廓为背景剪影对照 4 类清洁能源
    sub_series = stacks[1:]
    for i, (sname, svals, scol) in enumerate(sub_series):
        r, c = divmod(i, 2)
        ax = fig.add_subplot(gs[r, c + 1])
        ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="y", bottom_spine=True)
        # 背景煤电参照剪影
        ax.fill_between(years, 0, coal, color=tok["ghost"], alpha=0.38, edgecolor="none", zorder=1)
        ax.plot(years, coal, color=tok["ghost"], lw=0.8, alpha=0.8, zorder=2)
        # 焦点清洁能源面积
        ax.fill_between(years, 0, svals, color=scol, alpha=0.82, edgecolor="none", zorder=3)
        ax.plot(years, svals, color=scol, lw=1.6, zorder=4)

        ax.set_title(sname, fontsize=10.2, fontweight="bold", color=scol, loc="left", pad=5)
        ax.set_xlim(2000, 2025.5)
        ax.set_ylim(0, 1300)
        ax.set_xticks([2000, 2012, 2025])
        ax.set_yticks([0, 600, 1200])
        ax.tick_params(axis="y", labelsize=7.8, colors=tok["ink_muted"], length=0)
        ax.tick_params(axis="x", labelsize=7.8, colors=tok["ink_muted"])
        if c == 1:
            ax.tick_params(axis="y", labelleft=False)
        if r == 0:
            ax.tick_params(axis="x", labelbottom=False, length=0)
        if i == 0:
            ev.add_curved_callout(
                ax, "煤电装机参照轮廓", xy=(2016, coal[16] * 0.85), xytext=(2001.2, 1080),
                rad=-0.18, theme_ctx=ctx, color=tok["ink_secondary"], fontsize=7.6,
            )

    ev.add_editorial_header(
        fig,
        title="2015 年后<光伏>与<风电>接棒增长，与传统煤电剪影形成鲜明追赶态势",
        subtitle="全国分电源装机容量演变（GW，2000–2025） | 左为堆叠总览直标，右为各清洁能源相对煤电轮廓的同期对照",
        highlights=[{"color": cat[1]}, {"color": cat[2]}],
        theme_ctx=ctx,
        accent_bar=True,
        title_size=14.8,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟能源装机年度统计序列（2000–2025）",
        note="T3 · 直标堆叠 + 背景剪影分面（Stacked & Silhouette）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "t3_stacked_evolution_direct"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[T3] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
