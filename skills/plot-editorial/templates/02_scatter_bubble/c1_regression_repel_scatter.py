#!/usr/bin/env python3
"""
C1 · 回归拟合 + 防重叠牵引标注散点（Regression Fit + Repelled Callout Scatter）
致敬标杆图 5（经济学人 HDI vs CPI）与图.txt #5/#7：
半透明带描边散点 + 对数/OLS 回归曲线与 95% 置信带 + 顶部无框单行图例 + 自动防重叠牵引线标注重点样本。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import matplotlib.pyplot as plt
import numpy as np
import statsmodels.api as sm
import editorial_viz as ev

# === 一键换肤配置 ===
THEME = "editorial_white"   # "editorial_white" | "editorial_warm" | "editorial_dark"
CARD_BORDER = False


def build_figure(theme: str = THEME, card_border: bool = CARD_BORDER):
    ctx = ev.apply_theme(theme, lang="zh", card_border=card_border)
    tok, cat = ctx["tokens"], ctx["cat6"]

    rng = np.random.default_rng(505)
    region_specs = [
        ("欧洲与中亚",   cat[2], 26, (52, 92),  0.03),
        ("亚太地区",     cat[0], 22, (28, 86),  0.01),
        ("美洲地区",     cat[3], 20, (22, 78),  0.00),
        ("中东与北非",   cat[4], 16, (18, 72), -0.02),
        ("撒哈拉以南",   cat[1], 24, (12, 54), -0.06),
    ]

    xs, ys, cols, groups = [], [], [], []
    for rname, rcol, n, (lo, hi), shift in region_specs:
        x_r = rng.uniform(lo, hi, n)
        y_r = 0.08 + 0.195 * np.log(x_r) + shift + rng.normal(0, 0.068, n)
        y_r = np.clip(y_r, 0.34, 0.97)
        xs.append(x_r)
        ys.append(y_r)
        cols.extend([rcol] * n)
        groups.append((rname, rcol, x_r, y_r))

    all_x = np.concatenate(xs)
    all_y = np.concatenate(ys)

    # Statsmodels 对数回归 y ~ log(x) + 95% 置信带
    x_grid = np.linspace(11, 93, 200)
    X_fit = sm.add_constant(np.log(all_x))
    model = sm.OLS(all_y, X_fit).fit()
    pred = model.get_prediction(sm.add_constant(np.log(x_grid))).summary_frame(alpha=0.05)

    # 精选 12 个典型标注样本（分布在曲线上下及两端）
    featured_entities = [
        ("挪威",     88.0, 0.955, cat[2]),
        ("新加坡",   84.5, 0.935, cat[0]),
        ("德国",     80.5, 0.942, cat[2]),
        ("美国",     74.0, 0.922, cat[3]),
        ("日本",     76.2, 0.910, cat[0]),
        ("智利",     68.5, 0.855, cat[3]),
        ("中国",     45.0, 0.788, cat[0]),
        ("阿根廷",   36.0, 0.842, cat[3]),
        ("希腊",     49.5, 0.880, cat[2]),
        ("加纳",     47.0, 0.605, cat[1]),
        ("卢旺达",   54.5, 0.540, cat[1]),
        ("尼日尔",   31.0, 0.395, cat[1]),
    ]

    fig, ax = plt.subplots(figsize=(10.2, 6.2))
    fig.subplots_adjust(left=0.085, right=0.955, top=0.755, bottom=0.135)
    ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="y", bottom_spine=True)

    # 95% 置信区间带与回归拟合曲线
    ax.fill_between(x_grid, pred["mean_ci_lower"], pred["mean_ci_upper"],
                    color=tok["ghost"], alpha=0.35, edgecolor="none", zorder=1)
    ax.plot(x_grid, pred["mean"], color=tok["baseline"], lw=2.2, alpha=0.85,
            label=f"对数拟合 y ~ log(x) (R² = {model.rsquared:.2f})", zorder=3)

    # 分组散点（半透明填充 + 清晰轮廓）
    for rname, rcol, xr, yr in groups:
        ax.scatter(xr, yr, s=48, color=rcol, alpha=0.58, edgecolors=rcol, linewidths=0.9, label=rname, zorder=4)

    # 高亮重点样本点并生成防重叠标签
    fx = [f[1] for f in featured_entities]
    fy = [f[2] for f in featured_entities]
    fc = [f[3] for f in featured_entities]
    ax.scatter(fx, fy, s=64, color=fc, alpha=0.95, edgecolors=tok["ink_primary"], linewidths=1.0, zorder=6)

    texts = []
    for ename, ex, ey, _ in featured_entities:
        texts.append(ax.text(ex, ey, ename, fontsize=8.4, fontweight="bold", color=tok["ink_primary"], zorder=12))

    ax.set_xlim(9, 96)
    ax.set_ylim(0.32, 1.02)
    ax.set_yticks([0.4, 0.6, 0.8, 1.0])
    ax.set_xticks([20, 40, 60, 80])
    ax.set_xlabel("清廉感知指数（0 = 最腐败，100 = 最清廉）", fontsize=9.8, color=tok["ink_secondary"], labelpad=7)
    ax.set_ylabel("人类发展指数 HDI（1.0 = 最高）", fontsize=9.8, color=tok["ink_secondary"], labelpad=8)
    ax.tick_params(axis="y", length=0, labelsize=8.8, colors=tok["ink_muted"])
    ax.tick_params(axis="x", labelsize=8.8, colors=tok["ink_muted"])

    # 顶部无框单行图例
    ax.legend(
        loc="lower left", bbox_to_anchor=(0.0, 1.015),
        ncol=6, frameon=False, fontsize=8.2, handletextpad=0.35, columnspacing=1.05,
    )

    # 最后一步调用自动防重叠：开启密集区步长放大、避让拟合曲线、0.6pt 低饱和浅灰引导线与背景同色文字描边
    all_pts_x = np.concatenate([all_x, fx])
    all_pts_y = np.concatenate([all_y, fy])
    all_pts_s = np.concatenate([np.full(len(all_x), 48.0), np.full(len(fx), 64.0)])
    ev.repel_labels(
        ax, texts,
        x=all_pts_x, y=all_pts_y,
        point_sizes=all_pts_s,
        avoid_curve=(x_grid, pred["mean"]),
        dense_step_boost=1.45,
        arrow_lw=0.6,
        halo=True,
        halo_lw=2.2,
        theme_ctx=ctx,
    )

    ev.add_editorial_header(
        fig,
        title="治理清廉度与人类发展呈显著对数正相关，中等区间国家分化最大",
        subtitle=f"120 个经济体清廉感知指数与 HDI 截面关系 | 实线为 OLS 对数回归（R² = {model.rsquared:.2f}），阴影为 95% 置信带",
        theme_ctx=ctx,
        accent_bar=True,
        title_size=15.0,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟跨国治理与发展截面数据（n=120）",
        note="C1 · 回归拟合 + 自动防重叠牵引散点（Regression & Repel）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "c1_regression_repel_scatter"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[C1] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
