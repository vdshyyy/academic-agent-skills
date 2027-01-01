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
"""
from __future__ import annotations

import argparse
import math
import sys
import warnings
from pathlib import Path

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
    if pd.isna(p):
        return "NaN"
    return "< 0.001" if p < 0.001 else f"= {p:.4f}"


def _signed_cohen_d(x: np.ndarray, y: np.ndarray) -> float:
    nx, ny = len(x), len(y)
    vx, vy = np.var(x, ddof=1), np.var(y, ddof=1)
    sp = math.sqrt(((nx - 1) * vx + (ny - 1) * vy) / max(1, nx + ny - 2))
    diff = float(np.mean(x) - np.mean(y))
    if sp > 0:
        return float(diff / sp)
    if abs(diff) <= 1e-12:
        return 0.0
    return float("nan")


def _cohen_d_ci95(d: float, nx: int, ny: int) -> tuple[float, float]:
    """Hedges & Olkin (1985) asymptotic 95% CI for Cohen's d."""
    if not math.isfinite(d) or nx < 2 or ny < 2:
        return (float("nan"), float("nan"))
    se = math.sqrt((nx + ny) / (nx * ny) + (d * d) / (2.0 * (nx + ny)))
    z = float(stats.norm.ppf(0.975))
    return (d - z * se, d + z * se)


def cmd_compare2(args) -> str:
    df = _load(Path(args.input), args.sheet)[[args.value, args.group]].dropna()
    groups = list(df[args.group].unique())
    if len(groups) != 2:
        raise SystemExit(f"compare2 需要恰好 2 个分组，当前检出 {len(groups)} 个：{groups}")
    g1, g2 = groups[0], groups[1]
    x = df.loc[df[args.group] == g1, args.value].to_numpy(dtype=float)
    y = df.loc[df[args.group] == g2, args.value].to_numpy(dtype=float)

    # 1. Descriptive assumption screen
    norm_df = ac.check_normality_per_group(df, args.value, args.group, plot=False)
    norm_p = dict(zip(norm_df["Group"], norm_df["p-value"]))
    hom = ac.check_homogeneity_of_variance(df, args.value, args.group, plot=False)

    # 2. Prespecified Welch t-test (pingouin 0.7)
    welch = pg.ttest(x, y, correction=True)
    row = welch.iloc[0]
    t_val = float(row["T"])
    dof = float(row["dof"])
    p_val = float(row["p_val"])
    ci = row["CI95"]
    d_signed = _signed_cohen_d(x, y)
    d_lo, d_hi = _cohen_d_ci95(d_signed, len(x), len(y))
    d_cell = (
        f"$d = {d_signed:+.3f}$ (95% CI [{d_lo:+.3f}, {d_hi:+.3f}])"
        if math.isfinite(d_signed)
        else "未定义（合并标准差 $s_p = 0$，常量组退化）"
    )
    d_inline = (
        f"Cohen's $d = {d_signed:+.2f}$（95% CI $[{d_lo:+.2f}, {d_hi:+.2f}]$）"
        if math.isfinite(d_signed)
        else "Cohen's $d$ 未定义（两组均为零方差常量但均值不等）"
    )
    bf10 = row["BF10"] if "BF10" in welch.columns else "—"

    # 3. Non-parametric robustness check (Mann-Whitney U)
    mwu = pg.mwu(x, y).iloc[0]
    u_val, p_mwu, rbc = float(mwu["U_val"]), float(mwu["p_val"]), float(mwu["RBC"])

    L = [f"# 两组独立比较统计分析报告（`{args.value}` 按 `{args.group}`）\n"]
    L.append("## 一、分组描述统计\n")
    L.append("| 组别 | 样本量 $n$ | 均值 | 标准差 | 中位数 | IQR | Shapiro $p$ |")
    L.append("|---|---|---|---|---|---|---|")
    for name, arr in [(g1, x), (g2, y)]:
        iqr = float(np.percentile(arr, 75) - np.percentile(arr, 25))
        sp = float(norm_p.get(name, np.nan))
        L.append(f"| {name} | {len(arr)} | {np.mean(arr):.3f} | {np.std(arr, ddof=1):.3f} | {np.median(arr):.3f} | {iqr:.3f} | {_fmt_p(sp)} |")

    L.append(f"\n- **方差齐性（Levene 检验）**：$F = {hom['statistic']:.3f}$，$p$ {_fmt_p(hom['p_value'])}（提示：主分析已预指定 Welch t 检验，不依赖等方差假设）。\n")

    L.append("## 二、主分析与稳健性检验结果\n")
    L.append("| 检验方法 | 统计量 | 自由度 | 精确 $p$ 值 | 有符号效应量（含 95% CI） | 均值差 95% CI | 贝叶斯因子 $\\text{BF}_{10}$ |")
    L.append("|---|---|---|---|---|---|---|")
    L.append(f"| **Welch 独立 t 检验（主分析）** | $t = {t_val:.3f}$ | {dof:.2f} | {_fmt_p(p_val)} | {d_cell} | [{ci[0]:.3f}, {ci[1]:.3f}] | {bf10} |")
    L.append(f"| Mann-Whitney U（非参稳健对照） | $U = {u_val:.1f}$ | — | {_fmt_p(p_mwu)} | $r_{{rb}} = {rbc:+.3f}$ | — | — |")

    diff = float(np.mean(x) - np.mean(y))
    sig_txt = "存在统计学显著差异" if p_val < 0.05 else "未观察到统计学显著差异"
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
        f"> 采用预指定的 Welch 独立样本 $t$ 检验比较「{g1}」（$n = {len(x)}$，$M = {np.mean(x):.2f}$，$SD = {np.std(x, ddof=1):.2f}$）"
        f"与「{g2}」（$n = {len(y)}$，$M = {np.mean(y):.2f}$，$SD = {np.std(y, ddof=1):.2f}$）在「{args.value}」上的差异。"
        f"结果显示，两组{sig_txt}（均值差 $\\Delta = {diff:+.2f}$，95% CI $[{ci[0]:.2f}, {ci[1]:.2f}]$，"
        f"$t({dof:.2f}) = {t_val:.2f}$，$p$ {_fmt_p(p_val)}，{d_inline}，$\\text{{BF}}_{{10}} = {bf10}$）。"
        f"{mwu_sentence}"
    )
    return "\n".join(L)


