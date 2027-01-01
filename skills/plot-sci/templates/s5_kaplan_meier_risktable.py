#!/usr/bin/env python3
"""
s5_kaplan_meier_risktable.py — Pure-SciPy/NumPy Kaplan-Meier Survival Curve + 95% Greenwood CI
+ Censoring Marks + Aligned Risk Table + Asymptotic Two-Group Log-Rank Test.
Zero external dependency (no lifelines required).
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

PALETTE = "contrast_vivid"
SKIN = "white"


def km_estimator(times: np.ndarray, events: np.ndarray):
    """Return (t_step, surv, ci_low, ci_high, censor_t, censor_s)."""
    order = np.argsort(times)
    t_s = times[order]
    e_s = events[order].astype(int)
    uniq_t = np.unique(t_s)

    t_out = [0.0]
    s_out = [1.0]
    lo_out = [1.0]
    hi_out = [1.0]
    cen_t, cen_s = [], []

    surv = 1.0
    greenwood_sum = 0.0
    n_at_risk = len(t_s)

    for ut in uniq_t:
        mask = t_s == ut
        d_i = int(np.sum(e_s[mask] == 1))
        c_i = int(np.sum(e_s[mask] == 0))
        if d_i > 0 and n_at_risk > 0:
            surv *= (1.0 - d_i / n_at_risk)
            if n_at_risk > d_i:
                greenwood_sum += d_i / (n_at_risk * (n_at_risk - d_i))
            se = surv * np.sqrt(greenwood_sum)
            t_out.append(float(ut))
            s_out.append(surv)
            lo_out.append(max(0.0, surv - 1.96 * se))
            hi_out.append(min(1.0, surv + 1.96 * se))
        if c_i > 0:
            cen_t.append(float(ut))
            cen_s.append(surv)
        n_at_risk -= (d_i + c_i)

    return (
        np.array(t_out), np.array(s_out), np.array(lo_out), np.array(hi_out),
        np.array(cen_t), np.array(cen_s),
    )


def logrank_test(t1: np.ndarray, e1: np.ndarray, t2: np.ndarray, e2: np.ndarray):
    """Asymptotic Mantel-Haenszel (chi-square) two-group log-rank test (returns chi2, p_value)."""
    all_event_t = np.unique(np.concatenate([t1[e1 == 1], t2[e2 == 1]]))
    o1_tot, e1_tot, var_tot = 0.0, 0.0, 0.0
    for ut in all_event_t:
        n1 = float(np.sum(t1 >= ut))
        n2 = float(np.sum(t2 >= ut))
        n = n1 + n2
        if n <= 1:
            continue
        d1 = float(np.sum((t1 == ut) & (e1 == 1)))
        d2 = float(np.sum((t2 == ut) & (e2 == 1)))
        d = d1 + d2
        o1_tot += d1
        e1_tot += n1 * d / n
        var_tot += (n1 * n2 * d * (n - d)) / (n**2 * (n - 1.0))
    chi2 = (o1_tot - e1_tot) ** 2 / max(var_tot, 1e-12)
    p = float(stats.chi2.sf(chi2, df=1))
    return chi2, p


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=9.0)
    C = ctx["colors"]
    tok = ctx["tokens"]
    rng = np.random.default_rng(2026)

    n_per_group = 95
    max_t = 60.0
    # Simulated event times (Weibull/Exponential) + administrative/random censoring
    raw_t_trt = rng.exponential(scale=52.0, size=n_per_group)
    cen_trt = rng.uniform(18.0, max_t, size=n_per_group)
    t_trt = np.minimum(np.minimum(raw_t_trt, cen_trt), max_t)
    e_trt = (raw_t_trt <= np.minimum(cen_trt, max_t)).astype(int)

    raw_t_ctl = rng.exponential(scale=28.0, size=n_per_group)
    cen_ctl = rng.uniform(18.0, max_t, size=n_per_group)
    t_ctl = np.minimum(np.minimum(raw_t_ctl, cen_ctl), max_t)
    e_ctl = (raw_t_ctl <= np.minimum(cen_ctl, max_t)).astype(int)

    chi2_val, p_lr = logrank_test(t_trt, e_trt, t_ctl, e_ctl)

    fig = plt.figure(figsize=vc.journal_figsize("nature", "1.5col", height_ratio=0.82, scale=1.25))
    gs = gridspec.GridSpec(2, 1, figure=fig, height_ratios=[3.6, 1.0], hspace=0.28)
    ax = fig.add_subplot(gs[0])
    ax_tbl = fig.add_subplot(gs[1], sharex=ax)

    vc.style_sci_axes(ax, ctx, grid_axis="y")
    series = [
        ("干预方案组", t_trt, e_trt, C[0], "-"),
        ("常规对照组", t_ctl, e_ctl, C[1], "--"),
    ]
    for name, times, events, col, ls in series:
        ts, sv, lo, hi, ct, cs = km_estimator(times, events)
        ts_ext = np.append(ts, max_t)
        sv_ext = np.append(sv, sv[-1])
        lo_ext = np.append(lo, lo[-1])
        hi_ext = np.append(hi, hi[-1])
        ax.fill_between(ts_ext, lo_ext, hi_ext, step="post", color=col, alpha=0.14, lw=0)
        ax.step(ts_ext, sv_ext, where="post", color=col, lw=1.9, ls=ls, label=f"{name} (n={len(times)})")
        if ct.size:
            ax.scatter(ct, cs, marker="|", s=36, color=col, lw=1.0, zorder=4)

    ax.axhline(0.5, color=tok["ink_muted"], ls=":", lw=0.85)
    p_txt = "p < 0.001" if p_lr < 0.001 else f"p = {p_lr:.3f}"
    ax.text(
        0.04, 0.10,
        f"Log-rank $\\chi^2 = {chi2_val:.2f}$, {p_txt}\n竖线表示删失样本；阴影为 95% CI",
        transform=ax.transAxes, fontsize=8.0, color=tok["ink_primary"], va="bottom",
    )
    ax.set_xlim(0, max_t + 1.5)
    ax.set_ylim(-0.02, 1.04)
    ax.set_yticks([0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_ylabel("无事件生存概率 $S(t)$")
    ax.set_xlabel("随访时间（月）")
    ax.legend(loc="upper right", frameon=False)

    # ---- Risk Table ----
    ticks = [0, 12, 24, 36, 48, 60]
    ax.set_xticks(ticks)
    ax_tbl.axis("off")
    ax_tbl.set_ylim(-0.4, 2.3)
    ax_tbl.text(-7.8, 1.95, "在险人数 (At risk)", fontsize=8.2, fontweight="bold", color=tok["ink_primary"], va="center", ha="left")

    for row_idx, (name, times, _e, col, _ls) in enumerate(series):
        y_row = 1.15 - row_idx * 0.95
        ax_tbl.text(-7.8, y_row, name, fontsize=8.0, fontweight="bold", color=col, va="center", ha="left")
        for tk in ticks:
            cnt = int(np.sum(times >= tk))
            ax_tbl.text(tk, y_row, str(cnt), fontsize=8.2, fontfamily="monospace", color=tok["ink_primary"], va="center", ha="center")

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "s5_kaplan_meier_risktable"
    print(build_figure(out))
