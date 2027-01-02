#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
plot_cli.py — Unified Real-Data CLI for the 12 Highest-Frequency Academic Charts.

Directly consumes real CSV/Excel/Parquet tables (and optional `stat_suite.py --json-out`
structured JSON) without copying or editing demo templates. Shares `viz_core.py` palettes,
monotonic gradients, publication typography, and deterministic QA (`audit_figure`).

Subcommands:
  raincloud   : Half-violin + boxplot + raw jitter comparison (supports --stats stat_result.json)
  ranked-bar  : Horizontal ranked bar (mode='sort' monotonic gradient | mode='highlight' focus-1)
  tornado     : Sensitivity / ablation tornado chart (left translucent bordered, right solid)
  scatter-reg : Scatter plot with OLS fit, 95% CI band & R^2/p annotation (optional --group)
  reg-diag    : 4-panel OLS regression diagnostics (Residuals, Q-Q, Scale-Location, Leverage/Cook)
  km          : Kaplan-Meier survival curves + 95% Greenwood CI + risk table + asymptotic log-rank
  roc-pr      : Multi-model ROC + Precision-Recall dual-panel curves (AUC / AP)
  pca         : PCA biplot + marginal KDEs + explicit data-concentration vs Hotelling T^2 mean ellipse
  heatmap     : Correlation matrix (with p-stars) or pivoted metric heatmap with auto-contrast labels
  forest      : Coefficient / effect-size forest plot with 95% CI (supports --regress-json directly)
  dumbbell    : Paired before-vs-after dumbbell comparison (supports --stats paired_result.json with SHA-256 guard)
  grouped-bar : Grouped bar chart with mean ± 95% CI/SD/SE error bars and strict zero-baseline enforcement
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.gridspec as gridspec
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import viz_core as vc

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


def _load_table(path: Path, sheet: Optional[str] = None) -> pd.DataFrame:
    ext = path.suffix.lower()
    if ext in (".xlsx", ".xls"):
        return pd.read_excel(path, sheet_name=sheet or 0)
    if ext == ".parquet":
        return pd.read_parquet(path)
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
        try:
            return pd.read_csv(path, encoding=enc)
        except UnicodeDecodeError:
            continue
    return pd.read_csv(path, encoding="utf-8", errors="replace")


def _parse_formats(fmt_str: str) -> Tuple[str, ...]:
    return tuple(f.strip().lstrip(".").lower() for f in fmt_str.split(",") if f.strip()) or ("png",)


def _fmt_p_short(p: Optional[float]) -> str:
    if p is None or not math.isfinite(float(p)):
        return "p = N/A"
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"


def _compute_group_value_sha256(df: pd.DataFrame, group_col: str, value_col: str) -> str:
    """Must match stat_suite._compute_group_data_fingerprint exactly."""
    pairs = sorted(
        (str(g), f"{float(v):.12g}")
        for g, v in zip(df[group_col].tolist(), df[value_col].tolist())
    )
    h = hashlib.sha256()
    h.update(f"{group_col}\0{value_col}\0{len(pairs)}\n".encode("utf-8"))
    for g, v in pairs:
        h.update(f"{g}\t{v}\n".encode("utf-8"))
    return h.hexdigest()


def _verify_stats_matches_csv(stat_json: Dict, df: pd.DataFrame, group_col: str, value_col: str) -> None:
    """Fail loudly if --stats JSON does not match the CSV data being plotted (prevents stale/swapped annotations)."""
    errors: List[str] = []
    if stat_json.get("group_col") and str(stat_json["group_col"]) != str(group_col):
        errors.append(f"分组列不一致: stats={stat_json['group_col']!r} vs csv={group_col!r}")
    if stat_json.get("value_col") and str(stat_json["value_col"]) != str(value_col):
        errors.append(f"数值列不一致: stats={stat_json['value_col']!r} vs csv={value_col!r}")

    df_str_g = df[group_col].astype(str)
    csv_groups = set(df_str_g.unique().tolist())
    json_groups_list = stat_json.get("groups", [])
    json_groups = {str(g["name"]) for g in json_groups_list}
    if json_groups and json_groups != csv_groups:
        errors.append(f"分组集合不一致: stats={sorted(json_groups)} vs csv={sorted(csv_groups)}")

    for gm in json_groups_list:
        gname = str(gm["name"])
        if gname not in csv_groups:
            continue
        arr = df.loc[df_str_g == gname, value_col].to_numpy(dtype=float)
        if int(len(arr)) != int(gm["n"]):
            errors.append(f"分组 {gname!r} 样本量不一致: stats n={gm['n']} vs csv n={len(arr)}")
            continue
        csv_mean = float(np.mean(arr))
        j_mean = float(gm["mean"])
        if abs(csv_mean - j_mean) > max(1e-4, 1e-4 * abs(j_mean)):
            errors.append(f"分组 {gname!r} 均值不一致: stats M={j_mean:.4f} vs csv M={csv_mean:.4f}")
        if len(arr) >= 2 and gm.get("sd") is not None:
            csv_sd = float(np.std(arr, ddof=1))
            j_sd = float(gm["sd"])
            if math.isfinite(j_sd) and abs(csv_sd - j_sd) > max(1e-3, 1e-3 * abs(j_sd)):
                errors.append(f"分组 {gname!r} 标准差不一致: stats SD={j_sd:.4f} vs csv SD={csv_sd:.4f}")

    sig = stat_json.get("data_signature")
    if isinstance(sig, dict) and sig.get("schema") == "group_value_sha256_v1" and sig.get("sha256"):
        csv_sha = _compute_group_value_sha256(df, group_col, value_col)
        if csv_sha != sig["sha256"]:
            errors.append(f"数据内容指纹 SHA-256 不一致: stats={sig['sha256'][:12]} vs csv={csv_sha[:12]}")

    if errors:
        raise SystemExit(
            "[STAT_DATA_MISMATCH] --stats 统计 JSON 与当前 CSV 数据不一致，拒绝静默出图（防止张冠李戴或复用过期统计结果）：\n  - "
            + "\n  - ".join(errors)
            + "\n请先基于当前数据重新运行 stat_suite.py --json-out 后再调用 plot_cli.py。"
        )


# ---------------------------------------------------------------------------
# 1. raincloud
# ---------------------------------------------------------------------------
def cmd_raincloud(args) -> Dict:
    df = _load_table(Path(args.csv), args.sheet)[[args.group, args.value]].dropna(subset=[args.group]).copy()
    raw_non_null = int(df[args.value].notna().sum())
    df[args.value] = pd.to_numeric(df[args.value], errors="coerce").replace([np.inf, -np.inf], np.nan)
    df = df.dropna(subset=[args.value])
    if len(df) < 2:
        raise SystemExit(f"raincloud 数值列 {args.value!r} 有效样本不足 2 行")
    if len(df) < raw_non_null:
        raise SystemExit(f"raincloud 数值列 {args.value!r} 包含 {raw_non_null - len(df)} 个非数值/非有限值，请先清洗数据")
    ctx = vc.apply_sci_theme(palette=args.palette, skin=args.skin, lang="zh", base_fontsize=9.5)
    C = ctx["colors"]
    tok = ctx["tokens"]

    stat_json = None
    if args.stats:
        stat_json = json.loads(Path(args.stats).read_text(encoding="utf-8"))
        _verify_stats_matches_csv(stat_json, df, args.group, args.value)
        groups = [g["name"] for g in stat_json.get("groups", []) if g["name"] in set(df[args.group].astype(str))]
    else:
        groups = list(dict.fromkeys(df[args.group].astype(str).tolist()))
    if len(groups) < 2:
        raise SystemExit(f"raincloud 至少需要 2 个分组，当前仅 {len(groups)} 个")

    df_str_g = df[args.group].astype(str)
    vals_by_g = [df.loc[df_str_g == g, args.value].to_numpy(dtype=float) for g in groups]

    w_fig = max(6.8, 2.7 * len(groups) + 1.8)
    fig, ax = plt.subplots(figsize=(min(w_fig, 12.0), 4.8), dpi=150)
    vc.style_sci_axes(ax, ctx, grid_axis="y")
    rng = np.random.default_rng(7)

    all_vals = np.concatenate(vals_by_g)
    ymin, ymax = float(all_vals.min()), float(all_vals.max())
    span = max(ymax - ymin, 1e-6)
    kde_ymin, kde_ymax = ymin, ymax

    for idx, (gname, vals) in enumerate(zip(groups, vals_by_g)):
        col = C[idx % len(C)]
        # Right half-violin KDE (skip gracefully if constant or n < 3)
        if len(vals) >= 3 and float(np.ptp(vals)) > 1e-12:
            kde = stats.gaussian_kde(vals)
            pad_k = max(float(np.std(vals, ddof=1)) * 1.1, span * 0.14)
            ys = np.linspace(vals.min() - pad_k, vals.max() + pad_k, 220)
            dens = kde(ys)
            dens_s = dens / max(float(dens.max()), 1e-12) * 0.28
            kde_ymin = min(kde_ymin, float(ys.min()))
            kde_ymax = max(kde_ymax, float(ys.max()))
            ax.fill_betweenx(ys, idx + 0.06, idx + 0.06 + dens_s, color=col, alpha=0.22, zorder=2)
            ax.plot(idx + 0.06 + dens_s, ys, color=col, lw=1.35, zorder=3)

        # Center boxplot
        ax.boxplot(
            [vals],
            positions=[idx],
            widths=0.085,
            patch_artist=True,
            showfliers=False,
            zorder=4,
            boxprops=dict(facecolor=col, edgecolor=tok["ink_primary"], lw=0.9, alpha=0.86),
            medianprops=dict(color="#FFFFFF", lw=1.8),
            whiskerprops=dict(color=tok["ink_primary"], lw=1.0),
            capprops=dict(color=tok["ink_primary"], lw=1.0),
        )
        # Left raw jitter points
        jitter = rng.uniform(-0.22, -0.09, size=len(vals))
        ax.scatter(idx + jitter, vals, s=16, color=col, alpha=0.48, edgecolors="none", zorder=3)

    # Significance / inference annotation (direct from --stats JSON if supplied)
    y_data_top = max(ymax, kde_ymax)
    y_top = y_data_top + span * 0.12
    anova_badge = None
    if len(groups) == 2:
        brk_text = None
        if stat_json is not None and stat_json.get("command") == "compare2":
            welch = stat_json["welch"]
            eff = stat_json["effect_size"]
            if welch.get("inferable") and eff.get("defined"):
                d_lo, d_hi = eff["cohen_d_ci95"]
                brk_text = (
                    f"Welch t = {welch['t']:.2f}, {_fmt_p_short(welch['p_value'])} | "
                    f"Cohen's d = {eff['cohen_d']:+.2f} (95% CI [{d_lo:+.2f}, {d_hi:+.2f}])"
                )
            else:
                brk_text = f"均值差 Δ = {welch['mean_diff']:+.2f}（参数推断不可用：退化或样本不足）"
        elif len(vals_by_g[0]) >= 2 and len(vals_by_g[1]) >= 2:
            x, y = vals_by_g[0], vals_by_g[1]
            vx, vy = float(np.var(x, ddof=1)), float(np.var(y, ddof=1))
            if vx > 0 or vy > 0:
                tres = stats.ttest_ind(x, y, equal_var=False)
                sp = math.sqrt(((len(x) - 1) * vx + (len(y) - 1) * vy) / (len(x) + len(y) - 2))
                d_v = (float(x.mean()) - float(y.mean())) / sp if sp > 0 else float("nan")
                brk_text = f"Welch t = {tres.statistic:.2f}, {_fmt_p_short(float(tres.pvalue))}, d = {d_v:+.2f}"
        if brk_text:
            h_brk = span * 0.04
            y_brk = y_data_top + span * 0.04
            vc.add_sig_bracket(ax, 0.0, 1.0, y_brk, h_brk, brk_text, ctx, fontsize=8.4)
            y_top = max(y_top, y_brk + h_brk + span * 0.14)
    elif stat_json is not None and stat_json.get("command") == "anova":
        wa = stat_json.get("welch_anova", {})
        if wa.get("inferable"):
            anova_badge = f"Welch ANOVA F({wa['ddof1']:.0f}, {wa['ddof2']:.1f}) = {wa['F']:.2f}, {_fmt_p_short(wa['p_value'])}"

    tick_labels = []
    if stat_json is not None and stat_json.get("command") in ("compare2", "anova"):
        gmap = {g["name"]: g for g in stat_json["groups"]}
        for g in groups:
            gm = gmap.get(g)
            tick_labels.append(f"{g}\n(n={gm['n']}, M={gm['mean']:.2f})" if gm else g)
    else:
        for g, arr in zip(groups, vals_by_g):
            tick_labels.append(f"{g}\n(n={len(arr)}, M={float(arr.mean()):.2f})")

    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels(tick_labels)
    ax.set_xlim(-0.42, len(groups) - 0.52)
    ax.set_ylim(min(ymin - span * 0.09, kde_ymin - span * 0.04), y_top)
    ax.set_ylabel(args.ylabel or args.value)
    if args.title:
        ax.set_title(args.title, loc="left", fontweight="bold", pad=18 if anova_badge else 10)
    if anova_badge:
        ax.text(0.0, 1.02, anova_badge, transform=ax.transAxes, fontsize=8.2, color=tok["ink_secondary"], ha="left", va="bottom")
    fig.tight_layout()

    report = vc.save_pub_fig(fig, Path(args.out), formats=_parse_formats(args.formats), dpi=args.dpi, ctx=ctx)
    plt.close(fig)
    return report


