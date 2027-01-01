#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
stat_suite.py — 端到端统计推断、假设诊断、效应量与论文级中文汇报 CLI
基于通用开源栈：pingouin + statsmodels + scipy + pandas/numpy（零私有依赖）。

子命令:
  compare2 : 两组独立比较（前提诊断 + 预指定 Welch t + 有符号 Cohen's d & 95% CI + Mann-Whitney 对照 + BF10）
  anova    : 多组独立比较（Levene + One-way/Welch ANOVA + Games-Howell/Tukey 事后检验 + 偏 η² + Kruskal-Wallis）
  regress  : 多元线性回归（OLS + HC3 稳健标准误对照 + Koenker BP 异方差 + VIF + 可选 --ordered DW）
  power    : 先验样本量计算或已知样本量反推最小可检出效应量（敏感性分析 MDE）

所有子命令均支持 `--json-out <path>` 导出严格 RFC 8259 结构化结果 JSON，供下游绘图与论文冻结账本直接读取。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import warnings
from pathlib import Path
from typing import Any, Dict, Tuple

warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=DeprecationWarning)
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import numpy as np
import pandas as pd
import pingouin as pg
from scipy import stats
import statsmodels.api as sm
from statsmodels.stats.power import TTestIndPower, FTestAnovaPower

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import assumption_checks as ac


def _load(path: Path, sheet=None) -> pd.DataFrame:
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


def _fmt_p(p: float) -> str:
    if p is None or pd.isna(p) or not math.isfinite(float(p)):
        return "NaN"
    return "< 0.001" if p < 0.001 else f"= {p:.4f}"


def _fmt_num(v: float, fmt: str = ".3f", fallback: str = "未定义") -> str:
    if v is None or pd.isna(v) or not math.isfinite(float(v)):
        return fallback
    return format(float(v), fmt)


def _fmt_adaptive(v: float, base_dec: int = 3, signed: bool = False) -> str:
    """Format numbers without losing precision on small-magnitude scales (e.g. 0.001..0.008)."""
    if v is None or pd.isna(v) or not math.isfinite(float(v)):
        return "未定义"
    fv = float(v)
    av = abs(fv)
    if 0.0 < av < 10.0 ** (-(base_dec - 1)):
        return f"{fv:+.4g}" if signed else f"{fv:.4g}"
    spec = f"+.{base_dec}f" if signed else f".{base_dec}f"
    return format(fv, spec)


def _compute_group_data_fingerprint(df: pd.DataFrame, group_col: str, value_col: str) -> Dict[str, Any]:
    """Compute a deterministic content fingerprint over (group, value) pairs for cross-module consistency."""
    pairs = sorted(
        (str(g), f"{float(v):.12g}")
        for g, v in zip(df[group_col].tolist(), df[value_col].tolist())
    )
    h = hashlib.sha256()
    h.update(f"{group_col}\0{value_col}\0{len(pairs)}\n".encode("utf-8"))
    for g, v in pairs:
        h.update(f"{g}\t{v}\n".encode("utf-8"))
    return {
        "schema": "group_value_sha256_v1",
        "group_col": str(group_col),
        "value_col": str(value_col),
        "n_total": len(pairs),
        "sha256": h.hexdigest(),
    }


def _json_safe(obj: Any) -> Any:
    """Recursively convert numpy scalars and non-finite floats (NaN/Inf) into strict JSON values."""
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, (np.integer, int)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        return f if math.isfinite(f) else None
    return obj


def _signed_cohen_d(x: np.ndarray, y: np.ndarray) -> float:
    nx, ny = len(x), len(y)
    if nx < 2 or ny < 2:
        return float("nan")
    vx, vy = np.var(x, ddof=1), np.var(y, ddof=1)
    sp = math.sqrt(((nx - 1) * vx + (ny - 1) * vy) / max(1, nx + ny - 2))
    diff = float(np.mean(x) - np.mean(y))
    if sp > 0:
        return float(diff / sp)
    # Denominator sp == 0 (whether diff == 0 or diff != 0): standardized effect size is undefined
    return float("nan")


def _cohen_d_ci95(d: float, nx: int, ny: int) -> Tuple[float, float]:
    """Hedges & Olkin (1985) asymptotic 95% CI for Cohen's d."""
    if not math.isfinite(d) or nx < 2 or ny < 2:
        return (float("nan"), float("nan"))
    se = math.sqrt((nx + ny) / (nx * ny) + (d * d) / (2.0 * (nx + ny)))
    z = float(stats.norm.ppf(0.975))
    return (d - z * se, d + z * se)


def _safe_normality_map(df: pd.DataFrame, value_col: str, group_col: str) -> Tuple[Dict[Any, float], list[str]]:
    """Run per-group Shapiro-Wilk safely; record zero-variance constant groups instead of raising."""
    norm_p: Dict[Any, float] = {}
    const_groups: list[str] = []
    for g, frame in df.groupby(group_col, sort=False, observed=True):
        arr = frame[value_col].dropna().to_numpy(dtype=float)
        if arr.size < 3 or float(np.ptp(arr)) == 0.0:
            norm_p[g] = float("nan")
            if arr.size >= 1 and float(np.ptp(arr)) == 0.0:
                const_groups.append(str(g))
            continue
        try:
            res = ac.check_normality(arr, name=str(g), plot=False)
            norm_p[g] = float(res["p_value"])
        except ValueError:
            norm_p[g] = float("nan")
    return norm_p, const_groups


