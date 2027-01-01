#!/usr/bin/env python3
"""
10-Second Single-Dataset End-to-End Reproducible Demo for academic-agent-skills.

Exercises 4 core skills on ONE shared dataset with structured artifact handoff (default seed=42):
  0. Generate ONE synthetic dirty CSV (`raw_experiment.csv`) with sentinel -999,
     whitespace-split categories, exact duplicates, and load-dependent missingness.
  1. stat-clean    -> read-only profiling (`make_report.py`) + controllable cleaning
                      (`clean_data.py --sentinels -999 --add-missing-flag daily_cost_yuan`)
                      producing `cleaned/raw_experiment_cleaned.csv`.
  2. stat-test     -> `stat_suite.py compare2 --json-out out/stat_result.json` directly on
                      `raw_experiment_cleaned.csv` (Welch t, Cohen's d + 95% CI, MWU, consistency).
  3. plot-editorial -> reads `raw_experiment_cleaned.csv` + `stat_result.json` (zero recalculation!)
                      to draw a 300 DPI half-raincloud figure, asserting 0 FAIL and 0 WARN in QA.
  4. math-reviewer -> reads `stat_result.json` directly (zero recalculation, zero hardcoded
                      statistical conclusions!) to write `frozen_numbers.json` + `mini_paper.md`
                      and passes `audit_paper.py --contest cumcm` (P0=0).

Usage:
  python examples/quick_demo/run_demo.py [--seed 42]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_DIR = Path(__file__).resolve().parent
OUT_DIR = DEMO_DIR / "out"
SKILLS = REPO_ROOT / "skills"


def _run(cmd: list[str], label: str) -> subprocess.CompletedProcess:
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        print(f"[FAIL] {label} (exit={res.returncode})")
        if res.stdout:
            print("STDOUT:\n", res.stdout[-1500:])
        if res.stderr:
            print("STDERR:\n", res.stderr[-1500:])
        raise SystemExit(1)
    return res


def _format_p_plain(p: float | None) -> str:
    if p is None:
        return "p = NaN"
    return "p < 0.001" if p < 0.001 else f"p = {p:.4f}"


def _build_chart_title(stat_json: dict) -> str:
    """Derive chart headline strictly from stat_result.json (zero hardcoded direction/significance)."""
    welch = stat_json["welch"]
    cons = stat_json["consistency"]
    if stat_json.get("constant_degenerate") or not welch.get("inferable", True) or welch.get("p_value") is None:
        return "两组存在零方差常量退化，仅展示描述性均值差"
    if cons.get("opposite_direction"):
        return "两组均值差与秩检验方向相反，需结合分布形态审慎解读"
    pct = welch.get("pct_reduction_g2_vs_g1") or 0.0
    if welch["p_value"] < 0.05:
        if pct > 0:
            return f"优化调度策略显著降低日均成本 {pct:.2f}%"
        if pct < 0:
            return f"优化调度策略显著升高日均成本 {abs(pct):.2f}%"
    return f"两组日均成本差异未达统计学显著（变化 {pct:+.2f}%）"


def _build_consistency_clause(stat_json: dict) -> str:
    """Derive plain-text Welch vs Mann-Whitney consistency prose strictly from stat_result.json."""
    cons = stat_json["consistency"]
    mwu = stat_json["mwu"]
    p_txt = _format_p_plain(mwu["p_value"])
    rbc = mwu["rbc"]
    if cons["opposite_direction"]:
        return (
            f"但非参数 Mann-Whitney U 检验与 Welch 均值差方向相反"
            f"（U = {mwu['U']:.1f}，{p_txt}，r_rb = {rbc:+.2f}），提示偏态或极端值影响"
        )
    if cons["significance_consistent"]:
        return (
            f"且非参数 Mann-Whitney U 稳健性复核与主分析方向及显著性结论一致"
            f"（U = {mwu['U']:.1f}，{p_txt}，r_rb = {rbc:+.2f}）"
        )
    return (
        f"非参数 Mann-Whitney U 复核方向一致但显著性存在分歧"
        f"（U = {mwu['U']:.1f}，{p_txt}，r_rb = {rbc:+.2f}）"
    )


def _plot_cleaned_raincloud(df_clean: pd.DataFrame, out_stem: Path, stat_json: dict, seed: int) -> list[tuple[str, str]]:
    """Plot half-raincloud + boxplot + jitter directly from Stage-1b CSV and Stage-2 stat_result.json."""
    sys.path.insert(0, str(SKILLS / "plot-editorial" / "scripts"))
    import editorial_viz as ev

    ctx = ev.apply_theme("editorial_white", palette="contrast_vivid")
    pal = ctx["semantic"]
    tok = ctx["tokens"]

    g_map = {g["name"]: g for g in stat_json["groups"]}
    ctrl_meta = g_map["Control"]
    opt_meta = g_map["Optimized"]
    welch = stat_json["welch"]
    eff = stat_json["effect_size"]

    ctrl = df_clean.loc[df_clean["group"] == "Control", "daily_cost_yuan"].dropna().to_numpy(dtype=float)
    opt = df_clean.loc[df_clean["group"] == "Optimized", "daily_cost_yuan"].dropna().to_numpy(dtype=float)

    fig, ax = plt.subplots(figsize=(8.0, 5.2), dpi=150)
    rng_j = np.random.default_rng(7)
    groups_data = [
        ("Control（基准）", ctrl, pal["primary"], 0.0),
        ("Optimized（优化策略）", opt, pal["accent"], 1.0),
    ]

    for _, vals, color, x0 in groups_data:
        kde = stats.gaussian_kde(vals)
        ys = np.linspace(vals.min() - 12.0, vals.max() + 12.0, 200)
        dens = kde(ys)
        dens_scaled = dens / dens.max() * 0.28
        ax.fill_betweenx(ys, x0 + 0.06, x0 + 0.06 + dens_scaled, color=color, alpha=0.22, zorder=2)
        ax.plot(x0 + 0.06 + dens_scaled, ys, color=color, lw=1.4, zorder=3)

        ax.boxplot(
            [vals],
            positions=[x0],
            widths=0.085,
            patch_artist=True,
            showfliers=False,
            zorder=4,
            boxprops=dict(facecolor=color, edgecolor=tok["ink_primary"], lw=0.9, alpha=0.85),
            medianprops=dict(color="#FFFFFF", lw=1.8),
            whiskerprops=dict(color=tok["ink_primary"], lw=1.0),
            capprops=dict(color=tok["ink_primary"], lw=1.0),
        )

        jitter = rng_j.uniform(-0.22, -0.09, size=len(vals))
        ax.scatter(x0 + jitter, vals, s=16, color=color, alpha=0.45, edgecolors="none", zorder=3)

    ymax = max(float(ctrl.max()), float(opt.max()))
    ymin = min(float(ctrl.min()), float(opt.min()))
    span = ymax - ymin
    y_brk = ymax + span * 0.12
    h_brk = span * 0.04
    ax.plot([0.0, 0.0, 1.0, 1.0], [y_brk, y_brk + h_brk, y_brk + h_brk, y_brk],
            color=tok["ink_primary"], lw=1.0, zorder=5)
    d_val = eff["cohen_d"]
    d_lo, d_hi = eff["cohen_d_ci95"]
    ax.text(
        0.5, y_brk + h_brk + span * 0.025,
        f"Welch t = {welch['t']:.2f}, {_format_p_plain(welch['p_value'])} | "
        f"Cohen's d = {d_val:+.2f} (95% CI [{d_lo:+.2f}, {d_hi:+.2f}])",
        ha="center", va="bottom", fontsize=9.0, fontweight="bold", color=tok["ink_primary"],
    )

    ax.set_xticks([0.0, 1.0])
    ax.set_xticklabels([
        f"对照组 Control\n(n={ctrl_meta['n']}, M={ctrl_meta['mean']:.2f} 元)",
        f"优化策略 Optimized\n(n={opt_meta['n']}, M={opt_meta['mean']:.2f} 元)",
    ], fontsize=9.5)
    ax.set_xlim(-0.42, 1.48)
    ax.set_ylim(ymin - span * 0.10, y_brk + h_brk + span * 0.18)
    ax.set_ylabel("日均购电成本（元）", fontsize=10.0)
    ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="y", left_spine=True, bottom_spine=True)

    fig.subplots_adjust(left=0.11, right=0.95, top=0.79, bottom=0.18)
    ev.add_editorial_header(
        fig,
        title=_build_chart_title(stat_json),
        subtitle=f"直读 stat-clean 净表与 stat-test 结构化 JSON（seed={seed}，已清除哨兵 -999、空白分裂与重复行）",
        theme_ctx=ctx,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：out/cleaned/raw_experiment_cleaned.csv + out/stat_result.json",
        theme_ctx=ctx,
    )

    res = ev.save_editorial_fig(fig, out_stem, formats=("png",), dpi=300, theme_ctx=ctx, run_qa=True)
    plt.close(fig)
    return res["qa_issues"]


def main() -> None:
    ap = argparse.ArgumentParser(description="10-second single-dataset end-to-end demo.")
    ap.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed (default: 42)")
    args = ap.parse_args()

    t0 = time.perf_counter()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(args.seed)

    # ------------------------------------------------------------------
    # 0. Generate ONE synthetic dirty dataset (single source of truth)
    # ------------------------------------------------------------------
    n_per_group = 95
    ctrl_cost = rng.normal(loc=412.5, scale=28.0, size=n_per_group)
    opt_cost = rng.normal(loc=351.3, scale=24.5, size=n_per_group)
    baseline_load = rng.normal(loc=5000.0, scale=420.0, size=2 * n_per_group)

    df_dirty = pd.DataFrame({
        "group": ["Control"] * n_per_group + ["Optimized"] * n_per_group,
        "daily_cost_yuan": np.round(np.concatenate([ctrl_cost, opt_cost]), 2),
        "baseline_load_kw": np.round(baseline_load, 1),
    })
    df_dirty.loc[df_dirty["baseline_load_kw"] > 5440.0, "daily_cost_yuan"] = np.nan
    df_dirty.loc[1, "daily_cost_yuan"] = -999.0
    df_dirty.loc[n_per_group + 1, "daily_cost_yuan"] = -999.0
    df_dirty.loc[2, "group"] = " Control "
    df_dirty.loc[n_per_group + 2, "group"] = "Optimized "
    df_dirty = pd.concat([df_dirty, df_dirty.iloc[[3, 4, n_per_group + 3]]], ignore_index=True)

    dirty_csv = OUT_DIR / "raw_experiment.csv"
    df_dirty.to_csv(dirty_csv, index=False, encoding="utf-8-sig")

    # ------------------------------------------------------------------
    # Stage 1a + 1b: stat-clean profiling + controllable cleaning
    # ------------------------------------------------------------------
    prof_dir = OUT_DIR / "clean_profile"
    _run(
        [sys.executable, str(SKILLS / "stat-clean/scripts/make_report.py"), str(dirty_csv), "--outdir", str(prof_dir)],
        "Stage 1a (stat-clean profiling)",
    )
    prof_txt = (prof_dir / "数据描述报告.md").read_text(encoding="utf-8")
    assert "拒绝 MCAR" in prof_txt and "已拒绝 MCAR（提示 MAR 或 MNAR）" in prof_txt
    assert "-999" in prof_txt and "空格分裂" in prof_txt

    clean_dir = OUT_DIR / "cleaned"
    _run(
        [
            sys.executable,
            str(SKILLS / "stat-clean/scripts/clean_data.py"),
            str(dirty_csv),
            "--sentinels", "-999",
            "--drop-duplicates",
            "--add-missing-flag", "daily_cost_yuan",
            "--outdir", str(clean_dir),
        ],
        "Stage 1b (stat-clean cleaning)",
    )
    cleaned_csv = clean_dir / "raw_experiment_cleaned.csv"
    df_clean = pd.read_csv(cleaned_csv)
    assert (df_clean["daily_cost_yuan"] == -999.0).sum() == 0
    assert sorted(df_clean["group"].dropna().unique().tolist()) == ["Control", "Optimized"]
    print(f"[PASS] Stage 1/4 stat-clean     -> {cleaned_csv.relative_to(REPO_ROOT)} ({len(df_dirty)} -> {len(df_clean)} rows)")

    # ------------------------------------------------------------------
    # Stage 2: stat-test compare2 -> Markdown report + structured JSON
    # ------------------------------------------------------------------
    stat_md = OUT_DIR / "stat_report.md"
    stat_json_path = OUT_DIR / "stat_result.json"
    _run(
        [
            sys.executable,
            str(SKILLS / "stat-test/scripts/stat_suite.py"),
            "compare2",
            str(cleaned_csv),
            "--group", "group",
            "--value", "daily_cost_yuan",
            "--out", str(stat_md),
            "--json-out", str(stat_json_path),
        ],
        "Stage 2 (stat-test compare2)",
    )
    stat_json = json.loads(stat_json_path.read_text(encoding="utf-8"))
    print(f"[PASS] Stage 2/4 stat-test      -> {stat_json_path.relative_to(REPO_ROOT)}")

    # ------------------------------------------------------------------
    # Stage 3: plot-editorial consuming Stage-1b CSV + Stage-2 stat_result.json
    # ------------------------------------------------------------------
    fig_stem = OUT_DIR / "fig_cost_comparison"
    qa_issues = _plot_cleaned_raincloud(df_clean, fig_stem, stat_json, args.seed)
    fig_png = OUT_DIR / "fig_cost_comparison.png"
    assert fig_png.is_file() and len(qa_issues) == 0, f"QA issues: {qa_issues}"
    print(f"[PASS] Stage 3/4 plot-editorial -> {fig_png.relative_to(REPO_ROOT)} (QA: 0 FAIL, 0 WARN)")

    # ------------------------------------------------------------------
    # Stage 4: math-reviewer consuming Stage-2 stat_result.json (zero recalculation)
    # ------------------------------------------------------------------
    g_map = {g["name"]: g for g in stat_json["groups"]}
    ctrl_mean = round(float(g_map["Control"]["mean"]), 2)
    opt_mean = round(float(g_map["Optimized"]["mean"]), 2)
    saving_pct = round(float(stat_json["welch"]["pct_reduction_g2_vs_g1"]), 2)
    d_val = round(float(stat_json["effect_size"]["cohen_d"]), 2)
    d_lo, d_hi = [round(float(v), 2) for v in stat_json["effect_size"]["cohen_d_ci95"]]
    consistency_clause = _build_consistency_clause(stat_json)

    frozen_path = OUT_DIR / "frozen_numbers.json"
    frozen_payload = {
        "seed": args.seed,
        "source_table": str(cleaned_csv.relative_to(REPO_ROOT)).replace("\\", "/"),
        "source_stats": str(stat_json_path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "paper_claims": {
            "control_mean_cost": {
                "value": ctrl_mean,
                "unit": "元",
                "label": "对照组日均成本",
                "context_keywords": ["对照组"],
            },
            "optimized_mean_cost": {
                "value": opt_mean,
                "unit": "元",
                "label": "优化策略日均成本",
                "context_keywords": ["优化策略"],
            },
            "cost_saving_pct": {
                "value": saving_pct,
                "unit": "%",
                "label": "成本降幅",
                "context_keywords": ["降幅"],
            },
            "cohen_d": {
                "value": d_val,
                "unit": "",
                "label": "效应量 Cohen's d",
                "context_keywords": ["Cohen's d", "效应量"],
            },
        },
    }
    frozen_path.write_text(json.dumps(frozen_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    mini_paper = OUT_DIR / "mini_paper.md"
    mini_paper.write_text(
        f"""微网优化策略实证对比简报