# ---------------------------------------------------------------------------
# 2. ranked-bar
# ---------------------------------------------------------------------------
def cmd_ranked_bar(args) -> Dict:
    df = _load_table(Path(args.csv), args.sheet)[[args.label, args.value]].dropna().copy()
    df[args.value] = pd.to_numeric(df[args.value], errors="coerce").replace([np.inf, -np.inf], np.nan)
    df = df.dropna().sort_values(args.value, ascending=False).reset_index(drop=True)
    if df.empty:
        raise SystemExit("ranked-bar 输入表无有效有限数值记录")

    ctx = vc.apply_sci_theme(palette=args.palette, skin=args.skin, lang="zh", base_fontsize=9.2)
    C = ctx["colors"]
    tok = ctx["tokens"]

    labels = df[args.label].astype(str).tolist()
    vals = df[args.value].to_numpy(dtype=float)
    n = len(vals)

    fig, ax = plt.subplots(figsize=vc.adaptive_figsize(n, base_width=7.8, row_height=0.38, min_height=4.2), dpi=150)
    vc.style_sci_axes(ax, ctx, grid_axis="x")

    # Plot largest at top
    labels_rev = labels[::-1]
    vals_rev = vals[::-1]
    y_pos = np.arange(n)

    if args.mode == "highlight":
        k_top = max(1, int(args.highlight_top))
        bar_cols = [C[0] if (n - 1 - i) < k_top else "#C8CCD4" for i in range(n)]
    else:
        # Monotonic gradient strictly mapping higher value -> deeper color
        bar_cols = vc.sequential_bar_colors(vals_rev, ctx=ctx, gradient=args.gradient)

    ax.barh(y_pos, vals_rev, height=0.64, color=bar_cols, edgecolor="none", zorder=3)
    vmax = float(np.max(np.abs(vals_rev))) if n else 1.0
    pad = max(vmax * 0.02, 1e-6)
    for yp, v in zip(y_pos, vals_rev):
        ha = "left" if v >= 0 else "right"
        x_txt = v + pad if v >= 0 else v - pad
        ax.text(x_txt, yp, f"{v:.2f}", va="center", ha=ha, fontsize=8.4, color=tok["ink_primary"])

    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels_rev)
    if float(vals_rev.min()) >= 0:
        ax.set_xlim(0.0, vmax * 1.18)
    else:
        ax.axvline(0.0, color=tok["spine"], lw=0.9)
        ax.set_xlim(float(vals_rev.min()) * 1.20, float(vals_rev.max()) * 1.20)
    ax.set_xlabel(args.xlabel or args.value)
    if args.title:
        ax.set_title(args.title, loc="left", fontweight="bold", pad=10)
    fig.tight_layout()

    report = vc.save_pub_fig(fig, Path(args.out), formats=_parse_formats(args.formats), dpi=args.dpi, ctx=ctx)
    plt.close(fig)
    return report


# ---------------------------------------------------------------------------
# 3. tornado
# ---------------------------------------------------------------------------
def cmd_tornado(args) -> Dict:
    df = _load_table(Path(args.csv), args.sheet)[[args.label, args.low, args.high]].dropna().copy()
    df[args.low] = pd.to_numeric(df[args.low], errors="coerce").replace([np.inf, -np.inf], np.nan)
    df[args.high] = pd.to_numeric(df[args.high], errors="coerce").replace([np.inf, -np.inf], np.nan)
    df = df.dropna()
    if df.empty:
        raise SystemExit("tornado 输入表无有效有限数值记录")
    base = float(args.baseline)
    df["_swing"] = (df[args.high] - df[args.low]).abs()
    df = df.sort_values("_swing", ascending=True).reset_index(drop=True)  # largest at top

    ctx = vc.apply_sci_theme(palette=args.palette, skin=args.skin, lang="zh", base_fontsize=9.2)
    tok = ctx["tokens"]
    n = len(df)
    fig, ax = plt.subplots(figsize=vc.adaptive_figsize(n, base_width=8.2, row_height=0.42, min_height=4.2), dpi=150)
    vc.style_sci_axes(ax, ctx, grid_axis="x")

    swings = df["_swing"].to_numpy(dtype=float)
    grad_cols = vc.sequential_bar_colors(swings, ctx=ctx, gradient=args.gradient)
    y_pos = np.arange(n)

    low_deltas = df[args.low].to_numpy(dtype=float) - base
    high_deltas = df[args.high].to_numpy(dtype=float) - base
    max_abs = max(float(np.max(np.abs(low_deltas))), float(np.max(np.abs(high_deltas))), 1e-6)

    for i, (ld, hd, col) in enumerate(zip(low_deltas, high_deltas, grad_cols)):
        rgb = col[:3]
        # Left side (low perturbation): translucent fill + crisp dark border
        ax.barh(i, ld, left=base, height=0.58, facecolor=(rgb[0], rgb[1], rgb[2], 0.28), edgecolor=(rgb[0], rgb[1], rgb[2], 0.95), lw=1.1, zorder=3)
        # Right side (high perturbation): solid fill
        ax.barh(i, hd, left=base, height=0.58, facecolor=(rgb[0], rgb[1], rgb[2], 0.92), edgecolor="none", zorder=3)
        ax.text(base + ld - max_abs * 0.03 * (1 if ld < 0 else -1), i, f"{ld:+.2f}",
                va="center", ha="right" if ld < 0 else "left", fontsize=8.0, color=tok["ink_secondary"])
        ax.text(base + hd + max_abs * 0.03 * (1 if hd >= 0 else -1), i, f"{hd:+.2f}",
                va="center", ha="left" if hd >= 0 else "right", fontsize=8.0, color=tok["ink_primary"], fontweight="bold")

    ax.axvline(base, color=tok["ink_primary"], ls="--", lw=1.0, zorder=4)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(df[args.label].astype(str).tolist())
    ax.set_xlim(base - max_abs * 1.28, base + max_abs * 1.28)
    ax.set_xlabel(args.xlabel or f"指标变化（基准值 = {base:.2f}）")
    top_c = grad_cols[-1][:3]
    leg_l = mpatches.Patch(facecolor=(top_c[0], top_c[1], top_c[2], 0.28), edgecolor=(top_c[0], top_c[1], top_c[2], 0.95), lw=1.1, label="负向扰动（描框）")
    leg_r = mpatches.Patch(facecolor=(top_c[0], top_c[1], top_c[2], 0.92), edgecolor="none", label="正向扰动（实心）")
    ax.legend(handles=[leg_l, leg_r], loc="lower right", frameon=False, fontsize=8.2)
    if args.title:
        ax.set_title(args.title, loc="left", fontweight="bold", pad=10)
    fig.tight_layout()

    report = vc.save_pub_fig(fig, Path(args.out), formats=_parse_formats(args.formats), dpi=args.dpi, ctx=ctx)
    plt.close(fig)
    return report


# ---------------------------------------------------------------------------
# 4. scatter-reg
# ---------------------------------------------------------------------------
def cmd_scatter_reg(args) -> Dict:
    cols = [args.x, args.y] + ([args.group] if args.group else [])
    df = _load_table(Path(args.csv), args.sheet)[cols].dropna().copy()
    x = pd.to_numeric(df[args.x], errors="coerce").to_numpy(dtype=float)
    y = pd.to_numeric(df[args.y], errors="coerce").to_numpy(dtype=float)
    ok = np.isfinite(x) & np.isfinite(y)
    df, x, y = df.loc[ok].reset_index(drop=True), x[ok], y[ok]
    if len(x) < 3:
        raise SystemExit("scatter-reg 至少需要 3 个有效观测点")
    if float(np.ptp(x)) == 0.0:
        raise SystemExit("scatter-reg 自变量 x 为常量（方差为 0），无法拟合线性回归")

    ctx = vc.apply_sci_theme(palette=args.palette, skin=args.skin, lang="zh", base_fontsize=9.5)
    C, MK, tok = ctx["colors"], ctx["markers"], ctx["tokens"]

    fig, ax = plt.subplots(figsize=(7.2, 4.9), dpi=150)
    vc.style_sci_axes(ax, ctx, grid_axis="both")

    if args.group:
        for idx, gname in enumerate(dict.fromkeys(df[args.group].astype(str))):
            m = df[args.group].astype(str).to_numpy() == gname
            ax.scatter(x[m], y[m], s=32, color=C[idx % len(C)], marker=MK[idx % len(MK)],
                       alpha=0.80, edgecolors="white", lw=0.45, label=f"{gname} (n={int(m.sum())})", zorder=4)
    else:
        ax.scatter(x, y, s=30, color=C[0], alpha=0.72, edgecolors="white", lw=0.45, zorder=4)

    # OLS fit + 95% mean confidence band
    lr = stats.linregress(x, y)
    xg = np.linspace(float(x.min()), float(x.max()), 200)
    yg = lr.intercept + lr.slope * xg
    resid = y - (lr.intercept + lr.slope * x)
    s_err = math.sqrt(float(np.sum(resid ** 2)) / max(len(x) - 2, 1))
    t_crit = float(stats.t.ppf(0.975, df=max(len(x) - 2, 1)))
    sxx = float(np.sum((x - x.mean()) ** 2))
    ci_half = t_crit * s_err * np.sqrt(1.0 / len(x) + (xg - x.mean()) ** 2 / max(sxx, 1e-12))

    fit_col = tok["ink_primary"] if args.group else C[1]
    ax.fill_between(xg, yg - ci_half, yg + ci_half, color=fit_col, alpha=0.14, zorder=2)
    ax.plot(xg, yg, color=fit_col, lw=1.8, label=f"OLS 拟合 (R²={lr.rvalue**2:.3f}, {_fmt_p_short(lr.pvalue)})", zorder=5)

    ax.set_xlabel(args.xlabel or args.x)
    ax.set_ylabel(args.ylabel or args.y)
    ax.legend(loc="best", frameon=False, fontsize=8.3)
    if args.title:
        ax.set_title(args.title, loc="left", fontweight="bold", pad=10)
    fig.tight_layout()

    report = vc.save_pub_fig(fig, Path(args.out), formats=_parse_formats(args.formats), dpi=args.dpi, ctx=ctx)
    plt.close(fig)
    return report