def _safe_levene(df: pd.DataFrame, value_col: str, group_col: str) -> Dict[str, Any]:
    try:
        hom = ac.check_homogeneity_of_variance(df, value_col, group_col, plot=False)
        return {"statistic": float(hom["statistic"]), "p_value": float(hom["p_value"]), "degenerate": False}
    except ValueError as exc:
        return {"statistic": float("nan"), "p_value": float("nan"), "degenerate": True, "note": str(exc)}


def _compare2_core(args) -> Tuple[str, Dict[str, Any]]:
    df = _load(Path(args.input), args.sheet)[[args.value, args.group]].dropna()
    groups = list(df[args.group].unique())
    if len(groups) != 2:
        raise SystemExit(f"compare2 需要恰好 2 个分组，当前检出 {len(groups)} 个：{groups}")
    g1, g2 = groups[0], groups[1]
    x = df.loc[df[args.group] == g1, args.value].to_numpy(dtype=float)
    y = df.loc[df[args.group] == g2, args.value].to_numpy(dtype=float)

    # 1. Descriptive assumption screen (graceful on zero-variance constant groups)
    norm_p, const_groups = _safe_normality_map(df, args.value, args.group)
    hom = _safe_levene(df, args.value, args.group)

    vx = float(np.var(x, ddof=1)) if len(x) > 1 else float("nan")
    vy = float(np.var(y, ddof=1)) if len(y) > 1 else float("nan")
    insufficient_n = (len(x) < 2 or len(y) < 2)
    both_constant = (not insufficient_n) and (vx == 0.0 and vy == 0.0)
    non_inferable = insufficient_n or both_constant
    diff = float(np.mean(x) - np.mean(y))
    d_signed = _signed_cohen_d(x, y)
    d_lo, d_hi = _cohen_d_ci95(d_signed, len(x), len(y))

    # 2. Prespecified Welch t-test (reject when either group has n < 2 or both groups are zero-variance constants)
    if non_inferable:
        t_val = float("nan")
        dof = float("nan")
        p_val = float("nan")
        ci = [float("nan"), float("nan")]
        bf10 = "—"
    else:
        welch = pg.ttest(x, y, correction=True)
        row = welch.iloc[0]
        t_val = float(row["T"])
        dof = float(row["dof"])
        p_val = float(row["p_val"])
        # Compute full-precision Welch 95% CI directly (pingouin's CI95 column is pre-rounded to 2 decimals)
        se_w = math.sqrt(float(np.var(x, ddof=1)) / len(x) + float(np.var(y, ddof=1)) / len(y))
        t_crit_w = float(stats.t.ppf(0.975, df=max(dof, 1e-9))) if (math.isfinite(dof) and dof > 0) else float(stats.norm.ppf(0.975))
        ci = [diff - t_crit_w * se_w, diff + t_crit_w * se_w]
        bf10 = str(row["BF10"]) if "BF10" in welch.columns else "—"

    # 3. Non-parametric robustness check (Mann-Whitney U)
    mwu = pg.mwu(x, y).iloc[0]
    u_val, p_mwu, rbc = float(mwu["U_val"]), float(mwu["p_val"]), float(mwu["RBC"])

    unavail_tag = "样本量不足（n < 2）" if insufficient_n else "合并标准差 $s_p = 0$，常量组退化"
    d_cell = (
        f"$d = {d_signed:+.3f}$ (95% CI [{d_lo:+.3f}, {d_hi:+.3f}])"
        if math.isfinite(d_signed)
        else f"未定义（{unavail_tag}）"
    )
    d_inline = (
        f"Cohen's $d = {d_signed:+.2f}$（95% CI $[{d_lo:+.2f}, {d_hi:+.2f}]$）"
        if math.isfinite(d_signed)
        else f"Cohen's $d$ 未定义（{unavail_tag}）"
    )

    L = [f"# 两组独立比较统计分析报告（`{args.value}` 按 `{args.group}`）\n"]
    L.append("## 一、分组描述统计\n")
    L.append("| 组别 | 样本量 $n$ | 均值 | 标准差 | 中位数 | IQR | Shapiro $p$ |")
    L.append("|---|---|---|---|---|---|---|")
    group_summaries = []
    for name, arr in [(g1, x), (g2, y)]:
        iqr = float(np.percentile(arr, 75) - np.percentile(arr, 25))
        sp = float(norm_p.get(name, float("nan")))
        m_v = float(np.mean(arr))
        sd_v = float(np.std(arr, ddof=1)) if len(arr) > 1 else float("nan")
        med_v = float(np.median(arr))
        sd_str = _fmt_num(sd_v, ".3f", "—")
        sp_str = "样本不足跳过" if len(arr) < 3 else ("常量组跳过" if str(name) in const_groups else _fmt_p(sp))
        L.append(f"| {name} | {len(arr)} | {m_v:.3f} | {sd_str} | {med_v:.3f} | {iqr:.3f} | {sp_str} |")
        group_summaries.append({
            "name": str(name),
            "n": int(len(arr)),
            "mean": m_v,
            "sd": sd_v,
            "median": med_v,
            "iqr": iqr,
            "shapiro_p": sp,
            "is_constant": (len(arr) >= 2 and str(name) in const_groups),
        })

    if insufficient_n:
        L.append("\n- **⚠️ 样本量不足提示**：至少存在一个分组有效观测数 $n < 2$，无法估计该组样本方差，常规两独立样本 Welch 检验、自由度、置信区间与 Cohen's $d$ 均不可用。\n")
    elif hom["degenerate"]:
        L.append("\n- **方差齐性（Levene 检验）**：存在零方差常量组，Levene 检验不适用（已自动跳过并保留主检验退化提示）。\n")
    else:
        L.append(
            f"\n- **方差齐性（Levene 检验）**：$F = {hom['statistic']:.3f}$，$p$ {_fmt_p(hom['p_value'])}"
            "（提示：主分析已预指定 Welch t 检验，不依赖等方差假设）。\n"
        )
    if const_groups and not insufficient_n:
        L.append(
            f"- **⚠️ 退化边界提示**：组 {', '.join(const_groups)} 组内方差为 0（全部观测值相同），"
            "请核实数据是否发生截断、定值填充或测量仪器饱和。\n"
        )

    L.append("## 二、主分析与稳健性检验结果\n")
    L.append("| 检验方法 | 统计量 | 自由度 | 精确 $p$ 值 | 有符号效应量（含 95% CI） | 均值差 95% CI | 贝叶斯因子 $\\text{BF}_{10}$ |")
    L.append("|---|---|---|---|---|---|---|")
    t_unavail = "不可用（样本量 n < 2）" if insufficient_n else "不可用（常量组退化）"
    t_cell = f"$t = {_fmt_num(t_val, '.3f', t_unavail)}$" if math.isfinite(t_val) else t_unavail
    dof_cell = _fmt_num(dof, ".2f", "—")
    p_cell = _fmt_p(p_val) if math.isfinite(p_val) else "不可用"
    ci_cell = (
        f"[{_fmt_adaptive(ci[0], 3)}, {_fmt_adaptive(ci[1], 3)}]"
        if (math.isfinite(ci[0]) and math.isfinite(ci[1]))
        else "不可用"
    )
    L.append(
        f"| **Welch 独立 t 检验（主分析）** | {t_cell} | {dof_cell} | {p_cell} | {d_cell} | "
        f"{ci_cell} | {bf10} |"
    )
    L.append(f"| Mann-Whitney U（非参稳健对照） | $U = {u_val:.1f}$ | — | {_fmt_p(p_mwu)} | $r_{{rb}} = {rbc:+.3f}$ | — | — |")

    if non_inferable:
        opposite_dir = None
        same_sig = None
        if insufficient_n:
            mwu_sentence = (
                "由于至少一组有效样本量 $n < 2$（无法估计组内方差），常规两独立样本 Welch 检验、自由度、$p$ 值、置信区间与 Cohen's $d$ 均不可用；"
                "此处仅汇报描述性均值差，切勿据此作常规参数显著性推断（请补充样本后再检验）。"
            )
        else:
            mwu_sentence = (
                "由于两组组内方差均为 0（无抽样变异），常规参数 Welch 检验、自由度、$p$ 值、置信区间与 Cohen's $d$ 均不可用；"
                "此处仅汇报描述性均值差，切勿据此作常规参数显著性推断（请核实测量精度或数据截断）。"
            )
        L.append("\n## 三、论文规范统计汇报句式（可直接参考改写）\n")
        sd1_txt = _fmt_num(float(np.std(x, ddof=1)) if len(x) > 1 else float("nan"), ".2f", "不可估")
        sd2_txt = _fmt_num(float(np.std(y, ddof=1)) if len(y) > 1 else float("nan"), ".2f", "不可估")
        L.append(
            f"> 比较「{g1}」（$n = {len(x)}$，$M = {np.mean(x):.2f}$，$SD = {sd1_txt}$）"
            f"与「{g2}」（$n = {len(y)}$，$M = {np.mean(y):.2f}$，$SD = {sd2_txt}$）在「{args.value}」上的观测值，"
            f"描述性均值差为 $\\Delta = {diff:+.2f}$。{mwu_sentence}"
        )
    else:
        sig_txt = "存在统计学显著差异" if (math.isfinite(p_val) and p_val < 0.05) else "未观察到统计学显著差异"
        opposite_dir = (diff * rbc < 0) and (abs(diff) > 1e-12) and (abs(rbc) > 1e-12)
        same_sig = (p_val < 0.05) == (p_mwu < 0.05)
        if opposite_dir:
            mwu_sentence = (
                f"【注意：方向相反】非参数 Mann-Whitney $U$ 与 Welch 均值差方向相反"
                f"（$U = {u_val:.1f}$，$p$ {_fmt_p(p_mwu)}，$r_{{rb}} = {rbc:+.2f}$），"
                f"提示分布存在严重偏态或极端离群值主导均值，切勿仅凭均值差下结论，请结合中位数/IQR 与分布图复核。"
            )
        elif same_sig:
            mwu_sentence = (
                f"非参数 Mann-Whitney $U$ 稳健性复核与主分析方向及显著性结论一致"
                f"（$U = {u_val:.1f}$，$p$ {_fmt_p(p_mwu)}，$r_{{rb}} = {rbc:+.2f}$）。"
            )
        else:
            mwu_sentence = (
                f"非参数 Mann-Whitney $U$ 稳健性复核与主分析方向一致，但显著性结论存在分歧"
                f"（$U = {u_val:.1f}$，$p$ {_fmt_p(p_mwu)}，$r_{{rb}} = {rbc:+.2f}$），提示偏态或极端值影响，请谨慎解读。"
            )

        L.append("\n## 三、论文规范统计汇报句式（可直接参考改写）\n")
        L.append(
            f"> 采用预指定的 Welch 独立样本 $t$ 检验比较「{g1}」（$n = {len(x)}$，$M = {_fmt_adaptive(float(np.mean(x)), 2)}$，$SD = {_fmt_adaptive(float(np.std(x, ddof=1)), 2)}$）"
            f"与「{g2}」（$n = {len(y)}$，$M = {_fmt_adaptive(float(np.mean(y)), 2)}$，$SD = {_fmt_adaptive(float(np.std(y, ddof=1)), 2)}$）在「{args.value}」上的差异。"
            f"结果显示，两组{sig_txt}（均值差 $\\Delta = {_fmt_adaptive(diff, 2, signed=True)}$，95% CI $[{_fmt_adaptive(ci[0], 2)}, {_fmt_adaptive(ci[1], 2)}]$，"
            f"$t({dof:.2f}) = {t_val:.2f}$，$p$ {_fmt_p(p_val)}，{d_inline}，$\\text{{BF}}_{{10}} = {bf10}$）。"
            f"{mwu_sentence}"
        )

    m1 = float(np.mean(x))
    pct_reduction = ((m1 - float(np.mean(y))) / m1 * 100.0) if abs(m1) > 1e-12 else float("nan")
    payload = _json_safe({
        "command": "compare2",
        "value_col": args.value,
        "group_col": args.group,
        "data_signature": _compute_group_data_fingerprint(df, args.group, args.value),
        "groups": group_summaries,
        "levene": hom,
        "welch": {
            "inferable": not non_inferable,
            "t": t_val,
            "dof": dof,
            "p_value": p_val,
            "mean_diff": diff,
            "diff_ci95": ci,
            "pct_reduction_g2_vs_g1": pct_reduction,
            "bf10": bf10,
        },
        "effect_size": {
            "cohen_d": d_signed,
            "cohen_d_ci95": [d_lo, d_hi],
            "defined": math.isfinite(d_signed),
        },
        "mwu": {
            "U": u_val,
            "p_value": p_mwu,
            "rbc": rbc,
        },
        "consistency": {
            "direction_consistent": None if opposite_dir is None else (not opposite_dir),
            "significance_consistent": same_sig,
            "opposite_direction": opposite_dir,
            "summary_sentence": mwu_sentence,
        },
        "constant_groups": const_groups,
        "constant_degenerate": both_constant,
        "insufficient_sample": insufficient_n,
    })
    return "\n".join(L), payload


