#!/usr/bin/env python3
"""
ml5_learning_validation_curve.py — Real Scikit-Learn Learning Curve & Hyperparameter Validation Curve Dual-Panel.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.pyplot as plt
import numpy as np
from sklearn.datasets import make_classification
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.model_selection import learning_curve, validation_curve
import viz_core as vc

PALETTE = "contrast_vivid"
SKIN = "white"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.9)
    C = ctx["colors"]
    tok = ctx["tokens"]

    X, y = make_classification(
        n_samples=650, n_features=14, n_informative=8, n_redundant=3,
        class_sep=1.15, flip_y=0.05, random_state=42,
    )
    est = GradientBoostingClassifier(n_estimators=70, max_depth=3, learning_rate=0.08, random_state=42)

    train_sizes, tr_scores, va_scores = learning_curve(
        est, X, y, cv=5, scoring="roc_auc",
        train_sizes=np.linspace(0.15, 1.0, 8), n_jobs=1,
    )
    depths = np.array([1, 2, 3, 4, 5, 6, 8])
    v_tr, v_va = validation_curve(
        GradientBoostingClassifier(n_estimators=70, learning_rate=0.08, random_state=42),
        X, y, param_name="max_depth", param_range=depths, cv=5, scoring="roc_auc", n_jobs=1,
    )

    fig, (ax_l, ax_v) = plt.subplots(1, 2, figsize=vc.journal_figsize("nature", "double", height_ratio=0.45, scale=1.2))
    fig.subplots_adjust(wspace=0.25)

    # ---- Panel a: Learning curve ----
    vc.style_sci_axes(ax_l, ctx, grid_axis="both")
    tr_m, tr_s = tr_scores.mean(axis=1), tr_scores.std(axis=1)
    va_m, va_s = va_scores.mean(axis=1), va_scores.std(axis=1)

    ax_l.fill_between(train_sizes, tr_m - tr_s, np.minimum(1.0, tr_m + tr_s), color=C[0], alpha=0.13, lw=0)
    ax_l.fill_between(train_sizes, va_m - va_s, np.minimum(1.0, va_m + va_s), color=C[1], alpha=0.14, lw=0)
    ax_l.plot(train_sizes, tr_m, color=C[0], marker="o", ms=4.5, lw=1.8, label="训练集 AUC (Mean ± SD)")
    ax_l.plot(train_sizes, va_m, color=C[1], ls="--", marker="s", ms=4.4, markerfacecolor=tok["bg"], markeredgewidth=1.2, lw=1.8, label="5 折验证集 AUC")

    gap = tr_m[-1] - va_m[-1]
    ax_l.annotate(
        f"泛化差距 = {gap:.3f}",
        xy=(train_sizes[-1], (tr_m[-1] + va_m[-1]) / 2),
        xytext=(-92, -16), textcoords="offset points",
        fontsize=7.8, color=tok["ink_secondary"],
        arrowprops=dict(arrowstyle="->", color=tok["ink_muted"], lw=0.8),
    )
    ax_l.set_ylim(0.74, 1.02)
    ax_l.set_yticks([0.75, 0.80, 0.85, 0.90, 0.95, 1.00])
    ax_l.set_xlabel("训练样本量 (n)")
    ax_l.set_ylabel("ROC-AUC 得分")
    ax_l.legend(loc="lower right", frameon=False, fontsize=7.8)
    vc.add_panel_label(ax_l, "a", ctx, x=-0.14, y=1.05)

    # ---- Panel b: Validation curve (max_depth) ----
    vc.style_sci_axes(ax_v, ctx, grid_axis="both")
    vt_m, vt_s = v_tr.mean(axis=1), v_tr.std(axis=1)
    vv_m, vv_s = v_va.mean(axis=1), v_va.std(axis=1)
    best_i = int(np.argmax(vv_m))
    best_d = depths[best_i]

    ax_v.fill_between(depths, vt_m - vt_s, np.minimum(1.0, vt_m + vt_s), color=C[0], alpha=0.13, lw=0)
    ax_v.fill_between(depths, vv_m - vv_s, np.minimum(1.0, vv_m + vv_s), color=C[1], alpha=0.14, lw=0)
    ax_v.plot(depths, vt_m, color=C[0], marker="o", ms=4.5, lw=1.8, label="训练集 AUC")
    ax_v.plot(depths, vv_m, color=C[1], ls="--", marker="s", ms=4.4, markerfacecolor=tok["bg"], markeredgewidth=1.2, lw=1.8, label="5 折验证集 AUC")

    ax_v.axvline(best_d, color=C[2], ls=":", lw=1.2)
    ax_v.scatter([best_d], [vv_m[best_i]], s=65, color=C[2], edgecolors="white", lw=0.8, zorder=5)
    ax_v.text(best_d + 0.18, vv_m[best_i] - 0.032, f"最优深度 = {best_d}\n(AUC={vv_m[best_i]:.3f})", fontsize=7.8, fontweight="bold", color=C[2], va="top")

    ax_v.set_xticks(depths)
    ax_v.set_ylim(0.74, 1.02)
    ax_v.set_yticks([0.75, 0.80, 0.85, 0.90, 0.95, 1.00])
    ax_v.set_xlabel("最大树深 (max_depth)")
    ax_v.set_ylabel("ROC-AUC 得分")
    ax_v.legend(loc="lower right", frameon=False, fontsize=7.8)
    vc.add_panel_label(ax_v, "b", ctx, x=-0.14, y=1.05)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "ml5_learning_validation_curve"
    print(build_figure(out))
