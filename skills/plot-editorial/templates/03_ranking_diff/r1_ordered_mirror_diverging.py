#!/usr/bin/env python3
"""
R1 · 有序发散阶梯色带排序图 + 顶部边际 Rug（Ordered Diverging Band & Top Rug）
致敬标杆图 2（Georgios Karamanis Food Insecurity）与图.txt #11：
用阶梯发散背景色带编码区间强度，0 轴用粗白/底色线切割，顶部叠加边际密度 rug，极值点直标名称。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
import editorial_viz as ev

# === 一键换肤配置 ===
THEME = "editorial_white"   # "editorial_white" | "editorial_warm" | "editorial_dark"
CARD_BORDER = False


def build_figure(theme: str = THEME, card_border: bool = CARD_BORDER):
    ctx = ev.apply_theme(theme, lang="zh", card_border=card_border)
    tok = ctx["tokens"]
    div_cmap = ctx["div_cmap"]

    rng = np.random.default_rng(808)
    # 模拟 108 个国家/地区女性与男性重度粮食不安全率差值（百分点）
    neg_vals = np.clip(-rng.gamma(1.3, 1.10, 32), -3.8, -0.05)
    pos_vals = np.clip(rng.gamma(1.35, 1.45, 70), 0.05, 5.4)
    outliers_neg = np.array([-7.2, -4.6, -2.5])
    outliers_pos = np.array([6.2, 8.1, 10.1])
    diffs = np.sort(np.concatenate([outliers_neg, neg_vals, pos_vals, outliers_pos]))
    y_rank = np.arange(1, len(diffs) + 1)

    fig, ax = plt.subplots(figsize=(10.2, 6.4))
    fig.subplots_adjust(left=0.075, right=0.955, top=0.775, bottom=0.130)
    ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="none", bottom_spine=False)

    # 阶梯发散背景色带（-8 到 +12，每 2 个百分点一段）
    edges = np.arange(-8, 12.1, 2.0)
    norm = mcolors.TwoSlopeNorm(vmin=-8.0, vcenter=0.0, vmax=12.0)
    band_alpha = 0.58 if theme != "editorial_dark" else 0.72
    for x0, x1 in zip(edges[:-1], edges[1:]):
        mid = 0.5 * (x0 + x1)
        ax.axvspan(x0, x1, color=div_cmap(norm(mid)), alpha=band_alpha, zorder=0)
        ax.axvline(x1, color=tok["bg"], lw=1.2, zorder=1)
    # 0 轴强调分割线
    ax.axvline(0.0, color=tok["bg"], lw=2.6, zorder=2)

    # 顶部边际 rug（放在 y_top 上方，不压数据）
    y_top = len(diffs) + 4
    neg_mask = diffs < 0
    pos_mask = diffs >= 0
    ax.vlines(diffs[neg_mask], y_top + 1.5, y_top + 7.2, color=div_cmap(norm(-6.0)), lw=0.85, alpha=0.85, clip_on=False)
    ax.vlines(diffs[pos_mask], y_top + 1.5, y_top + 7.2, color=div_cmap(norm(8.0)), lw=0.85, alpha=0.85, clip_on=False)

    # 排序点列
    ax.scatter(diffs, y_rank, s=16, color=tok["ink_primary"], alpha=0.92, edgecolors="none", zorder=5)

    # 极值直标（左右两端关键样本，位置错落避免重叠，数值与数据点严格一致）
    callouts = [
        (0,  f"样本 A ({diffs[0]:+.1f})",   0.0,   7.5, "center"),
        (1,  f"样本 B ({diffs[1]:+.1f})",   0.0,   7.5, "center"),
        (2,  f"样本 C ({diffs[2]:+.1f})",  -0.2,  10.5, "center"),
        (-4, f"样本 X ({diffs[-4]:+.1f})", -1.1,   5.5, "right"),
        (-3, f"样本 Y ({diffs[-3]:+.1f})",  0.0, -14.5, "center"),
        (-2, f"样本 Z ({diffs[-2]:+.1f})",  0.0, -11.0, "center"),
        (-1, f"样本 W ({diffs[-1]:+.1f})",  0.0, -11.0, "center"),
    ]
    for idx_i, label, dx, dy, ha in callouts:
        px, py = diffs[idx_i], y_rank[idx_i]
        ax.plot([px, px + dx * 0.3], [py, py + dy * 0.72], color=tok["ink_primary"], lw=0.65, alpha=0.75, zorder=6)
        ax.text(px + dx, py + dy, label, fontsize=8.0, fontweight="bold",
                color=tok["ink_primary"], ha=ha, va="center", zorder=8)

    n_pos = int(pos_mask.sum())
    n_neg = int(neg_mask.sum())

    ax.set_xlim(-8.0, 11.8)
    ax.set_ylim(-2, y_top)
    ax.set_yticks([])
    ax.set_xticks([-6, -4, -2, 0, 2, 4, 6, 8, 10])
    ax.set_xlabel("女性相对男性重度粮食不安全率差值（百分点 pp，>0 表示女性更高）",
                  fontsize=9.5, color=tok["ink_secondary"], labelpad=8)
    ax.set_ylabel("按差值升序排列的国家 / 地区（n=108）", fontsize=9.5, color=tok["ink_secondary"], labelpad=8)
    ax.tick_params(axis="x", length=0, labelsize=8.8, colors=tok["ink_muted"], pad=5)

    ev.add_editorial_header(
        fig,
        title=f"在 {n_pos} 个经济体中<女性面临更高比例>的重度粮食不安全，仅 {n_neg} 个<男性偏高>",
        subtitle="按男女差值严格排序的 108 个国家分布 | 背景阶梯色带标示偏离强度，顶部短竖线展示边际密度聚集",
        highlights=[{"color": div_cmap(norm(8.0))}, {"color": div_cmap(norm(-6.0))}],
        theme_ctx=ctx,
        accent_bar=True,
        title_size=14.6,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟 FAO 跨国性别差异监测截面（n=108）",
        note="R1 · 阶梯发散排序点图 + 边际 Rug（Ordered Diverging）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "r1_ordered_mirror_diverging"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[R1] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