def cmd_compare2(args) -> str:
    md, payload = _compare2_core(args)
    if getattr(args, "json_out", None):
        jp = Path(args.json_out)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return md


def _anova_core(args) -> Tuple[str, Dict[str, Any]]:
    df = _load(Path(args.input), args.sheet)[[args.value, args.group]].dropna()
    groups = sorted(df[args.group].unique(), key=str)
    if len(groups) < 3:
        raise SystemExit(f"anova 至少需要 3 个分组，当前仅 {len(groups)} 个（两组请用 compare2）")

    norm_p, const_groups = _safe_normality_map(df, args.value, args.group)
    hom = _safe_levene(df, args.value, args.group)
    grp_arrays = {g: df.loc[df[args.group] == g, args.value].to_numpy(dtype=float) for g in groups}
    small_groups = [str(g) for g in groups if len(grp_arrays[g]) < 2]
    all_constant = all(len(a) < 2 or float(np.var(a, ddof=1)) == 0.0 for a in grp_arrays.values())
    has_zero_var = bool(const_groups) or bool(small_groups)
    equal_var = bool(not hom["degenerate"] and not small_groups and hom["p_value"] > 0.05)

    kw_inferable = float(np.ptp(df[args.value].to_numpy(dtype=float))) > 0.0
    if kw_inferable:
        kw = pg.kruskal(dv=args.value, between=args.group, data=df).iloc[0]
        kw_H, kw_df, kw_p = float(kw["H"]), int(kw["ddof1"]), float(kw["p_unc"])
    else:
        kw_H, kw_df, kw_p = float("nan"), len(groups) - 1, float("nan")

    classic_inferable = (not small_groups) and (not all_constant)
    if classic_inferable:
        aov_std = pg.anova(dv=args.value, between=args.group, data=df, detailed=True)
        std_row = aov_std.iloc[0]
        f_std, p_std, np2 = float(std_row["F"]), float(std_row["p_unc"]), float(std_row["np2"])
        df1_s, df2_s = float(aov_std.iloc[0]["DF"]), float(aov_std.iloc[1]["DF"])
    else:
        f_std, p_std, np2, df1_s, df2_s = float("nan"), float("nan"), float("nan"), float(len(groups) - 1), float("nan")

    welch_inferable = (not small_groups) and (not has_zero_var)
    if welch_inferable:
        aov_welch = pg.welch_anova(dv=args.value, between=args.group, data=df).iloc[0]
        w_F, w_df1, w_df2 = float(aov_welch["F"]), float(aov_welch["ddof1"]), float(aov_welch["ddof2"])
        w_p, w_np2 = float(aov_welch["p_unc"]), float(aov_welch["np2"])
    else:
        w_F, w_df1, w_df2, w_p, w_np2 = float("nan"), float(len(groups) - 1), float("nan"), float("nan"), float("nan")

    L = [f"# 多组独立比较统计分析报告（`{args.value}` 按 `{args.group}`，共 {len(groups)} 组）\n"]
    L.append("## 一、各组描述统计与前提诊断\n")
    L.append("| 组别 | $n$ | 均值 | 标准差 | 中位数 | Shapiro $p$ |")
    L.append("|---|---|---|---|---|---|")
    grp_list = []
    for g in groups:
        arr = grp_arrays[g]
        sd_g = float(np.std(arr, ddof=1)) if len(arr) >= 2 else float("nan")
        sp = float(norm_p.get(g, float("nan")))
        if len(arr) < 2:
            sp_str = "样本量不足(n<2)"
        elif str(g) in const_groups:
            sp_str = "常量组跳过"
        else:
            sp_str = _fmt_p(sp)
        L.append(
            f"| {g} | {len(arr)} | {_fmt_adaptive(float(np.mean(arr)), 3)} | "
            f"{_fmt_adaptive(sd_g, 3) if math.isfinite(sd_g) else '不可估'} | "
            f"{_fmt_adaptive(float(np.median(arr)), 3)} | {sp_str} |"
        )
        grp_list.append({
            "name": str(g), "n": int(len(arr)), "mean": float(np.mean(arr)),
            "sd": sd_g, "median": float(np.median(arr)), "shapiro_p": sp,
        })

    if small_groups:
        L.append(
            f"\n- **退化诊断（样本量不足）**：分组 {small_groups} 样本量 $n < 2$，无法估计组内方差；"
            f"参数 ANOVA / Welch ANOVA 与事后两两检验不可用，仅保留描述统计与非参参考，请先补足样本。\n"
        )
    elif has_zero_var:
        L.append(
            f"\n- **退化诊断（零方差常量组）**：分组 {const_groups} 组内方差为 0，Welch ANOVA（逆方差加权）与 Games-Howell 不适用；"
            f"请优先参考非参 Kruskal-Wallis，并在核实测量截断/精度后谨慎参考经典 ANOVA。\n"
        )
    else:
        L.append(
            f"\n- **方差齐性（Levene 检验）**：$F = {hom['statistic']:.3f}$，$p$ {_fmt_p(hom['p_value'])} → "
            f"{'未拒绝齐性，可参考经典 ANOVA + Tukey HSD' if equal_var else '方差不齐，主分析采用 **Welch ANOVA + Games-Howell**'}。\n"
        )

    L.append("## 二、总体差异检验汇总\n")
    L.append("| 检验方法 | 统计量 | 自由度 | 精确 $p$ 值 | 效应量 |")
    L.append("|---|---|---|---|---|")
    if welch_inferable:
        L.append(f"| **Welch ANOVA（方差不齐稳健）** | $F = {w_F:.3f}$ | ({w_df1:.0f}, {w_df2:.2f}) | {_fmt_p(w_p)} | $\\eta_p^2 = {w_np2:.3f}$ |")
    else:
        reason = "存在 n<2 分组" if small_groups else "存在零方差常量组"
        L.append(f"| **Welch ANOVA（方差不齐稳健）** | 不可用（{reason}） | — | 不可用 | — |")
    if classic_inferable:
        L.append(f"| 经典单因素 ANOVA | $F = {f_std:.3f}$ | ({df1_s:.0f}, {df2_s:.0f}) | {_fmt_p(p_std)} | $\\eta_p^2 = {np2:.3f}$ |")
    else:
        L.append("| 经典单因素 ANOVA | 不可用（退化/样本不足） | — | 不可用 | — |")
    if kw_inferable:
        L.append(f"| Kruskal-Wallis（非参稳健对照） | $H = {kw_H:.3f}$ | {kw_df} | {_fmt_p(kw_p)} | — |")
    else:
        L.append("| Kruskal-Wallis（非参稳健对照） | 不可用（全样本恒定） | — | 不可用 | — |")

    posthoc_list = []
    k_groups = len(groups)
    if small_groups or all_constant:
        ph_name = "不可用（退化/样本不足）"
        L.append(f"\n## 三、事后两两比较\n\n> ⚠️ 因{'存在 n < 2 分组' if small_groups else '全部组均无方差'}，无法进行参数事后两两推断。\n")
    else:
        if equal_var or (not welch_inferable and classic_inferable):
            ph = pg.pairwise_tukey(dv=args.value, between=args.group, data=df)
            ph_name = "Tukey HSD" if equal_var else "Tukey HSD（因零方差常量组降级，须谨慎解读）"
        else:
            ph = pg.pairwise_gameshowell(dv=args.value, between=args.group, data=df)
            ph_name = "Games-Howell"
        p_col = "p_tukey" if "p_tukey" in ph.columns else ("pval" if "pval" in ph.columns else "p_val")
        L.append(f"\n## 三、事后两两比较（{ph_name}）\n")
        L.append("| 对比组 A | 对比组 B | 均值差 | 同时 95% CI | 标准误 | 校正后 $p$ 值 | Hedges' $g$ |")
        L.append("|---|---|---|---|---|---|---|")
        for _, r in ph.iterrows():
            diff_ij = float(r["diff"])
            se_ij = float(r["se"])
            df_ij = float(r["df"]) if ("df" in ph.columns and pd.notna(r["df"]) and float(r["df"]) > 0) else float(df2_s)
            if math.isfinite(df_ij) and df_ij > 0 and k_groups >= 2:
                crit_ij = float(stats.studentized_range.ppf(0.95, k_groups, max(df_ij, 1.0))) / math.sqrt(2.0)
            else:
                crit_ij = float(stats.norm.ppf(0.975))
            ci_lo_ij, ci_hi_ij = diff_ij - crit_ij * se_ij, diff_ij + crit_ij * se_ij
            L.append(
                f"| {r['A']} | {r['B']} | {_fmt_adaptive(diff_ij, 3, signed=True)} | "
                f"[{_fmt_adaptive(ci_lo_ij, 3, signed=True)}, {_fmt_adaptive(ci_hi_ij, 3, signed=True)}] | "
                f"{_fmt_adaptive(se_ij, 3)} | {_fmt_p(float(r[p_col]))} | {float(r['hedges']):+.3f} |"
            )
            posthoc_list.append({
                "A": str(r["A"]), "B": str(r["B"]), "diff": diff_ij,
                "diff_ci95": [ci_lo_ij, ci_hi_ij],
                "ci_type": "simultaneous_studentized_range",
                "se": se_ij, "p_adj": float(r[p_col]), "hedges_g": float(r["hedges"]),
            })

    payload = _json_safe({
        "command": "anova",
        "value_col": args.value,
        "group_col": args.group,
        "data_signature": _compute_group_data_fingerprint(df, args.group, args.value),
        "groups": grp_list,
        "levene": hom,
        "constant_groups": const_groups,
        "insufficient_sample_groups": small_groups,
        "welch_anova": {
            "inferable": welch_inferable,
            "F": w_F, "ddof1": w_df1, "ddof2": w_df2, "p_value": w_p, "np2": w_np2,
        },
        "classic_anova": {"inferable": classic_inferable, "F": f_std, "df1": df1_s, "df2": df2_s, "p_value": p_std, "np2": np2},
        "kruskal_wallis": {"inferable": kw_inferable, "H": kw_H, "df": kw_df, "p_value": kw_p},
        "posthoc_method": ph_name,
        "posthoc": posthoc_list,
    })
    return "\n".join(L), payload


