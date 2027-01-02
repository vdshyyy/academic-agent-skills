#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
stat_suite.py — 端到端统计推断、假设诊断、效应量与论文级中文汇报 CLI
基于通用开源栈：pingouin + statsmodels + scipy + pandas/numpy（零私有依赖）。

子命令:
  compare2 : 两组独立比较（前提诊断 + 预指定 Welch t + 有符号 Cohen's d & 95% CI + Mann-Whitney 对照 + BF10）
  paired   : 配对样本前后测比较（差值正态诊断 + 配对 t & 全精度 95% CI + 有符号 Cohen's dz + Wilcoxon 稳健对照）
  anova    : 多组独立比较（Levene + One-way/Welch ANOVA + Games-Howell/Tukey 同时 95% CI + 偏 η² + Kruskal-Wallis）
  rm-anova : 单因素重复测量 ANOVA（Mauchly 球形度 + Greenhouse-Geisser 校正 + 偏 η² + Friedman + Bonferroni 事后）
  corr     : 双变量相关分析（Pearson r + Fisher z 95% CI + Spearman ρ 稳健对照 + 常量/小样本退化守卫）
  crosstab : 分类变量列联表检验（Pearson χ² + 期望频数检查 + 2×2 Fisher 精确检验 + Cramér's V & OR 95% CI）
  regress  : 多元线性回归（OLS + HC3 稳健标准误对照 + Koenker BP 异方差 + VIF + 可选 --ordered DW）
  logistic : 二分类 Logistic 回归（OR + 95% CI + Wald/LR p + McFadden 伪 R² + ROC-AUC + Brier 校准 + 分离守卫）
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
from regression_design import prepare_regression_design as _prepare_regression_design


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
    if args.value == args.group:
        raise SystemExit(f"compare2 参数无效：--value 与 --group 不能为同一列 ({args.value!r})")
    df_raw = _load(Path(args.input), args.sheet)[[args.value, args.group]].copy()
    df_raw[args.value] = pd.to_numeric(df_raw[args.value], errors="coerce")
    df_raw[args.value] = df_raw[args.value].replace([np.inf, -np.inf], np.nan)
    df = df_raw.dropna()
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
    if args.value == args.group:
        raise SystemExit(f"anova 参数无效：--value 与 --group 不能为同一列 ({args.value!r})")
    df_raw = _load(Path(args.input), args.sheet)[[args.value, args.group]].copy()
    df_raw[args.value] = pd.to_numeric(df_raw[args.value], errors="coerce")
    df_raw[args.value] = df_raw[args.value].replace([np.inf, -np.inf], np.nan)
    df = df_raw.dropna()
    groups = sorted(df[args.group].unique(), key=str)
    if len(groups) < 3:
        raise SystemExit(f"anova 至少需要 3 个分组，当前仅 {len(groups)} 个（两组请用 compare2）")

    norm_p, const_groups = _safe_normality_map(df, args.value, args.group)
    hom = _safe_levene(df, args.value, args.group)
    grp_arrays = {g: df.loc[df[args.group] == g, args.value].to_numpy(dtype=float) for g in groups}
    small_groups = [str(g) for g in groups if len(grp_arrays[g]) < 2]
    all_constant = all(len(a) < 2 or float(np.var(a, ddof=1)) == 0.0 for a in grp_arrays.values())
    has_zero_var = bool(const_groups) or bool(small_groups)
    # Prespecified heteroscedasticity-robust primary (Games-Howell) — never switch by Levene pre-test!
    posthoc_choice = getattr(args, "posthoc", "gameshowell") or "gameshowell"
    use_tukey = (posthoc_choice == "tukey")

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
            f"\n- **方差齐性诊断（Levene 检验，仅供参考、不作条件切换开关）**：$F = {hom['statistic']:.3f}$，$p$ {_fmt_p(hom['p_value'])}；"
            f"主分析预指定 **Welch ANOVA + {'Tukey HSD（用户显式指定）' if use_tukey else 'Games-Howell（方差不齐稳健）'}**。\n"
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
        if use_tukey or (not welch_inferable and classic_inferable):
            ph = pg.pairwise_tukey(dv=args.value, between=args.group, data=df)
            ph_name = "Tukey HSD" if use_tukey else "Tukey HSD（因零方差常量组降级，须谨慎解读）"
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


def _compute_table_fingerprint(df: pd.DataFrame, cols: list[str], schema: str = "table_cols_sha256_v1") -> Dict[str, Any]:
    """Compute a deterministic row-order-invariant SHA-256 content fingerprint over specified columns."""
    rows = []
    for rec in df[cols].itertuples(index=False, name=None):
        parts = []
        for v in rec:
            if isinstance(v, (int, float, np.number)) and not isinstance(v, bool):
                parts.append(f"{float(v):.12g}")
            else:
                parts.append(str(v))
        rows.append("\t".join(parts))
    rows.sort()
    h = hashlib.sha256()
    h.update(("\0".join(str(c) for c in cols) + f"\0{len(rows)}\n").encode("utf-8"))
    for line in rows:
        h.update((line + "\n").encode("utf-8"))
    return {
        "schema": schema,
        "columns": [str(c) for c in cols],
        "n": len(rows),
        "sha256": h.hexdigest(),
    }


