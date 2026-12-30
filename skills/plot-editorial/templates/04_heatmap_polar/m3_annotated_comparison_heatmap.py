#!/usr/bin/env python3
"""
M3 · 分面对比 / 标注相关矩阵热图（Annotated Comparison Correlation Heatmap）
致敬图.txt #13（web-heatmap-comparison）：
左右双面板对比两组样本的下三角相关矩阵，使用 0 值居中 Editorial_Div 发散色卡，
格内自适应深浅反色数值 + 显著性星号，共享单根紧凑色条。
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
from scipy import stats
import editorial_viz as ev

# === 一键换肤配置 ===
THEME = "editorial_white"   # "editorial_white" | "editorial_warm" | "editorial_dark"
CARD_BORDER = False


def _corr_and_p(data: np.ndarray):
    k = data.shape[1]
    r_mat = np.ones((k, k))
    p_mat = np.zeros((k, k))
    for i in range(k):
        for j in range(k):
            if i != j:
                r, p = stats.pearsonr(data[:, i], data[:, j])
                r_mat[i, j] = r
                p_mat[i, j] = p
    return r_mat, p_mat


def build_figure(theme: str = THEME, card_border: bool = CARD_BORDER):
    ctx = ev.apply_theme(theme, lang="zh", card_border=card_border)
    tok = ctx["tokens"]
    div_cmap = ctx["div_cmap"]

    rng = np.random.default_rng(1010)
    vars_cn = ["研发强度", "毛利率", "现金周转", "杠杆率", "库存天数", "出口占比"]
    k = len(vars_cn)

    # 构造两组不同相关结构的模拟数据（高成长制造组 vs 传统周期组）
    n = 90
    z1 = rng.normal(0, 1, n)
    z2 = rng.normal(0, 1, n)
    grp_a = np.column_stack([
        z1 + rng.normal(0, 0.45, n),
        0.82 * z1 + rng.normal(0, 0.55, n),
        0.65 * z1 + 0.3 * z2 + rng.normal(0, 0.6, n),
        -0.58 * z1 + rng.normal(0, 0.7, n),
        -0.45 * z1 + 0.5 * z2 + rng.normal(0, 0.75, n),
        0.52 * z1 - 0.35 * z2 + rng.normal(0, 0.65, n),
    ])
    grp_b = np.column_stack([
        z1 + rng.normal(0, 0.7, n),
        0.30 * z1 - 0.4 * z2 + rng.normal(0, 0.8, n),
        -0.25 * z1 + 0.65 * z2 + rng.normal(0, 0.65, n),
        0.48 * z2 - 0.2 * z1 + rng.normal(0, 0.75, n),
        0.62 * z2 + rng.normal(0, 0.65, n),
        -0.38 * z2 + 0.25 * z1 + rng.normal(0, 0.8, n),
    ])

    panels = [
        ("高成长科技制造组 (n=90)", *_corr_and_p(grp_a)),
        ("传统周期制造组 (n=90)",   *_corr_and_p(grp_b)),
    ]

    fig, axes = plt.subplots(1, 2, figsize=(10.8, 5.8))
    fig.subplots_adjust(left=0.105, right=0.885, top=0.775, bottom=0.155, wspace=0.22)

    norm = mcolors.TwoSlopeNorm(vmin=-1.0, vcenter=0.0, vmax=1.0)
    im_ref = None

    for ax, (ptitle, r_mat, p_mat) in zip(axes, panels):
        ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="none", bottom_spine=False)
        masked = np.ma.masked_where(np.triu(np.ones_like(r_mat, dtype=bool), k=1), r_mat)
        im_ref = ax.imshow(masked, cmap=div_cmap, norm=norm, aspect="equal")

        # 白色/底色网格缝隙提升现代杂志切割感
        ax.set_xticks(np.arange(k) - 0.5, minor=True)
        ax.set_yticks(np.arange(k) - 0.5, minor=True)
        ax.grid(which="minor", color=tok["bg"], linestyle="-", linewidth=2.2)
        ax.tick_params(which="minor", bottom=False, left=False)

        for i in range(k):
            for j in range(i + 1):
                val = r_mat[i, j]
                if i == j:
                    rgba = div_cmap(norm(val))
                    dcol = ev.contrast_text_color(rgba, light="#FFFFFF", dark="#1A1F1C")
                    ax.text(j, i, "1.00", ha="center", va="center", fontsize=8.0,
                            color=dcol, alpha=0.80, fontfamily="monospace")
                    continue
                star = "**" if p_mat[i, j] < 0.01 else ("*" if p_mat[i, j] < 0.05 else "")
                # 按填充背景亮度自适应黑白文字，确保高可读性
                rgba = div_cmap(norm(val))
                lum = 0.2126 * rgba[0] + 0.7152 * rgba[1] + 0.0722 * rgba[2]
                tcol = "#FFFFFF" if lum < 0.52 else "#1A1F1C"
                ax.text(j, i, f"{val:+.2f}{star}", ha="center", va="center",
                        fontsize=8.1, fontweight="bold" if star else "normal",
                        fontfamily="monospace", color=tcol)

        ax.set_xticks(range(k))
        ax.set_xticklabels(vars_cn, fontsize=8.5, rotation=28, ha="right", color=tok["ink_secondary"])
        ax.set_yticks(range(k))
        ax.set_yticklabels(vars_cn, fontsize=8.5, color=tok["ink_primary"], fontweight="bold")
        ax.tick_params(length=0, pad=5)
        ax.set_title(ptitle, fontsize=10.5, fontweight="bold", color=tok["ink_primary"], loc="left", pad=10)

    # 右侧独立细长 colorbar
    cax = fig.add_axes([0.905, 0.22, 0.016, 0.50])
    cb = fig.colorbar(im_ref, cax=cax)
    cb.outline.set_visible(False)
    cb.set_ticks([-1.0, -0.5, 0.0, 0.5, 1.0])
    cb.set_ticklabels(["-1.0", "-0.5", "0.0", "+0.5", "+1.0"])
    cb.ax.tick_params(labelsize=8.0, colors=tok["ink_muted"], length=2)
    cb.set_label("Pearson 相关系数 r", fontsize=8.6, color=tok["ink_secondary"], labelpad=6)

    ev.add_editorial_header(
        fig,
        title="科技制造组研发与毛利率呈强正相关，传统周期组则受杠杆与库存主导",
        subtitle="下三角 Pearson 相关矩阵并排对比 | 0 值居中发散色卡，* p < 0.05，** p < 0.01（双侧检验）",
        theme_ctx=ctx,
        accent_bar=True,
        title_size=14.6,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟制造业财务截面样本（每组 n=90，共 6 项核心指标）",
        note="M3 · 分面下三角相关矩阵热图（Comparison Heatmap）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "m3_annotated_comparison_heatmap"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[M3] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