def cmd_anova(args) -> str:
    df = _load(Path(args.input), args.sheet)[[args.value, args.group]].dropna()
    groups = sorted(df[args.group].unique(), key=str)
    if len(groups) < 3:
        raise SystemExit(f"anova 至少需要 3 个分组，当前仅 {len(groups)} 个（两组请用 compare2）")

    norm_df = ac.check_normality_per_group(df, args.value, args.group, plot=False)
    norm_p = dict(zip(norm_df["Group"], norm_df["p-value"]))
    hom = ac.check_homogeneity_of_variance(df, args.value, args.group, plot=False)
    equal_var = bool(hom["p_value"] > 0.05)

    aov_std = pg.anova(dv=args.value, between=args.group, data=df, detailed=True)
    aov_welch = pg.welch_anova(dv=args.value, between=args.group, data=df).iloc[0]
    kw = pg.kruskal(dv=args.value, between=args.group, data=df).iloc[0]

    # Post-hoc: Games-Howell (unequal var safe) + Tukey HSD (equal var)
    ph_gh = pg.pairwise_gameshowell(dv=args.value, between=args.group, data=df)
    ph_tk = pg.pairwise_tukey(dv=args.value, between=args.group, data=df)

    L = [f"# 多组独立比较统计分析报告（`{args.value}` 按 `{args.group}`，共 {len(groups)} 组）\n"]
    L.append("## 一、各组描述统计与前提诊断\n")
    L.append("| 组别 | $n$ | 均值 | 标准差 | 中位数 | Shapiro $p$ |")
    L.append("|---|---|---|---|---|---|")
    for g in groups:
        arr = df.loc[df[args.group] == g, args.value].to_numpy(dtype=float)
        sp = float(norm_p.get(g, np.nan))
        L.append(f"| {g} | {len(arr)} | {np.mean(arr):.3f} | {np.std(arr, ddof=1):.3f} | {np.median(arr):.3f} | {_fmt_p(sp)} |")
    L.append(f"\n- **方差齐性（Levene 检验）**：$F = {hom['statistic']:.3f}$，$p$ {_fmt_p(hom['p_value'])} → {'未拒绝齐性，可参考经典 ANOVA + Tukey HSD' if equal_var else '方差不齐，主分析采用 **Welch ANOVA + Games-Howell**'}。\n")

    std_row = aov_std.iloc[0]
    f_std, p_std, np2 = float(std_row["F"]), float(std_row["p_unc"]), float(std_row["np2"])
    df1_s, df2_s = float(aov_std.iloc[0]["DF"]), float(aov_std.iloc[1]["DF"])

    L.append("## 二、总体差异检验汇总\n")
    L.append("| 检验方法 | 统计量 | 自由度 | 精确 $p$ 值 | 效应量 |")
    L.append("|---|---|---|---|---|")
    L.append(f"| **Welch ANOVA（方差不齐稳健）** | $F = {float(aov_welch['F']):.3f}$ | ({float(aov_welch['ddof1']):.0f}, {float(aov_welch['ddof2']):.2f}) | {_fmt_p(float(aov_welch['p_unc']))} | $\\eta_p^2 = {float(aov_welch['np2']):.3f}$ |")
    L.append(f"| 经典单因素 ANOVA | $F = {f_std:.3f}$ | ({df1_s:.0f}, {df2_s:.0f}) | {_fmt_p(p_std)} | $\\eta_p^2 = {np2:.3f}$ |")
    L.append(f"| Kruskal-Wallis（非参稳健对照） | $H = {float(kw['H']):.3f}$ | {int(kw['ddof1'])} | {_fmt_p(float(kw['p_unc']))} | — |")

    ph = ph_tk if equal_var else ph_gh
    ph_name = "Tukey HSD" if equal_var else "Games-Howell"
    p_col = "p_tukey" if "p_tukey" in ph.columns else ("pval" if "pval" in ph.columns else "p_val")
    L.append(f"\n## 三、事后两两比较（{ph_name}）\n")
    L.append("| 对比组 A | 对比组 B | 均值差 | 标准误 | 校正后 $p$ 值 | Hedges' $g$ |")
    L.append("|---|---|---|---|---|---|")
    for _, r in ph.iterrows():
        L.append(f"| {r['A']} | {r['B']} | {float(r['diff']):+.3f} | {float(r['se']):.3f} | {_fmt_p(float(r[p_col]))} | {float(r['hedges']):+.3f} |")

    return "\n".join(L)