def _regress_core(args) -> Tuple[str, Dict[str, Any]]:
    x_cols = [c.strip() for c in args.x.split(",") if c.strip()]
    if not x_cols:
        raise SystemExit("regress 参数无效：--x 不能为空")
    if len(set(x_cols)) != len(x_cols):
        raise SystemExit(f"regress 参数无效：--x 包含重复列名 {x_cols}")
    if args.y in x_cols:
        raise SystemExit(f"regress 参数无效：因变量 {args.y!r} 不能同时出现在自变量 --x 中")
    cat_arg = [c.strip() for c in getattr(args, "categorical", "").split(",") if c.strip()] if getattr(args, "categorical", None) else []
    df_raw = _load(Path(args.input), args.sheet)[[args.y] + x_cols].copy()
    df, X_design, design_cols, cat_refs, const_x = _prepare_regression_design(df_raw, args.y, x_cols, cat_arg)
    nobs = int(len(df))
    p_pred = len(design_cols)

    # Degeneracy guards before OLS/HC3/VIF
    const_y = (nobs == 0 or float(df[args.y].nunique(dropna=True)) <= 1)
    too_few = nobs <= p_pred + 1 or p_pred == 0
    rank_deficient = False
    if not too_few and not const_x:
        X_chk = sm.add_constant(X_design.astype(float), has_constant="add")
        rank_deficient = int(np.linalg.matrix_rank(X_chk.to_numpy(dtype=float))) < X_chk.shape[1]

    if too_few or const_y or const_x or rank_deficient:
        reasons = []
        if too_few:
            reasons.append(f"有效样本量 n={nobs} 不足（需 n > p+1 = {p_pred + 1}）")
        if const_y:
            reasons.append(f"因变量 `{args.y}` 为常量（方差为 0）")
        if const_x:
            reasons.append(f"自变量 {const_x} 为常量（方差为 0）")
        if rank_deficient:
            reasons.append("设计矩阵存在完全多重共线性（满秩检验未通过）")
        msg = "；".join(reasons)
        L = [f"# 多元线性回归与诊断报告（因变量 `{args.y}`，$n = {nobs}$）\n", f"> ⚠️ **退化拒绝**：无法进行 OLS / HC3 推断——{msg}。\n"]
        payload = _json_safe({
            "command": "regress", "y_col": args.y, "x_cols": x_cols, "design_cols": design_cols,
            "categorical_reference_levels": cat_refs, "nobs": nobs,
            "inferable": False, "degenerate_reason": msg, "coefficients": [],
        })
        return "\n".join(L), payload

    y = df[args.y].astype(float)
    X = sm.add_constant(X_design.astype(float), has_constant="add")
    ols = sm.OLS(y, X).fit()
    resid_norm = float(np.linalg.norm(ols.resid))
    endog_norm = max(1.0, float(np.linalg.norm(ols.model.endog)))
    near_zero_resid = resid_norm <= np.finfo(float).eps * endog_norm * len(ols.resid)
    perfect_fit = bool(float(ols.ssr) <= 1e-18 * max(float(np.sum((y - y.mean()) ** 2)), 1.0) or near_zero_resid)

    def _build_perfect_fit_return(reason_msg: str) -> Tuple[str, Dict[str, Any]]:
        coef_list_pf = [
            {
                "name": str(nm), "B": float(ols.params[nm]), "ols_se": 0.0,
                "ols_ci95": [float(ols.params[nm]), float(ols.params[nm])], "ols_p": float("nan"),
                "hc3_se": 0.0, "hc3_ci95": [float(ols.params[nm]), float(ols.params[nm])], "hc3_p": float("nan"),
                "std_beta": None, "vif": None,
            }
            for nm in ols.params.index
        ]
        L_pf = [
            f"# 多元线性回归与诊断报告（因变量 `{args.y}`，$n = {nobs}$）\n",
            f"> ⚠️ **退化诊断**：{reason_msg}（$R^2 = {float(ols.rsquared):.6f}$，请检查是否存在定义恒等式、高偏置数值下溢或目标泄漏）。\n",
        ]
        payload_pf = _json_safe({
            "command": "regress", "y_col": args.y, "x_cols": x_cols, "nobs": nobs,
            "inferable": False, "perfect_fit": True, "degenerate_reason": reason_msg,
            "r_squared": float(ols.rsquared), "coefficients": coef_list_pf,
        })
        return "\n".join(L_pf), payload_pf

    if perfect_fit:
        return _build_perfect_fit_return("残差平方和几乎为 0（精确/近精确线性拟合），标准误与异方差/正态检验退化不可用")

    hat_diag = np.asarray(ols.get_influence().hat_matrix_diag, dtype=float)
    max_leverage = float(np.max(hat_diag)) if len(hat_diag) else float("nan")
    unit_leverage = bool(np.any(hat_diag >= 1.0 - 1e-10))

    hc3 = ols.get_robustcov_results(cov_type="HC3")
    hc3_bse_arr = np.asarray(hc3.bse, dtype=float)
    hc3_inferable = bool((not unit_leverage) and np.all(np.isfinite(hc3_bse_arr)))

    try:
        diag = ac.check_regression_diagnostics(ols, plot=False, ordered=args.ordered)
    except ValueError as exc:
        return _build_perfect_fit_return(f"回归残差诊断不可用（{exc}）")

    y_z = (y - y.mean()) / y.std(ddof=1)
    X_z = sm.add_constant((X_design.astype(float) - X_design.mean()) / X_design.std(ddof=1), has_constant="add")
    std_betas = sm.OLS(y_z, X_z).fit().params

    reg_warnings: List[str] = []
    if not hc3_inferable:
        reason_hc3 = (
            f"存在单位杠杆观测（max h_ii = {max_leverage:.6f}，常见于仅含 1 条观测的稀疏分类水平），"
            "HC3 稳健标准误公式中 (1 - h_ii)^(-2) 退化无定义，已置空 HC3 推断并标记 hc3_inferable=False / inferable=False；"
            "经典 OLS 点估计与传统标准误列于下表供参考，正式分析请合并稀疏类别或核查极端杠杆点。"
        )
        reg_warnings.append(reason_hc3)

    L = [f"# 多元线性回归与诊断报告（因变量 `{args.y}`，$n = {int(ols.nobs)}$）\n"]
    if reg_warnings:
        for rw in reg_warnings:
            L.append(f"> ⚠️ **稳健推断阻断（单位杠杆退化）**：{rw}\n")
    L.append("## 一、模型拟合与假设诊断摘要\n")
    L.append(f"- **整体显著性**：$F({int(ols.df_model)}, {int(ols.df_resid)}) = {ols.fvalue:.3f}$，$p$ {_fmt_p(ols.f_pvalue)}")
    L.append(f"- **解释度**：$R^2 = {ols.rsquared:.4f}$，调整后 $R^2_{{\\text{{adj}}}} = {ols.rsquared_adj:.4f}$，AIC = {ols.aic:.2f}")
    bp = diag["heteroscedasticity"]
    rn = diag["residual_normality"]
    L.append(f"- **残差正态性（Shapiro-Wilk）**：$W = {rn['statistic']:.4f}$，$p$ {_fmt_p(rn['p_value'])}")
    L.append(f"- **异方差检验（Koenker Breusch-Pagan）**：$\\text{{LM}} = {bp['statistic']:.3f}$，$p$ {_fmt_p(bp['p_value'])} → {'未拒绝同方差' if bp['ok'] else '⚠️ 存在异方差，下表已同步给出 **HC3 稳健标准误**'}")
    if args.ordered and diag["autocorrelation"]["statistic"] is not None:
        L.append(f"- **残差自相关（Durbin-Watson，有序序列）**：$DW = {diag['autocorrelation']['statistic']:.3f}$")
    L.append(f"- **最大方差膨胀因子（VIF）**：`{diag['max_vif']:.2f}`（{'正常 < 5' if diag['max_vif'] < 5 else '⚠️ 存在共线风险，注意估计精度'}）")
    L.append(f"- **最大杠杆值（Leverage）**：`{max_leverage:.4f}`（{'正常 < 1' if not unit_leverage else '⚠️ 命中单位杠杆 h_ii = 1，HC3 稳健推断已阻断'}）\n")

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
        ols_lo, ols_hi = float(ols_ci_df.loc[name, 0]), float(ols_ci_df.loc[name, 1])
        sb = "—" if name == "const" else f"{float(std_betas[name]):+.3f}"
        vf = "—" if name == "const" else f"{float(vif_map.get(name, np.nan)):.2f}"
        if hc3_inferable:
            rse = float(hc3_se[name])
            rpv = float(hc3_p[name])
            hc3_lo, hc3_hi = float(hc3_ci_arr[idx_c, 0]), float(hc3_ci_arr[idx_c, 1])
            hc3_se_s = f"{rse:.4f}"
            hc3_ci_s = f"[{hc3_lo:+.4f}, {hc3_hi:+.4f}]"
            hc3_p_s = _fmt_p(rpv)
            hc3_ci_out = [hc3_lo, hc3_hi]
        else:
            rse, rpv, hc3_ci_out = None, None, None
            hc3_se_s, hc3_ci_s, hc3_p_s = "—", "—", "—"
        L.append(
            f"| `{name}` | {b:+.4f} | {se:.4f} | [{ols_lo:+.4f}, {ols_hi:+.4f}] | {_fmt_p(pv)} | "
            f"{hc3_se_s} | {hc3_ci_s} | {hc3_p_s} | {sb} | {vf} |"
        )
        coef_list.append({
            "name": str(name), "B": b, "ols_se": se, "ols_ci95": [ols_lo, ols_hi], "ols_p": pv,
            "hc3_se": rse, "hc3_ci95": hc3_ci_out, "hc3_p": rpv,
            "std_beta": None if name == "const" else float(std_betas[name]),
            "vif": None if name == "const" else float(vif_map.get(name, np.nan)),
        })

    if cat_refs:
        ref_txt = "；".join(f"`{k}`（参照={v}）" for k, v in cat_refs.items())
        L.append(f"- **分类自变量哑变量编码**：{ref_txt}")
    L.append("\n> 诊断画图提示：请调用 `plot-sci` 模板 3（回归诊断四联图：残差/Q-Q/Scale-Location/Cook 距离）做可视化目检。")
    payload = _json_safe({
        "command": "regress",
        "inferable": hc3_inferable,
        "ols_inferable": True,
        "hc3_inferable": hc3_inferable,
        "unit_leverage_detected": unit_leverage,
        "max_leverage": max_leverage,
        "degenerate_reason": reg_warnings[0] if reg_warnings else None,
        "warnings": reg_warnings,
        "y_col": args.y,
        "x_cols": x_cols,
        "design_cols": design_cols,
        "categorical_reference_levels": cat_refs,
        "nobs": int(ols.nobs),
        "data_signature": _compute_table_fingerprint(df, [args.y] + x_cols, schema="regress_cols_sha256_v1"),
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
    if not (0.0 < alpha < 1.0):
        raise SystemExit(f"power 参数无效：--alpha 必须在 (0, 1) 内，当前为 {alpha}")
    if not (0.0 < pwr < 1.0):
        raise SystemExit(f"power 参数无效：--power 必须在 (0, 1) 内，当前为 {pwr}")
    if args.test == "anova" and args.groups < 2:
        raise SystemExit(f"power 参数无效：anova 的 --groups 至少需要 2，当前为 {args.groups}")
    if args.effect is not None and args.effect <= 0.0:
        raise SystemExit(f"power 参数无效：--effect 必须大于 0，当前为 {args.effect}")
    if args.n is not None:
        min_n = 2 if args.test == "ttest" else max(args.groups + 1, 4)
        if args.n < min_n:
            raise SystemExit(f"power 参数无效：{args.test} 的 --n 至少需要 {min_n}，当前为 {args.n}")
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


def _compute_paired_data_fingerprint(pre: np.ndarray, post: np.ndarray, pre_col: str, post_col: str) -> Dict[str, Any]:
    """Compute a deterministic content fingerprint over (pre, post) pairs for paired/dumbbell handoff."""
    pairs = sorted((f"{float(a):.12g}", f"{float(b):.12g}") for a, b in zip(pre.tolist(), post.tolist()))
    h = hashlib.sha256()
    h.update(f"{pre_col}\0{post_col}\0{len(pairs)}\n".encode("utf-8"))
    for a, b in pairs:
        h.update(f"{a}\t{b}\n".encode("utf-8"))
    return {
        "schema": "paired_cols_sha256_v1",
        "pre_col": str(pre_col),
        "post_col": str(post_col),
        "n": len(pairs),
        "sha256": h.hexdigest(),
    }


def _paired_core(args) -> Tuple[str, Dict[str, Any]]:
    if args.pre == args.post:
        raise SystemExit(f"paired 参数无效：--pre 与 --post 不能为同一列 ({args.pre!r})")
    df = _load(Path(args.input), args.sheet)[[args.pre, args.post]].dropna()
    pre = pd.to_numeric(df[args.pre], errors="coerce").replace([np.inf, -np.inf], np.nan)
    post = pd.to_numeric(df[args.post], errors="coerce").replace([np.inf, -np.inf], np.nan)
    valid = pre.notna() & post.notna()
    x_pre = pre[valid].to_numpy(dtype=float)
    x_post = post[valid].to_numpy(dtype=float)
    n = int(len(x_pre))
    diff = x_post - x_pre

    m_pre = float(np.mean(x_pre)) if n > 0 else float("nan")
    m_post = float(np.mean(x_post)) if n > 0 else float("nan")
    sd_pre = float(np.std(x_pre, ddof=1)) if n >= 2 else float("nan")
    sd_post = float(np.std(x_post, ddof=1)) if n >= 2 else float("nan")
    m_diff = float(np.mean(diff)) if n > 0 else float("nan")
    sd_diff = float(np.std(diff, ddof=1)) if n >= 2 else float("nan")

    insufficient_n = n < 2
    zero_var_diff = (not insufficient_n) and (sd_diff == 0.0)
    non_inferable = insufficient_n or zero_var_diff

    shapiro_p = float("nan")
    if 3 <= n <= 5000 and not zero_var_diff:
        shapiro_p = float(stats.shapiro(diff).pvalue)

    if non_inferable:
        t_val, dof, p_val = float("nan"), float("nan"), float("nan")
        ci = [float("nan"), float("nan")]
        dz, dz_lo, dz_hi = float("nan"), float("nan"), float("nan")
    else:
        dof = float(n - 1)
        se = sd_diff / math.sqrt(n)
        t_val = m_diff / se
        p_val = float(2.0 * stats.t.sf(abs(t_val), df=dof))
        t_crit = float(stats.t.ppf(0.975, df=dof))
        ci = [m_diff - t_crit * se, m_diff + t_crit * se]
        dz = m_diff / sd_diff
        se_dz = math.sqrt(1.0 / n + (dz ** 2) / (2.0 * n))
        dz_lo, dz_hi = dz - 1.96 * se_dz, dz + 1.96 * se_dz

    # Wilcoxon signed-rank robustness check
    nonzero_diff = diff[diff != 0.0]
    w_inferable = len(nonzero_diff) >= 1 and n >= 2
    if w_inferable:
        w_res = stats.wilcoxon(diff, zero_method="wilcox")
        w_stat, p_w = float(w_res.statistic), float(w_res.pvalue)
    else:
        w_stat, p_w = float("nan"), float("nan")

    L = [f"# 配对样本前后测比较统计分析报告（`{args.post}` − `{args.pre}`，$n = {n}$）\n"]
    L.append("## 一、配对描述统计与差值正态诊断\n")
    L.append("| 指标 | $n$ | 均值 | 标准差 | 中位数 | Shapiro $p$ |")
    L.append("|---|---|---|---|---|---|")
    L.append(f"| 前测 `{args.pre}` | {n} | {_fmt_adaptive(m_pre, 3)} | {_fmt_adaptive(sd_pre, 3)} | {_fmt_adaptive(float(np.median(x_pre)) if n else float('nan'), 3)} | — |")
    L.append(f"| 后测 `{args.post}` | {n} | {_fmt_adaptive(m_post, 3)} | {_fmt_adaptive(sd_post, 3)} | {_fmt_adaptive(float(np.median(x_post)) if n else float('nan'), 3)} | — |")
    sp_txt = "样本不足/常量跳过" if not math.isfinite(shapiro_p) else _fmt_p(shapiro_p)
    L.append(f"| 差值（后 − 前） | {n} | {_fmt_adaptive(m_diff, 3, signed=True)} | {_fmt_adaptive(sd_diff, 3)} | {_fmt_adaptive(float(np.median(diff)) if n else float('nan'), 3, signed=True)} | {sp_txt} |")

    L.append("\n## 二、配对假设检验结果\n")
    L.append("| 检验方法 | 统计量 | 自由度 | 精确 $p$ 值 | 均值差 95% CI | 有符号效应量 $d_z$（95% CI） |")
    L.append("|---|---|---|---|---|---|")
    if non_inferable:
        reason = "样本量 n < 2" if insufficient_n else "全部配对差值恒定（方差为 0）"
        L.append(f"| **配对 $t$ 检验（主分析）** | 不可用（{reason}） | — | 不可用 | — | 未定义 |")
    else:
        L.append(
            f"| **配对 $t$ 检验（主分析）** | $t = {t_val:.3f}$ | {dof:.0f} | {_fmt_p(p_val)} | "
            f"[{_fmt_adaptive(ci[0], 3, signed=True)}, {_fmt_adaptive(ci[1], 3, signed=True)}] | "
            f"$d_z = {dz:+.3f}$ ([{dz_lo:+.3f}, {dz_hi:+.3f}]) |"
        )
    if w_inferable:
        L.append(f"| Wilcoxon 符号秩（非参稳健对照） | $W = {w_stat:.1f}$ | — | {_fmt_p(p_w)} | — | — |")
    else:
        L.append("| Wilcoxon 符号秩（非参稳健对照） | 不可用（无非零差值或样本不足） | — | 不可用 | — | — |")

    payload = _json_safe({
        "command": "paired",
        "pre_col": args.pre,
        "post_col": args.post,
        "n": n,
        "data_signature": _compute_paired_data_fingerprint(x_pre, x_post, args.pre, args.post),
        "summary": {
            "pre_mean": m_pre, "pre_sd": sd_pre,
            "post_mean": m_post, "post_sd": sd_post,
            "mean_diff": m_diff, "sd_diff": sd_diff,
            "shapiro_diff_p": shapiro_p,
        },
        "paired_t": {
            "inferable": not non_inferable,
            "t": t_val, "dof": dof, "p_value": p_val,
            "mean_diff": m_diff, "diff_ci95": ci,
        },
        "effect_size": {
            "cohen_dz": dz, "cohen_dz_ci95": [dz_lo, dz_hi],
            "defined": math.isfinite(dz),
        },
        "wilcoxon": {
            "inferable": w_inferable,
            "W": w_stat, "p_value": p_w,
        },
        "constant_diff": zero_var_diff,
        "insufficient_sample": insufficient_n,
    })
    return "\n".join(L), payload


def cmd_paired(args) -> str:
    md, payload = _paired_core(args)
    if getattr(args, "json_out", None):
        jp = Path(args.json_out)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return md


def _corr_core(args) -> Tuple[str, Dict[str, Any]]:
    if args.x == args.y:
        raise SystemExit(f"corr 参数无效：--x 与 --y 不能为同一列 ({args.x!r})")
    df = _load(Path(args.input), args.sheet)[[args.x, args.y]].dropna()
    sx = pd.to_numeric(df[args.x], errors="coerce").replace([np.inf, -np.inf], np.nan)
    sy = pd.to_numeric(df[args.y], errors="coerce").replace([np.inf, -np.inf], np.nan)
    valid = sx.notna() & sy.notna()
    xv = sx[valid].to_numpy(dtype=float)
    yv = sy[valid].to_numpy(dtype=float)
    n = int(len(xv))

    insufficient_n = n < 3
    constant_var = (not insufficient_n) and (float(np.ptp(xv)) == 0.0 or float(np.ptp(yv)) == 0.0)
    non_inferable = insufficient_n or constant_var

    if non_inferable:
        r_p, p_p, ci_p = float("nan"), float("nan"), [float("nan"), float("nan")]
        rho_s, p_s = float("nan"), float("nan")
    else:
        r_res = stats.pearsonr(xv, yv)
        r_p, p_p = float(r_res.statistic), float(r_res.pvalue)
        if abs(r_p) >= 1.0 - 1e-12:
            ci_p = [r_p, r_p]
        elif n >= 4:
            z_r = math.atanh(r_p)
            se_z = 1.0 / math.sqrt(n - 3.0)
            ci_p = [math.tanh(z_r - 1.96 * se_z), math.tanh(z_r + 1.96 * se_z)]
        else:
            ci_p = [float("nan"), float("nan")]
        s_res = stats.spearmanr(xv, yv)
        rho_s, p_s = float(s_res.statistic), float(s_res.pvalue)

    L = [f"# 双变量相关分析报告（`{args.x}` × `{args.y}`，$n = {n}$）\n"]
    L.append("| 相关方法 | 相关系数 | 精确 $p$ 值 | 95% 置信区间 | 说明 |")
    L.append("|---|---|---|---|---|")
    if non_inferable:
        reason = "有效样本量 n < 3" if insufficient_n else "至少一列为常量（方差为 0）"
        L.append(f"| **Pearson 积矩相关** | 不可用（{reason}） | 不可用 | — | 无法计算相关系数 |")
        L.append(f"| Spearman 秩相关 | 不可用（{reason}） | 不可用 | — | 无法计算秩相关 |")
    else:
        ci_txt = f"[{ci_p[0]:+.3f}, {ci_p[1]:+.3f}]" if (math.isfinite(ci_p[0]) and math.isfinite(ci_p[1])) else "不可估(n=3)"
        L.append(f"| **Pearson 积矩相关** | $r = {r_p:+.4f}$ | {_fmt_p(p_p)} | {ci_txt} | Fisher $z$ 置信区间 |")
        L.append(f"| Spearman 秩相关（稳健对照） | $\\rho = {rho_s:+.4f}$ | {_fmt_p(p_s)} | — | 单调关联稳健复核 |")

    payload = _json_safe({
        "command": "corr",
        "x_col": args.x,
        "y_col": args.y,
        "n": n,
        "data_signature": _compute_table_fingerprint(pd.DataFrame({args.x: xv, args.y: yv}), [args.x, args.y], schema="corr_cols_sha256_v1"),
        "inferable": not non_inferable,
        "insufficient_sample": insufficient_n,
        "constant_variable": constant_var,
        "pearson": {"r": r_p, "p_value": p_p, "ci95": ci_p},
        "spearman": {"rho": rho_s, "p_value": p_s},
    })
    return "\n".join(L), payload


def cmd_corr(args) -> str:
    md, payload = _corr_core(args)
    if getattr(args, "json_out", None):
        jp = Path(args.json_out)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return md


def _crosstab_core(args) -> Tuple[str, Dict[str, Any]]:
    if args.row == args.col:
        raise SystemExit(f"crosstab 参数无效：--row 与 --col 不能为同一列 ({args.row!r})")
    df = _load(Path(args.input), args.sheet)[[args.row, args.col]].dropna()
    ct = pd.crosstab(df[args.row].astype(str), df[args.col].astype(str))
    obs = ct.to_numpy(dtype=float)
    n_total = int(obs.sum())
    r_cnt, c_cnt = ct.shape
    degenerate = r_cnt < 2 or c_cnt < 2 or n_total == 0

    if degenerate:
        chi2_v, p_chi2, dof = float("nan"), float("nan"), 0
        cramers_v = float("nan")
        pct_low_exp = float("nan")
        fisher_info = None
    else:
        chi2_v, p_chi2, dof, expected = stats.chi2_contingency(obs, correction=False)
        chi2_v, p_chi2, dof = float(chi2_v), float(p_chi2), int(dof)
        min_dim = min(r_cnt, c_cnt) - 1
        cramers_v = math.sqrt(chi2_v / (n_total * min_dim)) if (n_total * min_dim > 0) else float("nan")
        pct_low_exp = float(np.mean(expected < 5.0) * 100.0)
        fisher_info = None
        if r_cnt == 2 and c_cnt == 2:
            or_f, p_f = stats.fisher_exact(obs)
            a, b, c, d = obs[0, 0], obs[0, 1], obs[1, 0], obs[1, 1]
            haldane = bool(min(a, b, c, d) == 0)
            a1, b1, c1, d1 = (a + 0.5, b + 0.5, c + 0.5, d + 0.5) if haldane else (a, b, c, d)
            or_woolf = (a1 * d1) / (b1 * c1)
            se_log_or = math.sqrt(1.0 / a1 + 1.0 / b1 + 1.0 / c1 + 1.0 / d1)
            or_ci = [math.exp(math.log(or_woolf) - 1.96 * se_log_or), math.exp(math.log(or_woolf) + 1.96 * se_log_or)]
            fisher_info = {
                "odds_ratio_exact": float(or_f),
                "p_value": float(p_f),
                "odds_ratio_woolf": float(or_woolf),
                "or_ci95": or_ci,
                "haldane_correction": haldane,
                "zero_cell": haldane,
                "ci_method": "woolf_haldane_0.5" if haldane else "woolf",
            }

    L = [f"# 列联表独立性检验报告（`{args.row}` × `{args.col}`，$N = {n_total}$，维度 {r_cnt}×{c_cnt}）\n"]
    if degenerate:
        L.append("> ⚠️ 退化列联表（行数或列数 < 2，或有效样本量为 0），无法执行卡方或 Fisher 精确检验。\n")
    else:
        L.append("## 一、观测频数表\n")
        cols = [str(c) for c in ct.columns]
        L.append("| " + args.row + " \\ " + args.col + " | " + " | ".join(cols) + " | 合计 |")
        L.append("|" + "---|" * (len(cols) + 2))
        for rname, row_vals in ct.iterrows():
            vals = [str(int(v)) for v in row_vals.tolist()]
            L.append(f"| {rname} | " + " | ".join(vals) + f" | {int(row_vals.sum())} |")
        L.append("\n## 二、独立性检验与效应量\n")
        L.append("| 检验方法 | 统计量 | 自由度 | 精确 $p$ 值 | 效应量 |")
        L.append("|---|---|---|---|---|")
        L.append(f"| Pearson $\\chi^2$ 检验 | $\\chi^2 = {chi2_v:.3f}$ | {dof} | {_fmt_p(p_chi2)} | Cramér's $V = {cramers_v:.3f}$ |")
        if fisher_info is not None:
            lo_or, hi_or = fisher_info["or_ci95"]
            if fisher_info["haldane_correction"]:
                raw_or_s = "∞" if math.isinf(fisher_info["odds_ratio_exact"]) else f"{fisher_info['odds_ratio_exact']:.3f}"
                L.append(
                    f"| **Fisher 精确检验（2×2，含零单元）** | 原始 OR = {raw_or_s} | — | "
                    f"{_fmt_p(fisher_info['p_value'])} | Haldane (+0.5) 校正 OR = {fisher_info['odds_ratio_woolf']:.3f}，"
                    f"Woolf 95% CI [{lo_or:.3f}, {hi_or:.3f}] |"
                )
            else:
                L.append(
                    f"| **Fisher 精确检验（2×2）** | OR = {fisher_info['odds_ratio_exact']:.3f} | — | "
                    f"{_fmt_p(fisher_info['p_value'])} | Woolf OR 95% CI [{lo_or:.3f}, {hi_or:.3f}] |"
                )
        mc_p = None
        if fisher_info is None and pct_low_exp > 20.0:
            # Monte Carlo exact chi-square permutation p-value for sparse R x C tables (>2x2)
            rng_mc = np.random.default_rng(42)
            row_idx = np.repeat(np.arange(r_cnt), obs.sum(axis=1).astype(int))
            col_idx = np.repeat(np.arange(c_cnt), obs.sum(axis=0).astype(int))
            ge_cnt = 0
            n_sim = 2000
            for _ in range(n_sim):
                perm = rng_mc.permutation(col_idx)
                sim = np.zeros((r_cnt, c_cnt), dtype=float)
                np.add.at(sim, (row_idx, perm), 1.0)
                sim_chi2 = float(np.sum((sim - expected) ** 2 / np.maximum(expected, 1e-12)))
                if sim_chi2 >= chi2_v - 1e-12:
                    ge_cnt += 1
            mc_p = float((ge_cnt + 1) / (n_sim + 1))
            L.append(f"| **蒙特卡洛精确卡方（{r_cnt}×{c_cnt} 稀疏表）** | $\\chi^2 = {chi2_v:.3f}$ | — | {_fmt_p(mc_p)} | 2000 次固定边缘置换 |")

        if fisher_info is not None and pct_low_exp > 0:
            exp_warn = f"期望频数 < 5 的单元格占 {pct_low_exp:.1f}%（2×2 稀疏表已自动补算 Fisher 精确检验，建议以其为主）。"
        elif mc_p is not None:
            exp_warn = f"期望频数 < 5 的单元格占 {pct_low_exp:.1f}%（超过 20%，已自动补算 {r_cnt}×{c_cnt} 蒙特卡洛精确检验 p {_fmt_p(mc_p)}）。"
        else:
            exp_warn = f"期望频数 < 5 的单元格占 {pct_low_exp:.1f}%（满足大样本卡方近似条件）。"
        L.append(f"\n- **期望频数诊断**：{exp_warn}")

    payload = _json_safe({
        "command": "crosstab",
        "row_col": args.row,
        "col_col": args.col,
        "n_total": n_total,
        "data_signature": _compute_table_fingerprint(df, [args.row, args.col], schema="crosstab_cols_sha256_v1"),
        "shape": [r_cnt, c_cnt],
        "inferable": not degenerate,
        "counts": {str(r): {str(c): int(ct.loc[r, c]) for c in ct.columns} for r in ct.index},
        "chi2": {"statistic": chi2_v, "dof": dof, "p_value": p_chi2, "pct_low_expected": pct_low_exp},
        "effect_size": {"cramers_v": cramers_v},
        "fisher_2x2": fisher_info,
        "monte_carlo_exact_p": mc_p if not degenerate else None,
    })
    return "\n".join(L), payload


def cmd_crosstab(args) -> str:
    md, payload = _crosstab_core(args)
    if getattr(args, "json_out", None):
        jp = Path(args.json_out)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return md


def _logistic_core(args) -> Tuple[str, Dict[str, Any]]:
    from sklearn.metrics import brier_score_loss, roc_auc_score
    from statsmodels.stats.outliers_influence import variance_inflation_factor

    x_cols = [c.strip() for c in args.x.split(",") if c.strip()]
    if not x_cols:
        raise SystemExit("logistic 参数无效：--x 不能为空")
    if len(set(x_cols)) != len(x_cols):
        raise SystemExit(f"logistic 参数无效：--x 包含重复列名 {x_cols}")
    if args.y in x_cols:
        raise SystemExit(f"logistic 参数无效：因变量 {args.y!r} 不能同时出现在自变量 --x 中")

    cat_arg = [c.strip() for c in getattr(args, "categorical", "").split(",") if c.strip()] if getattr(args, "categorical", None) else []
    df_raw = _load(Path(args.input), args.sheet)[[args.y] + x_cols].copy()
    df, X_design, design_cols, cat_refs, const_x = _prepare_regression_design(df_raw, args.y, x_cols, cat_arg)
    nobs = int(len(df))
    p_pred = len(design_cols)

    y_vals = df[args.y].to_numpy(dtype=float) if nobs > 0 else np.array([], dtype=float)
    non_binary = nobs > 0 and not np.all(np.isin(y_vals, [0.0, 1.0]))
    if non_binary:
        bad_y = sorted({float(v) for v in np.unique(y_vals) if v not in (0.0, 1.0)})[:5]
        raise SystemExit(f"logistic 因变量 {args.y!r} 必须严格为二分类 0/1，检测到非法值: {bad_y}")

    n_pos = int(np.sum(y_vals == 1.0)) if nobs > 0 else 0
    n_neg = int(np.sum(y_vals == 0.0)) if nobs > 0 else 0
    single_class = (n_pos == 0 or n_neg == 0)
    too_few = nobs <= p_pred + 1 or p_pred == 0
    rank_deficient = False
    if not too_few and not const_x and not single_class:
        X_chk = sm.add_constant(X_design.astype(float), has_constant="add")
        rank_deficient = int(np.linalg.matrix_rank(X_chk.to_numpy(dtype=float))) < X_chk.shape[1]

    if too_few or single_class or const_x or rank_deficient:
        reasons = []
        if too_few:
            reasons.append(f"有效样本量 n={nobs} 不足（需 n > p+1 = {p_pred + 1}）")
        if single_class:
            reasons.append(f"因变量 `{args.y}` 仅含单一类别（正类 {n_pos}，负类 {n_neg}）")
        if const_x:
            reasons.append(f"自变量 {const_x} 为常量（方差为 0）")
        if rank_deficient:
            reasons.append("设计矩阵存在完全多重共线性（秩亏）")
        msg = "；".join(reasons)
        L = [f"# 二分类 Logistic 回归分析报告（因变量 `{args.y}`，$n = {nobs}$）\n", f"> ⚠️ **退化拒绝**：无法进行 Logistic 极大似然推断——{msg}。\n"]
        payload = _json_safe({
            "command": "logistic", "y_col": args.y, "x_cols": x_cols, "nobs": nobs,
            "n_pos": n_pos, "n_neg": n_neg, "inferable": False,
            "degenerate_reason": msg, "coefficients": [],
        })
        return "\n".join(L), payload

    y = df[args.y].astype(float)
    X = sm.add_constant(X_design.astype(float), has_constant="add")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            res = sm.Logit(y, X).fit(disp=False, maxiter=200)
        converged = bool(getattr(res, "mle_retvals", {}).get("converged", True))
        se_arr = np.asarray(res.bse, dtype=float)
        if (not converged) or (not np.all(np.isfinite(se_arr))) or float(np.max(se_arr)) > 1e4:
            raise ValueError("极大似然估计未收敛或存在完全/准完全分离（系数标准误发散），建议改用 Firth 惩罚 Logistic 或正则化模型")
    except Exception as exc:
        msg = f"Logistic 拟合退化或存在完全分离（{exc}）"
        L = [f"# 二分类 Logistic 回归分析报告（因变量 `{args.y}`，$n = {nobs}$）\n", f"> ⚠️ **退化拒绝**：{msg}。\n"]
        payload = _json_safe({
            "command": "logistic", "y_col": args.y, "x_cols": x_cols, "nobs": nobs,
            "n_pos": n_pos, "n_neg": n_neg, "inferable": False,
            "separation_or_nonconverged": True, "degenerate_reason": msg, "coefficients": [],
        })
        return "\n".join(L), payload

    pred_p = np.asarray(res.predict(X), dtype=float)
    auc_v = float(roc_auc_score(y, pred_p))
    brier_v = float(brier_score_loss(y, pred_p))
    mcfadden = float(res.prsquared)
    llr = float(res.llr)
    llr_p = float(res.llr_pvalue)
    aic_v = float(res.aic)
    ci_df = res.conf_int(alpha=0.05)

    vif_map: Dict[str, float] = {}
    if len(design_cols) >= 2:
        X_mat = X.to_numpy(dtype=float)
        for idx_v, nm in enumerate(X.columns):
            if nm != "const":
                vif_map[str(nm)] = float(variance_inflation_factor(X_mat, idx_v))

    L = [f"# 二分类 Logistic 回归分析报告（因变量 `{args.y}`，$n = {nobs}$，正类 {n_pos} / 负类 {n_neg}）\n"]
    L.append("## 一、模型整体拟合与区分/校准指标\n")
    L.append(f"- **似然比检验**：$\\text{{LLR }} \\chi^2({int(res.df_model)}) = {llr:.3f}$，$p$ {_fmt_p(llr_p)}")
    L.append(f"- **伪 $R^2$ 与信息准则**：McFadden 伪 $R^2 = {mcfadden:.4f}$，AIC = {aic_v:.2f}")
    metric_note = "ROC-AUC 和 Brier Score 均在拟合数据上计算，评估泛化性能请使用独立测试集或交叉验证的折外预测。"
    L.append(f"- **样本内（In-Sample）拟合表现**：ROC-AUC = **{auc_v:.4f}**，Brier Score = **{brier_v:.4f}**")
    L.append(f"> {metric_note}\n")

    L.append("## 二、回归系数与优势比（Odds Ratio, OR）表\n")
    L.append("| 变量 | $\\beta$ (log-OR) | SE | Wald $z$ | $p$ | **OR ($e^\\beta$)** | **OR 95% CI** | VIF |")
    L.append("|---|---|---|---|---|---|---|---|")
    coef_list = []
    for nm in res.params.index:
        b = float(res.params[nm])
        se = float(res.bse[nm])
        zv = float(res.tvalues[nm])
        pv = float(res.pvalues[nm])
        lo_b, hi_b = float(ci_df.loc[nm, 0]), float(ci_df.loc[nm, 1])
        or_v = float(np.exp(np.clip(b, -50, 50)))
        or_lo = float(np.exp(np.clip(lo_b, -50, 50)))
        or_hi = float(np.exp(np.clip(hi_b, -50, 50)))
        vf = vif_map.get(str(nm))
        vf_str = "—" if vf is None else f"{vf:.2f}"
        L.append(f"| `{nm}` | {b:+.4f} | {se:.4f} | {zv:+.3f} | {_fmt_p(pv)} | {or_v:.3f} | [{or_lo:.3f}, {or_hi:.3f}] | {vf_str} |")
        coef_list.append({
            "name": str(nm), "beta": b, "se": se, "z": zv, "p_value": pv,
            "beta_ci95": [lo_b, hi_b], "odds_ratio": or_v, "or_ci95": [or_lo, or_hi],
            "vif": vf,
        })

    if cat_refs:
        ref_txt = "；".join(f"`{k}`（参照={v}）" for k, v in cat_refs.items())
        L.append(f"\n- **分类自变量哑变量编码**：{ref_txt}")

    payload = _json_safe({
        "command": "logistic",
        "y_col": args.y,
        "x_cols": x_cols,
        "design_cols": design_cols,
        "categorical_reference_levels": cat_refs,
        "nobs": nobs,
        "data_signature": _compute_table_fingerprint(df, [args.y] + x_cols, schema="logistic_cols_sha256_v1"),
        "n_pos": n_pos,
        "n_neg": n_neg,
        "inferable": True,
        "llr_chi2": llr,
        "df_model": int(res.df_model),
        "llr_p": llr_p,
        "mcfadden_r2": mcfadden,
        "aic": aic_v,
        "metrics_scope": "in_sample",
        "metrics_note": metric_note,
        "roc_auc": auc_v,
        "brier_score": brier_v,
        "coefficients": coef_list,
    })
    return "\n".join(L), payload


def cmd_logistic(args) -> str:
    md, payload = _logistic_core(args)
    if getattr(args, "json_out", None):
        jp = Path(args.json_out)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return md


def _rm_anova_core(args) -> Tuple[str, Dict[str, Any]]:
    if len({args.value, args.within, args.subject}) != 3:
        raise SystemExit(f"rm-anova 参数无效：--value ({args.value!r})、--within ({args.within!r}) 与 --subject ({args.subject!r}) 必须为 3 个不同列")
    df_raw = _load(Path(args.input), args.sheet)[[args.value, args.within, args.subject]].copy()
    df_raw[args.value] = pd.to_numeric(df_raw[args.value], errors="coerce").replace([np.inf, -np.inf], np.nan)
    df = df_raw.dropna()
    df[args.within] = df[args.within].astype(str)
    df[args.subject] = df[args.subject].astype(str)

    levels = list(dict.fromkeys(df[args.within].tolist()))
    # Average duplicate cells within same (subject, within) and keep complete-case subjects
    cells = df.groupby([args.subject, args.within])[args.value]
    counts = cells.size()
    duplicate_cells = int((counts > 1).sum())
    notes = []
    if duplicate_cells:
        notes.append(
            f"发现 {duplicate_cells} 个重复单元（同一受试者、同一水平），"
            f"涉及 {int(counts[counts > 1].sum())} 条有效记录，已按单元取均值。"
            "请核对是否为重复录入，确认取均值符合研究设计。"
        )
    L = [f"# 单因素重复测量方差分析报告（`{args.value}` ~ `{args.within}` | 受试者 `{args.subject}`）\n"]
    L.extend(f"> ⚠️ {note}\n" for note in notes)
    cell_df = cells.mean().reset_index()
    piv = cell_df.pivot(index=args.subject, columns=args.within, values=args.value)
    piv_complete = piv.dropna(axis=0, how="any")
    n_subj_total = int(len(piv))
    n_subj_complete = int(len(piv_complete))
    n_levels = int(piv_complete.shape[1]) if not piv_complete.empty else len(levels)

    if n_levels < 2 or n_subj_complete < 3:
        msg = f"重复测量 ANOVA 至少需要 ≥2 个时间/条件水平且 ≥3 名完整受试者（当前 {n_levels} 水平，完整受试者 {n_subj_complete}/{n_subj_total}）"
        L.append(f"> ⚠️ **退化拒绝**：{msg}。\n")
        payload = _json_safe({
            "command": "rm-anova", "value_col": args.value, "within_col": args.within, "subject_col": args.subject,
            "warnings": notes, "duplicate_cells": duplicate_cells,
            "n_levels": n_levels, "n_subjects_complete": n_subj_complete, "n_subjects_total": n_subj_total,
            "inferable": False, "degenerate_reason": msg,
        })
        return "\n".join(L), payload

    # Check zero variance across all subjects/conditions
    if float(np.ptp(piv_complete.to_numpy(dtype=float))) == 0.0:
        msg = "所有完整受试者在全部重复测量水平上的取值完全相同（方差为 0）"
        L.append(f"> ⚠️ **退化拒绝**：{msg}。\n")
        payload = _json_safe({
            "command": "rm-anova", "value_col": args.value, "within_col": args.within, "subject_col": args.subject,
            "warnings": notes, "duplicate_cells": duplicate_cells,
            "n_levels": n_levels, "n_subjects_complete": n_subj_complete, "n_subjects_total": n_subj_total,
            "inferable": False, "degenerate_reason": msg,
        })
        return "\n".join(L), payload

    complete_subjs = set(piv_complete.index.tolist())
    df_comp = cell_df[cell_df[args.subject].isin(complete_subjs)].copy()

    if n_subj_complete < n_subj_total:
        L.append(f"> ℹ️ 完整受试者 $n = {n_subj_complete}$（总受试者 {n_subj_total}，自动剔除含缺失水平的 {n_subj_total - n_subj_complete} 名受试者；若缺失较多建议改用线性混合效应模型 LMM）。\n")

    L.append("## 一、各水平描述性统计\n")
    L.append("| 水平 | 完整 $n$ | 均值 | 标准差 | 中位数 |")
    L.append("|---|---|---|---|---|")
    level_stats = []
    for lv in levels:
        if lv not in piv_complete.columns:
            continue
        arr = piv_complete[lv].to_numpy(dtype=float)
        m_v, sd_v, med_v = float(np.mean(arr)), float(np.std(arr, ddof=1)), float(np.median(arr))
        L.append(f"| {lv} | {len(arr)} | {m_v:.4f} | {sd_v:.4f} | {med_v:.4f} |")
        level_stats.append({"level": lv, "n": int(len(arr)), "mean": m_v, "sd": sd_v, "median": med_v})

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        rm_tbl = pg.rm_anova(dv=args.value, within=args.within, subject=args.subject, data=df_comp, detailed=True, correction=True)
    row = rm_tbl.iloc[0]
    f_val = float(row["F"]) if pd.notna(row.get("F")) else float("nan")
    df1 = float(row["ddof1"]) if "ddof1" in row else float(row.get("DF", np.nan))
    df2 = float(row["ddof2"]) if "ddof2" in row else float(rm_tbl.iloc[1]["DF"]) if len(rm_tbl) > 1 and "DF" in rm_tbl.columns else float("nan")
    p_unc = float(row["p_unc"]) if "p_unc" in row else float(row.get("p-unc", np.nan))
    p_gg = float(row["p_GG_corr"]) if "p_GG_corr" in row and pd.notna(row["p_GG_corr"]) else (float(row["p-GG-corr"]) if "p-GG-corr" in row and pd.notna(row["p-GG-corr"]) else p_unc)
    eps = float(row["eps"]) if "eps" in row and pd.notna(row["eps"]) else 1.0
    w_spher = float(row["W_spher"]) if "W_spher" in row and pd.notna(row["W_spher"]) else (float(row["W-spher"]) if "W-spher" in row and pd.notna(row["W-spher"]) else None)
    p_spher = float(row["p_spher"]) if "p_spher" in row and pd.notna(row["p_spher"]) else (float(row["p-spher"]) if "p-spher" in row and pd.notna(row["p-spher"]) else None)
    ng2 = float(row["ng2"]) if "ng2" in row and pd.notna(row["ng2"]) else float("nan")
    ss_eff = float(row["SS"]) if "SS" in row and pd.notna(row["SS"]) else float("nan")
    ss_err = float(rm_tbl.iloc[1]["SS"]) if len(rm_tbl) > 1 and "SS" in rm_tbl.columns and pd.notna(rm_tbl.iloc[1]["SS"]) else float("nan")
    np2 = float(ss_eff / (ss_eff + ss_err)) if (math.isfinite(ss_eff) and math.isfinite(ss_err) and (ss_eff + ss_err) > 0) else ng2

    L.append("\n## 二、主效应与球形度（Greenhouse-Geisser 校正）\n")
    if w_spher is not None and p_spher is not None:
        sph_note = "违背球形度假设，主结论采纳 **Greenhouse-Geisser 校正**" if p_spher < 0.05 else "未拒绝球形度假设（仍同步报告 GG 校正供稳健对照）"
        L.append(f"- **Mauchly 球形度检验**：$W = {w_spher:.4f}$，$p$ {_fmt_p(p_spher)}，Greenhouse-Geisser $\\varepsilon = {eps:.4f}$ → {sph_note}")
    L.append(f"- **RM-ANOVA 主效应**：$F({df1:g}, {df2:g}) = {f_val:.3f}$，未校正 $p$ {_fmt_p(p_unc)}，**GG 校正 $p_{{\\text{{GG}}}}$ {_fmt_p(p_gg)}**，偏 $\\eta_p^2 = {np2:.3f}$（广义 $\\eta_G^2 = {ng2:.3f}$）")

    friedman_info = None
    if n_levels >= 3:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fr = pg.friedman(dv=args.value, within=args.within, subject=args.subject, data=df_comp).iloc[0]
        q_stat = float(fr["Q"])
        p_fr = float(fr["p_unc"]) if "p_unc" in fr else float(fr["p-unc"])
        w_kendall = float(fr["W"])
        friedman_info = {"Q": q_stat, "df": n_levels - 1, "p_value": p_fr, "kendall_w": w_kendall}
        L.append(f"- **非参稳健对照（Friedman 检验）**：$Q({n_levels - 1}) = {q_stat:.3f}$，$p$ {_fmt_p(p_fr)}，Kendall's $W = {w_kendall:.3f}$")

    posthoc_list = []
    posthoc_warning = None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            pw = pg.pairwise_tests(dv=args.value, within=args.within, subject=args.subject, data=df_comp, padjust="bonf", effsize="hedges")
        L.append("\n## 三、事后两两配对比较（Bonferroni 校正）\n")
        L.append("| 水平 A | 水平 B | 均值差 (A − B) | $t$ | 校正 $p_{\\text{Bonf}}$ | Hedges' $g$ |")
        L.append("|---|---|---|---|---|---|")
        p_col = "p_corr" if "p_corr" in pw.columns else ("p-corr" if "p-corr" in pw.columns else ("p_unc" if "p_unc" in pw.columns else "p-unc"))
        for _, r in pw.iterrows():
            a_nm, b_nm = str(r["A"]), str(r["B"])
            diff_ab = float(piv_complete[a_nm].mean() - piv_complete[b_nm].mean())
            t_ab = float(r["T"]) if pd.notna(r.get("T")) else float("nan")
            p_ab = float(r[p_col]) if pd.notna(r.get(p_col)) else float("nan")
            g_ab = float(r["hedges"]) if pd.notna(r.get("hedges")) else float("nan")
            L.append(f"| {a_nm} | {b_nm} | {diff_ab:+.4f} | {t_ab:+.3f} | {_fmt_p(p_ab)} | {g_ab:+.3f} |")
            posthoc_list.append({"A": a_nm, "B": b_nm, "mean_diff": diff_ab, "t": t_ab, "p_bonf": p_ab, "hedges_g": g_ab})
    except Exception as exc:
        posthoc_warning = f"事后两两比较计算失败（{type(exc).__name__}: {exc}）"
        L.append(f"\n> ⚠️ **事后比较提示**：{posthoc_warning}。")

    payload = _json_safe({
        "command": "rm-anova",
        "value_col": args.value,
        "within_col": args.within,
        "subject_col": args.subject,
        "warnings": notes, "duplicate_cells": duplicate_cells,
        "n_levels": n_levels,
        "n_subjects_complete": n_subj_complete,
        "n_subjects_total": n_subj_total,
        "data_signature": _compute_table_fingerprint(df_comp, [args.subject, args.within, args.value], schema="rm_anova_cols_sha256_v1"),
        "inferable": True,
        "levels": level_stats,
        "rm_anova": {
            "F": f_val, "ddof1": df1, "ddof2": df2,
            "p_unc": p_unc, "p_gg": p_gg, "eps_gg": eps,
            "W_spher": w_spher, "p_spher": p_spher,
            "partial_eta2": np2, "generalized_eta2": ng2,
        },
        "friedman": friedman_info,
        "posthoc_bonf": posthoc_list,
        "posthoc_warning": posthoc_warning,
    })
    return "\n".join(L), payload


def cmd_rm_anova(args) -> str:
    md, payload = _rm_anova_core(args)
    if getattr(args, "json_out", None):
        jp = Path(args.json_out)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return md


def _run_unit_root_pair(y: np.ndarray, regression: str = "c") -> Dict:
    """Run paired ADF (H0: unit root) + KPSS (H0: stationary) tests with 4-quadrant verdict."""
    from statsmodels.tsa.stattools import adfuller, kpss

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        adf_stat, adf_p, adf_lag, adf_nobs, adf_crit, _ = adfuller(y, regression=regression, autolag="AIC")
        kpss_stat, kpss_p, kpss_lags, kpss_crit = kpss(y, regression=regression, nlags="auto")

    adf_rej = bool(adf_p < 0.05)
    kpss_rej = bool(kpss_p < 0.05)
    kpss_bound = "<=0.01" if kpss_p <= 0.0100001 else (">=0.10" if kpss_p >= 0.0999999 else "exact")

    if adf_rej and not kpss_rej:
        verdict = "stationary"
        verdict_zh = "平稳序列（ADF 拒绝单位根且 KPSS 未拒绝平稳）"
    elif (not adf_rej) and kpss_rej:
        verdict = "non_stationary"
        verdict_zh = "非平稳 / 单位根序列（ADF 未拒绝单位根且 KPSS 拒绝平稳）"
    elif adf_rej and kpss_rej:
        verdict = "difference_or_trend_stationary"
        verdict_zh = "双拒绝（提示趋势平稳、分数阶差分或存在结构突变，建议核查 --regression ct 与断点）"
    else:
        verdict = "inconclusive"
        verdict_zh = "双未拒绝（检验功效偏低或样本偏短，建议结合 ACF 衰减速度审慎定阶）"

    return {
        "regression": regression,
        "adf": {
            "stat": float(adf_stat),
            "p_value": float(adf_p),
            "used_lag": int(adf_lag),
            "nobs": int(adf_nobs),
            "crit_1pct": float(adf_crit["1%"]),
            "crit_5pct": float(adf_crit["5%"]),
            "crit_10pct": float(adf_crit["10%"]),
            "reject_05": adf_rej,
        },
        "kpss": {
            "stat": float(kpss_stat),
            "p_value": float(kpss_p),
            "p_bound": kpss_bound,
            "lags": int(kpss_lags),
            "crit_1pct": float(kpss_crit["1%"]),
            "crit_5pct": float(kpss_crit["5%"]),
            "crit_10pct": float(kpss_crit["10%"]),
            "reject_05": kpss_rej,
        },
        "verdict": verdict,
        "verdict_zh": verdict_zh,
    }


def _ts_diag_core(args) -> Tuple[str, Dict]:
    from statsmodels.stats.diagnostic import acorr_ljungbox
    from statsmodels.tsa.stattools import acf, pacf

    df_raw = _load(Path(args.input), args.sheet)
    if args.value not in df_raw.columns:
        raise ValueError(f"列不存在: {args.value}")
    if args.time and args.time not in df_raw.columns:
        raise ValueError(f"时间列不存在: {args.time}")

    def _has_irregular_steps(series: pd.Series) -> bool:
        sk = series.dropna()
        if len(sk) < 4:
            return False
        raw_diffs = sk.diff().dropna()
        if pd.api.types.is_timedelta64_dtype(raw_diffs):
            step_vals = raw_diffs.dt.total_seconds().to_numpy(dtype=float)
        else:
            step_vals = pd.to_numeric(raw_diffs, errors="coerce").dropna().to_numpy(dtype=float)
        pos_steps = step_vals[step_vals > 0]
        if len(pos_steps) < 3:
            return False
        med_step = float(np.median(pos_steps))
        return bool(med_step > 0 and (float(np.max(pos_steps)) > 1.5 * med_step or float(np.min(pos_steps)) < 0.5 * med_step))

    time_warnings: List[str] = []
    df = df_raw[[args.time, args.value]].copy() if args.time else df_raw[[args.value]].copy()
    has_sort_key = False
    raw_irregular = False
    if args.time:
        t_parsed = pd.to_datetime(df[args.time], errors="coerce")
        if int(t_parsed.notna().sum()) >= max(3, int(len(df) * 0.8)):
            df["_sort_key"] = t_parsed
        else:
            df["_sort_key"] = pd.to_numeric(df[args.time], errors="coerce")
        if df["_sort_key"].notna().any():
            has_sort_key = True
            if not df["_sort_key"].dropna().is_monotonic_increasing:
                df = df.sort_values("_sort_key", kind="mergesort").reset_index(drop=True)
                time_warnings.append("已按时间列自动升序重排")
            n_dup_t = int(df["_sort_key"].dropna().duplicated().sum())
            if n_dup_t > 0:
                time_warnings.append(f"时间列存在 {n_dup_t} 条重复时间戳，请核对是否混入多实体面板")
            raw_irregular = _has_irregular_steps(df["_sort_key"])
            if raw_irregular:
                time_warnings.append("时间列存在不等间隔或缺期，常规等距差分与滞后阶解读需结合真实时间频率核对")

    raw_n = len(df)
    y_num = pd.to_numeric(df[args.value], errors="coerce").replace([np.inf, -np.inf], np.nan)
    n_missing = int(y_num.isna().sum())
    df_clean = df.loc[y_num.notna()].copy()
    if has_sort_key:
        if n_missing > 0 and (not raw_irregular) and _has_irregular_steps(df_clean["_sort_key"]):
            time_warnings.append(
                f"剔除 {n_missing} 条缺失/非有限值后时间列出现缺期/不等间隔，等距差分与滞后计算会压缩真实时间跨度，请先按原频率补齐或审慎解读"
            )
        df_clean = df_clean.drop(columns=["_sort_key"])
    elif "_sort_key" in df_clean.columns:
        df_clean = df_clean.drop(columns=["_sort_key"])
    df_clean[args.value] = y_num.loc[y_num.notna()].astype(float)
    y = df_clean[args.value].to_numpy(dtype=float)
    n = len(y)

    sig_cols = ([args.time] if args.time else []) + [args.value]
    data_sig = _compute_table_fingerprint(df_clean, sig_cols, schema="ts_diag_cols_sha256_v1")

    L = [f"# 时间序列平稳性与自相关诊断报告：`{args.value}`\n"]
    L.append(f"- **有效序列长度**：$T = {n}$（原始 {raw_n} 行，剔除缺失/非有限值 {n_missing} 行）")
    if time_warnings:
        for tw in time_warnings:
            L.append(f"- ⚠️ **时间顺序提醒**：{tw}")

    if n < 10:
        msg = f"有效观测数 T={n} < 10，样本过短无法执行 ADF/KPSS 与 Ljung-Box 诊断。"
        L.append(f"\n> ⚠️ **退化拒绝推断**：{msg}")
        payload = _json_safe({
            "command": "ts-diag", "value_col": args.value, "time_col": args.time,
            "n": n, "n_missing": n_missing, "data_signature": data_sig,
            "inferable": False, "reason": "insufficient_observations", "warnings": time_warnings,
        })
        return "\n".join(L), payload

    y_std = float(np.std(y, ddof=1))
    if y_std == 0.0:
        msg = f"序列 `{args.value}` 为零方差常量（恒等于 {float(y[0]):.4f}），拒绝执行单位根与自相关检验。"
        L.append(f"\n> ⚠️ **退化拒绝推断**：{msg}")
        payload = _json_safe({
            "command": "ts-diag", "value_col": args.value, "time_col": args.time,
            "n": n, "n_missing": n_missing, "mean": float(y[0]), "sd": 0.0,
            "data_signature": data_sig, "inferable": False, "reason": "constant_series", "warnings": time_warnings,
        })
        return "\n".join(L), payload

    level_res = _run_unit_root_pair(y, regression=args.regression)
    diff1_res = None
    recommended_d: Optional[int] = 0 if level_res["verdict"] == "stationary" else None

    if level_res["verdict"] != "stationary" and n >= 12:
        dy = np.diff(y)
        if float(np.std(dy, ddof=1)) > 0.0:
            diff1_res = _run_unit_root_pair(dy, regression="c")
            if diff1_res["verdict"] == "stationary":
                recommended_d = 1
            elif level_res["verdict"] == "non_stationary":
                recommended_d = 2 if diff1_res["verdict"] == "non_stationary" else 1

    max_lag_default = min(10, max(1, n // 5))
    max_lag = int(args.lags) if args.lags is not None else max_lag_default
    max_lag = max(1, min(max_lag, max(1, n // 2 - 2)))

    lb_df = acorr_ljungbox(y, lags=list(range(1, max_lag + 1)), return_df=True)
    lb_rows = [
        {"lag": int(lag), "lb_stat": float(row["lb_stat"]), "p_value": float(row["lb_pvalue"])}
        for lag, row in lb_df.iterrows()
    ]
    lb_final = lb_rows[-1]
    is_white_noise = bool(lb_final["p_value"] >= 0.05)

    acf_vals = acf(y, nlags=max_lag, fft=False)
    pacf_vals = pacf(y, nlags=max_lag, method="ywm")
    band_95 = 1.96 / math.sqrt(n)
    sig_acf = [i for i in range(1, len(acf_vals)) if abs(float(acf_vals[i])) > band_95]
    sig_pacf = [i for i in range(1, len(pacf_vals)) if abs(float(pacf_vals[i])) > band_95]

    # When level series is non-stationary and diff1 was computed, also run Ljung-Box + ACF/PACF on Δy_t for Box-Jenkins identification
    diff1_lb_payload = None
    diff1_ap_payload = None
    if diff1_res is not None:
        dy = np.diff(y)
        nd = len(dy)
        if nd >= 10 and float(np.std(dy, ddof=1)) > 0.0:
            d_max_lag = max(1, min(max_lag, max(1, nd // 2 - 2)))
            dlb_df = acorr_ljungbox(dy, lags=list(range(1, d_max_lag + 1)), return_df=True)
            dlb_rows = [
                {"lag": int(lag), "lb_stat": float(row["lb_stat"]), "p_value": float(row["lb_pvalue"])}
                for lag, row in dlb_df.iterrows()
            ]
            dlb_final = dlb_rows[-1]
            d_acf = acf(dy, nlags=d_max_lag, fft=False)
            d_pacf = pacf(dy, nlags=d_max_lag, method="ywm")
            d_band = 1.96 / math.sqrt(nd)
            d_sig_acf = [i for i in range(1, len(d_acf)) if abs(float(d_acf[i])) > d_band]
            d_sig_pacf = [i for i in range(1, len(d_pacf)) if abs(float(d_pacf[i])) > d_band]
            diff1_lb_payload = {
                "max_lag": d_max_lag,
                "final_stat": dlb_final["lb_stat"],
                "final_p_value": dlb_final["p_value"],
                "is_white_noise_05": bool(dlb_final["p_value"] >= 0.05),
                "lags": dlb_rows,
            }
            diff1_ap_payload = {
                "bartlett_band_95": d_band,
                "acf": [float(v) for v in d_acf],
                "pacf": [float(v) for v in d_pacf],
                "significant_acf_lags": d_sig_acf,
                "significant_pacf_lags": d_sig_pacf,
            }

    L.append(f"- **描述统计**：均值 = {float(np.mean(y)):.4f}，标准差 = {y_std:.4f}，范围 = [{float(np.min(y)):.4f}, {float(np.max(y)):.4f}]")
    L.append("\n## 一、双检验平稳性诊断（ADF × KPSS）\n")
    L.append("| 序列 | 检验 | 统计量 | $p$ 值 | 滞后阶 | 5% 临界值 | 结论 |")
    L.append("|---|---|---|---|---|---|---|")
    a_l, k_l = level_res["adf"], level_res["kpss"]
    kp_str = f"{k_l['p_value']:.4f} ({k_l['p_bound']})" if k_l["p_bound"] != "exact" else _fmt_p(k_l["p_value"])
    L.append(f"| 原序列 $y_t$ (`{args.regression}`) | ADF ($H_0$: 单位根) | {a_l['stat']:.3f} | {_fmt_p(a_l['p_value'])} | {a_l['used_lag']} | {a_l['crit_5pct']:.3f} | {'拒绝 $H_0$' if a_l['reject_05'] else '未拒绝'} |")
    L.append(f"| 原序列 $y_t$ (`{args.regression}`) | KPSS ($H_0$: 平稳) | {k_l['stat']:.3f} | {kp_str} | {k_l['lags']} | {k_l['crit_5pct']:.3f} | {'拒绝 $H_0$' if k_l['reject_05'] else '未拒绝'} |")
    if diff1_res is not None:
        a_d, k_d = diff1_res["adf"], diff1_res["kpss"]
        kpd_str = f"{k_d['p_value']:.4f} ({k_d['p_bound']})" if k_d["p_bound"] != "exact" else _fmt_p(k_d["p_value"])
        L.append(f"| 一阶差分 $\\Delta y_t$ (`c`) | ADF ($H_0$: 单位根) | {a_d['stat']:.3f} | {_fmt_p(a_d['p_value'])} | {a_d['used_lag']} | {a_d['crit_5pct']:.3f} | {'拒绝 $H_0$' if a_d['reject_05'] else '未拒绝'} |")
        L.append(f"| 一阶差分 $\\Delta y_t$ (`c`) | KPSS ($H_0$: 平稳) | {k_d['stat']:.3f} | {kpd_str} | {k_d['lags']} | {k_d['crit_5pct']:.3f} | {'拒绝 $H_0$' if k_d['reject_05'] else '未拒绝'} |")

    L.append(f"\n- **原序列综合判定**：{level_res['verdict_zh']}。")
    if diff1_res is not None:
        L.append(f"- **一阶差分复检**：{diff1_res['verdict_zh']}。")
    if recommended_d is not None:
        L.append(f"- **建议差分阶数**：$d = {recommended_d}$。")

    L.append(f"\n## 二、白噪声与自相关诊断（Ljung-Box & ACF/PACF，最大滞后 {max_lag}）\n")
    L.append(f"- **Ljung-Box 检验（lag = {max_lag}）**：$Q({max_lag}) = {lb_final['lb_stat']:.3f}$，$p$ {_fmt_p(lb_final['p_value'])} → {'未拒绝白噪声假设（序列近似纯随机）' if is_white_noise else '显著拒绝白噪声假设（存在可建模的自相关结构）'}。")
    L.append(f"- **白噪声大样本 95% 参考带（$\\pm 1.96/\\sqrt{{n}}$，自相关序列仅作参考）**：$\\pm {band_95:.3f}$；显著 ACF 滞后阶 = `{sig_acf[:8]}`，显著 PACF 滞后阶 = `{sig_pacf[:8]}`。")
    L.append("\n| Lag | ACF | PACF | Ljung-Box $Q$ | $p$ 值 |")
    L.append("|---|---|---|---|---|")
    for row in lb_rows[: min(len(lb_rows), 12)]:
        lg = row["lag"]
        L.append(f"| {lg} | {float(acf_vals[lg]):+.4f} | {float(pacf_vals[lg]):+.4f} | {row['lb_stat']:.3f} | {_fmt_p(row['p_value'])} |")

    if diff1_lb_payload is not None and diff1_ap_payload is not None:
        dml = diff1_lb_payload["max_lag"]
        L.append(f"\n## 三、一阶差分序列 $\\Delta y_t$ 白噪声与自相关诊断（Box-Jenkins 定阶参考，最大滞后 {dml}）\n")
        L.append(
            f"- **差分序列 Ljung-Box（lag = {dml}）**：$Q({dml}) = {diff1_lb_payload['final_stat']:.3f}$，$p$ {_fmt_p(diff1_lb_payload['final_p_value'])} → "
            f"{'未拒绝白噪声（提示纯随机游走 ARIMA(0,1,0)）' if diff1_lb_payload['is_white_noise_05'] else '拒绝白噪声（差分后仍存在显著 AR/MA 结构，可据下表定 p/q）'}。"
        )
        L.append(
            f"- **差分 Bartlett 95% 显著带**：$\\pm {diff1_ap_payload['bartlett_band_95']:.3f}$；"
            f"显著 ACF 滞后 = `{diff1_ap_payload['significant_acf_lags'][:8]}`，显著 PACF 滞后 = `{diff1_ap_payload['significant_pacf_lags'][:8]}`。"
        )

    payload = _json_safe({
        "command": "ts-diag",
        "value_col": args.value,
        "time_col": args.time,
        "n": n,
        "n_missing": n_missing,
        "mean": float(np.mean(y)),
        "sd": y_std,
        "data_signature": data_sig,
        "inferable": True,
        "warnings": time_warnings,
        "level": level_res,
        "diff1": diff1_res,
        "recommended_d": recommended_d,
        "ljung_box": {
            "max_lag": max_lag,
            "final_stat": lb_final["lb_stat"],
            "final_p_value": lb_final["p_value"],
            "is_white_noise_05": is_white_noise,
            "lags": lb_rows,
        },
        "acf_pacf": {
            "bartlett_band_95": band_95,
            "acf": [float(v) for v in acf_vals],
            "pacf": [float(v) for v in pacf_vals],
            "significant_acf_lags": sig_acf,
            "significant_pacf_lags": sig_pacf,
        },
        "diff1_ljung_box": diff1_lb_payload,
        "diff1_acf_pacf": diff1_ap_payload,
    })
    return "\n".join(L), payload


def cmd_ts_diag(args) -> str:
    md, payload = _ts_diag_core(args)
    if getattr(args, "json_out", None):
        jp = Path(args.json_out)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return md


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

    ppair = sub.add_parser("paired", help="配对样本前后测比较（配对 t + 全精度 95% CI + Cohen's dz + Wilcoxon）")
    ppair.add_argument("input")
    ppair.add_argument("--pre", required=True, help="前测列名")
    ppair.add_argument("--post", required=True, help="后测列名")
    ppair.add_argument("--sheet", default=None)
    ppair.add_argument("--out", default=None)
    ppair.add_argument("--json-out", default=None, help="可选：导出结构化统计结果 JSON")

    pa = sub.add_parser("anova", help="多组独立比较（预指定 Welch ANOVA + Games-Howell，可选 --posthoc tukey）")
    pa.add_argument("input")
    pa.add_argument("--value", required=True)
    pa.add_argument("--group", required=True)
    pa.add_argument("--posthoc", choices=("gameshowell", "tukey"), default="gameshowell")
    pa.add_argument("--sheet", default=None)
    pa.add_argument("--out", default=None)
    pa.add_argument("--json-out", default=None, help="可选：导出结构化统计结果 JSON")

    pc = sub.add_parser("corr", help="双变量相关分析（Pearson r + Fisher z 95% CI + Spearman ρ）")
    pc.add_argument("input")
    pc.add_argument("--x", required=True)
    pc.add_argument("--y", required=True)
    pc.add_argument("--sheet", default=None)
    pc.add_argument("--out", default=None)
    pc.add_argument("--json-out", default=None, help="可选：导出结构化统计结果 JSON")

    px = sub.add_parser("crosstab", help="分类变量列联表独立性检验（Pearson χ² + 2×2 Fisher 精确 + Cramér's V & OR）")
    px.add_argument("input")
    px.add_argument("--row", required=True)
    px.add_argument("--col", required=True)
    px.add_argument("--sheet", default=None)
    px.add_argument("--out", default=None)
    px.add_argument("--json-out", default=None, help="可选：导出结构化统计结果 JSON")

    pr = sub.add_parser("regress", help="多元线性回归 + HC3 稳健标准误 + BP/VIF/DW 诊断（支持分类自变量自动哑变量）")
    pr.add_argument("input")
    pr.add_argument("--y", required=True)
    pr.add_argument("--x", required=True, help="自变量列名，逗号分隔（字符型因子自动哑变量编码）")
    pr.add_argument("--categorical", default=None, help="可选：显式指定为分类自变量的列名，逗号分隔（如数值型编码组别）")
    pr.add_argument("--ordered", action="store_true", help="行按时间/顺序排列时启用 Durbin-Watson 诊断")
    pr.add_argument("--sheet", default=None)
    pr.add_argument("--out", default=None)
    pr.add_argument("--json-out", default=None, help="可选：导出结构化统计结果 JSON")

    plog = sub.add_parser("logistic", help="二分类 Logistic 回归（OR + 95% CI + LLR + McFadden R² + AUC + Brier + 分类自变量）")
    plog.add_argument("input")
    plog.add_argument("--y", required=True, help="二分类 0/1 因变量列名")
    plog.add_argument("--x", required=True, help="自变量列名，逗号分隔（字符型因子自动哑变量编码）")
    plog.add_argument("--categorical", default=None, help="可选：显式指定为分类自变量的列名，逗号分隔")
    plog.add_argument("--sheet", default=None)
    plog.add_argument("--out", default=None)
    plog.add_argument("--json-out", default=None, help="可选：导出结构化统计结果 JSON")

    prm = sub.add_parser("rm-anova", help="单因素重复测量 ANOVA（Mauchly 球形度 + GG 校正 + 偏 η² + Friedman + Bonferroni 事后）")
    prm.add_argument("input")
    prm.add_argument("--value", required=True, help="因变量列名")
    prm.add_argument("--within", required=True, help="受试者内重复测量水平列（如 time/condition）")
    prm.add_argument("--subject", required=True, help="受试者/个体 ID 列")
    prm.add_argument("--sheet", default=None)
    prm.add_argument("--out", default=None)
    prm.add_argument("--json-out", default=None, help="可选：导出结构化统计结果 JSON")

    pts = sub.add_parser("ts-diag", help="时间序列平稳性与自相关诊断（ADF + KPSS 双检 + 一阶差分复检 + Ljung-Box + ACF/PACF）")
    pts.add_argument("input")
    pts.add_argument("--value", required=True, help="时间序列数值列名")
    pts.add_argument("--time", default=None, help="可选：时间戳/顺序列名（自动校验升序与重复时间）")
    pts.add_argument("--regression", choices=("c", "ct"), default="c", help="确定性成分：c（仅常数，默认）或 ct（常数+线性趋势）")
    pts.add_argument("--lags", type=int, default=None, help="可选：Ljung-Box / ACF / PACF 最大滞后阶")
    pts.add_argument("--sheet", default=None)
    pts.add_argument("--out", default=None)
    pts.add_argument("--json-out", default=None, help="可选：导出结构化统计结果 JSON")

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
    fn = {
        "compare2": cmd_compare2,
        "paired": cmd_paired,
        "anova": cmd_anova,
        "corr": cmd_corr,
        "crosstab": cmd_crosstab,
        "regress": cmd_regress,
        "logistic": cmd_logistic,
        "rm-anova": cmd_rm_anova,
        "ts-diag": cmd_ts_diag,
        "power": cmd_power,
    }[args.cmd]
    md = fn(args)
    print(md)
    if getattr(args, "out", None):
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(md, encoding="utf-8")
        print(f"\n[已保存] {out_p}")


if __name__ == "__main__":
    main()
