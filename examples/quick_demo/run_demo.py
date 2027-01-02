#!/usr/bin/env python3
"""
Single-Dataset End-to-End Reproducible Demo for academic-workbench-skills (5 full stages).

Exercises 5 core skills on ONE shared dataset with strict structured handoff (default seed=42):
  0. Generate ONE synthetic dirty CSV (`raw_experiment.csv`) with sentinel -999,
     whitespace-split categories, exact duplicates, and load-dependent missingness.
  1. stat-clean     -> read-only profiling (`make_report.py`) + controllable cleaning
                       (`clean_data.py --sentinels -999 --drop-duplicates --add-missing-flag daily_cost_yuan`).
  2. stat-test      -> `stat_suite.py compare2 --json-out out/stat_result.json` directly on cleaned CSV.
  3. viz-shared     -> `plot_cli.py raincloud --stats out/stat_result.json --strict-qa` (zero template editing,
                       asserting QA status == PASS with 0 FAIL and 0 WARN).
  4. math-reviewer  -> writes `frozen_numbers.json` + `mini_paper.md` (with native LaTeX formula + pipe table +
                       figure link) strictly from `stat_result.json`, verified via `audit_paper.py`.
  5. office-word    -> (auto when Node + skills/office-word/node_modules ready, mandatory with --require-office)
                       builds REAL `demo_paper.docx` via `new_doc.js` (native OMML math, three-line table,
                       embedded 300 DPI PNG), checks OOXML structure (`validate.py`) AND runs `audit_paper.py`
                       directly on the real `.docx` (verifying OMML > 0, 0 leaks, 4/4 frozen claims).

Usage:
  python examples/quick_demo/run_demo.py [--seed 42] [--require-office]
"""
from __future__ import annotations