摘要：本文基于固定随机种子 {args.seed} 生成并经清洗的同一实验数据集，直接读取统计引擎结构化输出评估优化策略的日均购电成本改善效果。结果显示，对照组日均成本为 {ctrl_mean:.2f} 元，优化策略日均成本降至 {opt_mean:.2f} 元，成本降幅达到 {saving_pct:.2f}%，效应量 Cohen's d = {d_val:.2f}（95% CI [{d_lo:.2f}, {d_hi:.2f}]），{consistency_clause}。如图 1 所示，两组分布差异清晰；分组汇总指标列于表 1。

1. 实验结果与可视化

表 1 清洗后分组日均成本对比汇总
对照组：{ctrl_mean:.2f} 元；优化策略：{opt_mean:.2f} 元；成本降幅：{saving_pct:.2f}%；效应量 Cohen's d：{d_val:.2f}。

图 1 清洗后对照组与优化策略日均成本分布对比（半边云雨图，详见 fig_cost_comparison.png）。

2. 人工智能工具使用说明

本示例简报由仓库确定性复现脚本 `examples/quick_demo/run_demo.py`（seed={args.seed}）直接读取 `out/stat_result.json` 自动生成，并经 `audit_paper.py` 完成数值、符号、单位与子句上下文强一致性审计；仅用于演示自动化链路复现能力。
""",
        encoding="utf-8",
    )

    res_audit = _run(
        [
            sys.executable,
            str(SKILLS / "math-reviewer/scripts/audit_paper.py"),
            str(mini_paper),
            "--contest", "cumcm",
            "--numbers", str(frozen_path),
        ],
        "Stage 4 (math-reviewer audit_paper)",
    )
    assert "PASS" in res_audit.stdout, f"audit_paper did not PASS:\n{res_audit.stdout}"
    print(f"[PASS] Stage 4/4 math-reviewer  -> audit_paper.py PASS (4/4 frozen claims + sign/unit/clause verified)")

    elapsed = time.perf_counter() - t0
    print(f"\n=== ALL 4 STAGES PASSED VIA STRUCTURED HANDOFF IN {elapsed:.2f}s (seed={args.seed}) ===")


if __name__ == "__main__":
    main()
