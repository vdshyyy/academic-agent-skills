#!/usr/bin/env python3
"""
R4 · 高亮排名跃迁图（Highlighted Bump & Slope Chart）
适用场景：多期排名变化或两期斜率跃迁，仅高亮 2–3 条焦点路径，其余退为灰影，首尾两端直标名称与名次。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import matplotlib.pyplot as plt
import numpy as np
from scipy.interpolate import make_interp_spline
import editorial_viz as ev

# === 一键换肤配置 ===
THEME = "editorial_white"   # "editorial_white" | "editorial_warm" | "editorial_dark"
CARD_BORDER = False


def build_figure(theme: str = THEME, card_border: bool = CARD_BORDER):
    ctx = ev.apply_theme(theme, lang="zh", card_border=card_border)
    tok, cat, sem = ctx["tokens"], ctx["cat6"], ctx["semantic"]

    years = np.array([2020, 2021, 2022, 2023, 2024, 2025], dtype=float)
    # 8 项编程语言/技术栈 6 年生态热度排名（1 为榜首）
    rankings = {
        "Python":     ([2, 2, 1, 1, 1, 1], cat[0], True),
        "Rust":       ([8, 7, 6, 4, 3, 2], sem["accent"], True),
        "TypeScript": ([5, 4, 3, 3, 2, 3], sem["positive"], True),
        "JavaScript": ([1, 1, 2, 2, 4, 4], tok["ghost"], False),
        "Java":       ([3, 3, 4, 5, 5, 5], tok["ghost"], False),
        "Go":         ([6, 6, 5, 6, 6, 6], tok["ghost"], False),
        "C++":        ([4, 5, 7, 7, 7, 7], tok["ghost"], False),
        "R":          ([7, 8, 8, 8, 8, 8], tok["ghost"], False),
    }

    fig, ax = plt.subplots(figsize=(10.2, 6.1))
    fig.subplots_adjust(left=0.140, right=0.840, top=0.790, bottom=0.120)
    ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="x", bottom_spine=False)

    x_smooth = np.linspace(years[0], years[-1], 240)

    # 先画背景灰影，再画 3 条高亮主角曲线
    for is_focus_pass in (False, True):
        for name, (ranks, col, is_hi) in rankings.items():
            if is_hi != is_focus_pass:
                continue
            r_arr = np.array(ranks, dtype=float)
            # 平滑 S 曲线过渡（k=3 样条微调避免过冲：改用分段 Hermite 近似更稳健）
            xs_seg, ys_seg = [], []
            for a, b, ra, rb in zip(years[:-1], years[1:], r_arr[:-1], r_arr[1:]):
                u = np.linspace(0, 1, 30)
                s = 3 * u**2 - 2 * u**3
                xs_seg.append(a + (b - a) * u)
                ys_seg.append(ra + (rb - ra) * s)
            x_curve = np.concatenate(xs_seg)
            y_curve = np.concatenate(ys_seg)

            lw = 2.8 if is_hi else 1.3
            alpha = 0.95 if is_hi else 0.55
            z = 5 if is_hi else 2
            ax.plot(x_curve, y_curve, color=col, lw=lw, alpha=alpha, zorder=z)
            ax.scatter(years, r_arr, color=col, s=55 if is_hi else 24,
                       edgecolors=tok["bg"], lw=1.2 if is_hi else 0.7, alpha=alpha, zorder=z + 1)

            txt_col = col if is_hi else tok["ink_muted"]
            fw = "bold" if is_hi else "normal"
            ax.text(years[0] - 0.18, r_arr[0], f"{name}  #{int(r_arr[0])}",
                    fontsize=8.8 if is_hi else 8.2, fontweight=fw, color=txt_col,
                    ha="right", va="center", clip_on=False)
            ax.text(years[-1] + 0.18, r_arr[-1], f"#{int(r_arr[-1])}  {name}",
                    fontsize=8.8 if is_hi else 8.2, fontweight=fw, color=txt_col,
                    ha="left", va="center", clip_on=False)

    ax.invert_yaxis()
    ax.set_xlim(2019.8, 2025.2)
    ax.set_ylim(8.6, 0.4)
    ax.set_yticks([])
    ax.set_xticks(years)
    ax.set_xticklabels([f"{int(y)}" for y in years])
    ax.tick_params(axis="x", length=0, labelsize=9.0, colors=tok["ink_muted"], pad=6)

    ev.add_editorial_header(
        fig,
        title="<Python>稳居榜首，<Rust>六年连跳六位跃升至第二，<TypeScript>站稳前三",
        subtitle="2020–2025 开发者生态综合排名跃迁（#1 = 最高） | 仅高亮核心趋势线，其余 5 项退为灰影参照",
        highlights=[{"color": cat[0]}, {"color": sem["accent"]}, {"color": sem["positive"]}],
        theme_ctx=ctx,
        accent_bar=True,
        title_size=14.6,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟开发者年度生态活跃度排行（2020–2025）",
        note="R4 · 高亮排名跃迁图（Highlighted Bump Chart）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "r4_highlighted_slope_bump"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[R4] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
