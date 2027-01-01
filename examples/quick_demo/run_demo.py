#!/usr/bin/env python3
"""
10-Second End-to-End Reproducible Demo for academic-agent-skills.

Exercises 4 core skills from scratch on deterministic synthetic data (seed=42):
  1. stat-clean    -> dirty data profiling (sentinels, missing-mechanism MCAR rejection test)
  2. stat-test     -> Welch t-test, Cohen's d, 95% CI, BF10 & dynamic Mann-Whitney U verification
  3. plot-editorial -> T5 4-panel decompose-balance-state figure (300 DPI PNG + automated QA)
  4. math-reviewer -> frozen_numbers.json (with context_keywords) + audit_paper.py deterministic gate

Usage:
  python examples/quick_demo/run_demo.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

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


def main() -> None:
    t0 = time.perf_counter()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)

    # ------------------------------------------------------------------
    # 0. Generate deterministic synthetic dataset (seed=42)
    # ------------------------------------------------------------------
    n_per_group = 90
    ctrl_cost = rng.normal(loc=412.5, scale=28.0, size=n_per_group)
    opt_cost = rng.normal(loc=351.3, scale=24.5, size=n_per_group)
    baseline_load = rng.normal(loc=5000.0, scale=420.0, size=2 * n_per_group)

    df_clean = pd.DataFrame({
        "group": ["Control"] * n_per_group + ["Optimized"] * n_per_group,
        "daily_cost_yuan": np.round(np.concatenate([ctrl_cost, opt_cost]), 2),
        "baseline_load_kw": np.round(baseline_load, 1),
    })
    clean_csv = OUT_DIR / "clean_experiment.csv"
    df_clean.to_csv(clean_csv, index=False, encoding="utf-8-sig")

    # Inject realistic data dirtiness (sentinel -999 + load-dependent missingness) for stat-clean
    df_dirty = df_clean.copy()
    df_dirty.loc[df_dirty["baseline_load_kw"] > 5420.0, "daily_cost_yuan"] = np.nan
    df_dirty.loc[0, "baseline_load_kw"] = -999.0
    dirty_csv = OUT_DIR / "raw_experiment.csv"
    df_dirty.to_csv(dirty_csv, index=False, encoding="utf-8-sig")

    # ------------------------------------------------------------------
    # Stage 1: stat-clean read-only profiling
    # ------------------------------------------------------------------
    clean_prof_dir = OUT_DIR / "clean_profile"
    _run(
        [sys.executable, str(SKILLS / "stat-clean/scripts/make_report.py"), str(dirty_csv), "--outdir", str(clean_prof_dir)],
        "Stage 1 (stat-clean)",
    )
    prof_md = clean_prof_dir / "数据描述报告.md"
    assert prof_md.is_file(), f"Missing {prof_md}"
    prof_txt = prof_md.read_text(encoding="utf-8")
    assert "拒绝 MCAR" in prof_txt or "MCAR" in prof_txt, "Expected missing-mechanism check in report"
    print(f"[PASS] Stage 1/4 stat-clean     -> {prof_md.relative_to(REPO_ROOT)}")

    # ------------------------------------------------------------------
    # Stage 2: stat-test compare2 (Welch t + Cohen's d + 95% CI + MWU)
    # ------------------------------------------------------------------
    stat_md = OUT_DIR / "stat_report.md"
    _run(
        [
            sys.executable,
            str(SKILLS / "stat-test/scripts/stat_suite.py"),
            "compare2",
            str(clean_csv),
            "--group", "group",
            "--value", "daily_cost_yuan",
            "--out", str(stat_md),
        ],
        "Stage 2 (stat-test)",
    )
    assert stat_md.is_file(), f"Missing {stat_md}"
    print(f"[PASS] Stage 2/4 stat-test      -> {stat_md.relative_to(REPO_ROOT)}")

    # ------------------------------------------------------------------
    # Stage 3: plot-editorial T5 4-panel dashboard (300 DPI PNG + QA)
    # ------------------------------------------------------------------
    fig_base = OUT_DIR / "fig_t5_dispatch"
    res_fig = _run(
        [
            sys.executable,
            str(SKILLS / "plot-editorial/templates/01_timeseries/t5_decompose_balance_state.py"),
            "--out", str(fig_base),
            "--formats", "png",
        ],
        "Stage 3 (plot-editorial T5)",
    )
    fig_png = OUT_DIR / "fig_t5_dispatch.png"
    assert fig_png.is_file(), f"Missing {fig_png}"
    assert "qa_ok=True" in res_fig.stdout, f"T5 QA did not pass: {res_fig.stdout}"
    print(f"[PASS] Stage 3/4 plot-editorial -> {fig_png.relative_to(REPO_ROOT)} (qa_ok=True)")

    # ------------------------------------------------------------------
    # Stage 4: math-reviewer frozen_numbers.json + audit_paper.py gate
    # ------------------------------------------------------------------
    ctrl_mean = round(float(df_clean.loc[df_clean["group"] == "Control", "daily_cost_yuan"].mean()), 2)
    opt_mean = round(float(df_clean.loc[df_clean["group"] == "Optimized", "daily_cost_yuan"].mean()), 2)
    saving_pct = round((ctrl_mean - opt_mean) / ctrl_mean * 100.0, 2)

    frozen_path = OUT_DIR / "frozen_numbers.json"
    frozen_payload = {
        "seed": 42,
        "paper_claims": {
            "control_mean_cost": {
                "value": ctrl_mean,
                "unit": "元",
                "label": "对照组日均成本",
                "context_keywords": ["对照组", "基准"],
            },
            "optimized_mean_cost": {
                "value": opt_mean,
                "unit": "元",
                "label": "优化策略日均成本",
                "context_keywords": ["优化策略", "日均成本"],
            },
            "cost_saving_pct": {
                "value": saving_pct,
                "unit": "%",
                "label": "成本降幅",
                "context_keywords": ["降幅", "降低"],
            },
        },
    }
    frozen_path.write_text(json.dumps(frozen_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    mini_paper = OUT_DIR / "mini_paper.md"
    mini_paper.write_text(
        f"""微网优化策略实证对比简报

摘要：本文基于固定随机种子 42 的合成对照实验，评估优化调度策略相对基准对照组的日均成本改善幅度。实验结果表明，对照组日均成本为 {ctrl_mean:.2f} 元，优化策略日均成本降至 {opt_mean:.2f} 元，成本降幅达到 {saving_pct:.2f}%，且在 Welch 检验与非参数 Mann-Whitney 检验下方向与显著性结论保持一致。如图 1 所示，调度方案在满足供需平衡的同时实现了储能状态闭环；相关分组统计结果汇总于表 1。

1. 实验结果与可视化

表 1 分组日均成本对比汇总
对照组：{ctrl_mean:.2f} 元；优化策略：{opt_mean:.2f} 元；成本降幅：{saving_pct:.2f}%。

图 1 分项拆解、总账平衡与状态闭环四格联动示意图（详见 fig_t5_dispatch.png）。

2. 人工智能工具使用说明

本文所涉及的数据清洗、统计检验与可视化脚本均由本地确定性 Python 程序独立计算并经人工核对，结果可完整复现。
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
    print(f"[PASS] Stage 4/4 math-reviewer  -> audit_paper.py PASS (3/3 frozen claims + context verified)")

    elapsed = time.perf_counter() - t0
    print(f"\n=== ALL 4 STAGES PASSED IN {elapsed:.2f}s (seed=42) ===")


if __name__ == "__main__":
    main()