def cmd_regress(args) -> str:
    x_cols = [c.strip() for c in args.x.split(",") if c.strip()]
    df = _load(Path(args.input), args.sheet)[[args.y] + x_cols].dropna()
    y = df[args.y].astype(float)
    X = sm.add_constant(df[x_cols].astype(float))
    ols = sm.OLS(y, X).fit()
    hc3 = ols.get_robustcov_results(cov_type="HC3")
    diag = ac.check_regression_diagnostics(ols, plot=False, ordered=args.ordered)

    # Standardized beta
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
    L.append("## 二、回归系数表（经典 OLS vs HC3 稳健标准误）\n")
    L.append("| 变量 | 非标准化 $B$ | OLS SE | OLS $p$ | **HC3 SE** | **HC3 $p$** | 标准化 $\\beta$ | VIF |")
    L.append("|---|---|---|---|---|---|---|---|")
    hc3_se = dict(zip(ols.params.index, hc3.bse))
    hc3_p = dict(zip(ols.params.index, hc3.pvalues))
    for name in ols.params.index:
        b = float(ols.params[name])
        se = float(ols.bse[name])
        pv = float(ols.pvalues[name])
        rse = float(hc3_se[name])
        rpv = float(hc3_p[name])
        sb = "—" if name == "const" else f"{float(std_betas[name]):+.3f}"
        vf = "—" if name == "const" else f"{float(vif_map.get(name, np.nan)):.2f}"
        L.append(f"| `{name}` | {b:+.4f} | {se:.4f} | {_fmt_p(pv)} | {rse:.4f} | {_fmt_p(rpv)} | {sb} | {vf} |")

    L.append("\n> 诊断画图提示：请调用 `plot-sci` 模板 3（回归诊断四联图：残差/Q-Q/Scale-Location/Cook 距离）做可视化目检。")
    return "\n".join(L)