# ---------------------------------------------------------------------------
# 5. reg-diag (4-panel OLS diagnostics)
# ---------------------------------------------------------------------------
def cmd_reg_diag(args) -> Dict:
    import statsmodels.api as sm

    x_cols = [c.strip() for c in args.x.split(",") if c.strip()]
    if not x_cols or len(set(x_cols)) != len(x_cols) or args.y in x_cols:
        raise SystemExit(f"reg-diag 参数无效：--x 不能为空、重复或包含因变量 {args.y!r}")
    raw = _load_table(Path(args.csv), args.sheet)[[args.y] + x_cols]
    raw_non_null = int(raw.notna().all(axis=1).sum())
    cat_cols = [c.strip() for c in args.categorical.split(",") if c.strip()]
    # Load the same encoder as stat-test, without loading its inference dependencies.
    stat_dir = SCRIPT_DIR.parent / "stat-test" / "scripts"
    if (stat_dir / "regression_design.py").is_file():
        if str(stat_dir) not in sys.path:
            sys.path.insert(0, str(stat_dir))
        from regression_design import prepare_regression_design
        df, design, cols, refs, constant = prepare_regression_design(raw, args.y, x_cols, cat_cols)
    else:
        # Preserve numeric-only diagnostics when viz-shared is copied alone.
        if cat_cols:
            raise SystemExit("reg-diag 分类编码需要同级 stat-test/scripts/regression_design.py")
        df = raw.apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
        design, cols, refs = df[x_cols].astype(float), x_cols, {}
        constant = [c for c in x_cols if df[c].nunique() <= 1]
    if raw_non_null > 0 and len(df) < raw_non_null:
        raise SystemExit(f"reg-diag 有 {raw_non_null - len(df)} 行包含非数值/非有限值或空类别，请检查数据或指定 --categorical")
    if len(df) <= len(cols) + 2:
        raise SystemExit(f"reg-diag 有效样本量不足（n={len(df)}，编码后需 > p+2 = {len(cols) + 2}）")
    if df[args.y].nunique() <= 1 or constant:
        raise SystemExit("reg-diag 因变量或自变量存在常量列（方差为 0），无法进行残差诊断")
    y = df[args.y].astype(float)
    X = sm.add_constant(design, has_constant="add")
    if int(np.linalg.matrix_rank(X.to_numpy(dtype=float))) < X.shape[1]:
        raise SystemExit("reg-diag 设计矩阵存在完全多重共线性（秩亏），无法进行 OLS 诊断")
    ols = sm.OLS(y, X).fit()
    if float(ols.ssr) <= 1e-18 * max(float(np.sum((y - y.mean()) ** 2)), 1.0):
        raise SystemExit("reg-diag 残差平方和几乎为 0（精确拟合），标准化残差退化不可绘制")
    infl = ols.get_influence()
    if np.any(infl.hat_matrix_diag >= 1.0 - 1e-12):
        raise SystemExit("reg-diag 存在杠杆值为 1 的观测，无法计算标准化残差，请检查仅有一个样本的类别。")

    fitted = np.asarray(ols.fittedvalues, dtype=float)
    resid = np.asarray(ols.resid, dtype=float)
    std_resid = np.asarray(infl.resid_studentized_internal, dtype=float)
    leverage = np.asarray(infl.hat_matrix_diag, dtype=float)
    cooks_d = np.asarray(infl.cooks_distance[0], dtype=float)

    ctx = vc.apply_sci_theme(palette=args.palette, skin=args.skin, lang="zh", base_fontsize=8.8)
    C, tok = ctx["colors"], ctx["tokens"]

    fig, axes = plt.subplots(2, 2, figsize=vc.journal_figsize("nature", "double", height_ratio=0.72, scale=1.18), dpi=150)
    (ax1, ax2), (ax3, ax4) = axes

    # (a) Residuals vs Fitted
    vc.style_sci_axes(ax1, ctx, grid_axis="both")
    ax1.axhline(0, color=tok["ink_muted"], ls="--", lw=0.9)
    ax1.scatter(fitted, resid, s=22, color=C[0], alpha=0.68, edgecolors="white", lw=0.35)
    ax1.set_xlabel("拟合值")
    ax1.set_ylabel("残差")
    vc.add_panel_label(ax1, "a", ctx, x=-0.16, y=1.06)

    # (b) Normal Q-Q
    vc.style_sci_axes(ax2, ctx, grid_axis="both")
    (osm, osr), (slope, intercept, _) = stats.probplot(std_resid, dist="norm")
    ax2.scatter(osm, osr, s=22, color=C[0], alpha=0.68, edgecolors="white", lw=0.35)
    ax2.plot(osm, slope * osm + intercept, color=C[1], ls="--", lw=1.4)
    ax2.set_xlabel("理论正态分位数")
    ax2.set_ylabel("标准化残差")
    vc.add_panel_label(ax2, "b", ctx, x=-0.16, y=1.06)

    # (c) Scale-Location
    vc.style_sci_axes(ax3, ctx, grid_axis="both")
    sqrt_r = np.sqrt(np.abs(std_resid))
    ax3.scatter(fitted, sqrt_r, s=22, color=C[2], alpha=0.70, edgecolors="white", lw=0.35)
    order_f = np.argsort(fitted)
    if len(fitted) >= 6:
        k_win = max(3, len(fitted) // 6)
        smooth = pd.Series(sqrt_r[order_f]).rolling(k_win, center=True, min_periods=1).mean().to_numpy()
        ax3.plot(fitted[order_f], smooth, color=C[1], lw=1.5)
    ax3.set_xlabel("拟合值")
    ax3.set_ylabel(r"$\sqrt{|r_{\mathrm{std}}|}$（标准化残差）")
    vc.add_panel_label(ax3, "c", ctx, x=-0.16, y=1.06)

    # (d) Residuals vs Leverage (sized by Cook's D)
    vc.style_sci_axes(ax4, ctx, grid_axis="both")
    ax4.axhline(0, color=tok["ink_muted"], ls="--", lw=0.9)
    sizes = 18.0 + 260.0 * (cooks_d / max(float(cooks_d.max()), 1e-6))
    ax4.scatter(leverage, std_resid, s=sizes, color=C[3], alpha=0.55, edgecolors=tok["ink_primary"], lw=0.45)
    ax4.margins(x=0.08, y=0.09)
    ax4.set_xlabel("杠杆值 (Leverage)")
    ax4.set_ylabel("标准化残差")
    vc.add_panel_label(ax4, "d", ctx, x=-0.16, y=1.06)

    if args.title:
        fig.suptitle(args.title, x=0.04, ha="left", fontweight="bold", fontsize=11.0, y=0.99)
    fig.tight_layout(rect=(0, 0, 1, 0.96 if args.title else 1.0))

    report = vc.save_pub_fig(fig, Path(args.out), formats=_parse_formats(args.formats), dpi=args.dpi, ctx=ctx)
    report.update(design_cols=cols, categorical_reference_levels=refs, nobs=len(df))
    plt.close(fig)
    return report


# ---------------------------------------------------------------------------
# 6. km (Kaplan-Meier + Risk Table + Asymptotic Log-Rank)
# ---------------------------------------------------------------------------
def _km_curve(times: np.ndarray, events: np.ndarray):
    order = np.argsort(times)
    t_s, e_s = times[order], events[order].astype(int)
    t_out, s_out, lo_out, hi_out, cen_t, cen_s = [0.0], [1.0], [1.0], [1.0], [], []
    surv, g_sum, n_risk = 1.0, 0.0, len(t_s)
    for ut in np.unique(t_s):
        mask = t_s == ut
        d_i = int(np.sum(e_s[mask] == 1))
        c_i = int(np.sum(e_s[mask] == 0))
        if d_i > 0 and n_risk > 0:
            surv *= (1.0 - d_i / n_risk)
            if n_risk > d_i:
                g_sum += d_i / (n_risk * (n_risk - d_i))
            se = surv * math.sqrt(g_sum)
            t_out.append(float(ut))
            s_out.append(surv)
            lo_out.append(max(0.0, surv - 1.96 * se))
            hi_out.append(min(1.0, surv + 1.96 * se))
        if c_i > 0:
            cen_t.append(float(ut))
            cen_s.append(surv)
        n_risk -= (d_i + c_i)
    if len(t_s) > 0 and float(t_s[-1]) > t_out[-1]:
        t_out.append(float(t_s[-1]))
        s_out.append(surv)
        lo_out.append(lo_out[-1])
        hi_out.append(hi_out[-1])
    return (np.array(t_out), np.array(s_out), np.array(lo_out), np.array(hi_out), np.array(cen_t), np.array(cen_s))


def _asymptotic_logrank(t1: np.ndarray, e1: np.ndarray, t2: np.ndarray, e2: np.ndarray) -> Tuple[float, float]:
    all_t = np.unique(np.concatenate([t1[e1 == 1], t2[e2 == 1]]))
    if len(all_t) == 0:
        return float("nan"), float("nan")
    o1, ex1, var = 0.0, 0.0, 0.0
    for ut in all_t:
        n1, n2 = float(np.sum(t1 >= ut)), float(np.sum(t2 >= ut))
        n = n1 + n2
        if n <= 1:
            continue
        d1 = float(np.sum((t1 == ut) & (e1 == 1)))
        d2 = float(np.sum((t2 == ut) & (e2 == 1)))
        d = d1 + d2
        o1 += d1
        ex1 += n1 * d / n
        var += (n1 * n2 * d * (n - d)) / (n ** 2 * (n - 1.0))
    if var <= 1e-12:
        return float("nan"), float("nan")
    chi2 = (o1 - ex1) ** 2 / var
    return chi2, float(stats.chi2.sf(chi2, df=1))


def cmd_km(args) -> Dict:
    df = _load_table(Path(args.csv), args.sheet)[[args.time, args.event, args.group]].dropna().copy()
    t_num = pd.to_numeric(df[args.time], errors="coerce")
    e_num = pd.to_numeric(df[args.event], errors="coerce")
    if t_num.isna().any() or not np.all(np.isfinite(t_num.to_numpy(dtype=float))):
        raise SystemExit(f"km 时间列 {args.time!r} 包含非数值或非有限值")
    if (t_num < 0).any():
        raise SystemExit(f"km 时间列 {args.time!r} 包含负值（min={float(t_num.min()):g}），生存时间必须 ≥ 0")
    if e_num.isna().any() or not np.all(np.isfinite(e_num.to_numpy(dtype=float))):
        raise SystemExit(f"km 事件列 {args.event!r} 包含非数值或非有限值")
    if not np.all(np.isin(e_num.to_numpy(dtype=float), [0.0, 1.0])):
        bad_vals = sorted({float(v) for v in e_num.unique() if v not in (0.0, 1.0)})[:5]
        raise SystemExit(f"km 事件列 {args.event!r} 仅允许 0/1 编码，检测到非法值: {bad_vals}")
    df[args.time] = t_num.astype(float)
    df[args.event] = e_num.astype(int)
    groups = list(dict.fromkeys(df[args.group].astype(str).tolist()))
    if len(groups) < 2:
        raise SystemExit("km 至少需要 2 个分组")

    ctx = vc.apply_sci_theme(palette=args.palette, skin=args.skin, lang="zh", base_fontsize=9.0)
    C, LS, tok = ctx["colors"], ctx["linestyles"], ctx["tokens"]

    fig = plt.figure(figsize=(7.6, 5.4), dpi=150)
    gs = gridspec.GridSpec(2, 1, figure=fig, height_ratios=[4.2, 1.3], hspace=0.22)
    ax = fig.add_subplot(gs[0])
    ax_tbl = fig.add_subplot(gs[1], sharex=ax)
    vc.style_sci_axes(ax, ctx, grid_axis="y")

    max_t = float(pd.to_numeric(df[args.time], errors="coerce").max())
    ticks = np.linspace(0.0, max_t, 6)
    grp_arrays = []
    for idx, gname in enumerate(groups):
        sub = df.loc[df[args.group].astype(str) == gname]
        t_arr = sub[args.time].to_numpy(dtype=float)
        e_arr = sub[args.event].to_numpy(dtype=int)
        grp_arrays.append((gname, t_arr, e_arr))
        ts, ss, lo, hi, ct, cs = _km_curve(t_arr, e_arr)
        col = C[idx % len(C)]
        ax.step(ts, ss, where="post", color=col, ls=LS[idx % len(LS)], lw=1.9, label=f"{gname} (n={len(t_arr)})", zorder=4)
        ax.fill_between(ts, lo, hi, step="post", color=col, alpha=0.14, zorder=2)
        if len(ct):
            ax.scatter(ct, cs, marker="|", s=42, color=col, lw=1.1, zorder=5)

    if len(grp_arrays) == 2:
        chi2_v, p_lr = _asymptotic_logrank(grp_arrays[0][1], grp_arrays[0][2], grp_arrays[1][1], grp_arrays[1][2])
        if math.isfinite(chi2_v) and math.isfinite(p_lr):
            lr_txt = f"Asymptotic Log-rank χ² = {chi2_v:.2f}, {_fmt_p_short(p_lr)}"
        else:
            lr_txt = "Asymptotic Log-rank: 无有效事件（不可估计）"
        ax.text(
            0.03, 0.08,
            f"{lr_txt}\n竖线为删失；阴影为 95% Greenwood CI",
            transform=ax.transAxes, fontsize=8.2, color=tok["ink_primary"],
            bbox=dict(boxstyle="round,pad=0.35", facecolor=tok["panel"], edgecolor=tok["grid"], lw=0.8),
        )

    ax.set_ylim(-0.02, 1.05)
    ax.set_ylabel("生存概率 S(t)")
    ax.legend(loc="upper right", frameon=False, fontsize=8.5)
    if args.title:
        ax.set_title(args.title, loc="left", fontweight="bold", pad=10)

    # Risk table
    ax_tbl.axis("off")
    ax_tbl.set_ylim(-0.5, len(grp_arrays) + 0.3)
    ax_tbl.text(-0.02, len(grp_arrays) - 0.15, "风险人数", transform=ax_tbl.get_yaxis_transform(),
                ha="right", va="center", fontsize=8.2, fontweight="bold", color=tok["ink_primary"])
    for idx, (gname, t_arr, _) in enumerate(grp_arrays):
        row_y = len(grp_arrays) - 1 - idx
        ax_tbl.text(-0.02, row_y, gname[:12], transform=ax_tbl.get_yaxis_transform(),
                    ha="right", va="center", fontsize=8.0, color=C[idx % len(C)], fontweight="bold")
        for tk in ticks:
            n_at = int(np.sum(t_arr >= tk))
            ax_tbl.text(tk, row_y, str(n_at), ha="center", va="center", fontsize=8.0, color=tok["ink_secondary"])
    ax.set_xticks(ticks)
    ax.set_xlabel(args.xlabel or args.time)
    fig.subplots_adjust(left=0.17, right=0.96, top=0.91, bottom=0.07)

    report = vc.save_pub_fig(fig, Path(args.out), formats=_parse_formats(args.formats), dpi=args.dpi, ctx=ctx)
    plt.close(fig)
    return report


# ---------------------------------------------------------------------------
# 7. roc-pr (Multi-Model ROC + Precision-Recall)
# ---------------------------------------------------------------------------
def cmd_roc_pr(args) -> Dict:
    from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score, roc_curve

    score_cols = [c.strip() for c in args.score_cols.split(",") if c.strip()]
    df = _load_table(Path(args.csv), args.sheet)[[args.y_true] + score_cols].dropna().copy()
    y_num = pd.to_numeric(df[args.y_true], errors="coerce")
    if y_num.isna().any() or not np.all(np.isfinite(y_num.to_numpy(dtype=float))):
        raise SystemExit("roc-pr 的 --y-true 列包含非数值或非有限值")
    if not np.all(np.isin(y_num.to_numpy(dtype=float), [0.0, 1.0])):
        bad_y = sorted({float(v) for v in y_num.unique() if v not in (0.0, 1.0)})[:5]
        raise SystemExit(f"roc-pr 的 --y-true 列必须严格为二分类 0/1，检测到非法值: {bad_y}")
    y_true = y_num.to_numpy(dtype=int)
    if len(np.unique(y_true)) < 2:
        raise SystemExit("roc-pr 的 --y-true 仅含单一类别，无法计算 ROC/PR 曲线与 AUC")
    for col_name in score_cols:
        sc = pd.to_numeric(df[col_name], errors="coerce")
        if sc.isna().any() or not np.all(np.isfinite(sc.to_numpy(dtype=float))):
            raise SystemExit(f"roc-pr 预测分数字段 {col_name!r} 包含非数值或 ±Inf，无法绘制 ROC/PR 曲线")
        df[col_name] = sc.astype(float)

    ctx = vc.apply_sci_theme(palette=args.palette, skin=args.skin, lang="zh", base_fontsize=9.0)
    C, LS, tok = ctx["colors"], ctx["linestyles"], ctx["tokens"]

    fig, (ax_roc, ax_pr) = plt.subplots(1, 2, figsize=vc.journal_figsize("nature", "double", height_ratio=0.47, scale=1.18), dpi=150)
    vc.style_sci_axes(ax_roc, ctx, grid_axis="both")
    vc.style_sci_axes(ax_pr, ctx, grid_axis="both")

    ax_roc.plot([0, 1], [0, 1], color=tok["ink_muted"], ls=":", lw=1.0, label="随机基线 (AUC=0.500)")
    prev = float(np.mean(y_true))
    ax_pr.axhline(prev, color=tok["ink_muted"], ls=":", lw=1.0, label=f"正类占比基线 ({prev:.3f})")

    for idx, col_name in enumerate(score_cols):
        scores = df[col_name].to_numpy(dtype=float)
        col = C[idx % len(C)]
        ls = LS[idx % len(LS)]
        fpr, tpr, _ = roc_curve(y_true, scores)
        auc_v = float(roc_auc_score(y_true, scores))
        prec, rec, _ = precision_recall_curve(y_true, scores)
        ap_v = float(average_precision_score(y_true, scores))
        ax_roc.plot(fpr, tpr, color=col, ls=ls, lw=1.8, label=f"{col_name} (AUC={auc_v:.3f})")
        ax_pr.plot(rec, prec, color=col, ls=ls, lw=1.8, label=f"{col_name} (AP={ap_v:.3f})")

    ax_roc.set_xlabel("假阳性率 (1 - 特异度)")
    ax_roc.set_ylabel("真阳性率 (灵敏度)")
    ax_roc.set_xlim(-0.02, 1.02)
    ax_roc.set_ylim(-0.02, 1.02)
    ax_roc.legend(loc="upper center", bbox_to_anchor=(0.5, -0.23), frameon=False, fontsize=8.0)
    vc.add_panel_label(ax_roc, "a", ctx, x=-0.14, y=1.05)

    ax_pr.set_xlabel("召回率 (Recall)")
    ax_pr.set_ylabel("精确率 (Precision)")
    ax_pr.set_xlim(-0.02, 1.02)
    ax_pr.set_ylim(-0.02, 1.02)
    ax_pr.legend(loc="upper center", bbox_to_anchor=(0.5, -0.23), frameon=False, fontsize=8.0)
    vc.add_panel_label(ax_pr, "b", ctx, x=-0.14, y=1.05)

    if args.title:
        fig.suptitle(args.title, x=0.04, ha="left", fontweight="bold", fontsize=10.8, y=0.99)
    fig.set_figheight(fig.get_figheight() + 1.05 + 0.15 * max(0, len(score_cols) - 3))
    fig.tight_layout(rect=(0, 0, 1, 0.98 if args.title else 1.0))

    report = vc.save_pub_fig(fig, Path(args.out), formats=_parse_formats(args.formats), dpi=args.dpi, ctx=ctx)
    plt.close(fig)
    return report


# ---------------------------------------------------------------------------
# 8. pca (PCA Biplot with explicit data vs Hotelling T^2 mean ellipse)
# ---------------------------------------------------------------------------
def _pca_ellipse_scale(n: int, kind: str = "data", level: float = 0.95) -> float:
    if kind == "data":
        return float(np.sqrt(stats.chi2.ppf(level, df=2)))
    if n < 3:
        raise SystemExit("Hotelling T^2 均值置信椭圆要求每组至少 3 个样本")
    return float(np.sqrt(2.0 * (n - 1) / (n * (n - 2)) * stats.f.ppf(level, dfn=2, dfd=n - 2)))


def cmd_pca(args) -> Dict:
    from sklearn.decomposition import PCA
    from sklearn.preprocessing import StandardScaler

    feat_cols = [c.strip() for c in args.features.split(",") if c.strip()]
    if len(feat_cols) < 2:
        raise SystemExit("pca 至少需要 2 个特征列")
    df = _load_table(Path(args.csv), args.sheet)[feat_cols + [args.group]].copy()
    for fc in feat_cols:
        df[fc] = pd.to_numeric(df[fc], errors="coerce").replace([np.inf, -np.inf], np.nan)
    df = df.dropna()
    if len(df) < 3:
        raise SystemExit(f"pca 有效样本量不足（n={len(df)}，至少需要 3 行）")
    X_raw = df[feat_cols].to_numpy(dtype=float)
    stds = np.std(X_raw, axis=0)
    non_const_idx = [i for i, sd in enumerate(stds) if np.isfinite(sd) and sd > 1e-12]
    if len(non_const_idx) < 2:
        raise SystemExit("pca 需要至少 2 个非常量数值特征列（当前非常量特征不足 2 列）")
    if len(non_const_idx) < len(feat_cols):
        feat_cols = [feat_cols[i] for i in non_const_idx]
        X_raw = X_raw[:, non_const_idx]
    X_std = StandardScaler().fit_transform(X_raw)
    pca = PCA(n_components=2).fit(X_std)
    scores = pca.transform(X_std)
    evr = pca.explained_variance_ratio_ * 100.0
    if not np.all(np.isfinite(evr)):
        raise SystemExit("pca 方差解释率不可估计（特征矩阵退化）")
    loadings = pca.components_.T * np.sqrt(pca.explained_variance_)

    ctx = vc.apply_sci_theme(palette=args.palette, skin=args.skin, lang="zh", base_fontsize=9.0)
    C, MK, tok = ctx["colors"], ctx["markers"], ctx["tokens"]

    fig = plt.figure(figsize=vc.journal_figsize("nature", "1.5col", height_ratio=0.86, scale=1.24), dpi=150)
    gs = gridspec.GridSpec(2, 2, figure=fig, width_ratios=[4.3, 1.0], height_ratios=[1.0, 4.3], hspace=0.06, wspace=0.06)
    ax_top = fig.add_subplot(gs[0, 0])
    ax_main = fig.add_subplot(gs[1, 0], sharex=ax_top)
    ax_right = fig.add_subplot(gs[1, 1], sharey=ax_main)
    vc.style_sci_axes(ax_main, ctx, grid_axis="both")
    ax_main.axhline(0, color=tok["ink_muted"], ls=":", lw=0.85, zorder=1)
    ax_main.axvline(0, color=tok["ink_muted"], ls=":", lw=0.85, zorder=1)

    for am in (ax_top, ax_right):
        vc.style_sci_axes(am, ctx, grid_axis=None)
        am.spines["left"].set_visible(False)
        am.spines["bottom"].set_visible(False)
        am.tick_params(left=False, labelleft=False, bottom=False, labelbottom=False)

    span_x = max(float(scores[:, 0].max() - scores[:, 0].min()), 1.0)
    span_y = max(float(scores[:, 1].max() - scores[:, 1].min()), 1.0)
    x_lo, x_hi = float(scores[:, 0].min()) - span_x * 0.22, float(scores[:, 0].max()) + span_x * 0.22
    y_lo, y_hi = float(scores[:, 1].min()) - span_y * 0.22, float(scores[:, 1].max()) + span_y * 0.22
    gx = np.linspace(x_lo, x_hi, 200)
    gy = np.linspace(y_lo, y_hi, 200)

    g_vals = df[args.group].astype(str).to_numpy()
    for gi, glbl in enumerate(dict.fromkeys(g_vals)):
        m = g_vals == glbl
        col = C[gi % len(C)]
        sx, sy = scores[m, 0], scores[m, 1]
        if len(sx) >= 3:
            scale = _pca_ellipse_scale(len(sx), kind=args.ellipse)
            cov = np.cov(sx, sy)
            eigvals, eigvecs = np.linalg.eigh(cov)
            ord_e = eigvals.argsort()[::-1]
            eigvals, eigvecs = eigvals[ord_e], eigvecs[:, ord_e]
            ang = math.degrees(math.atan2(eigvecs[1, 0], eigvecs[0, 0]))
            w_e, h_e = 2.0 * scale * np.sqrt(np.maximum(eigvals, 1e-9))
            ax_main.add_patch(mpatches.Ellipse((float(sx.mean()), float(sy.mean())), w_e, h_e, angle=ang, facecolor=col, edgecolor="none", alpha=0.12, zorder=2))
            ax_main.add_patch(mpatches.Ellipse((float(sx.mean()), float(sy.mean())), w_e, h_e, angle=ang, facecolor="none", edgecolor=col, ls="--", lw=1.25, alpha=0.88, zorder=3))
            if float(np.ptp(sx)) > 1e-9:
                dx = stats.gaussian_kde(sx)(gx)
                ax_top.fill_between(gx, 0, dx, color=col, alpha=0.18, lw=0)
                ax_top.plot(gx, dx, color=col, lw=1.3)
            if float(np.ptp(sy)) > 1e-9:
                dy = stats.gaussian_kde(sy)(gy)
                ax_right.fill_betweenx(gy, 0, dy, color=col, alpha=0.18, lw=0)
                ax_right.plot(dy, gy, color=col, lw=1.3)
        ax_main.scatter(sx, sy, s=26, color=col, marker=MK[gi % len(MK)], alpha=0.82, edgecolors="white", lw=0.4, label=f"{glbl} (n={int(m.sum())})", zorder=4)

    # Loading arrows scaled cleanly into score range
    max_load = max(float(np.max(np.linalg.norm(loadings, axis=1))), 1e-6)
    arrow_scale = min(span_x, span_y) * 0.32 / max_load
    texts = []
    for vi, fname in enumerate(feat_cols[:10]):
        vx, vy = float(loadings[vi, 0]) * arrow_scale, float(loadings[vi, 1]) * arrow_scale
        ax_main.annotate("", xy=(vx, vy), xytext=(0, 0),
                         arrowprops=dict(arrowstyle="-|>,head_length=0.45,head_width=0.22", color=tok["ink_primary"], lw=1.1), zorder=5)
        t = ax_main.text(vx * 1.12, vy * 1.12, fname, fontsize=8.0, fontweight="bold",
                         color=tok["ink_primary"], ha="left" if vx >= 0 else "right", va="bottom" if vy >= 0 else "top", zorder=6)
        texts.append(t)
    vc.apply_text_halo(texts, ctx, linewidth=2.3)

    ax_main.set_xlim(x_lo, x_hi)
    ax_main.set_ylim(y_lo, y_hi)
    ax_main.set_xlabel(f"主成分 PC1（方差解释率 {evr[0]:.1f}%）")
    ax_main.set_ylabel(f"主成分 PC2（方差解释率 {evr[1]:.1f}%）")
    ell_title = "虚线：95% 正态数据聚集椭圆" if args.ellipse == "data" else "虚线：95% Hotelling T² 均值置信椭圆"
    ax_main.legend(loc="upper left", frameon=False, fontsize=7.8, title=ell_title, title_fontsize=7.2)
    if args.title:
        fig.suptitle(args.title, x=0.06, ha="left", fontweight="bold", fontsize=10.8, y=0.98)

    report = vc.save_pub_fig(fig, Path(args.out), formats=_parse_formats(args.formats), dpi=args.dpi, ctx=ctx)
    plt.close(fig)
    return report


# ---------------------------------------------------------------------------
# 9. heatmap (Correlation matrix with p-stars OR pivoted metric heatmap)
# ---------------------------------------------------------------------------
def _adjust_corr_pvalues(pmat: np.ndarray, method: str) -> Tuple[np.ndarray, int]:
    """One family of finite, unique off-diagonal tests, mirrored for display."""
    i, j = np.triu_indices_from(pmat, k=1)
    valid = np.isfinite(pmat[i, j])
    i, j = i[valid], j[valid]
    p = pmat[i, j]
    if len(p) and method != "none":
        from statsmodels.stats.multitest import multipletests
        p = multipletests(p, method={"bh": "fdr_bh", "holm": "holm"}[method])[1]
    result = pmat.copy()
    result[i, j] = result[j, i] = p
    return result, len(p)


def cmd_heatmap(args) -> Dict:
    df_raw = _load_table(Path(args.csv), args.sheet)
    ctx = vc.apply_sci_theme(palette=args.palette, skin=args.skin, lang="zh", base_fontsize=9.0)
    tok = ctx["tokens"]

    if args.cols:
        cols = [c.strip() for c in args.cols.split(",") if c.strip()]
        if len(cols) < 2 or len(set(cols)) != len(cols):
            raise SystemExit("heatmap --cols 至少需要 2 个数值列，列名不可重复")
        sub = df_raw[cols].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
        if len(sub) < 3:
            raise SystemExit(f"heatmap --cols 有效样本量不足（n={len(sub)}，至少需要 3 行）")
        const_cols = [c for c in cols if float(sub[c].nunique()) <= 1]
        if len(const_cols) == len(cols):
            raise SystemExit(f"heatmap --cols 所有列均为常量（方差为 0），无法计算相关矩阵")
        k = len(cols)
        mat = np.ones((k, k), dtype=float)
        pmat = np.full((k, k), np.nan)
        for i, col in enumerate(cols):
            if col in const_cols:
                mat[i, i] = np.nan
        for i in range(k):
            for j in range(i + 1, k):
                if float(sub.iloc[:, i].nunique()) <= 1 or float(sub.iloc[:, j].nunique()) <= 1:
                    rv, pv = float("nan"), float("nan")
                elif args.method == "spearman":
                    res = stats.spearmanr(sub.iloc[:, i], sub.iloc[:, j])
                    rv, pv = float(res.statistic), float(res.pvalue)
                else:
                    res = stats.pearsonr(sub.iloc[:, i], sub.iloc[:, j])
                    rv, pv = float(res.statistic), float(res.pvalue)
                mat[i, j] = mat[j, i] = rv
                pmat[i, j] = pmat[j, i] = pv
        pmat, n_tests = _adjust_corr_pvalues(pmat, args.p_adjust)
        row_labels = col_labels = cols
        cmap = plt.get_cmap("RdBu_r")
        vmin, vmax = -1.0, 1.0
        cbar_label = f"{'Spearman ρ' if args.method == 'spearman' else 'Pearson r'} 相关系数"
        is_corr = True
    elif args.row and args.col and args.value:
        piv = df_raw.pivot_table(index=args.row, columns=args.col, values=args.value, aggfunc="mean")
        row_labels = [str(x) for x in piv.index.tolist()]
        col_labels = [str(x) for x in piv.columns.tolist()]
        mat = piv.to_numpy(dtype=float)
        pmat = None
        cmap = vc.get_gradient_cmap(args.gradient)
        vmin, vmax = float(np.nanmin(mat)), float(np.nanmax(mat))
        if abs(vmax - vmin) < 1e-12:
            vmax = vmin + 1.0
        cbar_label = args.value
        is_corr = False
    else:
        raise SystemExit("heatmap 请传 --cols a,b,c（相关矩阵），或同时传 --row --col --value（分组数值矩阵）")

    nr, nc = mat.shape
    w_fig = max(5.6, min(11.0, 0.88 * nc + 2.4))
    h_fig = max(4.6, min(9.5, 0.72 * nr + 1.8))
    fig, ax = plt.subplots(figsize=(w_fig, h_fig), dpi=150)
    im = ax.imshow(mat, cmap=cmap, vmin=vmin, vmax=vmax, aspect="auto")

    # Crisp white cell borders
    ax.set_xticks(np.arange(nc))
    ax.set_yticks(np.arange(nr))
    ax.set_xticklabels(col_labels, rotation=28 if nc >= 5 else 0, ha="right" if nc >= 5 else "center")
    ax.set_yticklabels(row_labels)
    ax.set_xticks(np.arange(-0.5, nc, 1), minor=True)
    ax.set_yticks(np.arange(-0.5, nr, 1), minor=True)
    ax.grid(which="minor", color="#FFFFFF", linestyle="-", linewidth=1.2)
    ax.tick_params(which="minor", bottom=False, left=False)
    for sp in ax.spines.values():
        sp.set_visible(False)

    # Auto-contrast cell labels
    norm = matplotlib.colors.Normalize(vmin=vmin, vmax=vmax)
    for i in range(nr):
        for j in range(nc):
            v = mat[i, j]
            if not math.isfinite(v):
                continue
            r_c, g_c, b_c, _ = cmap(norm(v))
            lum = 0.299 * r_c + 0.587 * g_c + 0.114 * b_c
            txt_col = "#FFFFFF" if lum < 0.52 else tok["ink_primary"]
            if is_corr:
                if i == j:
                    lbl = "1.00"
                else:
                    pv = float(pmat[i, j])
                    star = "***" if pv < 0.001 else ("**" if pv < 0.01 else ("*" if pv < 0.05 else ""))
                    lbl = f"{v:+.2f}\n{star}" if star else f"{v:+.2f}"
            else:
                lbl = f"{v:.2f}"
            ax.text(j, i, lbl, ha="center", va="center", color=txt_col, fontsize=8.0, fontweight="bold" if (is_corr and i != j and pmat[i, j] < 0.05) else "normal")

    cb = fig.colorbar(im, ax=ax, fraction=0.042, pad=0.03)
    cb.set_label(cbar_label, fontsize=8.5, color=tok["ink_secondary"])
    cb.outline.set_visible(False)
    if args.title:
        ax.set_title(args.title, loc="left", fontweight="bold", pad=12)
    if is_corr:
        label = {"bh": "BH-FDR 校正", "holm": "Holm 校正", "none": "原始 p 值（未校正）"}[args.p_adjust]
        fig.text(0.5, 0.025, f"{label}（{n_tests} 对）    * p < 0.05    ** p < 0.01    *** p < 0.001",
                 ha="center", va="bottom", fontsize=8, color=ctx["tokens"]["ink_secondary"])
    fig.tight_layout(rect=(0, 0.07 if is_corr else 0, 1, 1))

    report = vc.save_pub_fig(fig, Path(args.out), formats=_parse_formats(args.formats), dpi=args.dpi, ctx=ctx)
    if is_corr:
        report.update(p_adjust=args.p_adjust, n_tests=n_tests)
    plt.close(fig)
    return report


# ---------------------------------------------------------------------------
# 10. forest (Effect-size / regression coefficient forest plot, supports --regress-json)
# ---------------------------------------------------------------------------
def cmd_forest(args) -> Dict:
    ctx = vc.apply_sci_theme(palette=args.palette, skin=args.skin, lang="zh", base_fontsize=9.2)
    C, tok = ctx["colors"], ctx["tokens"]

    subtitle = None
    is_or_scale = False
    ref_val = float(args.ref) if args.ref is not None else 0.0
    if args.regress_json:
        rj = json.loads(Path(args.regress_json).read_text(encoding="utf-8"))
        cmd_name = rj.get("command")
        if cmd_name not in ("regress", "logistic"):
            raise SystemExit(f"forest --regress-json 需要 stat_suite.py regress 或 logistic 导出的 JSON，当前 command={cmd_name!r}")
        if not rj.get("inferable", True):
            raise SystemExit(f"forest --regress-json 传入的回归结果不可推断（inferable=False: {rj.get('reason') or rj.get('degenerate_reason', '退化模型')}），无法绘制置信区间森林图")
        # If --csv is also passed, verify SHA-256 data_signature against the live CSV using the exact same preprocessing as stat_suite.py
        if args.csv and isinstance(rj.get("data_signature"), dict) and rj["data_signature"].get("sha256"):
            sig = rj["data_signature"]
            sig_cols = sig.get("columns") or ([rj.get("y_col")] + list(rj.get("x_cols", [])))
            y_col_sig = rj.get("y_col") or sig_cols[0]
            x_cols_sig = list(rj.get("x_cols") or [c for c in sig_cols if c != y_col_sig])
            cat_cols_sig = list((rj.get("categorical_reference_levels") or {}).keys())
            raw_chk = _load_table(Path(args.csv), args.sheet)[sig_cols].copy()
            stat_dir = SCRIPT_DIR.parent / "stat-test" / "scripts"
            if (stat_dir / "regression_design.py").is_file() and y_col_sig in raw_chk.columns and all(c in raw_chk.columns for c in x_cols_sig):
                if str(stat_dir) not in sys.path:
                    sys.path.insert(0, str(stat_dir))
                from regression_design import prepare_regression_design
                df_chk, _, _, _, _ = prepare_regression_design(raw_chk, y_col_sig, x_cols_sig, cat_cols_sig)
            else:
                cat_set = set(cat_cols_sig)
                df_chk = raw_chk.copy()
                for sc in sig_cols:
                    if sc in cat_set:
                        df_chk[sc] = df_chk[sc].where(df_chk[sc].notna(), np.nan).map(
                            lambda v: str(v).strip() if pd.notna(v) else np.nan
                        )
                        df_chk.loc[df_chk[sc] == "", sc] = np.nan
                    else:
                        df_chk[sc] = pd.to_numeric(df_chk[sc], errors="coerce").replace([np.inf, -np.inf], np.nan)
                df_chk = df_chk.dropna()
            def _fmt_cell(v):
                if isinstance(v, (int, float, np.number)) and not isinstance(v, (bool, np.bool_)):
                    return f"{float(v):.12g}"
                return str(v)
            rows_chk = sorted("\t".join(_fmt_cell(v) for v in rec) for rec in df_chk[sig_cols].itertuples(index=False, name=None))
            h_chk = hashlib.sha256()
            h_chk.update(("\0".join(str(c) for c in sig_cols) + f"\0{len(rows_chk)}\n").encode("utf-8"))
            for ln in rows_chk:
                h_chk.update((ln + "\n").encode("utf-8"))
            if h_chk.hexdigest() != sig["sha256"]:
                raise SystemExit(
                    f"[STAT_DATA_MISMATCH] forest --regress-json 与 --csv 数据内容指纹 SHA-256 不一致："
                    f"stats={sig['sha256'][:12]} vs csv={h_chk.hexdigest()[:12]}，请重新运行 stat_suite.py {cmd_name} --json-out。"
                )
        rows = [c for c in rj.get("coefficients", []) if args.include_const or c.get("name") != "const"]
        labels, est_l, lo_l, hi_l, pvals = [], [], [], [], []
        if cmd_name == "logistic":
            is_or_scale = True
            ref_val = float(args.ref) if args.ref is not None else 1.0
            for c in rows:
                ci = c.get("or_ci95")
                or_val = c.get("odds_ratio")
                if or_val is None or not isinstance(ci, (list, tuple)) or len(ci) != 2 or ci[0] is None or ci[1] is None:
                    raise SystemExit(f"forest --regress-json 变量 {c.get('name')!r} 缺少有限的 or_ci95")
                ef, lf, hf = float(or_val), float(ci[0]), float(ci[1])
                if not (math.isfinite(ef) and math.isfinite(lf) and math.isfinite(hf)):
                    raise SystemExit(f"forest --regress-json 变量 {c.get('name')!r} 的 OR 或置信区间包含非有限值")
                labels.append(str(c["name"]))
                est_l.append(ef)
                lo_l.append(lf)
                hi_l.append(hf)
                pv = c.get("p_value")
                pvals.append(float(pv) if pv is not None else float("nan"))
            auc_v = rj.get("roc_auc")
            r2_v = rj.get("mcfadden_r2")
            auc_s = f"{float(auc_v):.3f}" if auc_v is not None and math.isfinite(float(auc_v)) else "N/A"
            r2_s = f"{float(r2_v):.3f}" if r2_v is not None and math.isfinite(float(r2_v)) else "N/A"
            subtitle = f"因变量: {rj.get('y_col', '')} | n = {rj.get('nobs', '?')}, 样本内 ROC-AUC = {auc_s}, Pseudo R² = {r2_s}"
            xlabel = args.xlabel or "优势比 Odds Ratio（95% CI，虚线 OR = 1）"
        else:
            ci_key = "hc3_ci95" if args.se_type == "hc3" else "ols_ci95"
            p_key = "hc3_p" if args.se_type == "hc3" else "ols_p"
            for c in rows:
                ci = c.get(ci_key)
                b_val = c.get("B")
                if b_val is None or not isinstance(ci, (list, tuple)) or len(ci) != 2 or ci[0] is None or ci[1] is None:
                    raise SystemExit(f"forest --regress-json 变量 {c.get('name')!r} 缺少有限的 {ci_key}（回归模型可能完美拟合或退化）")
                bf, lf, hf = float(b_val), float(ci[0]), float(ci[1])
                if not (math.isfinite(bf) and math.isfinite(lf) and math.isfinite(hf)):
                    raise SystemExit(f"forest --regress-json 变量 {c.get('name')!r} 的估计值或置信区间包含非有限值")
                labels.append(str(c["name"]))
                est_l.append(bf)
                lo_l.append(lf)
                hi_l.append(hf)
                pv = c.get(p_key)
                pvals.append(float(pv) if pv is not None else float("nan"))
            se_tag = "HC3 稳健 95% CI" if args.se_type == "hc3" else "OLS 95% CI"
            adj_r2 = rj.get("r_squared_adj")
            adj_str = f"{float(adj_r2):.3f}" if adj_r2 is not None and math.isfinite(float(adj_r2)) else "N/A"
            subtitle = f"因变量: {rj.get('y_col', '')} | n = {rj.get('nobs', '?')}, Adj R² = {adj_str} ({se_tag})"
            xlabel = args.xlabel or f"回归系数 B（{se_tag}）"
        est = np.array(est_l, dtype=float)
        lo = np.array(lo_l, dtype=float)
        hi = np.array(hi_l, dtype=float)
    else:
        if not (args.csv and args.label and args.estimate and args.low and args.high):
            raise SystemExit("forest 请传 --regress-json，或同时传 --csv --label --estimate --low --high")
        df = _load_table(Path(args.csv), args.sheet)[[args.label, args.estimate, args.low, args.high]].dropna().copy()
        for col in (args.estimate, args.low, args.high):
            df[col] = pd.to_numeric(df[col], errors="coerce").replace([np.inf, -np.inf], np.nan)
        if df[[args.estimate, args.low, args.high]].isna().any().any():
            raise SystemExit("forest 数值列包含非数值或非有限值")
        labels = df[args.label].astype(str).tolist()
        est = df[args.estimate].to_numpy(dtype=float)
        lo = df[args.low].to_numpy(dtype=float)
        hi = df[args.high].to_numpy(dtype=float)
        pvals = None
        xlabel = args.xlabel or f"估计值（95% CI，参照线 = {ref_val:g}）"

    n = len(labels)
    if n < 1:
        raise SystemExit("forest 无可绘制的变量条目")
    y_pos = np.arange(n)[::-1]
    h_fig = max(3.6, 0.56 * n + 1.6)
    fig, ax = plt.subplots(figsize=(8.6, min(h_fig, 10.5)), dpi=150)
    vc.style_sci_axes(ax, ctx, grid_axis="x")
    ax.axvline(ref_val, color=tok["ink_muted"], ls="--", lw=1.15, zorder=2)

    xmin, xmax = min(float(lo.min()), ref_val), max(float(hi.max()), ref_val)
    span = max(xmax - xmin, 1e-6)
    text_x = xmax + span * 0.08

    for idx in range(n):
        sig = (lo[idx] > ref_val) or (hi[idx] < ref_val)
        col = C[0] if sig else tok["ink_muted"]
        ax.hlines(y_pos[idx], lo[idx], hi[idx], color=col, lw=2.0, zorder=3)
        ax.plot([lo[idx], hi[idx]], [y_pos[idx], y_pos[idx]], "|", color=col, ms=7, mew=1.4, zorder=3)
        ax.scatter([est[idx]], [y_pos[idx]], s=54, color=col, marker="D" if sig else "o", edgecolors="#FFFFFF", linewidths=0.7, zorder=4)
        star = ""
        if pvals is not None and math.isfinite(pvals[idx]):
            star = " ***" if pvals[idx] < 0.001 else (" **" if pvals[idx] < 0.01 else (" *" if pvals[idx] < 0.05 else ""))
        txt_lbl = (
            f"{est[idx]:.3f} [{lo[idx]:.3f}, {hi[idx]:.3f}]{star}"
            if is_or_scale
            else f"{est[idx]:+.3f} [{lo[idx]:+.3f}, {hi[idx]:+.3f}]{star}"
        )
        ax.text(
            text_x, y_pos[idx],
            txt_lbl,
            va="center", ha="left", fontsize=8.1,
            color=tok["ink_primary"] if sig else tok["ink_secondary"],
            fontweight="bold" if sig else "normal",
        )

    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels)
    ax.set_xlim(xmin - span * 0.08, xmax + span * 0.56)
    ax.set_ylim(-0.65, n - 0.35)
    ax.set_xlabel(xlabel)
    if args.title:
        ax.set_title(args.title, loc="left", fontweight="bold", pad=18 if subtitle else 10)
    if subtitle:
        ax.text(0.0, 1.02, subtitle, transform=ax.transAxes, fontsize=8.2, color=tok["ink_secondary"], ha="left", va="bottom")
    fig.tight_layout()

    report = vc.save_pub_fig(fig, Path(args.out), formats=_parse_formats(args.formats), dpi=args.dpi, ctx=ctx)
    plt.close(fig)
    return report


