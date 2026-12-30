#!/usr/bin/env python3
"""
ml2_confusion_calibration.py — Row-Normalized Confusion Matrix (Count + %) & Calibration Curve (Reliability + Histogram).
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.gridspec as gridspec
import matplotlib.pyplot as plt
import numpy as np
from sklearn.calibration import calibration_curve
from sklearn.metrics import brier_score_loss, confusion_matrix
import viz_core as vc

PALETTE = "contrast_vivid"
SKIN = "white"


def compute_ece(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    bins = np.linspace(0, 1, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    for lo, hi in zip(bins[:-1], bins[1:]):
        mask = (y_prob >= lo) & (y_prob < hi if hi < 1.0 else y_prob <= hi)
        if mask.any():
            ece += (mask.sum() / n) * abs(y_true[mask].mean() - y_prob[mask].mean())
    return float(ece)


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.8)
    C = ctx["colors"]
    tok = ctx["tokens"]
    rng = np.random.default_rng(77)

    # Panel a data: 4-class confusion matrix
    classes = ["类别 I", "类别 II", "类别 III", "类别 IV"]
    cm = np.array([
        [86,  6,  3,  1],
        [ 5, 79,  8,  2],
        [ 2,  7, 82,  5],
        [ 1,  2,  6, 87],
    ])
    cm_norm = cm / cm.sum(axis=1, keepdims=True)
    acc = np.trace(cm) / cm.sum()

    # Panel b data: Calibrated vs Uncalibrated binary probabilities
    n = 800
    true_p = rng.beta(1.4, 2.2, n)
    y_bin = (rng.random(n) < true_p).astype(int)
    p_cal = np.clip(true_p + rng.normal(0, 0.04, n), 0.01, 0.99)
    # Overconfident uncalibrated model (pushed toward 0/1)
    logit_raw = np.log(true_p / (1 - true_p)) * 1.9 + 0.25 + rng.normal(0, 0.25, n)
    p_raw = 1.0 / (1.0 + np.exp(-logit_raw))

    fig = plt.figure(figsize=vc.journal_figsize("nature", "double", height_ratio=0.49, scale=1.2))
    gs = gridspec.GridSpec(2, 2, figure=fig, height_ratios=[3.2, 1.05], width_ratios=[1.02, 1.15], hspace=0.14, wspace=0.50)

    # ---- Panel a: Normalized Confusion Matrix (spans both rows on left) ----
    ax_cm = fig.add_subplot(gs[:, 0])
    im = ax_cm.imshow(cm_norm, cmap=ctx["seq_cmap"], vmin=0.0, vmax=1.0, aspect="equal")
    for r in range(len(classes)):
        for c_idx in range(len(classes)):
            val = cm_norm[r, c_idx]
            cnt = cm[r, c_idx]
            fg = "#FFFFFF" if val >= 0.52 else tok["ink_primary"]
            ax_cm.text(
                c_idx, r, f"{val * 100:.1f}%\n({cnt})",
                ha="center", va="center", fontsize=8.0,
                fontweight="bold" if r == c_idx else "normal", color=fg,
            )
    ax_cm.set_xticks(range(len(classes)))
    ax_cm.set_yticks(range(len(classes)))
    ax_cm.set_xticklabels(classes)
    ax_cm.set_yticklabels(classes)
    ax_cm.set_xlabel("模型预测类别")
    ax_cm.set_ylabel("真实标签类别")
    ax_cm.set_title(f"总准确率 = {acc * 100:.1f}% (n = {cm.sum()})", fontsize=8.8, fontweight="normal", color=tok["ink_secondary"], pad=6)
    for sp in ax_cm.spines.values():
        sp.set_visible(True)
        sp.set_color(tok["grid"])
        sp.set_linewidth(0.8)
    cbar = fig.colorbar(im, ax=ax_cm, fraction=0.044, pad=0.04)
    cbar.ax.tick_params(labelsize=7.5)
    cbar.set_label("行归一化召回率", fontsize=8.0)
    vc.add_panel_label(ax_cm, "a", ctx, x=-0.16, y=1.06)

    # ---- Panel b (top): Reliability / Calibration curve ----
    ax_cal = fig.add_subplot(gs[0, 1])
    vc.style_sci_axes(ax_cal, ctx, grid_axis="both")
    ax_cal.plot([0, 1], [0, 1], color=tok["ink_muted"], ls=":", lw=1.1, label="理想完美校准")

    for i, (lbl, probs, mk, ls) in enumerate([
        ("校准后模型", p_cal, "o", "-"),
        ("未校准模型", p_raw, "s", "--"),
    ]):
        frac_pos, mean_pred = calibration_curve(y_bin, probs, n_bins=9, strategy="uniform")
        brier = brier_score_loss(y_bin, probs)
        ece = compute_ece(y_bin, probs, n_bins=10)
        ax_cal.plot(
            mean_pred, frac_pos, color=C[i], ls=ls, marker=mk, ms=4.8, lw=1.8,
            markerfacecolor=C[i] if i == 0 else tok["bg"], markeredgewidth=1.2,
            label=f"{lbl} (Brier={brier:.3f}, ECE={ece:.3f})",
        )

    ax_cal.set_xlim(-0.02, 1.02)
    ax_cal.set_ylim(-0.03, 1.04)
    ax_cal.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
    ax_cal.tick_params(labelbottom=False)
    ax_cal.set_ylabel("观测正类比例")
    ax_cal.legend(loc="upper left", frameon=False, fontsize=7.5)
    vc.add_panel_label(ax_cal, "b", ctx, x=-0.14, y=1.06)

    # ---- Panel b (bottom): Predicted probability distribution histogram ----
    ax_hist = fig.add_subplot(gs[1, 1], sharex=ax_cal)
    vc.style_sci_axes(ax_hist, ctx, grid_axis="y")
    bins = np.linspace(0, 1, 16)
    ax_hist.hist(p_cal, bins=bins, color=C[0], alpha=0.45, edgecolor="white", lw=0.4, label="校准后")
    ax_hist.hist(p_raw, bins=bins, color=C[1], histtype="step", lw=1.4, label="未校准")
    ax_hist.set_xlabel("模型预测概率")
    ax_hist.set_ylabel("样本数")
    ax_hist.set_xticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "ml2_confusion_calibration"
    print(build_figure(out))
