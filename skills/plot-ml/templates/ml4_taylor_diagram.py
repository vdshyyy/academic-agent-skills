#!/usr/bin/env python3
"""
ml4_taylor_diagram.py — Pure-Matplotlib Publication Taylor Diagram.
Simultaneously displays Pearson correlation (r), standard deviation (sigma), and centered RMSE contours.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.pyplot as plt
import numpy as np
import viz_core as vc

PALETTE = "contrast_vivid"
SKIN = "white"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=9.0)
    C = ctx["colors"]
    mk_list = ctx["markers"]
    tok = ctx["tokens"]

    # Reference observation normalized SD = 1.0; models: (name, std_norm, corr_r)
    ref_std = 1.0
    s_max = 1.55
    models = [
        ("Stacking 融合 (本文)", 0.98, 0.962),
        ("LightGBM", 0.92, 0.935),
        ("XGBoost", 1.07, 0.928),
        ("随机森林 RF", 0.85, 0.885),
        ("支持向量回归 SVR", 1.18, 0.842),
        ("多元线性回归 OLS", 0.74, 0.755),
    ]

    fig = plt.figure(figsize=vc.journal_figsize("nature", "1.5col", height_ratio=0.86, scale=1.25))
    ax = fig.add_subplot(111, projection="polar")
    ax.set_thetamin(0)
    ax.set_thetamax(90)
    ax.set_rlim(0, s_max)
    ax.set_facecolor(tok["bg"])

    # Correlation radial ticks & grid
    corrs = [0.0, 0.2, 0.4, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99, 1.0]
    corr_angles = np.arccos(corrs)
    ax.set_xticks(corr_angles)
    ax.set_xticklabels([f"{c:g}" for c in corrs], fontsize=8.0, color=tok["ink_secondary"])
    ax.xaxis.grid(True, color=tok["grid"], lw=0.65, ls="-")

    # Standard deviation concentric ticks
    std_ticks = [0.0, 0.5, 1.0, 1.5]
    ax.set_yticks(std_ticks)
    ax.set_yticklabels([f"{s:.1f}" for s in std_ticks], fontsize=8.0, color=tok["ink_secondary"])
    ax.yaxis.grid(True, color=tok["grid"], lw=0.65, ls="-")
    ax.set_rlabel_position(90)

    # Highlight reference SD arc (r = ref_std)
    th_arc = np.linspace(0, np.pi / 2, 200)
    ax.plot(th_arc, np.full_like(th_arc, ref_std), color=tok["ink_primary"], ls="--", lw=1.1, zorder=2)

    # Centered RMSE contours around (x=ref_std, y=0)
    for crmse in (0.25, 0.50, 0.75, 1.00):
        ang = np.linspace(0, np.pi, 300)
        xs = ref_std + crmse * np.cos(ang)
        ys = crmse * np.sin(ang)
        rs = np.hypot(xs, ys)
        ths = np.arctan2(ys, xs)
        valid = (xs >= 0) & (ys >= 0) & (rs <= s_max)
        ax.plot(ths[valid], rs[valid], color=C[2], ls=":", lw=0.95, alpha=0.75, zorder=2)
        # Place contour label cleanly near top-left of arc inside quadrant
        v_idx = np.where(valid)[0]
        if len(v_idx) > 10:
            pick = v_idx[int(len(v_idx) * 0.78)]
            t_lbl = ax.text(ths[pick], rs[pick], f"{crmse:.2f}", fontsize=7.2, color=C[2], ha="center", va="center", zorder=3)
            vc.apply_text_halo([t_lbl], ctx, linewidth=2.0)

    # Reference star at (theta=0, r=ref_std)
    ax.scatter([0.0], [ref_std], marker="*", s=165, color=tok["ink_primary"], edgecolors="white", lw=0.6, zorder=6, label="实测观测值 (Ref)")

    # Plot each model with number badge & legend
    for i, (name, sd, r_val) in enumerate(models):
        theta = np.arccos(np.clip(r_val, 0.0, 1.0))
        crmse = float(np.sqrt(ref_std**2 + sd**2 - 2 * ref_std * sd * r_val))
        col = C[i % len(C)]
        ax.scatter(
            [theta], [sd], marker=mk_list[i % len(mk_list)], s=68 if i == 0 else 56,
            color=col, edgecolors="white", lw=0.7, zorder=5,
            label=f"[{i+1}] {name} (r={r_val:.2f}, cRMSE={crmse:.2f})",
        )
        t_num = ax.text(theta + 0.032, sd + 0.045, str(i + 1), fontsize=7.8, fontweight="bold", color=col, ha="center", va="center", zorder=6)
        vc.apply_text_halo([t_num], ctx, linewidth=2.0)

    # Axis descriptions cleanly outside tick labels
    ax.text(np.deg2rad(45), s_max * 1.16, "相关系数 (Pearson r)", ha="center", va="center", rotation=-45, fontsize=9.0, fontweight="bold", color=tok["ink_primary"])
    ax.text(-0.10, 0.50, "归一化标准差 ($\\sigma / \\sigma_{\\mathrm{ref}}$)", transform=ax.transAxes, ha="right", va="center", rotation=90, fontsize=8.8, color=tok["ink_primary"])
    ax.text(0.50, -0.10, "归一化标准差 ($\\sigma / \\sigma_{\\mathrm{ref}}$)", transform=ax.transAxes, ha="center", va="top", fontsize=8.8, color=tok["ink_primary"])

    ax.legend(loc="upper left", bbox_to_anchor=(0.96, 1.02), frameon=False, fontsize=7.6)
    ax.spines["polar"].set_color(tok["spine"])
    ax.spines["polar"].set_linewidth(0.9)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "ml4_taylor_diagram"
    print(build_figure(out))