def cmd_power(args) -> str:
    alpha = args.alpha
    pwr = args.power
    L = ["# 统计功效与样本量分析\n"]
    if args.test == "ttest":
        eng = TTestIndPower()
        if args.effect is not None and args.n is None:
            n_per = math.ceil(eng.solve_power(effect_size=args.effect, alpha=alpha, power=pwr, ratio=1.0, alternative="two-sided"))
            L.append(f"- **模式**：先验样本量规划（双侧独立样本 $t$ 检验，$\\alpha = {alpha}$，功效 $1-\\beta = {pwr}$）")
            L.append(f"- **目标效应量**：Cohen's $d = {args.effect}$")
            L.append(f"- **所需样本量**：每组至少 **$n = {n_per}$**，总样本 **$N = {2 * n_per}$**")
        elif args.n is not None and args.effect is None:
            mde = float(eng.solve_power(nobs1=args.n, alpha=alpha, power=pwr, ratio=1.0, alternative="two-sided"))
            L.append(f"- **模式**：敏感性分析（给定每组 $n = {args.n}$，总 $N = {2 * args.n}$，$\\alpha = {alpha}$，功效 $1-\\beta = {pwr}$）")
            L.append(f"- **最小可检出效应量（MDE）**：Cohen's **$d = {mde:.3f}$**（低于该效应量的真实差异在本样本下把握不足）")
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
        elif args.n is not None and args.effect is None:
            mde = float(eng.solve_power(nobs=args.n, alpha=alpha, power=pwr, k_groups=k))
            L.append(f"- **模式**：敏感性分析（{k} 组 ANOVA，总样本 $N = {args.n}$，$\\alpha = {alpha}$，功效 $1-\\beta = {pwr}$）")
            L.append(f"- **最小可检出效应量（MDE）**：Cohen's **$f = {mde:.3f}$**")
        else:
            raise SystemExit("anova 功效分析请二选一：传 --effect 算总样本量，或传 --n（总样本量）算 MDE")
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser(description="统计推断、假设诊断、效应量与论文汇报一体工具。")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p2 = sub.add_parser("compare2", help="两组独立比较（Welch t + Cohen's d + Mann-Whitney + BF10）")
    p2.add_argument("input")
    p2.add_argument("--value", required=True)
    p2.add_argument("--group", required=True)
    p2.add_argument("--sheet", default=None)
    p2.add_argument("--out", default=None)

    pa = sub.add_parser("anova", help="多组独立比较（Welch/One-way ANOVA + Games-Howell/Tukey + Kruskal）")
    pa.add_argument("input")
    pa.add_argument("--value", required=True)
    pa.add_argument("--group", required=True)
    pa.add_argument("--sheet", default=None)
    pa.add_argument("--out", default=None)

    pr = sub.add_parser("regress", help="多元线性回归 + HC3 稳健标准误 + BP/VIF/DW 诊断")
    pr.add_argument("input")
    pr.add_argument("--y", required=True)
    pr.add_argument("--x", required=True, help="自变量列名，逗号分隔")
    pr.add_argument("--ordered", action="store_true", help="行按时间/顺序排列时启用 Durbin-Watson 诊断")
    pr.add_argument("--sheet", default=None)
    pr.add_argument("--out", default=None)

    pp = sub.add_parser("power", help="先验样本量规划 / 敏感性 MDE 分析")
    pp.add_argument("--test", choices=("ttest", "anova"), default="ttest")
    pp.add_argument("--effect", type=float, default=None, help="目标效应量（t检验为 Cohen's d，ANOVA 为 Cohen's f）")
    pp.add_argument("--n", type=int, default=None, help="已知样本量（t检验为每组 n，ANOVA 为总 N）")
    pp.add_argument("--groups", type=int, default=3, help="ANOVA 组数（默认 3）")
    pp.add_argument("--alpha", type=float, default=0.05)
    pp.add_argument("--power", type=float, default=0.80)
    pp.add_argument("--out", default=None)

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
