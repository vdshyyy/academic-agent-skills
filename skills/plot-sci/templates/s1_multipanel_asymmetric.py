#!/usr/bin/env python3
"""
s1_multipanel_asymmetric.py — Nature/SCI Asymmetric Multi-Panel Composite (a, b, c, d).
Double-column (183 mm) GridSpec layout telling a complete 4-part quantitative story.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.gridspec as gridspec
import matplotlib.pyplot as plt
import numpy as np
from scipy import stats
import viz_core as vc

PALETTE = "contrast_vivid"  # A 撞色鲜明 (default); switchable: editorial (B), npg (C), lancet (D), okabe_ito (E), contrast_calm (F)
SKIN = "white"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.8)
    C = ctx["colors"]
    tok = ctx["tokens"]
    rng = np.random.default_rng(2026)

    # Nature double-column width = 183 mm (~7.20 in)
    fig = plt.figure(figsize=vc.journal_figsize("nature", "double", height_ratio=0.72, scale=1.22))
    gs = gridspec.GridSpec(
        2, 12, figure=fig,
        height_ratios=[1.08, 1.0],
        hspace=0.42, wspace=1.35,
    )

    # ---- Panel a: Main temporal response (wider hero panel: cols 0..6) ----
    ax_a = fig.add_subplot(gs[0, :7])
    vc.style_sci_axes(ax_a, ctx, grid_axis="y")
    t = np.linspace(0, 24, 25)
    ctrl_m = 42 + 10 * (1 - np.exp(-t / 10)) + rng.normal(0, 0.7, t.size)
    trt_m = 42 + 34 * (1 - np.exp(-t / 6.5)) + rng.normal(0, 0.8, t.size)
    ctrl_se = 1.6 + 0.05 * t
    trt_se = 1.8 + 0.06 * t

    ax_a.fill_between(t, trt_m - 1.96 * trt_se, trt_m + 1.96 * trt_se, color=C[0], alpha=0.14, lw=0)
    ax_a.fill_between(t, ctrl_m - 1.96 * ctrl_se, ctrl_m + 1.96 * ctrl_se, color=C[1], alpha=0.14, lw=0)
    ax_a.plot(t, trt_m, color=C[0], lw=1.9, marker="o", markevery=4, ms=4.2, label="优化策略 (n = 36)")
    ax_a.plot(t, ctrl_m, color=C[1], lw=1.8, ls="--", marker="s", markevery=4, ms=4.0, label="基线对照 (n = 36)")
    ax_a.axvline(6, color=tok["ink_muted"], ls=":", lw=0.9)
    ax_a.text(6.5, 57.5, "干预启动 (t = 6 h)", fontsize=7.8, color=tok["ink_secondary"])
    ax_a.set_xlim(-0.5, 24.8)
    ax_a.set_ylim(38, 86)
    ax_a.set_xlabel("观测时间 (h)")
    ax_a.set_ylabel("系统响应指数 (%)")
    ax_a.legend(loc="upper left", frameon=False)
    vc.add_panel_label(ax_a, "a", ctx, x=-0.11, y=1.05)

    # ---- Panel b: Endpoint distribution with significance bracket (cols 7..11) ----
    ax_b = fig.add_subplot(gs[0, 7:])
    vc.style_sci_axes(ax_b, ctx, grid_axis="y")
    g_ctrl = rng.normal(51.5, 4.6, 36)
    g_trt = rng.normal(75.2, 5.1, 36)
    u_stat, p_val = stats.mannwhitneyu(g_ctrl, g_trt, alternative="two-sided")

    for idx, (vals, col, lbl) in enumerate([(g_ctrl, C[1], "基线对照"), (g_trt, C[0], "优化策略")]):
        bp = ax_b.boxplot(
            [vals], positions=[idx], widths=0.38, patch_artist=True, showfliers=False,
            medianprops=dict(color=tok["ink_primary"], lw=1.4),
            whiskerprops=dict(color=tok["ink_secondary"], lw=0.9),
            capprops=dict(color=tok["ink_secondary"], lw=0.9),
            boxprops=dict(facecolor=col, edgecolor=col, alpha=0.22, lw=1.0),
        )
        jitter = rng.uniform(-0.11, 0.11, size=vals.size)
        ax_b.scatter(np.full(vals.size, idx) + jitter, vals, s=16, color=col, alpha=0.72, edgecolors="white", lw=0.35, zorder=3)
    vc.add_sig_bracket(ax_b, 0, 1, y=87.5, h=2.2, text=vc.format_p_value(p_val), ctx=ctx, fontsize=7.8)
    ax_b.set_xticks([0, 1])
    ax_b.set_xticklabels(["基线对照", "优化策略"])
    ax_b.set_xlim(-0.55, 1.55)
    ax_b.set_ylim(38, 96)
    ax_b.set_yticks([40, 50, 60, 70, 80, 90])
    ax_b.set_ylabel("24 h 稳态指数 (%)")
    vc.add_panel_label(ax_b, "b", ctx, x=-0.16, y=1.05)

    # ---- Panel c: Dose-response scatter + OLS regression & 95% CI (cols 0..5) ----
    ax_c = fig.add_subplot(gs[1, :6])
    vc.style_sci_axes(ax_c, ctx, grid_axis="both")
    dose = rng.uniform(0.5, 5.0, 55)
    resp = 44 + 7.2 * dose + rng.normal(0, 3.6, 55)
    slope, intercept, r_val, p_reg, _ = stats.linregress(dose, resp)
    x_grid = np.linspace(0.4, 5.1, 100)
    y_hat = intercept + slope * x_grid
    # Standard error of mean prediction
    resid = resp - (intercept + slope * dose)
    s_err = np.sqrt(np.sum(resid**2) / (len(dose) - 2))
    ci = 1.96 * s_err * np.sqrt(1 / len(dose) + (x_grid - dose.mean())**2 / np.sum((dose - dose.mean())**2))

    ax_c.fill_between(x_grid, y_hat - ci, y_hat + ci, color=C[2], alpha=0.16, lw=0)
    ax_c.plot(x_grid, y_hat, color=C[2], lw=1.8)
    ax_c.scatter(dose, resp, s=22, color=C[0], alpha=0.75, edgecolors="white", lw=0.4, zorder=3)
    ax_c.text(
        0.05, 0.92,
        f"$R^2 = {r_val**2:.2f}$, $p < 0.001$",
        transform=ax_c.transAxes, fontsize=8.0, color=tok["ink_primary"], va="top",
    )
    ax_c.set_xlabel("控制参数强度 $\\lambda$")
    ax_c.set_ylabel("稳态响应指数 (%)")
    ax_c.set_ylim(42, 92)
    vc.add_panel_label(ax_c, "c", ctx, x=-0.13, y=1.06)

    # ---- Panel d: Feature contribution horizontal bars (G6 blue->teal monotonic gradient: top=deepest) ----
    ax_d = fig.add_subplot(gs[1, 6:])
    vc.style_sci_axes(ax_d, ctx, grid_axis="x")
    feats = ["温度耦合", "迭代步长", "反馈增益", "边界阻尼", "初始偏置"]
    vals = np.array([34.2, 26.8, 19.5, 12.1, 7.4])
    bar_cols = vc.sequential_bar_colors(vals, ctx, gradient="blue_teal", low=0.16, high=0.98)
    y_pos = np.arange(len(feats))[::-1]
    ax_d.barh(y_pos, vals, height=0.58, color=bar_cols, edgecolor="none")
    for yp, v in zip(y_pos, vals):
        ax_d.text(v + 0.9, yp, f"{v:.1f}%", va="center", ha="left", fontsize=8.0, color=tok["ink_primary"])
    ax_d.set_yticks(y_pos)
    ax_d.set_yticklabels(feats)
    ax_d.set_xlim(0, 42)
    ax_d.set_xlabel("方差贡献占比 (%)")
    vc.add_panel_label(ax_d, "d", ctx, x=-0.17, y=1.06)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "s1_multipanel_asymmetric"
    print(build_figure(out))
