#!/usr/bin/env python3
"""
ml7_shap_dependence_pdp.py — SHAP Dependence Threshold Effect + 1D PDP/ICE Dual-Panel.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.pyplot as plt
import numpy as np
from statsmodels.nonparametric.smoothers_lowess import lowess
import viz_core as vc

PALETTE = "contrast_vivid"
SKIN = "white"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.9)
    C = ctx["colors"]
    tok = ctx["tokens"]
    rng = np.random.default_rng(512)

    n = 240
    temp = rng.uniform(5, 36, n)
    humidity = rng.uniform(25, 90, n)
    # Nonlinear threshold response turning steeply upward past 24°C, amplified by humidity
    shap_temp = -0.35 + 0.025 * (temp - 15) + 0.065 * np.maximum(0, temp - 24.0) ** 1.35 * (0.7 + 0.008 * humidity) + rng.normal(0, 0.16, n)

    fig, (ax_dep, ax_pdp) = plt.subplots(1, 2, figsize=vc.journal_figsize("nature", "double", height_ratio=0.46, scale=1.24))
    fig.subplots_adjust(wspace=0.44)

    # ---- Panel a: SHAP Dependence + Threshold + Interaction Coloring ----
    vc.style_sci_axes(ax_dep, ctx, grid_axis="both")
    ax_dep.axhline(0, color=tok["ink_muted"], ls=":", lw=0.9)
    ax_dep.axvline(24.0, color=C[3], ls="--", lw=1.15)
    sc = ax_dep.scatter(temp, shap_temp, c=humidity, cmap=ctx["div_cmap"], s=20, alpha=0.82, edgecolors="white", lw=0.25, zorder=3)
    sm_c = lowess(shap_temp, temp, frac=0.35)
    ax_dep.plot(sm_c[:, 0], sm_c[:, 1], color=tok["ink_primary"], lw=2.0, zorder=4, label="LOWESS 趋势")
    ax_dep.text(23.4, shap_temp.max() * 0.86, "阈值拐点 ≈ 24.0 °C", fontsize=7.9, fontweight="bold", color=C[3], ha="right", va="top")
    cbar = fig.colorbar(sc, ax=ax_dep, fraction=0.044, pad=0.03)
    cbar.ax.tick_params(labelsize=7.5)
    cbar.set_label("交互特征：相对湿度 (%)", fontsize=7.9)
    ax_dep.set_xlabel("核心特征：年均气温 (°C)")
    ax_dep.set_ylabel("年均气温的 SHAP 值")
    ax_dep.legend(loc="upper left", frameon=False, fontsize=7.8)
    vc.add_panel_label(ax_dep, "a", ctx, x=-0.14, y=1.05)

    # ---- Panel b: 1D ICE individual curves + Mean PDP + Rug ----
    vc.style_sci_axes(ax_pdp, ctx, grid_axis="both")
    x_grid = np.linspace(5, 36, 70)
    n_ice = 45
    ice_curves = []
    for _ in range(n_ice):
        base_lvl = rng.normal(52.0, 5.5)
        h_ind = rng.uniform(30, 88)
        curve = base_lvl + 0.25 * (x_grid - 15) + 0.55 * np.maximum(0, x_grid - 24.0) ** 1.32 * (0.7 + 0.008 * h_ind)
        ice_curves.append(curve)
        ax_pdp.plot(x_grid, curve, color=C[0], alpha=0.14, lw=0.8, zorder=2)

    pdp_mean = np.mean(ice_curves, axis=0)
    ax_pdp.plot(x_grid, pdp_mean, color=C[1], lw=2.3, zorder=4, label="均值偏依赖 (PDP)")
    # Dummy line for ICE legend
    ax_pdp.plot([], [], color=C[0], alpha=0.45, lw=1.0, label=f"个体条件期望 (ICE, n={n_ice})")
    ax_pdp.axvline(24.0, color=C[3], ls="--", lw=1.1)

    # Bottom data density rug
    y_min = min(c.min() for c in ice_curves) - 4.0
    y_max = max(c.max() for c in ice_curves) + 3.0
    ax_pdp.set_ylim(y_min, y_max)
    rug_h = (y_max - y_min) * 0.032
    ax_pdp.vlines(temp[::3], y_min, y_min + rug_h, color=tok["ink_muted"], alpha=0.55, lw=0.7)

    ax_pdp.set_xlabel("核心特征：年均气温 (°C)")
    ax_pdp.set_ylabel("模型预测响应值 $\\hat{y}$")
    ax_pdp.legend(loc="upper left", frameon=False, fontsize=7.8)
    vc.add_panel_label(ax_pdp, "b", ctx, x=-0.14, y=1.05)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "ml7_shap_dependence_pdp"
    print(build_figure(out))