# ---------------------------------------------------------------------------
# 11. dumbbell (Paired before-vs-after comparison, supports --stats paired JSON with SHA-256 guard)
# ---------------------------------------------------------------------------
def _verify_paired_stats_matches_csv(stat_json: Dict, x_pre: np.ndarray, x_post: np.ndarray, pre_col: str, post_col: str) -> None:
    """Fail loudly if paired --stats JSON disagrees with the CSV columns being plotted."""
    errors: List[str] = []
    if stat_json.get("command") != "paired":
        errors.append(f"统计 JSON command={stat_json.get('command')!r}，dumbbell 仅接受 stat_suite.py paired 输出")
    if stat_json.get("pre_col") and str(stat_json["pre_col"]) != str(pre_col):
        errors.append(f"前测列不一致: stats={stat_json['pre_col']!r} vs csv={pre_col!r}")
    if stat_json.get("post_col") and str(stat_json["post_col"]) != str(post_col):
        errors.append(f"后测列不一致: stats={stat_json['post_col']!r} vs csv={post_col!r}")
    if stat_json.get("n") is not None and int(stat_json["n"]) != len(x_pre):
        errors.append(f"配对样本量不一致: stats n={stat_json['n']} vs csv n={len(x_pre)}")
    sm = stat_json.get("summary") or {}
    if sm.get("pre_mean") is not None and len(x_pre) > 0:
        if abs(float(np.mean(x_pre)) - float(sm["pre_mean"])) > max(1e-4, 1e-4 * abs(float(sm["pre_mean"]))):
            errors.append(f"前测均值不一致: stats={sm['pre_mean']:.4f} vs csv={float(np.mean(x_pre)):.4f}")
    if sm.get("post_mean") is not None and len(x_post) > 0:
        if abs(float(np.mean(x_post)) - float(sm["post_mean"])) > max(1e-4, 1e-4 * abs(float(sm["post_mean"]))):
            errors.append(f"后测均值不一致: stats={sm['post_mean']:.4f} vs csv={float(np.mean(x_post)):.4f}")

    sig = stat_json.get("data_signature")
    if isinstance(sig, dict) and sig.get("schema") == "paired_cols_sha256_v1" and sig.get("sha256"):
        pairs = sorted((f"{float(a):.12g}", f"{float(b):.12g}") for a, b in zip(x_pre.tolist(), x_post.tolist()))
        h = hashlib.sha256()
        h.update(f"{pre_col}\0{post_col}\0{len(pairs)}\n".encode("utf-8"))
        for a, b in pairs:
            h.update(f"{a}\t{b}\n".encode("utf-8"))
        if h.hexdigest() != sig["sha256"]:
            errors.append(f"配对数据内容指纹 SHA-256 不一致: stats={sig['sha256'][:12]} vs csv={h.hexdigest()[:12]}")

    if errors:
        raise SystemExit(
            "[STAT_DATA_MISMATCH] --stats 配对统计 JSON 与当前 CSV 数据不一致，拒绝静默出图：\n  - "
            + "\n  - ".join(errors)
            + "\n请先基于当前数据重新运行 stat_suite.py paired --json-out。"
        )


