#!/usr/bin/env python3
"""
ml6_shap_beeswarm_bar.py — Publication SHAP Global Attribution Dual-Panel (Mean |SHAP| Bar + Beeswarm).
Works 100% offline without requiring the `shap` package; directly accepts any (n_samples, n_features)
`shap_values` and `X` numpy arrays when `shap` IS used.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.gridspec as gridspec
import matplotlib.pyplot as plt
import numpy as np
import viz_core as vc

PALETTE = "contrast_vivid"
SKIN = "white"


def _beeswarm_offsets(values: np.ndarray, max_half_width: float = 0.30, n_bins: int = 36) -> np.ndarray:
    """Deterministic symmetric density-based y-jitter mimicking shap.plots.beeswarm."""
    offsets = np.zeros_like(values, dtype=float)
    vmin, vmax = float(values.min()), float(values.max())
    if vmax <= vmin:
        return offsets
    bins = np.linspace(vmin, vmax + 1e-9, n_bins + 1)
    bin_idx = np.digitize(values, bins) - 1
    max_cnt = max(1, max(int(np.sum(bin_idx == b)) for b in range(n_bins)))
    for b in range(n_bins):
        idxs = np.where(bin_idx == b)[0]
        m = len(idxs)
        if m <= 1:
            continue
        spread = max_half_width * min(1.0, (m / max_cnt) ** 0.72)
        # Interleave symmetric ranks from center outward
        pos = np.linspace(-spread, spread, m)
        order = np.argsort(np.abs(pos))
        offsets[idxs] = pos[order]
    return offsets


def build_figure(out_stem: Path, *, explanation=None, scale="") -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.9)
    C = ctx["colors"]
    tok = ctx["tokens"]
    if explanation is not None:
        X, shap_vals, feat_names = explanation
        if X.shape != shap_vals.shape or X.shape[1] != len(feat_names) or not np.isfinite(shap_vals).all():
            raise ValueError("SHAP 数据维度或数值无效")
        if len(feat_names) > 15:
            keep = np.argsort(np.abs(shap_vals).mean(axis=0))[-15:]
            X, shap_vals, feat_names = X[:, keep], shap_vals[:, keep], np.asarray(feat_names)[keep]
    else:
        rng = np.random.default_rng(2026)

        # Demo (n=220, 8 features) SHAP values & normalized feature values (replace with real explainer output)
        feat_names = ["年均气温", "人口密度", "路网连通度", "夜间灯光", "绿地覆盖率", "海拔高程", "坡度因子", "历史基期值"]
        n = 220
        X = rng.normal(0, 1, size=(n, len(feat_names)))
        weights = np.array([0.85, 0.68, 0.52, -0.44, -0.38, -0.27, 0.21, 0.14])
        shap_vals = X * weights + rng.normal(0, 0.16, size=X.shape)
        # Add realistic nonlinear skew on top feature
        shap_vals[:, 0] += 0.28 * np.maximum(0, X[:, 0] - 0.6) ** 1.6

    mean_abs = np.mean(np.abs(shap_vals), axis=0)
    order = np.argsort(mean_abs)  # ascending so top feature is at top of y-axis
    sorted_names = [feat_names[i] for i in order]
    sorted_imp = mean_abs[order]

    fig = plt.figure(figsize=vc.journal_figsize("nature", "double", height_ratio=0.52, scale=1.22))
    gs = gridspec.GridSpec(1, 2, figure=fig, width_ratios=[1.0, 1.55], wspace=0.14)
    ax_bar = fig.add_subplot(gs[0])
    ax_bee = fig.add_subplot(gs[1], sharey=ax_bar)

    y_pos = np.arange(len(feat_names))

    # ---- Panel a: Mean |SHAP| Importance Bar ----
    vc.style_sci_axes(ax_bar, ctx, grid_axis="x")
    bar_cols = [C[0] if i >= len(feat_names) - 3 else tok["ghost"] for i in range(len(feat_names))]
    ax_bar.barh(y_pos, sorted_imp, height=0.58, color=bar_cols, alpha=0.9)
    for yp, val in zip(y_pos, sorted_imp):
        ax_bar.text(val + max(sorted_imp.max(), 1e-8) * 0.025, yp, f"{val:.2g}" if scale else f"{val:.2f}", va="center", ha="left", fontsize=7.8, color=tok["ink_primary"])
    ax_bar.set_yticks(y_pos)
    ax_bar.set_yticklabels(sorted_names)
    ax_bar.set_xlim(0, max(sorted_imp.max(), 1e-8) * 1.37)
    ax_bar.set_xlabel("平均 |SHAP 值|（全局重要性）")
    vc.add_panel_label(ax_bar, "a", ctx, x=-0.26, y=1.04)

    # ---- Panel b: SHAP Beeswarm ----
    vc.style_sci_axes(ax_bee, ctx, grid_axis="x")
    ax_bee.axvline(0, color=tok["ink_muted"], ls="--", lw=0.95, zorder=1)
    sc_last = None
    for row_idx, feat_idx in enumerate(order):
        sv = shap_vals[:, feat_idx]
        fv = X[:, feat_idx]
        # Percentile-clipped 0..1 normalization for clean color mapping
        lo, hi = np.percentile(fv, [2, 98])
        fv_norm = np.clip((fv - lo) / max(hi - lo, 1e-9), 0.0, 1.0)
        y_jit = row_idx + _beeswarm_offsets(sv, max_half_width=0.28)
        sc_last = ax_bee.scatter(
            sv, y_jit, c=fv_norm, cmap=ctx["div_cmap"], vmin=0.0, vmax=1.0,
            s=14, alpha=0.84, edgecolors="none", zorder=3,
        )

    ax_bee.tick_params(labelleft=False)
    ax_bee.set_xlabel(f"线性模型 SHAP（{scale}）" if scale else "SHAP 值（对模型预测输出的影响方向与幅度）")
    cbar = fig.colorbar(sc_last, ax=ax_bee, fraction=0.032, pad=0.03, aspect=24)
    cbar.set_ticks([0.0, 0.5, 1.0])
    cbar.set_ticklabels(["低", "中", "高"])
    cbar.ax.tick_params(labelsize=7.8)
    cbar.set_label("特征取值高低", fontsize=8.2)
    vc.add_panel_label(ax_bee, "b", ctx, x=-0.06, y=1.04)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "ml6_shap_beeswarm_bar"
    print(build_figure(out))
