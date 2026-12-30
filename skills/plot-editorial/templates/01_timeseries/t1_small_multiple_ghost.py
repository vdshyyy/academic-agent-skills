#!/usr/bin/env python3
"""
T1 · 分面淡影小多图（Small Multiples with Ghost Context）
适用场景：4–9 个主体跨时期趋势对比，每个面板高亮 1 个焦点对象，其余退为半透明淡影作为参照系。
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import matplotlib.pyplot as plt
import numpy as np
import editorial_viz as ev

# === 一键换肤配置 ===
THEME = "editorial_white"   # "editorial_white" | "editorial_warm" | "editorial_dark"
CARD_BORDER = False         # editorial_warm 贴进 Word 时可设为 True


def build_figure(theme: str = THEME, card_border: bool = CARD_BORDER):
    ctx = ev.apply_theme(theme, lang="zh", card_border=card_border)
    tok, cat = ctx["tokens"], ctx["cat6"]

    # 内置模拟数据：9 个主要经济体 2018–2025 季度消费者信心指数（基准 = 100）
    rng = np.random.default_rng(101)
    years = np.linspace(2018.0, 2025.75, 32)
    economies = [
        ("中国",   102.5, -0.35, 3.8, cat[1]),
        ("美国",   101.2, -0.20, 2.9, cat[0]),
        ("德国",   100.8, -0.60, 2.7, cat[2]),
        ("日本",    99.6, -0.18, 2.1, cat[3]),
        ("英国",    99.2, -0.45, 3.4, cat[4]),
        ("法国",   100.1, -0.30, 2.3, cat[0]),
        ("韩国",   100.5, -0.25, 2.6, cat[2]),
        ("意大利",  99.8, -0.15, 2.5, cat[1]),
        ("澳大利亚", 100.4, -0.32, 2.4, cat[3]),
    ]

    series = {}
    common_shock = -3.8 * np.exp(-((years - 2020.35) / 0.45) ** 2) - 2.6 * np.exp(-((years - 2022.8) / 0.85) ** 2)
    for name, base, drift, amp, col in economies:
        wave = amp * np.sin((years - 2018) * 1.15 + rng.uniform(0, 3.0)) * 0.45
        noise = np.cumsum(rng.normal(0, 0.35, len(years))) * 0.4
        vals = base + drift * (years - 2018) + common_shock * rng.uniform(0.7, 1.25) + wave + noise
        series[name] = (vals, col)

    fig, axes = plt.subplots(3, 3, figsize=(10.2, 7.6), sharex=True, sharey=True)
    fig.subplots_adjust(left=0.075, right=0.945, top=0.815, bottom=0.095, wspace=0.16, hspace=0.30)

    all_vals = np.concatenate([v for v, _ in series.values()])
    y_lo, y_hi = math.floor(all_vals.min() - 1.5), math.ceil(all_vals.max() + 2.0)

    for idx, (ax, (name, (vals, col))) in enumerate(zip(axes.flat, series.items())):
        ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="y", bottom_spine=False)
        ax.set_ylim(y_lo, y_hi)
        ax.set_xlim(2017.9, 2026.55)

        # 其余 8 个经济体退为背景淡影
        for other_name, (ovals, _) in series.items():
            if other_name != name:
                ax.plot(years, ovals, color=tok["ghost"], lw=0.85, alpha=0.55, zorder=1)

        # 100 景气荣枯基准线
        ax.axhline(100.0, color=tok["baseline"], lw=0.9, ls="--", alpha=0.72, zorder=2)

        # 当前焦点曲线与终点直标
        ax.plot(years, vals, color=col, lw=2.1, zorder=4)
        ax.scatter([years[-1]], [vals[-1]], color=col, s=28, edgecolors=tok["bg"], linewidths=0.9, zorder=5)
        ax.text(
            years[-1] + 0.16, vals[-1], f"{vals[-1]:.1f}",
            fontsize=8.2, fontweight="bold", color=col, va="center", ha="left", zorder=6,
        )

        ax.set_title(name, fontsize=10.5, fontweight="bold", color=tok["ink_primary"], loc="left", pad=5)
        ax.set_yticks([94, 100, 106])
        ax.set_xticks([2018, 2021, 2025])
        ax.tick_params(axis="x", labelsize=8.0, colors=tok["ink_muted"], length=2.5)
        ax.tick_params(axis="y", labelsize=8.0, colors=tok["ink_muted"], length=0)
        if idx % 3 != 0:
            ax.tick_params(axis="y", labelleft=False)
        if idx < 6:
            ax.tick_params(axis="x", labelbottom=False, length=0)

    ev.add_editorial_header(
        fig,
        title="2020 与 2022 两轮冲击后，主要经济体消费者信心普遍回落至基准线以下",
        subtitle="季度消费者信心指数（荣枯基准 = 100，2018–2025） | 每面板高亮单个经济体，淡灰细线为其余 8 国对照",
        theme_ctx=ctx,
        accent_bar=True,
        title_size=15.0,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟 OECD 宏观景气序列（n=32 季度/国）",
        note="T1 · 分面淡影小多图（Editorial Small Multiples）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "t1_small_multiple_ghost"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[T1] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
