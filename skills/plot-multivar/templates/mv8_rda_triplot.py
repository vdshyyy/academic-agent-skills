#!/usr/bin/env python3
"""
mv8_rda_triplot.py — Redundancy Analysis (RDA) Constrained Ordination Triplot (Pure NumPy/SciPy).
Projects multi-response matrix Y onto environmental/policy predictors X via exact OLS + SVD.
Shows grouped sample scores + 95% confidence ellipses, response arrows (solid), and constraint vectors (dashed).
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import viz_core as vc

PALETTE = "contrast_vivid"
SKIN = "white"


def _conf_ellipse(ax, pts: np.ndarray, color: str, n_std: float = 2.0) -> None:
    mean = pts.mean(axis=0)
    cov = np.cov(pts, rowvar=False)
    vals, vecs = np.linalg.eigh(cov)
    order = vals.argsort()[::-1]
    vals, vecs = vals[order], vecs[:, order]
    angle = np.degrees(np.arctan2(vecs[1, 0], vecs[0, 0]))
    w, h = 2.0 * n_std * np.sqrt(np.maximum(vals, 1e-9))
    ax.add_patch(mpatches.Ellipse(mean, w, h, angle=angle, facecolor=color, edgecolor=color, alpha=0.10, lw=1.0, zorder=1))
    ax.add_patch(mpatches.Ellipse(mean, w, h, angle=angle, facecolor="none", edgecolor=color, lw=1.1, ls="--", alpha=0.75, zorder=2))


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.8)
    C, tok = ctx["colors"], ctx["tokens"]
    rng = np.random.default_rng(2026)

    # 3 ecological/regional regimes (n=40 per group)
    n_per = 40
    group_labels = ["生态保护区", "城郊过渡带", "高密度城区"]
    g_ids = np.repeat(np.arange(3), n_per)
    n = len(g_ids)

    # 5 explanatory environmental predictors X
    env_names = ["年均降雨", "植被覆盖", "人口密度", "工业排污", "平均气温"]
    z1 = np.concatenate([rng.normal(-1.5, 0.55, n_per), rng.normal(0.0, 0.6, n_per), rng.normal(1.6, 0.55, n_per)])
    z2 = np.concatenate([rng.normal(0.4, 0.7, n_per), rng.normal(-0.8, 0.7, n_per), rng.normal(0.3, 0.7, n_per)])
    X_raw = np.column_stack([
        -0.75 * z1 + 0.55 * z2 + rng.normal(0, 0.5, n),
        -0.88 * z1 - 0.25 * z2 + rng.normal(0, 0.4, n),
        0.90 * z1 + 0.20 * z2 + rng.normal(0, 0.4, n),
        0.78 * z1 - 0.50 * z2 + rng.normal(0, 0.45, n),
        0.35 * z1 + 0.80 * z2 + rng.normal(0, 0.5, n),
    ])

    # 5 multi-response indicators Y driven by 2 orthogonal environmental gradients (z1 urbanization, z2 hydrothermal)
    resp_names = ["生物多样性", "水体优良率", "PM2.5浓度", "碳排强度", "热岛温差"]
    B_true = np.array([
        [0.15,  0.80, -0.45, -0.35, -0.25],   # 生物多样性 (strong vegetation + mild cool)
        [0.85,  0.25, -0.20, -0.55, -0.45],   # 水体优良率 (strong rainfall + low industrial)
        [-0.55, -0.35, 0.35,  0.85, -0.20],   # PM2.5浓度 (strong industrial + dry)
        [-0.20, -0.45, 0.75,  0.40,  0.30],   # 碳排强度 (urban + industrial)
        [-0.35, -0.30, 0.35, -0.10,  0.90],   # 热岛温差 (strong temperature)
    ]).T
    Y_raw = X_raw @ B_true + rng.normal(0, 0.85, (n, 5))

    # Exact RDA: standardize X and Y, fit Y_hat = X (X'X)^-1 X' Y, SVD(Y_hat)
    X = (X_raw - X_raw.mean(axis=0)) / X_raw.std(axis=0, ddof=1)
    Y = (Y_raw - Y_raw.mean(axis=0)) / Y_raw.std(axis=0, ddof=1)
    B_hat, *_ = np.linalg.lstsq(X, Y, rcond=None)
    Y_hat = X @ B_hat
    U, S, Vt = np.linalg.svd(Y_hat, full_matrices=False)
    eig = (S ** 2) / (n - 1)
    total_var = np.sum(Y ** 2) / (n - 1)
    constrained_var = np.sum(eig)
    r2 = constrained_var / total_var
    p_env = X.shape[1]
    r2_adj = 1.0 - (1.0 - r2) * (n - 1) / (n - p_env - 1)
    rda1_pct, rda2_pct = eig[0] / total_var * 100, eig[1] / total_var * 100

    # Permutation test (499 permutations) for constrained significance
    perm_r2 = []
    for _ in range(499):
        Yp = Y[rng.permutation(n)]
        Bp, *_ = np.linalg.lstsq(X, Yp, rcond=None)
        perm_r2.append(np.sum((X @ Bp) ** 2) / np.sum(Yp ** 2))
    p_perm = (1 + int(np.sum(np.array(perm_r2) >= r2))) / 500.0

    # Sample scores (LC), response loadings, and biplot env correlations
    site_scores = U[:, :2] * S[:2] / np.sqrt(n - 1)
    # Normalize to clean biplot radius
    sc_scale = np.max(np.abs(site_scores)) * 1.15
    sites = site_scores / sc_scale
    env_corr = np.array([[np.corrcoef(X[:, j], U[:, ax_i])[0, 1] for ax_i in range(2)] for j in range(X.shape[1])])
    resp_corr = np.array([[np.corrcoef(Y[:, j], U[:, ax_i])[0, 1] for ax_i in range(2)] for j in range(Y.shape[1])])

    fig, ax = plt.subplots(figsize=vc.journal_figsize("nature", "double", height_ratio=0.64, scale=1.08))
    vc.style_sci_axes(ax, ctx, grid_axis="both")
    ax.axhline(0, color=tok["spine"], lw=0.7, ls=":", alpha=0.65, zorder=1)
    ax.axvline(0, color=tok["spine"], lw=0.7, ls=":", alpha=0.65, zorder=1)

    for gi, gname in enumerate(group_labels):
        m = g_ids == gi
        pts = sites[m]
        _conf_ellipse(ax, pts, C[gi], n_std=1.9)
        ax.scatter(pts[:, 0], pts[:, 1], s=26, color=C[gi], alpha=0.72, edgecolors="white", lw=0.5, label=gname, zorder=3)

    # Environmental constraint vectors (dashed, dark Klein/ink) & Response vectors (solid, Hermès orange)
    texts = []
    for nm, (vx, vy) in zip(env_names, env_corr * 0.88):
        ax.annotate("", xy=(vx, vy), xytext=(0, 0),
                    arrowprops=dict(arrowstyle="-|>,head_length=0.45,head_width=0.25", color=tok["ink_primary"], lw=1.25, ls="--"), zorder=5)
        t = ax.text(vx * 1.10, vy * 1.10, nm, fontsize=8.0, fontweight="bold", color=tok["ink_primary"],
                    ha="left" if vx >= 0 else "right", va="bottom" if vy >= 0 else "top", zorder=7)
        texts.append(t)

    for nm, (vx, vy) in zip(resp_names, resp_corr * 0.72):
        ax.annotate("", xy=(vx, vy), xytext=(0, 0),
                    arrowprops=dict(arrowstyle="-|>,head_length=0.42,head_width=0.22", color=C[3], lw=1.35), zorder=6)
        t = ax.text(vx * 1.12, vy * 1.12, nm, fontsize=7.8, fontweight="bold", color=C[3],
                    ha="left" if vx >= 0 else "right", va="bottom" if vy >= 0 else "top", zorder=7)
        texts.append(t)
    vc.apply_text_halo(texts, ctx, linewidth=2.4)

    ax.set_xlim(-1.22, 1.25)
    ax.set_ylim(-1.12, 1.18)
    ax.set_xlabel(f"RDA1（解释总方差 {rda1_pct:.1f}%）")
    ax.set_ylabel(f"RDA2（解释总方差 {rda2_pct:.1f}%）")

    # Legend + arrow key + permutation R² badge
    leg_h, leg_l = ax.get_legend_handles_labels()
    leg_h.extend([
        plt.Line2D([0], [0], color=tok["ink_primary"], lw=1.3, ls="--", label="环境解释变量 (X)"),
        plt.Line2D([0], [0], color=C[3], lw=1.4, ls="-", label="响应指标 (Y)"),
    ])
    ax.legend(handles=leg_h, loc="upper left", frameon=True, facecolor="white", framealpha=0.9, edgecolor=tok["grid"], fontsize=7.6)
    p_str = "p < 0.001" if p_perm <= 0.002 else f"p = {p_perm:.3f}"
    ax.text(0.98, 0.03, f"约束方差 R² = {r2:.3f} · Adj. R² = {r2_adj:.3f}\n置换检验 (499次): {p_str}",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=7.6, color=tok["ink_primary"],
            bbox=dict(boxstyle="round,pad=0.35", facecolor=tok["panel"], edgecolor=tok["grid"], lw=0.8))

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "mv8_rda_triplot"
    print(build_figure(out))
