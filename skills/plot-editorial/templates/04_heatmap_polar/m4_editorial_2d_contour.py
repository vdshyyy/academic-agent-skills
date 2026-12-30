#!/usr/bin/env python3
"""
M4 · 二维核密度等高线分层热图 + 边际分布（Editorial 2D KDE Contour + Marginals）
吸收 Rougier《Scientific Visualization》分层等高线美学与 PMC 顶刊空间密度图：
大样本下彻底消除散点重叠，用感知均匀连续色阶 + 细等高线 + 顶/右双边际密度呈现双峰联合分布。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import matplotlib.gridspec as gridspec
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
from scipy.stats import gaussian_kde
import editorial_viz as ev

# === 一键换肤配置 ===
THEME = "editorial_white"   # "editorial_white" | "editorial_warm" | "editorial_dark"
CARD_BORDER = False


def build_figure(theme: str = THEME, card_border: bool = CARD_BORDER):
    ctx = ev.apply_theme(theme, lang="zh", card_border=card_border)
    tok, cat = ctx["tokens"], ctx["cat6"]
    seq_cmap = ctx["seq_cmap"]

    rng = np.random.default_rng(1111)
    # 构造 2,400 个双峰生态气候样点（年均温 ℃ vs 年降水量 mm）
    x1, y1 = rng.multivariate_normal([13.5, 920], [[4.5, 110], [110, 26000]], 1400).T
    x2, y2 = rng.multivariate_normal([21.8, 1680], [[5.8, -95], [-95, 42000]], 1000).T
    x = np.concatenate([x1, x2])
    y = np.concatenate([y1, y2])

    xg = np.linspace(5.0, 29.0, 140)
    yg = np.linspace(250.0, 2450.0, 140)
    XX, YY = np.meshgrid(xg, yg)
    kde2d = gaussian_kde(np.vstack([x, y]))
    ZZ = kde2d(np.vstack([XX.ravel(), YY.ravel()])).reshape(XX.shape)

    fig = plt.figure(figsize=(9.6, 6.8))
    gs = gridspec.GridSpec(
        2, 2, figure=fig,
        width_ratios=[4.2, 1.0], height_ratios=[1.0, 4.0],
        left=0.095, right=0.835, top=0.805, bottom=0.120,
        wspace=0.06, hspace=0.06,
    )

    ax_main = fig.add_subplot(gs[1, 0])
    ax_top = fig.add_subplot(gs[0, 0], sharex=ax_main)
    ax_right = fig.add_subplot(gs[1, 1], sharey=ax_main)

    # 主面板：分层 2D 核密度填充 + 极细轮廓线 + 抽样微点
    ev.style_minimal_axes(ax_main, theme_ctx=ctx, grid_axis="none", bottom_spine=True, left_spine=True)
    levels = np.linspace(ZZ.max() * 0.08, ZZ.max() * 1.02, 9)
    cf = ax_main.contourf(XX, YY, ZZ, levels=levels, cmap=seq_cmap, alpha=0.92, zorder=2)
    ax_main.contour(XX, YY, ZZ, levels=levels, colors=tok["bg"], linewidths=0.75, alpha=0.65, zorder=3)
    ax_main.scatter(x[::12], y[::12], s=7, color=tok["ink_primary"], alpha=0.18, edgecolors="none", zorder=4)

    # 双峰核心标注
    ax_main.text(13.5, 920, "温带湿润峰\n(13.5℃, 920mm)", fontsize=8.0, fontweight="bold",
                 color="#FFFFFF" if theme != "editorial_dark" else "#1E1E24",
                 ha="center", va="center", zorder=6)
    ax_main.text(21.8, 1680, "亚热带季风峰\n(21.8℃, 1680mm)", fontsize=8.0, fontweight="bold",
                 color="#FFFFFF" if theme != "editorial_dark" else "#1E1E24",
                 ha="center", va="center", zorder=6)

    ax_main.set_xlim(5.5, 28.5)
    ax_main.set_ylim(300, 2400)
    ax_main.set_xlabel("年均气温（℃）", fontsize=9.6, color=tok["ink_secondary"], labelpad=6)
    ax_main.set_ylabel("年均降水量（mm）", fontsize=9.6, color=tok["ink_secondary"], labelpad=7)
    ax_main.tick_params(labelsize=8.5, colors=tok["ink_muted"])

    # 顶部边际 X 密度
    ev.style_minimal_axes(ax_top, theme_ctx=ctx, grid_axis="none", bottom_spine=True, left_spine=False)
    kx = gaussian_kde(x)(xg)
    ax_top.fill_between(xg, 0, kx, color=cat[0], alpha=0.28, edgecolor="none")
    ax_top.plot(xg, kx, color=cat[0], lw=1.6)
    ax_top.set_yticks([])
    ax_top.tick_params(axis="x", labelbottom=False, length=0)

    # 右侧边际 Y 密度
    ev.style_minimal_axes(ax_right, theme_ctx=ctx, grid_axis="none", bottom_spine=False, left_spine=True)
    ky = gaussian_kde(y)(yg)
    ax_right.fill_betweenx(yg, 0, ky, color=cat[2], alpha=0.28, edgecolor="none")
    ax_right.plot(ky, yg, color=cat[2], lw=1.6)
    ax_right.set_xticks([])
    ax_right.tick_params(axis="y", labelleft=False, length=0)

    # 最右侧细长色条（科学计数缩放 ×10⁻⁴，刻度紧凑不裁切）
    cax = fig.add_axes([0.858, 0.120, 0.015, 0.530])
    cb = fig.colorbar(cf, cax=cax)
    cb.outline.set_visible(False)
    cb.ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v * 1e4:.1f}"))
    cb.ax.tick_params(labelsize=7.8, colors=tok["ink_muted"], length=2)
    cb.set_label(r"联合核密度（$\times 10^{-4}$）", fontsize=8.4, color=tok["ink_secondary"], labelpad=6)

    ev.add_editorial_header(
        fig,
        title="2,400 个生态监测样点呈明显气候双峰聚类，温带与季风区界限清晰",
        subtitle="二维核密度分层等高线（2D KDE）+ 顶部/右侧一维边际密度 | 彻底规避大样本散点重叠遮挡",
        theme_ctx=ctx,
        accent_bar=True,
        title_size=14.6,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟区域气象生态网格观测（N=2,400，高斯核密度估计）",
        note="M4 · 二维核密度等高线热图（2D KDE Contour）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "m4_editorial_2d_contour"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[M4] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
