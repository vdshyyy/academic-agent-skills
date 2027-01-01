#!/usr/bin/env python3
"""
ml1_roc_pr_combo.py — Multi-Model ROC + Precision-Recall Dual-Panel Curves with Bootstrap 95% CI & Iso-F1 Lines.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import auc, average_precision_score, precision_recall_curve, roc_curve
import viz_core as vc

PALETTE = "contrast_vivid"  # A 撞色鲜明
SKIN = "white"


def _bootstrap_roc_ci(y_true: np.ndarray, y_score: np.ndarray, fpr_grid: np.ndarray, rng: np.random.Generator, n_boot: int = 200):
    tprs = []
    n = len(y_true)
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        if len(np.unique(y_true[idx])) < 2:
            continue
        f, t, _ = roc_curve(y_true[idx], y_score[idx])
        tprs.append(np.interp(fpr_grid, f, t))
    arr = np.array(tprs)
    return np.percentile(arr, 2.5, axis=0), np.percentile(arr, 97.5, axis=0)


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.9)
    C = ctx["colors"]
    ls_list = ctx["linestyles"]
    tok = ctx["tokens"]
    rng = np.random.default_rng(2026)

    # Simulated imbalanced binary ground truth (28% positive) + 4 model probability scores
    n = 600
    y_true = (rng.random(n) < 0.28).astype(int)
    latent = y_true * 2.15 + rng.normal(0, 1.0, n)
    models = [
        ("融合集成 (本文)", 1.0 / (1.0 + np.exp(-(latent + rng.normal(0, 0.35, n) - 0.9)))),
        ("梯度提升 GBDT", 1.0 / (1.0 + np.exp(-(0.86 * latent + rng.normal(0, 0.52, n) - 0.8)))),
        ("随机森林 RF", 1.0 / (1.0 + np.exp(-(0.74 * latent + rng.normal(0, 0.65, n) - 0.7)))),
        ("逻辑回归 LR", 1.0 / (1.0 + np.exp(-(0.58 * latent + rng.normal(0, 0.78, n) - 0.6)))),
    ]

    fig, (ax_roc, ax_pr) = plt.subplots(1, 2, figsize=vc.journal_figsize("nature", "double", height_ratio=0.46, scale=1.2))
    fig.subplots_adjust(wspace=0.26)

    # ---- Panel a: ROC Curve ----
    vc.style_sci_axes(ax_roc, ctx, grid_axis="both")
    fpr_grid = np.linspace(0, 1, 200)
    ax_roc.plot([0, 1], [0, 1], color=tok["ghost"], ls=":", lw=1.1, label="随机猜测 (0.500)")
    for i, (name, score) in enumerate(models):
        fpr, tpr, _ = roc_curve(y_true, score)
        roc_auc = auc(fpr, tpr)
        lw = 2.0 if i == 0 else 1.5
        if i == 0:
            lo, hi = _bootstrap_roc_ci(y_true, score, fpr_grid, rng, n_boot=220)
            ax_roc.fill_between(fpr_grid, lo, hi, color=C[0], alpha=0.14, lw=0)
        ax_roc.plot(fpr, tpr, color=C[i], ls=ls_list[i], lw=lw, label=f"{name} (AUC={roc_auc:.3f})")

    ax_roc.set_xlim(-0.02, 1.02)
    ax_roc.set_ylim(-0.02, 1.03)
    ax_roc.set_xticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax_roc.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax_roc.set_xlabel("假阳性率 (1 - 特异度)")
    ax_roc.set_ylabel("真阳性率 (灵敏度)")
    ax_roc.legend(loc="lower right", frameon=False, fontsize=7.6)
    vc.add_panel_label(ax_roc, "a", ctx, x=-0.13, y=1.05)

    # ---- Panel b: Precision-Recall Curve with Iso-F1 contours ----
    vc.style_sci_axes(ax_pr, ctx, grid_axis="both")
    # Iso-F1 reference curves
    r_iso = np.linspace(0.02, 1.0, 200)
    for f1_val in (0.4, 0.6, 0.8):
        p_iso = f1_val * r_iso / np.maximum(2 * r_iso - f1_val, 1e-6)
        valid = (p_iso >= 0) & (p_iso <= 1.0) & (2 * r_iso > f1_val)
        ax_pr.plot(r_iso[valid], p_iso[valid], color=tok["grid"], lw=0.8, ls="-", zorder=1)
        ax_pr.text(0.985, f1_val / (2 - f1_val) + 0.015, f"F1={f1_val:.1f}", fontsize=6.8, color=tok["ink_muted"], ha="right", va="bottom")

    pos_rate = float(y_true.mean())
    ax_pr.axhline(pos_rate, color=tok["ghost"], ls=":", lw=1.1, label=f"正类基线 ({pos_rate:.2f})")
    for i, (name, score) in enumerate(models):
        prec, rec, _ = precision_recall_curve(y_true, score)
        ap = average_precision_score(y_true, score)
        lw = 2.0 if i == 0 else 1.5
        ax_pr.plot(rec, prec, color=C[i], ls=ls_list[i], lw=lw, label=f"{name} (AP={ap:.3f})", zorder=3)

    ax_pr.set_xlim(-0.02, 1.02)
    ax_pr.set_ylim(-0.02, 1.03)
    ax_pr.set_xticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax_pr.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax_pr.set_xlabel("召回率 (Recall)")
    ax_pr.set_ylabel("精确率 (Precision)")
    ax_pr.legend(loc="lower left", frameon=False, fontsize=7.6)
    vc.add_panel_label(ax_pr, "b", ctx, x=-0.13, y=1.05)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "ml1_roc_pr_combo"
    print(build_figure(out))