def cmd_dumbbell(args) -> Dict:
    df = _load_table(Path(args.csv), args.sheet)[[args.label, args.pre, args.post]].dropna().copy()
    df[args.pre] = pd.to_numeric(df[args.pre], errors="coerce")
    df[args.post] = pd.to_numeric(df[args.post], errors="coerce")
    df = df.dropna()
    if len(df) < 1:
        raise SystemExit("dumbbell 无有效成对数据")

    x_pre_all = df[args.pre].to_numpy(dtype=float)
    x_post_all = df[args.post].to_numpy(dtype=float)
    stat_badge = None
    if args.stats:
        sj = json.loads(Path(args.stats).read_text(encoding="utf-8"))
        _verify_paired_stats_matches_csv(sj, x_pre_all, x_post_all, args.pre, args.post)
        pt = sj["paired_t"]
        eff = sj["effect_size"]
        if pt.get("inferable") and eff.get("defined"):
            stat_badge = (
                f"Paired t({pt['dof']:.0f}) = {pt['t']:+.2f}, {_fmt_p_short(pt['p_value'])} | "
                f"Δ = {pt['mean_diff']:+.2f}, dz = {eff['cohen_dz']:+.2f}"
            )
        else:
            stat_badge = f"均值差 Δ = {sj['summary']['mean_diff']:+.2f}（参数配对推断不可用）"

    df["_delta"] = df[args.post] - df[args.pre]
    df = df.sort_values("_delta", ascending=True).reset_index(drop=True)

    ctx = vc.apply_sci_theme(palette=args.palette, skin=args.skin, lang="zh", base_fontsize=9.0)
    C, tok = ctx["colors"], ctx["tokens"]
    n = len(df)
    y_pos = np.arange(n)

    fig, ax = plt.subplots(figsize=(8.2, max(3.8, min(10.0, 0.50 * n + 1.8))), dpi=150)
    vc.style_sci_axes(ax, ctx, grid_axis="x")

    vmin = float(min(df[args.pre].min(), df[args.post].min()))
    vmax = float(max(df[args.pre].max(), df[args.post].max()))
    span = max(vmax - vmin, 1e-6)

    has_pos = bool((df["_delta"] >= 0).any())
    has_neg = bool((df["_delta"] < 0).any())
    for i, r in df.iterrows():
        p0, p1, d = float(r[args.pre]), float(r[args.post]), float(r["_delta"])
        col = C[0] if d >= 0 else C[1]
        ax.hlines(i, min(p0, p1), max(p0, p1), color=col, lw=2.2, alpha=0.72, zorder=2)
        ax.scatter([p0], [i], s=48, facecolor="#FFFFFF", edgecolor=tok["ink_secondary"], lw=1.4, zorder=4)
        ax.scatter([p1], [i], s=58, facecolor=col, edgecolor="#FFFFFF", lw=0.7, zorder=5)
        ax.text(
            max(p0, p1) + span * 0.03, i, f"{d:+.2f}",
            va="center", ha="left", fontsize=8.0, color=col, fontweight="bold",
        )

    from matplotlib.lines import Line2D
    handles = [Line2D([0], [0], marker="o", ls="none", ms=6.5, mfc="#FFFFFF", mec=tok["ink_secondary"], mew=1.4, label=args.pre)]
    if has_pos:
        handles.append(Line2D([0], [0], marker="o", ls="none", ms=7.0, mfc=C[0], mec="#FFFFFF", mew=0.6, label=f"{args.post} (↑)" if has_neg else args.post))
    if has_neg:
        handles.append(Line2D([0], [0], marker="o", ls="none", ms=7.0, mfc=C[1], mec="#FFFFFF", mew=0.6, label=f"{args.post} (↓)" if has_pos else args.post))

    ax.set_yticks(y_pos)
    ax.set_yticklabels(df[args.label].astype(str).tolist())
    ax.set_xlim(vmin - span * 0.08, vmax + span * 0.22)
    ax.set_xlabel(args.xlabel or f"{args.pre} → {args.post}")
    ax.legend(handles=handles, loc="lower right", frameon=True, facecolor=tok["panel"], edgecolor=tok["grid"], fontsize=8.2)
    if args.title:
        ax.set_title(args.title, loc="left", fontweight="bold", pad=18 if stat_badge else 10)
    if stat_badge:
        ax.text(0.0, 1.02, stat_badge, transform=ax.transAxes, fontsize=8.2, color=tok["ink_secondary"], ha="left", va="bottom")
    fig.tight_layout()

    report = vc.save_pub_fig(fig, Path(args.out), formats=_parse_formats(args.formats), dpi=args.dpi, ctx=ctx)
    plt.close(fig)
    return report


