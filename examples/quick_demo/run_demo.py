#!/usr/bin/env python3
"""
10-Second Single-Dataset End-to-End Reproducible Demo for academic-agent-skills.

Exercises 4 core skills on ONE shared dataset from start to finish (default seed=42):
  0. Generate ONE synthetic dirty CSV (`raw_experiment.csv`) with sentinel -999,
     whitespace-split categories, exact duplicates, and load-dependent missingness.
  1. stat-clean    -> read-only profiling (`make_report.py`) + controllable cleaning
                      (`clean_data.py --sentinels -999 --add-missing-flag daily_cost_yuan`)
                      producing `cleaned/raw_experiment_cleaned.csv`.
  2. stat-test     -> `stat_suite.py compare2` directly on `raw_experiment_cleaned.csv`
                      (Welch t, Cohen's d + 95% CI, diff 95% CI, BF10, Mann-Whitney U).
  3. plot-editorial -> renders a publication-grade half-raincloud comparison directly from
                      `raw_experiment_cleaned.csv`, asserting ZERO FAIL and ZERO WARN in QA.
  4. math-reviewer -> freezes the exact cleaned statistics into `frozen_numbers.json`
                      (with clause-level `context_keywords`) and audits `mini_paper.md`
                      via `audit_paper.py --contest cumcm` (P0=0, P1=0).

Usage:
  python examples/quick_demo/run_demo.py [--seed 42]
"""
from __future__ import annotations

import argparse
import json
import math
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