def cmd_anova(args) -> str:
    md, payload = _anova_core(args)
    if getattr(args, "json_out", None):
        jp = Path(args.json_out)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return md


def _regress_core(args) -> Tuple[str, Dict[str, Any]]:
    x_cols = [c.strip() for c in args.x.split(",") if c.strip()]
    df = _load(Path(args.input), args.sheet)[[args.y] + x_cols].dropna()
    y = df[args.y].astype(float)
    X = sm.add_constant(df[x_cols].astype(float))
    ols = sm.OLS(y, X).fit()
    hc3 = ols.get_robustcov_results(cov_type="HC3")
    diag = ac.check_regression_diagnostics(ols, plot=False, ordered=args.ordered)

    y_z = (y - y.mean()) / y.std(ddof=1)
    X_z = sm.add_constant((df[x_cols].astype(float) - df[x_cols].mean()) / df[x_cols].std(ddof=1))
    std_betas = sm.OLS(y_z, X_z).fit().params

    L = [f"# 多元线性回归与诊断报告（因变量 `{args.y}`，$n = {int(ols.nobs)}$）\n"]
    L.append("## 一、模型拟合与假设诊断摘要\n")
    L.append(f"- **整体显著性**：$F({int(ols.df_model)}, {int(ols.df_resid)}) = {ols.fvalue:.3f}$，$p$ {_fmt_p(ols.f_pvalue)}")
    L.append(f"- **解释度**：$R^2 = {ols.rsquared:.4f}$，调整后 $R^2_{{\\text{{adj}}}} = {ols.rsquared_adj:.4f}$，AIC = {ols.aic:.2f}")
    bp = diag["heteroscedasticity"]
    rn = diag["residual_normality"]
    L.append(f"- **残差正态性（Shapiro-Wilk）**：$W = {rn['statistic']:.4f}$，$p$ {_fmt_p(rn['p_value'])}")
    L.append(f"- **异方差检验（Koenker Breusch-Pagan）**：$\\text{{LM}} = {bp['statistic']:.3f}$，$p$ {_fmt_p(bp['p_value'])} → {'未拒绝同方差' if bp['ok'] else '⚠️ 存在异方差，下表已同步给出 **HC3 稳健标准误**'}")
    if args.ordered and diag["autocorrelation"]["statistic"] is not None:
        L.append(f"- **残差自相关（Durbin-Watson，有序序列）**：$DW = {diag['autocorrelation']['statistic']:.3f}$")
    L.append(f"- **最大方差膨胀因子（VIF）**：`{diag['max_vif']:.2f}`（{'正常 < 5' if diag['max_vif'] < 5 else '⚠️ 存在共线风险，注意估计精度'}）\n")

    vif_map = dict(zip(diag["vif"]["Variable"], diag["vif"]["VIF"]))
    L.append("## 二、回归系数表（经典 OLS vs HC3 稳健标准误，含 95% CI）\n")
    L.append("| 变量 | 非标准化 $B$ | OLS SE | OLS 95% CI | OLS $p$ | **HC3 SE** | **HC3 95% CI** | **HC3 $p$** | 标准化 $\\beta$ | VIF |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    hc3_se = dict(zip(ols.params.index, hc3.bse))
    hc3_p = dict(zip(ols.params.index, hc3.pvalues))
    ols_ci_df = ols.conf_int(alpha=0.05)
    hc3_ci_arr = np.asarray(hc3.conf_int(alpha=0.05), dtype=float)
    coef_list = []
    for idx_c, name in enumerate(ols.params.index):
        b = float(ols.params[name])
        se = float(ols.bse[name])
        pv = float(ols.pvalues[name])
        rse = float(hc3_se[name])
        rpv = float(hc3_p[name])
        ols_lo, ols_hi = float(ols_ci_df.loc[name, 0]), float(ols_ci_df.loc[name, 1])
        hc3_lo, hc3_hi = float(hc3_ci_arr[idx_c, 0]), float(hc3_ci_arr[idx_c, 1])
        sb = "—" if name == "const" else f"{float(std_betas[name]):+.3f}"
        vf = "—" if name == "const" else f"{float(vif_map.get(name, np.nan)):.2f}"
        L.append(
            f"| `{name}` | {b:+.4f} | {se:.4f} | [{ols_lo:+.4f}, {ols_hi:+.4f}] | {_fmt_p(pv)} | "
            f"{rse:.4f} | [{hc3_lo:+.4f}, {hc3_hi:+.4f}] | {_fmt_p(rpv)} | {sb} | {vf} |"
        )
        coef_list.append({
            "name": str(name), "B": b, "ols_se": se, "ols_ci95": [ols_lo, ols_hi], "ols_p": pv,
            "hc3_se": rse, "hc3_ci95": [hc3_lo, hc3_hi], "hc3_p": rpv,
            "std_beta": None if name == "const" else float(std_betas[name]),
            "vif": None if name == "const" else float(vif_map.get(name, np.nan)),
        })

    L.append("\n> 诊断画图提示：请调用 `plot-sci` 模板 3（回归诊断四联图：残差/Q-Q/Scale-Location/Cook 距离）做可视化目检。")
    payload = _json_safe({
        "command": "regress",
        "y_col": args.y,
        "x_cols": x_cols,
        "nobs": int(ols.nobs),
        "r_squared": float(ols.rsquared),
        "r_squared_adj": float(ols.rsquared_adj),
        "f_stat": float(ols.fvalue),
        "f_pvalue": float(ols.f_pvalue),
        "aic": float(ols.aic),
        "max_vif": float(diag["max_vif"]),
        "bp_lm": float(bp["statistic"]),
        "bp_pvalue": float(bp["p_value"]),
        "coefficients": coef_list,
    })
    return "\n".join(L), payload


def cmd_regress(args) -> str:
    md, payload = _regress_core(args)
    if getattr(args, "json_out", None):
        jp = Path(args.json_out)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return md


def _power_core(args) -> Tuple[str, Dict[str, Any]]:
    alpha = args.alpha
    pwr = args.power
    L = ["# 统计功效与样本量分析\n"]
    payload: Dict[str, Any] = {"command": "power", "test": args.test, "alpha": alpha, "power": pwr}
    if args.test == "ttest":
        eng = TTestIndPower()
        if args.effect is not None and args.n is None:
            n_per = math.ceil(eng.solve_power(effect_size=args.effect, alpha=alpha, power=pwr, ratio=1.0, alternative="two-sided"))
            L.append(f"- **模式**：先验样本量规划（双侧独立样本 $t$ 检验，$\\alpha = {alpha}$，功效 $1-\\beta = {pwr}$）")
            L.append(f"- **目标效应量**：Cohen's $d = {args.effect}$")
            L.append(f"- **所需样本量**：每组至少 **$n = {n_per}$**，总样本 **$N = {2 * n_per}$**")
            payload.update({"mode": "a_priori", "effect_size": args.effect, "n_per_group": n_per, "n_total": 2 * n_per})
        elif args.n is not None and args.effect is None:
            mde = float(eng.solve_power(nobs1=args.n, alpha=alpha, power=pwr, ratio=1.0, alternative="two-sided"))
            L.append(f"- **模式**：敏感性分析（给定每组 $n = {args.n}$，总 $N = {2 * args.n}$，$\\alpha = {alpha}$，功效 $1-\\beta = {pwr}$）")
            L.append(f"- **最小可检出效应量（MDE）**：Cohen's **$d = {mde:.3f}$**（低于该效应量的真实差异在本样本下把握不足）")
            payload.update({"mode": "sensitivity", "n_per_group": args.n, "n_total": 2 * args.n, "mde": mde})
        else:
            raise SystemExit("ttest 功效分析请二选一：传 --effect 算所需样本量，或传 --n 算最小可检出效应量 MDE")
    else:
        eng = FTestAnovaPower()
        k = args.groups
        if args.effect is not None and args.n is None:
            n_total = math.ceil(eng.solve_power(effect_size=args.effect, alpha=alpha, power=pwr, k_groups=k))
            n_per = math.ceil(n_total / k)
            L.append(f"- **模式**：先验样本量规划（{k} 组单因素 ANOVA，$\\alpha = {alpha}$，功效 $1-\\beta = {pwr}$）")
            L.append(f"- **目标效应量**：Cohen's $f = {args.effect}$")
            L.append(f"- **所需总样本量**：**$N = {n_total}$**（约每组 $n = {n_per}$）")
            payload.update({"mode": "a_priori", "groups": k, "effect_size": args.effect, "n_total": n_total, "n_per_group": n_per})
        elif args.n is not None and args.effect is None:
            mde = float(eng.solve_power(nobs=args.n, alpha=alpha, power=pwr, k_groups=k))
            L.append(f"- **模式**：敏感性分析（{k} 组 ANOVA，总样本 $N = {args.n}$，$\\alpha = {alpha}$，功效 $1-\\beta = {pwr}$）")
            L.append(f"- **最小可检出效应量（MDE）**：Cohen's **$f = {mde:.3f}$**")
            payload.update({"mode": "sensitivity", "groups": k, "n_total": args.n, "mde": mde})
        else:
            raise SystemExit("anova 功效分析请二选一：传 --effect 算总样本量，或传 --n（总样本量）算 MDE")
    return "\n".join(L), _json_safe(payload)


def cmd_power(args) -> str:
    md, payload = _power_core(args)
    if getattr(args, "json_out", None):
        jp = Path(args.json_out)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return md


def main() -> None:
    ap = argparse.ArgumentParser(description="统计推断、假设诊断、效应量与论文汇报一体工具。")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p2 = sub.add_parser("compare2", help="两组独立比较（Welch t + Cohen's d + Mann-Whitney + BF10）")
    p2.add_argument("input")
    p2.add_argument("--value", required=True)
    p2.add_argument("--group", required=True)
    p2.add_argument("--sheet", default=None)
    p2.add_argument("--out", default=None)
    p2.add_argument("--json-out", default=None, help="可选：导出结构化统计结果 JSON")

    pa = sub.add_parser("anova", help="多组独立比较（Welch/One-way ANOVA + Games-Howell/Tukey + Kruskal）")
    pa.add_argument("input")
    pa.add_argument("--value", required=True)
    pa.add_argument("--group", required=True)
    pa.add_argument("--sheet", default=None)
    pa.add_argument("--out", default=None)
    pa.add_argument("--json-out", default=None, help="可选：导出结构化统计结果 JSON")

    pr = sub.add_parser("regress", help="多元线性回归 + HC3 稳健标准误 + BP/VIF/DW 诊断")
    pr.add_argument("input")
    pr.add_argument("--y", required=True)
    pr.add_argument("--x", required=True, help="自变量列名，逗号分隔")
    pr.add_argument("--ordered", action="store_true", help="行按时间/顺序排列时启用 Durbin-Watson 诊断")
    pr.add_argument("--sheet", default=None)
    pr.add_argument("--out", default=None)
    pr.add_argument("--json-out", default=None, help="可选：导出结构化统计结果 JSON")

    pp = sub.add_parser("power", help="先验样本量规划 / 敏感性 MDE 分析")
    pp.add_argument("--test", choices=("ttest", "anova"), default="ttest")
    pp.add_argument("--effect", type=float, default=None, help="目标效应量（t检验为 Cohen's d，ANOVA 为 Cohen's f）")
    pp.add_argument("--n", type=int, default=None, help="已知样本量（t检验为每组 n，ANOVA 为总 N）")
    pp.add_argument("--groups", type=int, default=3, help="ANOVA 组数（默认 3）")
    pp.add_argument("--alpha", type=float, default=0.05)
    pp.add_argument("--power", type=float, default=0.80)
    pp.add_argument("--out", default=None)
    pp.add_argument("--json-out", default=None, help="可选：导出结构化统计结果 JSON")

    args = ap.parse_args()
    fn = {"compare2": cmd_compare2, "anova": cmd_anova, "regress": cmd_regress, "power": cmd_power}[args.cmd]
    md = fn(args)
    print(md)
    if getattr(args, "out", None):
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(md, encoding="utf-8")
        print(f"\n[已保存] {out_p}")


if __name__ == "__main__":
    main()
