#!/usr/bin/env python3
"""
mv1_pca_biplot_ellipse.py — PCA Biplot with Normal-Theory 95% Data Concentration Ellipses (or Hotelling T^2 Mean Ellipses), Marginal Densities & Loading Vectors.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.gridspec as gridspec
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
from scipy import stats
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler
import viz_core as vc

PALETTE = "contrast_vivid"  # A 撞色鲜明
SKIN = "white"


def ellipse_scale_factor(n: int, *, level: float = 0.95, kind: str = "data") -> float:
    """Return semi-axis multiplier for bivariate normal-theory ellipses:
      - kind='data': normal-theory data concentration ellipse, sqrt(chi2.ppf(level, df=2)).
        Describes approximate sample spread under bivariate normality; NOT a mean CI.
      - kind='mean': Hotelling's T^2 confidence ellipse for the 2D population mean,
        sqrt(2 * (n - 1) / (n * (n - 2)) * F.ppf(level, dfn=2, dfd=n - 2)).
    """
    if kind == "data":
        return float(np.sqrt(stats.chi2.ppf(level, df=2)))
    if kind == "mean":
        if n < 3:
            raise ValueError("Hotelling T^2 mean ellipse requires at least n >= 3 observations")
        return float(np.sqrt(2.0 * (n - 1) / (n * (n - 2)) * stats.f.ppf(level, dfn=2, dfd=n - 2)))
    raise ValueError(f"Unknown ellipse kind '{kind}'; choose 'data' or 'mean'")


def draw_pca_ellipse(
    ax,
    x: np.ndarray,
    y: np.ndarray,
    color,
    *,
    level: float = 0.95,
    kind: str = "data",
):
    """Draw a 2D normal-theory data concentration ellipse ('data') or Hotelling T^2 mean CI ellipse ('mean')."""
    scale = ellipse_scale_factor(len(x), level=level, kind=kind)
    cov = np.cov(x, y)
    eigvals, eigvecs = np.linalg.eigh(cov)
    order = eigvals.argsort()[::-1]
    eigvals, eigvecs = eigvals[order], eigvecs[:, order]
    angle = np.degrees(np.arctan2(eigvecs[1, 0], eigvecs[0, 0]))
    width, height = 2.0 * scale * np.sqrt(np.maximum(eigvals, 1e-9))
    ell = mpatches.Ellipse(
        xy=(float(np.mean(x)), float(np.mean(y))),
        width=width, height=height, angle=angle,
        facecolor=color, edgecolor=color, alpha=0.12, lw=0, zorder=2,
    )
    ell_edge = mpatches.Ellipse(
        xy=(float(np.mean(x)), float(np.mean(y))),
        width=width, height=height, angle=angle,
        facecolor="none", edgecolor=color, ls="--", lw=1.25, alpha=0.88, zorder=3,
    )
    ax.add_patch(ell)
    ax.add_patch(ell_edge)


# Backward-compatible alias (defaults to normal-theory 95% data concentration ellipse)
draw_confidence_ellipse = draw_pca_ellipse


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=9.0)
    C = ctx["colors"]
    mk = ctx["markers"]
    tok = ctx["tokens"]
    rng = np.random.default_rng(2026)

    # Synthetic 6-variable 3-cluster dataset
    var_names = ["研发投入", "产业集聚", "绿色效率", "人口密度", "能耗强度", "碳排强度"]
    n_g = 45
    means = [
        [2.2, 2.0, 2.1, 1.5, -1.6, -1.7],   # 领先转型区
        [0.1, 0.3, 0.2, 0.4,  0.2,  0.1],   # 稳态发展区
        [-1.8, -1.5, -1.7, -1.0, 1.9, 2.0], # 传统高耗区
    ]
    group_labels = ["领先转型区", "稳态发展区", "传统高耗区"]
    X_list, y_list = [], []
    for gi, mu in enumerate(means):
        blk = rng.normal(mu, 1.15, size=(n_g, len(var_names)))
        # Add realistic inter-variable correlation
        blk[:, 1] += 0.35 * blk[:, 0]
        blk[:, 5] += 0.45 * blk[:, 4]
        X_list.append(blk)
        y_list.append(np.full(n_g, gi))
    X = np.vstack(X_list)
    y = np.concatenate(y_list)

    X_std = StandardScaler().fit_transform(X)
    pca = PCA(n_components=2).fit(X_std)
    scores = pca.transform(X_std)
    evr = pca.explained_variance_ratio_ * 100
    loadings = pca.components_.T * np.sqrt(pca.explained_variance_)

    fig = plt.figure(figsize=vc.journal_figsize("nature", "1.5col", height_ratio=0.86, scale=1.24))
    gs = gridspec.GridSpec(2, 2, figure=fig, width_ratios=[4.3, 1.0], height_ratios=[1.0, 4.3], hspace=0.06, wspace=0.06)
    ax_top = fig.add_subplot(gs[0, 0])
    ax_main = fig.add_subplot(gs[1, 0], sharex=ax_top)
    ax_right = fig.add_subplot(gs[1, 1], sharey=ax_main)

    vc.style_sci_axes(ax_main, ctx, grid_axis="both")
    ax_main.axhline(0, color=tok["ink_muted"], ls=":", lw=0.85, zorder=1)
    ax_main.axvline(0, color=tok["ink_muted"], ls=":", lw=0.85, zorder=1)

    x_lo, x_hi = scores[:, 0].min() - 1.1, scores[:, 0].max() + 1.1
    y_lo, y_hi = scores[:, 1].min() - 1.1, scores[:, 1].max() + 1.1
    gx = np.linspace(x_lo, x_hi, 200)
    gy = np.linspace(y_lo, y_hi, 200)

    # Top/Right clean marginal axes
    for am in (ax_top, ax_right):
        vc.style_sci_axes(am, ctx, grid_axis=None)
        am.spines["left"].set_visible(False)
        am.spines["bottom"].set_visible(False)
        am.tick_params(left=False, labelleft=False, bottom=False, labelbottom=False)

    for gi, glbl in enumerate(group_labels):
        m = y == gi
        col = C[gi]
        draw_pca_ellipse(ax_main, scores[m, 0], scores[m, 1], col, level=0.95, kind="data")
        ax_main.scatter(
            scores[m, 0], scores[m, 1], s=26, color=col, marker=mk[gi],
            alpha=0.80, edgecolors="white", lw=0.4, zorder=4, label=f"{glbl} (n={m.sum()})",
        )
        # Group marginal KDEs
        d_x = stats.gaussian_kde(scores[m, 0])(gx)
        ax_top.fill_between(gx, 0, d_x, color=col, alpha=0.18, lw=0)
        ax_top.plot(gx, d_x, color=col, lw=1.35)
        d_y = stats.gaussian_kde(scores[m, 1])(gy)
        ax_right.fill_betweenx(gy, 0, d_y, color=col, alpha=0.18, lw=0)
        ax_right.plot(d_y, gy, color=col, lw=1.35)

    # Scaled variable loading arrows + haloed labels
    scale_vec = 2.65
    texts = []
    for vi, vname in enumerate(var_names):
        vx, vy = loadings[vi, 0] * scale_vec, loadings[vi, 1] * scale_vec
        ax_main.annotate(
            "", xy=(vx, vy), xytext=(0, 0),
            arrowprops=dict(arrowstyle="-|>,head_length=0.45,head_width=0.22", color=tok["ink_primary"], lw=1.15),
            zorder=5,
        )
        ha = "left" if vx >= 0 else "right"
        va = "bottom" if vy >= 0 else "top"
        # Small manual spread for tightly aligned pairs
        nudge_y = 0.24 if vi in (0, 5) else (-0.24 if vi in (2, 4) else 0.0)
        t = ax_main.text(
            vx * 1.12, vy * 1.12 + nudge_y, vname,
            fontsize=8.0, fontweight="bold", color=tok["ink_primary"], ha=ha, va=va, zorder=6,
        )
        texts.append(t)
    vc.apply_text_halo(texts, ctx, linewidth=2.4)

    ax_main.set_xlim(x_lo, x_hi)
    ax_main.set_ylim(y_lo, y_hi)
    ax_main.set_xlabel(f"主成分 PC1（方差解释率 {evr[0]:.1f}%）")
    ax_main.set_ylabel(f"主成分 PC2（方差解释率 {evr[1]:.1f}%）")
    ax_main.legend(
        loc="upper left",
        frameon=False,
        fontsize=7.8,
        title="虚线：95% 正态数据聚集椭圆",
        title_fontsize=7.2,
    )

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "mv1_pca_biplot_ellipse"
    print(build_figure(out))