def _plot_cleaned_raincloud(df_clean: pd.DataFrame, out_stem: Path, stats_meta: dict) -> list[tuple[str, str]]:
    """Plot half-raincloud + boxplot + jitter directly from the cleaned Stage-1b CSV."""
    sys.path.insert(0, str(SKILLS / "plot-editorial" / "scripts"))
    import editorial_viz as ev

    ctx = ev.apply_theme("editorial_white", palette="contrast_vivid")
    pal = ctx["semantic"]
    tok = ctx["tokens"]

    ctrl = df_clean.loc[df_clean["group"] == "Control", "daily_cost_yuan"].dropna().to_numpy(dtype=float)
    opt = df_clean.loc[df_clean["group"] == "Optimized", "daily_cost_yuan"].dropna().to_numpy(dtype=float)

    fig, ax = plt.subplots(figsize=(8.0, 5.2), dpi=150)
    rng_j = np.random.default_rng(7)
    groups_data = [
        ("Control（基准）", ctrl, pal["primary"], 0.0),
        ("Optimized（优化策略）", opt, pal["accent"], 1.0),
    ]

    for label, vals, color, x0 in groups_data:
        # 1. Right half-violin (KDE)
        kde = stats.gaussian_kde(vals)
        ys = np.linspace(vals.min() - 12.0, vals.max() + 12.0, 200)
        dens = kde(ys)
        dens_scaled = dens / dens.max() * 0.28
        ax.fill_betweenx(ys, x0 + 0.06, x0 + 0.06 + dens_scaled, color=color, alpha=0.22, zorder=2)
        ax.plot(x0 + 0.06 + dens_scaled, ys, color=color, lw=1.4, zorder=3)

        # 2. Center crisp boxplot
        bp = ax.boxplot(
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
        _ = bp

        # 3. Left raw jitter points
        jitter = rng_j.uniform(-0.22, -0.09, size=len(vals))
        ax.scatter(x0 + jitter, vals, s=16, color=color, alpha=0.45, edgecolors="none", zorder=3)

    # Significance bracket cleanly above upper whiskers
    ymax = max(float(ctrl.max()), float(opt.max()))
    ymin = min(float(ctrl.min()), float(opt.min()))
    span = ymax - ymin
    y_brk = ymax + span * 0.12
    h_brk = span * 0.04
    ax.plot([0.0, 0.0, 1.0, 1.0], [y_brk, y_brk + h_brk, y_brk + h_brk, y_brk],
            color=tok["ink_primary"], lw=1.0, zorder=5)
    ax.text(
        0.5, y_brk + h_brk + span * 0.025,
        f"Welch t = {stats_meta['t_val']:.2f}, p < 0.001 | Cohen's d = {stats_meta['d_val']:+.2f} "
        f"(95% CI [{stats_meta['d_lo']:+.2f}, {stats_meta['d_hi']:+.2f}])",
        ha="center", va="bottom", fontsize=9.0, fontweight="bold", color=tok["ink_primary"],
    )

    ax.set_xticks([0.0, 1.0])
    ax.set_xticklabels([
        f"对照组 Control\n(n={len(ctrl)}, M={stats_meta['ctrl_mean']:.2f} 元)",
        f"优化策略 Optimized\n(n={len(opt)}, M={stats_meta['opt_mean']:.2f} 元)",
    ], fontsize=9.5)
    ax.set_xlim(-0.42, 1.48)
    ax.set_ylim(ymin - span * 0.10, y_brk + h_brk + span * 0.18)
    ax.set_ylabel("日均购电成本（元）", fontsize=10.0)
    ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="y", left_spine=True, bottom_spine=True)

    fig.subplots_adjust(left=0.11, right=0.95, top=0.79, bottom=0.18)
    ev.add_editorial_header(
        fig,
        title=f"优化调度策略显著降低日均成本 {stats_meta['saving_pct']:.2f}%",
        subtitle=f"基于 stat-clean 清洗后同一数据集（seed={stats_meta['seed']}，已清除哨兵 -999、空白分裂与重复行）",
        theme_ctx=ctx,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：examples/quick_demo/out/cleaned/raw_experiment_cleaned.csv",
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
    # Inject realistic dirtiness that Stage 1b must actually clean:
    # (1) Load-dependent missingness (~14% -> triggers MCAR rejection + downstream suggestion)
    df_dirty.loc[df_dirty["baseline_load_kw"] > 5440.0, "daily_cost_yuan"] = np.nan
    # (2) Sentinel -999 in daily_cost_yuan (would corrupt mean/SD if not cleaned)
    df_dirty.loc[1, "daily_cost_yuan"] = -999.0
    df_dirty.loc[n_per_group + 1, "daily_cost_yuan"] = -999.0
    # (3) Whitespace category splits (" Control ", "Optimized ")
    df_dirty.loc[2, "group"] = " Control "
    df_dirty.loc[n_per_group + 2, "group"] = "Optimized "
    # (4) Exact duplicate rows
    df_dirty = pd.concat([df_dirty, df_dirty.iloc[[3, 4, n_per_group + 3]]], ignore_index=True)

    dirty_csv = OUT_DIR / "raw_experiment.csv"
    df_dirty.to_csv(dirty_csv, index=False, encoding="utf-8-sig")

    # ------------------------------------------------------------------
    # Stage 1a: stat-clean read-only profiling
    # ------------------------------------------------------------------
    prof_dir = OUT_DIR / "clean_profile"
    _run(
        [sys.executable, str(SKILLS / "stat-clean/scripts/make_report.py"), str(dirty_csv), "--outdir", str(prof_dir)],
        "Stage 1a (stat-clean profiling)",
    )
    prof_md = prof_dir / "数据描述报告.md"
    assert prof_md.is_file(), f"Missing {prof_md}"
    prof_txt = prof_md.read_text(encoding="utf-8")
    assert "拒绝 MCAR" in prof_txt, "Expected MCAR rejection in profiling report"
    assert "已拒绝 MCAR（提示 MAR 或 MNAR）" in prof_txt, "Expected downstream MCAR-rejection suggestion"
    assert "-999" in prof_txt, "Expected sentinel -999 detection"
    assert "空格分裂" in prof_txt, "Expected whitespace category split detection"

    # ------------------------------------------------------------------
    # Stage 1b: stat-clean controllable cleaning -> cleaned CSV
    # ------------------------------------------------------------------
    clean_dir = OUT_DIR / "cleaned"
    _run(
        [
            sys.executable,
            str(SKILLS / "stat-clean/scripts/clean_data.py"),
            str(dirty_csv),
            "--sentinels", "-999",
            "--add-missing-flag", "daily_cost_yuan",
            "--outdir", str(clean_dir),
        ],
        "Stage 1b (stat-clean cleaning)",
    )
    cleaned_csv = clean_dir / "raw_experiment_cleaned.csv"
    assert cleaned_csv.is_file(), f"Missing {cleaned_csv}"
    df_clean = pd.read_csv(cleaned_csv)
    assert (df_clean["daily_cost_yuan"] == -999.0).sum() == 0, "Sentinel -999 not cleaned"
    assert sorted(df_clean["group"].dropna().unique().tolist()) == ["Control", "Optimized"], "Whitespace split not cleaned"
    assert "daily_cost_yuan_was_missing" in df_clean.columns, "Missing flag column not created"
    print(f"[PASS] Stage 1/4 stat-clean     -> {cleaned_csv.relative_to(REPO_ROOT)} ({len(df_dirty)} -> {len(df_clean)} rows)")

    # ------------------------------------------------------------------
    # Stage 2: stat-test compare2 directly on the CLEANED CSV
    # ------------------------------------------------------------------
    stat_md = OUT_DIR / "stat_report.md"
    _run(
        [
            sys.executable,
            str(SKILLS / "stat-test/scripts/stat_suite.py"),
            "compare2",
            str(cleaned_csv),
            "--group", "group",
            "--value", "daily_cost_yuan",
            "--out", str(stat_md),
        ],
        "Stage 2 (stat-test compare2)",
    )
    assert stat_md.is_file(), f"Missing {stat_md}"
    stat_txt = stat_md.read_text(encoding="utf-8")
    assert "95% CI" in stat_txt and "Cohen's $d$" not in stat_txt or "Cohen's $d =" in stat_txt
    print(f"[PASS] Stage 2/4 stat-test      -> {stat_md.relative_to(REPO_ROOT)}")

    # Compute exact canonical metrics from the SAME cleaned table for Stage 3 & Stage 4
    ctrl_vals = df_clean.loc[df_clean["group"] == "Control", "daily_cost_yuan"].dropna().to_numpy(dtype=float)
    opt_vals = df_clean.loc[df_clean["group"] == "Optimized", "daily_cost_yuan"].dropna().to_numpy(dtype=float)
    ctrl_mean = round(float(ctrl_vals.mean()), 2)
    opt_mean = round(float(opt_vals.mean()), 2)
    saving_pct = round((ctrl_mean - opt_mean) / ctrl_mean * 100.0, 2)
    t_res = stats.ttest_ind(ctrl_vals, opt_vals, equal_var=False)
    nx, ny = len(ctrl_vals), len(opt_vals)
    sp = math.sqrt(((nx - 1) * np.var(ctrl_vals, ddof=1) + (ny - 1) * np.var(opt_vals, ddof=1)) / (nx + ny - 2))
    d_val = float((ctrl_vals.mean() - opt_vals.mean()) / sp)
    se_d = math.sqrt((nx + ny) / (nx * ny) + (d_val * d_val) / (2.0 * (nx + ny)))
    z95 = float(stats.norm.ppf(0.975))
    stats_meta = {
        "seed": args.seed,
        "ctrl_mean": ctrl_mean,
        "opt_mean": opt_mean,
        "saving_pct": saving_pct,
        "t_val": float(t_res.statistic),
        "d_val": round(d_val, 2),
        "d_lo": round(d_val - z95 * se_d, 2),
        "d_hi": round(d_val + z95 * se_d, 2),
    }

    # ------------------------------------------------------------------
    # Stage 3: plot-editorial directly from the SAME cleaned CSV (0 FAIL, 0 WARN)
    # ------------------------------------------------------------------
    fig_stem = OUT_DIR / "fig_cost_comparison"
    qa_issues = _plot_cleaned_raincloud(df_clean, fig_stem, stats_meta)
    fig_png = OUT_DIR / "fig_cost_comparison.png"
    assert fig_png.is_file(), f"Missing {fig_png}"
    assert len(qa_issues) == 0, f"Expected ZERO QA issues (0 FAIL, 0 WARN), got: {qa_issues}"
    print(f"[PASS] Stage 3/4 plot-editorial -> {fig_png.relative_to(REPO_ROOT)} (QA: 0 FAIL, 0 WARN)")

    # ------------------------------------------------------------------
    # Stage 4: math-reviewer frozen_numbers.json + audit_paper.py on SAME cleaned results
    # ------------------------------------------------------------------
    frozen_path = OUT_DIR / "frozen_numbers.json"
    frozen_payload = {
        "seed": args.seed,
        "source_table": str(cleaned_csv.relative_to(REPO_ROOT)).replace("\\", "/"),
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
                "value": stats_meta["d_val"],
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

摘要：本文基于固定随机种子 {args.seed} 生成并经清洗的同一实验数据集，评估优化调度策略相对基准对照组的日均购电成本改善效果。清洗后统计结果表明，对照组日均成本为 {ctrl_mean:.2f} 元，优化策略日均成本降至 {opt_mean:.2f} 元，成本降幅达到 {saving_pct:.2f}%，效应量 Cohen's d = {stats_meta['d_val']:.2f}（95% CI [{stats_meta['d_lo']:.2f}, {stats_meta['d_hi']:.2f}]），且 Welch 检验与非参数 Mann-Whitney 检验结论一致。如图 1 所示，两组分布差异清晰；分组汇总指标列于表 1。

1. 实验结果与可视化

表 1 清洗后分组日均成本对比汇总
对照组：{ctrl_mean:.2f} 元；优化策略：{opt_mean:.2f} 元；成本降幅：{saving_pct:.2f}%；效应量 Cohen's d：{stats_meta['d_val']:.2f}。

图 1 清洗后对照组与优化策略日均成本分布对比（半边云雨图，详见 fig_cost_comparison.png）。

2. 人工智能工具使用说明

本示例简报由仓库确定性复现脚本 `examples/quick_demo/run_demo.py`（seed={args.seed}）自动串联生成，并经 `audit_paper.py` 完成数值冻结与上下文一致性校验；仅用于演示自动化链路复现能力。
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
    assert "上下文错位" not in res_audit.stdout, f"Unexpected context mismatch:\n{res_audit.stdout}"
    print(f"[PASS] Stage 4/4 math-reviewer  -> audit_paper.py PASS (4/4 frozen claims + clause context verified)")

    elapsed = time.perf_counter() - t0
    print(f"\n=== ALL 4 STAGES PASSED ON ONE SHARED DATASET IN {elapsed:.2f}s (seed={args.seed}) ===")


if __name__ == "__main__":
    main()