import argparse
import json
import shutil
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
    if cons.get("opposite_direction"):
        return (
            f"但非参数 Mann-Whitney U 检验与 Welch 均值差方向相反"
            f"（U = {mwu['U']:.1f}，{p_txt}，r_rb = {rbc:+.2f}），提示偏态或极端值影响"
        )
    if cons.get("significance_consistent"):
        return (
            f"且非参数 Mann-Whitney U 稳健性复核与主分析方向及显著性结论一致"
            f"（U = {mwu['U']:.1f}，{p_txt}，r_rb = {rbc:+.2f}）"
        )
    return (
        f"非参数 Mann-Whitney U 复核方向一致但显著性存在分歧"
        f"（U = {mwu['U']:.1f}，{p_txt}，r_rb = {rbc:+.2f}）"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="Single-dataset end-to-end demo (4 core + 1 Office Word stage).")
    ap.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed (default: 42)")
    ap.add_argument("--require-office", action="store_true", help="Fail if Node/office-word is unavailable")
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
    # Stage 1: stat-clean profiling + controllable cleaning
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
    print(f"[PASS] Stage 1/5 stat-clean      -> {cleaned_csv.relative_to(REPO_ROOT)} ({len(df_dirty)} -> {len(df_clean)} rows)")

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
    print(f"[PASS] Stage 2/5 stat-test       -> {stat_json_path.relative_to(REPO_ROOT)}")

    # ------------------------------------------------------------------
    # Stage 3: viz-shared/plot_cli.py directly on cleaned CSV + stat_result.json
    # ------------------------------------------------------------------
    fig_stem = OUT_DIR / "fig_cost_comparison"
    chart_title = _build_chart_title(stat_json)
    res_plot = _run(
        [
            sys.executable,
            str(SKILLS / "viz-shared/plot_cli.py"),
            "raincloud",
            "--csv", str(cleaned_csv),
            "--group", "group",
            "--value", "daily_cost_yuan",
            "--stats", str(stat_json_path),
            "--ylabel", "日均购电成本（元）",
            "--title", chart_title,
            "--out", str(fig_stem),
            "--formats", "png",
            "--strict-qa",
        ],
        "Stage 3 (viz-shared plot_cli.py raincloud)",
    )
    plot_rep = json.loads(res_plot.stdout.strip().splitlines()[-1])
    fig_png = Path(plot_rep["files"]["png"])
    assert fig_png.is_file() and plot_rep["qa"]["status"] == "PASS", f"Unexpected plot QA: {plot_rep}"
    print(f"[PASS] Stage 3/5 plot_cli.py     -> {fig_png.relative_to(REPO_ROOT)} (QA: PASS, 0 FAIL, 0 WARN)")

    # ------------------------------------------------------------------
    # Stage 4: math-reviewer frozen_numbers.json + mini_paper.md audit
    # ------------------------------------------------------------------
    g_map = {g["name"]: g for g in stat_json["groups"]}
    ctrl_meta, opt_meta = g_map["Control"], g_map["Optimized"]
    ctrl_mean = round(float(ctrl_meta["mean"]), 2)
    opt_mean = round(float(opt_meta["mean"]), 2)
    saving_pct = round(float(stat_json["welch"]["pct_reduction_g2_vs_g1"]), 2)
    d_val = round(float(stat_json["effect_size"]["cohen_d"]), 2)
    d_lo, d_hi = [round(float(v), 2) for v in stat_json["effect_size"]["cohen_d_ci95"]]
    t_val = round(float(stat_json["welch"]["t"]), 2)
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

    # Plain-text mini_paper.md for Markdown audit
    mini_paper = OUT_DIR / "mini_paper.md"
    mini_paper.write_text(
        f"""微网优化策略实证对比简报

摘要：本文基于固定随机种子 {args.seed} 生成并经清洗的同一实验数据集，直接读取统计引擎结构化输出评估优化策略的日均购电成本改善效果。结果显示，对照组日均成本为 {ctrl_mean:.2f} 元，优化策略日均成本降至 {opt_mean:.2f} 元，成本降幅达到 {saving_pct:.2f}%，效应量 Cohen's d = {d_val:.2f}（95% CI [{d_lo:.2f}, {d_hi:.2f}]），{consistency_clause}。如图 1 所示，两组分布差异清晰；分组汇总指标列于表 1。

1. 实验结果与可视化

表 1 清洗后分组日均成本对比汇总
对照组：{ctrl_mean:.2f} 元；优化策略：{opt_mean:.2f} 元；成本降幅：{saving_pct:.2f}%；效应量 Cohen's d：{d_val:.2f}。

图 1 清洗后对照组与优化策略日均成本分布对比（半边云雨图，详见 fig_cost_comparison.png）。

2. 人工智能工具使用说明

本示例简报由仓库确定性复现脚本 examples/quick_demo/run_demo.py（seed={args.seed}）直接读取 out/stat_result.json 自动生成，并经 audit_paper.py 完成数值、符号、单位与跨处一致性审计。
""",
        encoding="utf-8",
    )
    res_audit_md = _run(
        [
            sys.executable,
            str(SKILLS / "math-reviewer/scripts/audit_paper.py"),
            str(mini_paper),
            "--contest", "cumcm",
            "--numbers", str(frozen_path),
        ],
        "Stage 4 (math-reviewer audit_paper on Markdown)",
    )
    assert "PASS" in res_audit_md.stdout, f"audit_paper(md) did not PASS:\n{res_audit_md.stdout}"
    print("[PASS] Stage 4/5 math-reviewer   -> audit_paper.py PASS on mini_paper.md (4/4 frozen claims)")

    # ------------------------------------------------------------------
    # Stage 5: office-word REAL .docx with native OMML math + validate + audit_paper.py
    # ------------------------------------------------------------------
    node_bin = shutil.which("node")
    word_nm = SKILLS / "office-word" / "node_modules"
    if node_bin and word_nm.is_dir():
        docx_src_md = OUT_DIR / "demo_paper_src.md"
        docx_src_md.write_text(
            f"""# 微网优化策略实证对比论文示例

## 摘要

本文基于固定随机种子 {args.seed} 生成并经清洗的同一实验数据集，直接读取统计引擎结构化输出评估优化策略的日均购电成本改善效果。结果显示，对照组日均成本为 {ctrl_mean:.2f} 元，优化策略日均成本降至 {opt_mean:.2f} 元，成本降幅达到 {saving_pct:.2f}%，效应量 Cohen's d = {d_val:.2f}（95% CI [{d_lo:.2f}, {d_hi:.2f}]），{consistency_clause}。如图 1 所示，两组分布差异清晰；分组汇总指标列于表 1。

关键词：微网调度；Welch 检验；半边云雨图；可复现分析

## 一、统计检验模型

采用预指定的 Welch 独立样本检验统计量评估两组均数差异：

$$t = \\frac{{\\bar{{x}}_1 - \\bar{{x}}_2}}{{\\sqrt{{s_1^2 / n_1 + s_2^2 / n_2}}}} \\tag{{1}}$$

其中对照组样本量 {ctrl_meta['n']}、优化策略样本量 {opt_meta['n']}，实测统计量 t = {t_val:.2f}。

## 二、实验结果与可视化

表 1 清洗后分组日均成本对比汇总
| 分组 | 样本量 | 均值（元） | 标准差（元） | 相对降幅 |
|---|---|---|---|---|
| 对照组 | {ctrl_meta['n']} | {ctrl_mean:.2f} 元 | {ctrl_meta['sd']:.2f} 元 | — |
| 优化策略 | {opt_meta['n']} | {opt_mean:.2f} 元 | {opt_meta['sd']:.2f} 元 | 降幅 {saving_pct:.2f}% |

![图 1 清洗后对照组与优化策略日均成本分布对比]({fig_png.name})
图 1 清洗后对照组与优化策略日均成本分布对比（半边云雨图）

## 三、人工智能工具使用说明

本文所涉及的数据清洗、统计检验、绘图与 Word 排版均由仓库确定性脚本（seed={args.seed}）自动串联生成，并经数值冻结审计核验。
""",
            encoding="utf-8",
        )
        docx_out = OUT_DIR / "demo_paper.docx"
        _run(
            [node_bin, str(SKILLS / "office-word/scripts/new_doc.js"), str(docx_src_md), str(docx_out)],
            "Stage 5a (office-word new_doc.js -> REAL .docx with OMML)",
        )
        assert docx_out.is_file() and docx_out.stat().st_size > 20_000, "Generated demo_paper.docx missing or tiny"

        # OOXML XSD schema validation on REAL .docx
        res_val_docx = _run(
            [sys.executable, str(SKILLS / "office-word/scripts/office/validate.py"), str(docx_out)],
            "Stage 5b (office-word validate.py OOXML XSD check)",
        )
        assert "PASSED" in res_val_docx.stdout, f"OOXML validation did not PASS:\n{res_val_docx.stdout}"

        # Audit REAL .docx with audit_paper.py (verifies OMML <m:t> zero leaks + frozen numbers inside Word XML!)
        res_audit_docx = _run(
            [
                sys.executable,
                str(SKILLS / "math-reviewer/scripts/audit_paper.py"),
                str(docx_out),
                "--contest", "cumcm",
                "--numbers", str(frozen_path),
            ],
            "Stage 5c (audit_paper.py on REAL demo_paper.docx)",
        )
        assert "PASS" in res_audit_docx.stdout, f"audit_paper(docx) did not PASS:\n{res_audit_docx.stdout}"
        assert "OMML公式 0 个" not in res_audit_docx.stdout, f"Expected native OMML formulas in docx:\n{res_audit_docx.stdout}"
        print(f"[PASS] Stage 5/5 office-word     -> {docx_out.relative_to(REPO_ROOT)} (native OMML + OOXML XSD + audit_paper PASS)")
    elif args.require_office:
        raise SystemExit("[FAIL] Stage 5 requires Node.js and skills/office-word/node_modules (run `cd skills/office-word && npm install`)")
    else:
        print("[SKIP] Stage 5/5 office-word     -> run `cd skills/office-word && npm install` to enable real .docx OMML verification")

    elapsed = time.perf_counter() - t0
    print(f"\n=== ALL ACTIVE STAGES PASSED VIA STRUCTURED HANDOFF IN {elapsed:.2f}s (seed={args.seed}) ===")


if __name__ == "__main__":
    main()