# ---------------------------------------------------------------------------
# 12. grouped-bar (Mean ± 95% CI / SD / SE with strict zero-baseline)
# ---------------------------------------------------------------------------
def cmd_grouped_bar(args) -> Dict:
    cols = [args.x, args.value] + ([args.hue] if args.hue else [])
    df = _load_table(Path(args.csv), args.sheet)[cols].dropna().copy()
    df[args.value] = pd.to_numeric(df[args.value], errors="coerce")
    df = df.dropna()
    if len(df) < 1:
        raise SystemExit("grouped-bar 无有效数据")

    stat_badge = None
    if getattr(args, "stats", None):
        sj = json.loads(Path(args.stats).read_text(encoding="utf-8"))
        _verify_stats_matches_csv(sj, df, args.x, args.value)
        if sj.get("command") == "anova":
            wa = sj.get("welch_anova", {})
            if wa.get("inferable"):
                stat_badge = f"Welch ANOVA F({wa['ddof1']:.0f}, {wa['ddof2']:.1f}) = {wa['F']:.2f}, {_fmt_p_short(wa['p_value'])}"
        elif sj.get("command") == "compare2":
            wt = sj.get("welch") or sj.get("welch_t") or {}
            if wt.get("inferable"):
                stat_badge = f"Welch t({wt['dof']:.1f}) = {wt['t']:+.2f}, {_fmt_p_short(wt['p_value'])}"

    ctx = vc.apply_sci_theme(palette=args.palette, skin=args.skin, lang="zh", base_fontsize=9.2)
    C, tok = ctx["colors"], ctx["tokens"]

    x_cats = list(dict.fromkeys(df[args.x].astype(str).tolist()))
    hue_cats = list(dict.fromkeys(df[args.hue].astype(str).tolist())) if args.hue else ["均值"]
    nx, nh = len(x_cats), len(hue_cats)

    def _err_val(arr: np.ndarray) -> float:
        if len(arr) < 2:
            return 0.0
        sd = float(np.std(arr, ddof=1))
        if args.err == "sd":
            return sd
        se = sd / math.sqrt(len(arr))
        if args.err == "se":
            return se
        return float(stats.t.ppf(0.975, df=len(arr) - 1)) * se

    fig, ax = plt.subplots(figsize=(max(6.4, min(11.0, 1.35 * nx + 1.8)), 4.6), dpi=150)
    vc.style_sci_axes(ax, ctx, grid_axis="y")

    total_w = 0.72
    bar_w = total_w / max(nh, 1)
    x_idx = np.arange(nx, dtype=float)
    df_x = df[args.x].astype(str)
    df_h = df[args.hue].astype(str) if args.hue else None

    all_tops: List[float] = []
    all_bots: List[float] = []
    for hi, hname in enumerate(hue_cats):
        means, errs = [], []
        for xname in x_cats:
            mask = (df_x == xname) & (df_h == hname) if df_h is not None else (df_x == xname)
            arr = df.loc[mask, args.value].to_numpy(dtype=float)
            if len(arr) > 0:
                means.append(float(np.mean(arr)))
                errs.append(_err_val(arr))
            else:
                # Never fabricate a 0.00 bar for missing (x, hue) combinations!
                means.append(float("nan"))
                errs.append(float("nan"))
        offs = x_idx + (hi - (nh - 1) / 2.0) * bar_w
        col = C[hi % len(C)]
        valid_idx = [i for i, mv in enumerate(means) if math.isfinite(mv)]
        if valid_idx:
            v_offs = [offs[i] for i in valid_idx]
            v_means = [means[i] for i in valid_idx]
            v_errs = [errs[i] for i in valid_idx]
            ax.bar(
                v_offs, v_means, width=bar_w * 0.90, color=col, alpha=0.88,
                edgecolor=tok["ink_primary"], linewidth=0.55,
                yerr=v_errs, capsize=3.2, error_kw=dict(ecolor=tok["ink_primary"], lw=1.0),
                label=hname if args.hue else None, zorder=3,
            )
            for xi_p, mv, ev in zip(v_offs, v_means, v_errs):
                top = mv + ev if mv >= 0 else mv - ev
                all_tops.append(max(mv + ev, 0.0))
                all_bots.append(min(mv - ev, 0.0))
                if nx * nh <= 16:
                    ax.text(
                        xi_p, top + (0.025 * max(abs(mv), 1.0) if mv >= 0 else -0.04 * max(abs(mv), 1.0)),
                        f"{mv:.2f}", ha="center", va="bottom" if mv >= 0 else "top",
                        fontsize=7.6, color=tok["ink_primary"],
                    )

    y_hi = max(all_tops) * 1.18 if all_tops and max(all_tops) > 0 else 1.0
    y_lo = min(all_bots) * 1.18 if all_bots and min(all_bots) < 0 else 0.0
    ax.set_ylim(y_lo, y_hi)
    if y_lo < 0:
        ax.axhline(0.0, color=tok["ink_primary"], lw=0.9, zorder=2)

    err_lbl = {"ci95": "95% CI", "sd": "SD", "se": "SE"}[args.err]
    ax.set_xticks(x_idx)
    ax.set_xticklabels(x_cats)
    ax.set_ylabel(args.ylabel or f"{args.value}（均值 ± {err_lbl}）")
    if args.hue:
        ax.legend(loc="upper right", frameon=False, fontsize=8.4)
    if args.title:
        ax.set_title(args.title, loc="left", fontweight="bold", pad=18 if stat_badge else 10)
    if stat_badge:
        ax.text(0.0, 1.02, stat_badge, transform=ax.transAxes, fontsize=8.2, color=tok["ink_secondary"], ha="left", va="bottom")
    fig.tight_layout()

    report = vc.save_pub_fig(fig, Path(args.out), formats=_parse_formats(args.formats), dpi=args.dpi, ctx=ctx)
    plt.close(fig)
    return report


# ---------------------------------------------------------------------------
# CLI Wiring
# ---------------------------------------------------------------------------
def _add_common(p: argparse.ArgumentParser, csv_required: bool = True) -> None:
    p.add_argument("--csv", required=csv_required, default=None, help="真实数据路径 (.csv/.xlsx/.parquet)")
    p.add_argument("--sheet", default=None, help="Excel 工作表名")
    p.add_argument("--out", required=True, help="输出文件前缀（不含后缀）")
    p.add_argument("--formats", default="png", help="输出格式，逗号分隔，如 png,svg,pdf")
    p.add_argument("--palette", default="contrast_vivid", help="配色方案：contrast_vivid(A)/editorial(B)/npg/lancet/okabe_ito/contrast_calm")
    p.add_argument("--skin", default="white", choices=("white", "warm", "dark"))
    p.add_argument("--dpi", type=int, default=300)
    p.add_argument("--title", default=None, help="可选主标题")
    p.add_argument("--strict-qa", action="store_true", help="QA 检出 FAIL 时返回非零退出码")


def main() -> None:
    ap = argparse.ArgumentParser(description="高频科研统计图统一真数据 CLI（共享 viz_core 配色与自动 QA）。")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("raincloud", help="半边云雨图 + 箱线 + 原始散点（支持 --stats stat_result.json）")
    _add_common(p1)
    p1.add_argument("--group", required=True)
    p1.add_argument("--value", required=True)
    p1.add_argument("--stats", default=None, help="可选：stat_suite.py compare2 --json-out 导出的 JSON")
    p1.add_argument("--ylabel", default=None)

    p2 = sub.add_parser("ranked-bar", help="排序单向渐变 / 突出单色退灰水平柱状图")
    _add_common(p2)
    p2.add_argument("--label", required=True)
    p2.add_argument("--value", required=True)
    p2.add_argument("--mode", choices=("sort", "highlight"), default="sort")
    p2.add_argument("--highlight-top", type=int, default=1)
    p2.add_argument("--gradient", default="blue_teal", choices=("blue_teal", "pomegranate", "ink_gray", "forest_gold"))
    p2.add_argument("--xlabel", default=None)

    p3 = sub.add_parser("tornado", help="敏感性/消融龙卷风图（左描框右填色）")
    _add_common(p3)
    p3.add_argument("--label", required=True)
    p3.add_argument("--low", required=True)
    p3.add_argument("--high", required=True)
    p3.add_argument("--baseline", type=float, required=True)
    p3.add_argument("--gradient", default="blue_teal", choices=("blue_teal", "pomegranate", "ink_gray", "forest_gold"))
    p3.add_argument("--xlabel", default=None)

    p4 = sub.add_parser("scatter-reg", help="回归散点图 + 95% 置信带")
    _add_common(p4)
    p4.add_argument("--x", required=True)
    p4.add_argument("--y", required=True)
    p4.add_argument("--group", default=None)
    p4.add_argument("--xlabel", default=None)
    p4.add_argument("--ylabel", default=None)

    p5 = sub.add_parser("reg-diag", help="OLS 回归四联诊断图（残差/Q-Q/Scale-Location/杠杆）")
    _add_common(p5)
    p5.add_argument("--y", required=True)
    p5.add_argument("--x", required=True, help="自变量列名，逗号分隔")
    p5.add_argument("--categorical", default="", help="指定分类自变量（如数字编码的分组），逗号分隔")

    p6 = sub.add_parser("km", help="Kaplan-Meier 生存曲线 + 风险表 + 渐近 Log-rank")
    _add_common(p6)
    p6.add_argument("--time", required=True)
    p6.add_argument("--event", required=True)
    p6.add_argument("--group", required=True)
    p6.add_argument("--xlabel", default=None)

    p7 = sub.add_parser("roc-pr", help="多模型 ROC + PR 双联曲线")
    _add_common(p7)
    p7.add_argument("--y-true", required=True)
    p7.add_argument("--score-cols", required=True, help="模型预测概率列名，逗号分隔")

    p8 = sub.add_parser("pca", help="PCA 双标图 + 边际密度（支持 data / mean 两类椭圆）")
    _add_common(p8)
    p8.add_argument("--features", required=True, help="特征列名，逗号分隔")
    p8.add_argument("--group", required=True)
    p8.add_argument("--ellipse", choices=("data", "mean"), default="data")

    p9 = sub.add_parser("heatmap", help="相关矩阵热图（含显著性星号）或分组指标热图")
    _add_common(p9)
    p9.add_argument("--cols", default=None, help="相关矩阵模式：数值列名逗号分隔")
    p9.add_argument("--method", choices=("pearson", "spearman"), default="pearson")
    p9.add_argument("--p-adjust", choices=("bh", "holm", "none"), default="bh",
                    help="相关矩阵的显著性校正：BH-FDR（默认）、Holm 或不校正")
    p9.add_argument("--row", default=None, help="透视矩阵模式：行字段")
    p9.add_argument("--col", default=None, help="透视矩阵模式：列字段")
    p9.add_argument("--value", default=None, help="透视矩阵模式：数值字段")
    p9.add_argument("--gradient", default="blue_teal", choices=("blue_teal", "pomegranate", "ink_gray", "forest_gold"))

    p10 = sub.add_parser("forest", help="效应量 / 回归系数森林图（支持直读 --regress-json）")
    _add_common(p10, csv_required=False)
    p10.add_argument("--regress-json", default=None, help="stat_suite.py regress 或 logistic --json-out 导出的 JSON")
    p10.add_argument("--se-type", choices=("hc3", "ols"), default="hc3")
    p10.add_argument("--include-const", action="store_true")
    p10.add_argument("--label", default=None)
    p10.add_argument("--estimate", default=None)
    p10.add_argument("--low", default=None)
    p10.add_argument("--high", default=None)
    p10.add_argument("--ref", type=float, default=None, help="无效参照线（回归系数默认 0，Logistic OR 默认 1）")
    p10.add_argument("--xlabel", default=None)

    p11 = sub.add_parser("dumbbell", help="配对前后测哑铃图（支持 --stats paired_result.json 指纹核验）")
    _add_common(p11)
    p11.add_argument("--label", required=True)
    p11.add_argument("--pre", required=True)
    p11.add_argument("--post", required=True)
    p11.add_argument("--stats", default=None, help="可选：stat_suite.py paired --json-out 导出的 JSON")
    p11.add_argument("--xlabel", default=None)

    p12 = sub.add_parser("grouped-bar", help="分组误差棒柱状图（均值 ± 95% CI/SD/SE，严格零基线，支持 --stats anova.json 指纹核验）")
    _add_common(p12)
    p12.add_argument("--x", required=True)
    p12.add_argument("--value", required=True)
    p12.add_argument("--hue", default=None)
    p12.add_argument("--stats", default=None, help="可选：stat_suite.py anova/compare2 --json-out 导出的 JSON")
    p12.add_argument("--err", choices=("ci95", "sd", "se"), default="ci95")
    p12.add_argument("--ylabel", default=None)

    args = ap.parse_args()
    dispatch = {
        "raincloud": cmd_raincloud,
        "ranked-bar": cmd_ranked_bar,
        "tornado": cmd_tornado,
        "scatter-reg": cmd_scatter_reg,
        "reg-diag": cmd_reg_diag,
        "km": cmd_km,
        "roc-pr": cmd_roc_pr,
        "pca": cmd_pca,
        "heatmap": cmd_heatmap,
        "forest": cmd_forest,
        "dumbbell": cmd_dumbbell,
        "grouped-bar": cmd_grouped_bar,
    }
    report = dispatch[args.cmd](args)
    print(json.dumps(report, ensure_ascii=False))
    if args.strict_qa and report.get("qa", {}).get("status") == "FAIL":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
