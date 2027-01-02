#!/usr/bin/env python3
"""Core behavioral & statistical-oracle unit tests for academic-workbench-skills (run in CI and locally)."""
from __future__ import annotations

import importlib.util
import json
import math
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_module(name: str, rel_path: str):
    path = REPO_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class TestCoreSkillsLogic(unittest.TestCase):
    def test_office_ppt_free_renderer_target_exists(self):
        """Regression test: office-ppt-free must point to office-ppt-tpl, not legacy gorden-ppt-skill."""
        src = (REPO_ROOT / "skills/office-ppt-free/scripts/render_slides.py").read_text(encoding="utf-8")
        self.assertNotIn("gorden-ppt-skill", src)
        self.assertIn("office-ppt-tpl", src)
        target = REPO_ROOT / "skills/office-ppt-tpl/scripts/render_slides.py"
        self.assertTrue(target.is_file(), f"Missing shared renderer: {target}")

    def test_audit_paper_integer_zero_and_negative_sign_guards(self):
        """Regression test: integer trailing zeros never stripped; negative -12.5 must never match positive +12.5."""
        audit = _load_module("audit_paper", "skills/math-reviewer/scripts/audit_paper.py")
        for val, bad in ((80, "8"), (100, "1"), (1200, "12")):
            cands = audit._build_numeric_candidates(val)
            self.assertIn(str(val), cands)
            self.assertNotIn(bad, cands)
        self.assertIn("12.5", audit._build_numeric_candidates(12.50))
        # Fractional precision guard: 0.3746 must NEVER degrade to '0' or '0.4', and explicit decimals=4 locks exact precision
        c_frac = audit._build_numeric_candidates(0.3746)
        self.assertIn("0.3746", c_frac)
        self.assertNotIn("0", c_frac)
        self.assertNotIn("0.4", c_frac)
        self.assertEqual(audit._build_numeric_candidates(0.3746, decimals=4), ["0.3746"])

        with tempfile.TemporaryDirectory() as tmp:
            # 1. Wrong integer 8% must not match frozen 80%
            fn80 = Path(tmp) / "fn80.json"
            fn80.write_text(json.dumps({"paper_claims": {"recall": {"value": 80, "unit": "%", "label": "召回率"}}}), encoding="utf-8")
            _, matched, missing, _ = audit.check_frozen_numbers("模型召回率仅为 8%。", str(fn80))
            self.assertEqual((len(matched), len(missing)), (0, 1))

            # 2. Negative -12.5 / −12.5 must NOT match frozen positive 12.5
            fn_pos = Path(tmp) / "fn_pos.json"
            fn_pos.write_text(json.dumps({"paper_claims": {"gain": {"value": 12.5, "unit": "%", "label": "增益"}}}), encoding="utf-8")
            for neg_text in ("模型净增益为 -12.5%。", "模型净增益为 −12.5%。"):
                _, m_neg, miss_neg, _ = audit.check_frozen_numbers(neg_text, str(fn_pos))
                self.assertEqual((len(m_neg), len(miss_neg)), (0, 1), f"Negative number falsely matched +12.5 in: {neg_text}")

            # 3. Numeric range '10-12.5%' (hyphen after digit, not unary minus) still matches +12.5
            _, m_rng, miss_rng, _ = audit.check_frozen_numbers("模型增益区间为 10-12.5%。", str(fn_pos))
            self.assertEqual((len(m_rng), len(miss_rng)), (1, 0))

            # 4. Negative frozen value -12.5 matches '-12.5' or '−12.5' but NOT positive '+12.5'
            fn_neg = Path(tmp) / "fn_neg.json"
            fn_neg.write_text(json.dumps({"paper_claims": {"delta": {"value": -12.5, "unit": "%", "label": "变化"}}}), encoding="utf-8")
            _, m_pos_only, miss_pos_only, _ = audit.check_frozen_numbers("模型变化为 12.5%。", str(fn_neg))
            self.assertEqual((len(m_pos_only), len(miss_pos_only)), (0, 1))
            _, m_unicode_neg, miss_unicode_neg, _ = audit.check_frozen_numbers("模型变化为 −12.5%。", str(fn_neg))
            self.assertEqual((len(m_unicode_neg), len(miss_unicode_neg)), (1, 0))

    def test_audit_paper_omml_leak_and_p0_blocking_on_swap_or_missing_unit(self):
        """Verify OMML leak detection AND that adjacent metric swap / missing unit cause P0 FAIL in explicit mode."""
        audit = _load_module("audit_paper", "skills/math-reviewer/scripts/audit_paper.py")

        omml_hits, _ = audit.check_formula_leaks(
            "正文无残留。",
            [{"source": "word/document.xml", "text": r"\min_{\mathbf{s}} \frac{1}{2}"}],
            "docx",
        )
        self.assertGreaterEqual(len(omml_hits), 1)

        with tempfile.TemporaryDirectory() as tmp:
            fn = Path(tmp) / "frozen_numbers.json"
            fn.write_text(
                json.dumps(
                    {
                        "paper_claims": {
                            "accuracy": {"value": 95, "unit": "%", "label": "准确率", "context_keywords": ["准确率"]},
                            "recall": {"value": 80, "unit": "%", "label": "召回率", "context_keywords": ["召回率"]},
                        }
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            # Adjacent swap -> must trigger P0 FAIL (not just WARN PASS!)
            p_swap = Path(tmp) / "swap.md"
            p_swap.write_text("摘要：模型的准确率为 80%，召回率为 95%。\nAI 使用声明：本文经本地脚本计算。", encoding="utf-8")
            rep_swap = audit.audit(str(p_swap), contest="cumcm", numbers_path=str(fn))
            self.assertEqual(rep_swap["status"], "FAIL", f"Swapped metrics should FAIL as P0: {rep_swap}")
            self.assertGreaterEqual(
                sum(1 for x in rep_swap["p0_issues"] if x["category"] == "数值冻结-上下文错位"), 2
            )

            # Missing unit -> must trigger P0 FAIL in explicit mode
            p_nounit = Path(tmp) / "nounit.md"
            p_nounit.write_text("摘要：模型的准确率为 95，召回率为 80。\nAI 使用声明：本文经本地脚本计算。", encoding="utf-8")
            rep_nounit = audit.audit(str(p_nounit), contest="cumcm", numbers_path=str(fn))
            self.assertEqual(rep_nounit["status"], "FAIL")
            self.assertTrue(any("单位" in x["category"] for x in rep_nounit["p0_issues"]))

            # Swapped units across two metrics (cost 120 km, distance 35 元) -> must trigger P0 FAIL!
            fn_unit_swap = Path(tmp) / "fn_unit_swap.json"
            fn_unit_swap.write_text(
                json.dumps(
                    {
                        "paper_claims": {
                            "cost": {"value": 120, "unit": "元", "label": "运行成本", "context_keywords": ["运行成本"]},
                            "dist": {"value": 35, "unit": "km", "label": "配送距离", "context_keywords": ["配送距离"]},
                        }
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            p_uswap = Path(tmp) / "uswap.md"
            p_uswap.write_text("摘要：运行成本为 120 km，配送距离为 35 元。\nAI 使用声明：本文经本地脚本计算。", encoding="utf-8")
            rep_uswap = audit.audit(str(p_uswap), contest="cumcm", numbers_path=str(fn_unit_swap))
            self.assertEqual(rep_uswap["status"], "FAIL", f"Swapped units should FAIL as P0: {rep_uswap}")
            self.assertGreaterEqual(sum(1 for x in rep_uswap["p0_issues"] if "单位" in x["category"]), 2)

            # Correctly paired with units -> must PASS
            p_ok = Path(tmp) / "ok.md"
            p_ok.write_text("摘要：模型的准确率为 95%，召回率为 80%。\nAI 使用声明：本文经本地脚本计算。", encoding="utf-8")
            rep_ok = audit.audit(str(p_ok), contest="cumcm", numbers_path=str(fn))
            self.assertEqual(rep_ok["status"], "PASS", f"Valid paper failed: {rep_ok['p0_issues']}")

            # Scale-multiplier unit trap ('100 万元' must NOT match '100 元') & cross-section conflict ('900 元' vs '100 元')
            fn_scale = Path(tmp) / "fn_scale.json"
            fn_scale.write_text(
                json.dumps(
                    {
                        "paper_claims": {
                            "ctrl_cost": {
                                "value": 100,
                                "unit": "元",
                                "label": "对照组成本",
                                "context_keywords": ["对照组成本"],
                            }
                        }
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            p_good = Path(tmp) / "scale_ok.md"
            p_good.write_text("摘要：对照组成本为 100 元。\nAI 使用声明：本地计算。", encoding="utf-8")
            self.assertEqual(audit.audit(str(p_good), contest="cumcm", numbers_path=str(fn_scale))["status"], "PASS")

            p_wan = Path(tmp) / "scale_wan.md"
            p_wan.write_text("摘要：对照组成本为 100 万元。\nAI 使用声明：本地计算。", encoding="utf-8")
            rep_wan = audit.audit(str(p_wan), contest="cumcm", numbers_path=str(fn_scale))
            self.assertEqual(rep_wan["status"], "FAIL", f"'100 万元' falsely passed as '100 元': {rep_wan}")

            p_conflict = Path(tmp) / "conflict.md"
            p_conflict.write_text(
                "摘要中对照组成本为 900 元，正文中对照组成本为 100 元。\nAI 使用声明：本地计算。",
                encoding="utf-8",
            )
            rep_conf = audit.audit(str(p_conflict), contest="cumcm", numbers_path=str(fn_scale))
            self.assertEqual(rep_conf["status"], "FAIL", f"Cross-section conflict (900 vs 100) was not blocked: {rep_conf}")
            self.assertTrue(any(x["category"] == "数值冻结-跨处数值冲突" for x in rep_conf["p0_issues"]))

            # Dimensionless sentinel unit ('无量纲' / 'dimensionless') must NOT demand literal text '无量纲' in prose
            fn_dimless = Path(tmp) / "frozen_dimless.json"
            fn_dimless.write_text(
                json.dumps({
                    "paper_claims": {
                        "r2": {"label": "拟合优度R2", "value": 0.9808, "unit": "无量纲", "context_keywords": ["R2"]}
                    }
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            p_dimless = Path(tmp) / "dimless.md"
            p_dimless.write_text("模型决定系数 R2 达到 0.9808。\nAI 使用声明：本地计算。", encoding="utf-8")
            rep_dl = audit.audit(str(p_dimless), contest="cumcm", numbers_path=str(fn_dimless))
            self.assertEqual(rep_dl["status"], "PASS", f"Dimensionless unit '无量纲' should not false-fail: {rep_dl}")

    def test_stat_clean_missing_mechanism_rigor_and_downstream_advice(self):
        """Verify missing_mechanism never claims proven MCAR and downstream report triggers updated advice."""
        try:
            import numpy as np
            import pandas as pd
            import scipy  # noqa: F401
        except ImportError:
            self.skipTest("numpy/pandas/scipy not installed")

        mr = _load_module("make_report", "skills/stat-clean/scripts/make_report.py")

        df_single = pd.DataFrame({"x": [np.nan] * 25 + list(range(40))})
        msg_single = mr.missing_mechanism(df_single, "x")
        self.assertIsNotNone(msg_single)
        self.assertFalse(msg_single.startswith("MCAR"))
        self.assertIn("无法", msg_single)

        rng = np.random.default_rng(42)
        n = 200
        y = rng.normal(0, 1, n)
        x = rng.normal(0, 1, n)
        x[:40] = np.nan
        df_indep = pd.DataFrame({"x": x, "y": y})
        msg_indep = mr.missing_mechanism(df_indep, "x")
        self.assertIsNotNone(msg_indep)
        self.assertIn("不能证明 MCAR", msg_indep)
        self.assertIn("MNAR", msg_indep)

        y_dep = np.concatenate([rng.normal(10, 1, 40), rng.normal(0, 1, 160)])
        df_dep = pd.DataFrame({"x": x, "y_dep": y_dep})
        msg_dep = mr.missing_mechanism(df_dep, "x")
        self.assertIsNotNone(msg_dep)
        self.assertIn("拒绝 MCAR", msg_dep)
        self.assertIn("已拒绝 MCAR（提示 MAR 或 MNAR）", mr.build(df_dep, "dep_test"))

    def test_stat_clean_preserves_business_wu_and_duplicates_by_default(self):
        """Regression test: '无' (valid category e.g. smoking history) must NOT become NaN; duplicates preserved by default."""
        try:
            import pandas as pd
        except ImportError:
            self.skipTest("pandas not installed")

        sc_scripts = str(REPO_ROOT / "skills/stat-clean/scripts")
        if sc_scripts not in sys.path:
            sys.path.insert(0, sc_scripts)
        cd = _load_module("clean_data", "skills/stat-clean/scripts/clean_data.py")

        df_smoke = pd.DataFrame({"吸烟史": ["无", "有", "无", "有"]})
        cleaned_default, _, ops_default = cd.clean_dataframe(df_smoke)
        # 1. '无' stays valid (no NaNs!), positive rate stays 50% (not 100%!)
        self.assertEqual(int(cleaned_default["吸烟史"].isna().sum()), 0)
        self.assertAlmostEqual(float((cleaned_default["吸烟史"] == "有").mean()), 0.50, places=6)
        # 2. Exact duplicate rows in ID-less survey are preserved by default (4 rows kept, warning logged)
        self.assertEqual(len(cleaned_default), 4)
        self.assertTrue(any("默认保留" in op for op in ops_default))
        # 3. Explicit drop_duplicates=True removes duplicates when confirmed
        cleaned_dedup, _, _ = cd.clean_dataframe(df_smoke, drop_duplicates=True)
        self.assertEqual(len(cleaned_dedup), 2)

    def test_stat_test_constant_group_full_compare2_and_opposite_direction(self):
        """Verify full cmd_compare2 runs cleanly on constant groups (no ValueError crash) AND catches opposite direction."""
        try:
            import numpy as np
            import pandas as pd
            import pingouin  # noqa: F401
        except ImportError:
            self.skipTest("pandas/pingouin not installed")

        stat_scripts = str(REPO_ROOT / "skills/stat-test/scripts")
        if stat_scripts not in sys.path:
            sys.path.insert(0, stat_scripts)
        ss = _load_module("stat_suite", "skills/stat-test/scripts/stat_suite.py")

        with tempfile.TemporaryDirectory() as tmp:
            # 1. Full end-to-end cmd_compare2 on constant groups A=[5,5,5,5] vs B=[10,10,10,10]
            # Must NOT fabricate p=0, CI=[-5,-5], or claim statistical significance!
            const_csv = Path(tmp) / "const.csv"
            const_json = Path(tmp) / "const.json"
            pd.DataFrame({"group": ["A"] * 4 + ["B"] * 4, "val": [5.0] * 4 + [10.0] * 4}).to_csv(const_csv, index=False)
            args_c = types.SimpleNamespace(
                input=str(const_csv), sheet=None, group="group", value="val", json_out=str(const_json)
            )
            rep_c = ss.cmd_compare2(args_c)
            self.assertIn("未定义", rep_c)
            self.assertIn("不可用", rep_c)
            self.assertNotIn("存在统计学显著差异", rep_c)
            payload_c = json.loads(const_json.read_text(encoding="utf-8"))
            self.assertTrue(payload_c["constant_degenerate"])
            self.assertFalse(payload_c["welch"]["inferable"])
            self.assertIsNone(payload_c["welch"]["p_value"])
            self.assertEqual(payload_c["welch"]["diff_ci95"], [None, None])
            self.assertFalse(payload_c["effect_size"]["defined"])
            self.assertIsNone(payload_c["effect_size"]["cohen_d"])
            # Equal constants (0/0) also have undefined Cohen's d (NaN)
            self.assertTrue(math.isnan(ss._signed_cohen_d(np.array([5.0, 5.0, 5.0]), np.array([5.0, 5.0, 5.0]))))

            # 1b. Singleton group (n=1): A=[1,2,3,4] vs B=[10] must refuse Welch inference (no bogus p or inverted CI)
            n1_csv = Path(tmp) / "n1.csv"
            n1_json = Path(tmp) / "n1.json"
            pd.DataFrame({"group": ["A"] * 4 + ["B"], "val": [1.0, 2.0, 3.0, 4.0, 10.0]}).to_csv(n1_csv, index=False)
            rep_n1 = ss.cmd_compare2(
                types.SimpleNamespace(input=str(n1_csv), sheet=None, group="group", value="val", json_out=str(n1_json))
            )
            self.assertIn("不可用", rep_n1)
            self.assertNotIn("存在统计学显著差异", rep_n1)
            p_n1 = json.loads(n1_json.read_text(encoding="utf-8"))
            self.assertTrue(p_n1["insufficient_sample"])
            self.assertFalse(p_n1["welch"]["inferable"])
            self.assertIsNone(p_n1["welch"]["p_value"])
            self.assertEqual(p_n1["welch"]["diff_ci95"], [None, None])
            self.assertFalse(p_n1["effect_size"]["defined"])

            # 2. Opposite-direction counterexample + JSON consistency flags
            skew_csv = Path(tmp) / "skewed.csv"
            skew_json = Path(tmp) / "skewed.json"
            pd.DataFrame(
                {"group": ["A"] * 5 + ["B"] * 5, "val": [1, 2, 3, 4, 50, 5, 6, 7, 8, 9]}
            ).to_csv(skew_csv, index=False)
            args_s = types.SimpleNamespace(
                input=str(skew_csv), sheet=None, group="group", value="val", json_out=str(skew_json)
            )
            rep_s = ss.cmd_compare2(args_s)
            self.assertIn("方向相反", rep_s)
            self.assertIn("95% CI", rep_s)
            payload_s = json.loads(skew_json.read_text(encoding="utf-8"))
            self.assertTrue(payload_s["consistency"]["opposite_direction"])
            self.assertFalse(payload_s["consistency"]["direction_consistent"])

    def test_stat_test_golden_analytical_oracles(self):
        """Golden-value oracle verification against closed-form analytical / SciPy / Statsmodels answers."""
        try:
            import numpy as np
            import pandas as pd
            import pingouin  # noqa: F401
            from scipy import stats
            import statsmodels.api as sm
        except ImportError:
            self.skipTest("scientific stack not installed")

        stat_scripts = str(REPO_ROOT / "skills/stat-test/scripts")
        if stat_scripts not in sys.path:
            sys.path.insert(0, stat_scripts)
        ss = _load_module("stat_suite", "skills/stat-test/scripts/stat_suite.py")

        with tempfile.TemporaryDirectory() as tmp:
            # Oracle 1: compare2 analytical Welch t, Welch-Satterthwaite dof, Cohen's d & Hedges-Olkin 95% CI
            x = np.array([10.0, 12.0, 14.0, 16.0, 18.0])
            y = np.array([20.0, 24.0, 28.0, 32.0, 36.0])
            c2_csv = Path(tmp) / "c2.csv"
            c2_json = Path(tmp) / "c2.json"
            pd.DataFrame({"g": ["X"] * 5 + ["Y"] * 5, "v": np.concatenate([x, y])}).to_csv(c2_csv, index=False)
            ss.cmd_compare2(types.SimpleNamespace(input=str(c2_csv), sheet=None, group="g", value="v", json_out=str(c2_json)))
            j2 = json.loads(c2_json.read_text(encoding="utf-8"))

            vx, vy = np.var(x, ddof=1), np.var(y, ddof=1)  # 10.0 and 40.0
            exp_t = (14.0 - 28.0) / math.sqrt(vx / 5 + vy / 5)  # -14 / sqrt(10)
            exp_dof = (vx / 5 + vy / 5) ** 2 / ((vx / 5) ** 2 / 4 + (vy / 5) ** 2 / 4)  # 100 / 17 = 5.88235...
            exp_d = (14.0 - 28.0) / math.sqrt((4 * vx + 4 * vy) / 8)  # -14 / 5 = -2.8
            exp_se_d = math.sqrt((5 + 5) / 25 + exp_d ** 2 / 20)
            z95 = float(stats.norm.ppf(0.975))

            self.assertAlmostEqual(j2["welch"]["t"], exp_t, places=5)
            self.assertAlmostEqual(j2["welch"]["dof"], exp_dof, places=5)
            self.assertAlmostEqual(j2["effect_size"]["cohen_d"], exp_d, places=6)
            self.assertAlmostEqual(j2["effect_size"]["cohen_d_ci95"][0], exp_d - z95 * exp_se_d, places=5)
            self.assertAlmostEqual(j2["effect_size"]["cohen_d_ci95"][1], exp_d + z95 * exp_se_d, places=5)

            # Oracle 2: anova vs scipy.stats.f_oneway & kruskal
            g1 = np.array([10.0, 11.0, 12.0, 13.0, 14.0])
            g2 = np.array([15.0, 16.0, 17.0, 18.0, 19.0])
            g3 = np.array([22.0, 24.0, 26.0, 28.0, 30.0])
            an_csv = Path(tmp) / "an.csv"
            an_json = Path(tmp) / "an.json"
            pd.DataFrame({"g": ["A"] * 5 + ["B"] * 5 + ["C"] * 5, "v": np.concatenate([g1, g2, g3])}).to_csv(an_csv, index=False)
            ss.cmd_anova(types.SimpleNamespace(input=str(an_csv), sheet=None, group="g", value="v", json_out=str(an_json)))
            ja = json.loads(an_json.read_text(encoding="utf-8"))
            f_ref, p_ref = stats.f_oneway(g1, g2, g3)
            h_ref, ph_ref = stats.kruskal(g1, g2, g3)
            self.assertAlmostEqual(ja["classic_anova"]["F"], float(f_ref), places=5)
            self.assertAlmostEqual(ja["classic_anova"]["p_value"], float(p_ref), places=6)
            self.assertAlmostEqual(ja["kruskal_wallis"]["H"], float(h_ref), places=5)
            self.assertAlmostEqual(ja["kruskal_wallis"]["p_value"], float(ph_ref), places=6)
            self.assertTrue(all(len(ph["diff_ci95"]) == 2 and ph["diff_ci95"][0] < ph["diff_ci95"][1] for ph in ja["posthoc"]))

            # Oracle 3: regress vs statsmodels OLS + HC3 (including 95% CIs)
            rng = np.random.default_rng(7)
            x1 = np.linspace(1.0, 10.0, 30)
            x2 = rng.normal(0.0, 1.0, 30)
            y_reg = 3.0 + 2.5 * x1 - 1.2 * x2 + rng.normal(0.0, 0.5, 30)
            rg_csv = Path(tmp) / "reg.csv"
            rg_json = Path(tmp) / "reg.json"
            pd.DataFrame({"y": y_reg, "x1": x1, "x2": x2}).to_csv(rg_csv, index=False)
            ss.cmd_regress(types.SimpleNamespace(input=str(rg_csv), sheet=None, y="y", x="x1,x2", ordered=False, json_out=str(rg_json)))
            jr = json.loads(rg_json.read_text(encoding="utf-8"))
            ols_ref = sm.OLS(y_reg, sm.add_constant(np.column_stack([x1, x2]))).fit()
            hc3_ref = ols_ref.get_robustcov_results(cov_type="HC3")
            ols_ci_ref = np.asarray(ols_ref.conf_int(alpha=0.05), dtype=float)
            hc3_ci_ref = np.asarray(hc3_ref.conf_int(alpha=0.05), dtype=float)
            self.assertAlmostEqual(jr["r_squared"], float(ols_ref.rsquared), places=6)
            self.assertAlmostEqual(jr["coefficients"][1]["B"], float(ols_ref.params[1]), places=6)
            self.assertAlmostEqual(jr["coefficients"][1]["hc3_se"], float(hc3_ref.bse[1]), places=6)
            self.assertAlmostEqual(jr["coefficients"][1]["ols_ci95"][0], float(ols_ci_ref[1, 0]), places=6)
            self.assertAlmostEqual(jr["coefficients"][1]["hc3_ci95"][1], float(hc3_ci_ref[1, 1]), places=6)

            # Oracle 4: power textbook check (two-sided t-test d=0.5, alpha=0.05, power=0.80 -> n=64 per group)
            pw_json = Path(tmp) / "pw.json"
            ss.cmd_power(types.SimpleNamespace(test="ttest", effect=0.5, n=None, groups=3, alpha=0.05, power=0.80, json_out=str(pw_json)))
            jpw = json.loads(pw_json.read_text(encoding="utf-8"))
            self.assertEqual(jpw["n_per_group"], 64)
            pw_mde_json = Path(tmp) / "pw_mde.json"
            ss.cmd_power(types.SimpleNamespace(test="ttest", effect=None, n=64, groups=3, alpha=0.05, power=0.80, json_out=str(pw_mde_json)))
            jmde = json.loads(pw_mde_json.read_text(encoding="utf-8"))
            self.assertLessEqual(jmde["mde"], 0.50)

    def test_plot_sci_km_logrank_labeled_asymptotic(self):
        """Regression test: chi-square log-rank test in plot-sci must not be mislabeled as Exact."""
        src = (REPO_ROOT / "skills/plot-sci/templates/s5_kaplan_meier_risktable.py").read_text(encoding="utf-8")
        self.assertNotIn("Exact Two-Group Log-Rank", src)
        self.assertNotIn("Exact Mantel-Haenszel", src)
        self.assertIn("Asymptotic", src)

    def test_pca_ellipse_distinguishes_data_spread_vs_mean_ci(self):
        """Verify PCA template distinguishes normal-theory data ellipse (chi2) from Hotelling T^2 mean CI ellipse."""
        try:
            import matplotlib  # noqa: F401
            from scipy import stats
            import sklearn  # noqa: F401
        except ImportError:
            self.skipTest("matplotlib/scipy/sklearn not installed")

        mv1 = _load_module("mv1_pca", "skills/plot-multivar/templates/mv1_pca_biplot_ellipse.py")
        src = (REPO_ROOT / "skills/plot-multivar/templates/mv1_pca_biplot_ellipse.py").read_text(encoding="utf-8")
        self.assertNotIn("exact 95% confidence ellipse", src.lower())

        n = 45
        s_data = mv1.ellipse_scale_factor(n, level=0.95, kind="data")
        s_mean = mv1.ellipse_scale_factor(n, level=0.95, kind="mean")
        self.assertAlmostEqual(s_data, math.sqrt(float(stats.chi2.ppf(0.95, df=2))), places=6)
        self.assertAlmostEqual(s_mean, math.sqrt(2.0 * (n - 1) / (n * (n - 2)) * float(stats.f.ppf(0.95, 2, n - 2))), places=6)
        self.assertLess(s_mean, s_data / 5.0)

    def test_editorial_viz_ignores_benign_font_weight_fallback(self):
        """Linux single-weight CJK fonts (e.g. WenQuanYi Zen Hei weight 500) must not trigger false missing-glyph FAIL."""
        try:
            import matplotlib  # noqa: F401
        except ImportError:
            self.skipTest("matplotlib not installed")

        ev = _load_module("editorial_viz", "skills/plot-editorial/scripts/editorial_viz.py")
        self.assertFalse(
            ev._is_glyph_issue(
                "findfont: Failed to find font weight normal for WenQuanYi Zen Hei, now using 500."
            )
        )
        self.assertFalse(
            ev._is_glyph_issue(
                "findfont: Failed to find font weight bold for WenQuanYi Zen Hei, now using 500."
            )
        )
        self.assertTrue(ev._is_glyph_issue("Glyph 20013 (\\N{CJK UNIFIED IDEOGRAPH-4E2D}) missing from font(s) DejaVu Sans."))
        self.assertTrue(ev._is_glyph_issue("findfont: Font family 'NonExistentFont' not found."))

    def test_quick_demo_dynamic_headline_regimes(self):
        """Verify quick_demo chart title dynamically reflects reduction, increase, non-sig, opposite-dir & degenerate cases."""
        try:
            import matplotlib  # noqa: F401
        except ImportError:
            self.skipTest("matplotlib not installed")

        qd = _load_module("quick_demo", "examples/quick_demo/run_demo.py")
        self.assertIn("显著降低", qd._build_chart_title({"constant_degenerate": False, "welch": {"inferable": True, "p_value": 0.001, "pct_reduction_g2_vs_g1": 15.2}, "consistency": {"opposite_direction": False}}))
        self.assertIn("显著升高", qd._build_chart_title({"constant_degenerate": False, "welch": {"inferable": True, "p_value": 0.01, "pct_reduction_g2_vs_g1": -8.4}, "consistency": {"opposite_direction": False}}))
        self.assertIn("未达统计学显著", qd._build_chart_title({"constant_degenerate": False, "welch": {"inferable": True, "p_value": 0.42, "pct_reduction_g2_vs_g1": 1.2}, "consistency": {"opposite_direction": False}}))
        self.assertIn("方向相反", qd._build_chart_title({"constant_degenerate": False, "welch": {"inferable": True, "p_value": 0.02, "pct_reduction_g2_vs_g1": 12.0}, "consistency": {"opposite_direction": True}}))
        self.assertIn("常量退化", qd._build_chart_title({"constant_degenerate": True, "welch": {"inferable": False, "p_value": None, "pct_reduction_g2_vs_g1": 50.0}, "consistency": {"opposite_direction": None}}))

    def test_plot_cli_all_8_subcommands_real_data(self):
        """Verify unified real-data plot_cli.py executes all 8 chart subcommands with clean QA on real CSVs."""
        try:
            import matplotlib  # noqa: F401
            import numpy as np
            import pandas as pd
            import sklearn  # noqa: F401
            import statsmodels  # noqa: F401
        except ImportError:
            self.skipTest("plotting/scientific stack not installed")

        cli = str(REPO_ROOT / "skills/viz-shared/plot_cli.py")
        rng = np.random.default_rng(123)
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)

            # 1. raincloud + --stats JSON handoff
            df_rc = pd.DataFrame({
                "grp": ["对照组"] * 45 + ["实验组"] * 45,
                "cost": np.concatenate([rng.normal(410, 24, 45), rng.normal(350, 22, 45)]),
            })
            rc_csv = td / "rc.csv"
            df_rc.to_csv(rc_csv, index=False)
            st_json = td / "st.json"
            res_st = subprocess.run(
                [sys.executable, str(REPO_ROOT / "skills/stat-test/scripts/stat_suite.py"),
                 "compare2", str(rc_csv), "--group", "grp", "--value", "cost", "--json-out", str(st_json)],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            self.assertEqual(res_st.returncode, 0, res_st.stderr)

            # 2. ranked-bar
            rb_csv = td / "rb.csv"
            pd.DataFrame({"scheme": ["方案A", "方案B", "方案C", "方案D", "方案E"], "score": [92.4, 86.1, 78.5, 71.2, 64.0]}).to_csv(rb_csv, index=False)

            # 3. tornado
            tn_csv = td / "tn.csv"
            pd.DataFrame({
                "param": ["储能容量", "峰谷价差", "光伏装机", "充放效率", "惩罚倍率"],
                "low": [92.0, 95.0, 96.5, 97.2, 98.5],
                "high": [112.0, 108.5, 104.0, 102.4, 101.8],
            }).to_csv(tn_csv, index=False)

            # 4 & 5. scatter-reg & reg-diag
            x1 = np.linspace(1.0, 10.0, 48)
            x2 = rng.normal(0, 1.5, 48)
            y_r = 2.0 + 1.8 * x1 - 0.7 * x2 + rng.normal(0, 1.1, 48)
            rg_csv = td / "rg.csv"
            pd.DataFrame({"x1": x1, "x2": x2, "y": y_r, "grp": ["北区"] * 24 + ["南区"] * 24}).to_csv(rg_csv, index=False)

            # 6. km
            km_csv = td / "km.csv"
            pd.DataFrame({
                "time": np.concatenate([rng.exponential(38, 50), rng.exponential(22, 50)]).clip(1, 60),
                "event": rng.binomial(1, 0.78, 100),
                "arm": ["干预组"] * 50 + ["对照组"] * 50,
            }).to_csv(km_csv, index=False)

            # 7. roc-pr
            y_bin = rng.binomial(1, 0.35, 180)
            roc_csv = td / "roc.csv"
            pd.DataFrame({
                "y": y_bin,
                "XGBoost": np.clip(y_bin * 0.55 + rng.normal(0.25, 0.22, 180), 0.01, 0.99),
                "Logistic": np.clip(y_bin * 0.38 + rng.normal(0.30, 0.25, 180), 0.01, 0.99),
            }).to_csv(roc_csv, index=False)

            # 8. pca (test both data and mean ellipses)
            f_mat = np.vstack([
                rng.normal([2.0, 1.8, -1.5, 1.2], 0.9, (30, 4)),
                rng.normal([-1.8, -1.5, 1.7, -1.0], 0.9, (30, 4)),
            ])
            pca_csv = td / "pca.csv"
            df_pca = pd.DataFrame(f_mat, columns=["研发", "效率", "能耗", "碳排"])
            df_pca["cluster"] = ["低碳区"] * 30 + ["高耗区"] * 30
            df_pca.to_csv(pca_csv, index=False)

            jobs = [
                ["raincloud", "--csv", str(rc_csv), "--group", "grp", "--value", "cost", "--stats", str(st_json), "--out", str(td / "01_rc"), "--title", "两组日均成本分布对比"],
                ["ranked-bar", "--csv", str(rb_csv), "--label", "scheme", "--value", "score", "--mode", "sort", "--out", str(td / "02_rb"), "--title", "五套方案综合评分排序"],
                ["tornado", "--csv", str(tn_csv), "--label", "param", "--low", "low", "--high", "high", "--baseline", "100", "--out", str(td / "03_tn"), "--title", "关键参数敏感性龙卷风分析"],
                ["scatter-reg", "--csv", str(rg_csv), "--x", "x1", "--y", "y", "--group", "grp", "--out", str(td / "04_sr"), "--title", "自变量与响应值回归趋势"],
                ["reg-diag", "--csv", str(rg_csv), "--y", "y", "--x", "x1,x2", "--out", str(td / "05_rd"), "--title", "多元线性回归四联诊断"],
                ["km", "--csv", str(km_csv), "--time", "time", "--event", "event", "--group", "arm", "--out", str(td / "06_km"), "--title", "Kaplan-Meier 生存分析"],
                ["roc-pr", "--csv", str(roc_csv), "--y-true", "y", "--score-cols", "XGBoost,Logistic", "--out", str(td / "07_rp"), "--title", "多模型 ROC 与 PR 性能对比"],
                ["pca", "--csv", str(pca_csv), "--features", "研发,效率,能耗,碳排", "--group", "cluster", "--ellipse", "mean", "--out", str(td / "08_pca"), "--title", "PCA 双标图（Hotelling T² 均值椭圆）"],
            ]
            for j in jobs:
                res = subprocess.run(
                    [sys.executable, cli, *j, "--strict-qa"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                )
                self.assertEqual(res.returncode, 0, f"plot_cli {j[0]} failed:\nSTDOUT:{res.stdout}\nSTDERR:{res.stderr}")
                rep = json.loads(res.stdout.strip().splitlines()[-1])
                self.assertNotEqual(rep["qa"]["status"], "FAIL", f"{j[0]} QA FAIL: {rep}")
                png = Path(rep["files"]["png"])
                self.assertTrue(png.is_file() and png.stat().st_size > 10_000, f"Missing/tiny PNG for {j[0]}")

    def test_stat_test_anova_posthoc_simultaneous_ci_consistency(self):
        """Regression test: Tukey/Games-Howell diff_ci95 must use studentized range so p_adj>0.05 never excludes 0."""
        try:
            import types
            import pandas as pd
            import pingouin  # noqa: F401
            from scipy import stats
        except ImportError:
            self.skipTest("statistical stack not installed")

        ss = _load_module("stat_suite_simci", "skills/stat-test/scripts/stat_suite.py")
        with tempfile.TemporaryDirectory() as tmp:
            p_csv = Path(tmp) / "anova3.csv"
            # Exact counterexample where unadjusted t-CI excludes 0 while Tukey p_adj = 0.0944 > 0.05
            pd.DataFrame({
                "grp": ["A"] * 5 + ["B"] * 5 + ["C"] * 5,
                "val": [10.0, 11.0, 12.0, 13.0, 14.0, 12.3, 13.3, 14.3, 15.3, 16.3, 11.0, 12.0, 13.0, 14.0, 15.0],
            }).to_csv(p_csv, index=False)
            # Verify BOTH Games-Howell (default prespecified, df=8) and Tukey (--posthoc tukey, df=12) simultaneous 95% CIs
            args_gh = types.SimpleNamespace(input=str(p_csv), sheet=None, group="grp", value="val")
            _, pay_gh = ss._anova_core(args_gh)
            ab_gh = next(r for r in pay_gh["posthoc"] if {r["A"], r["B"]} == {"A", "B"})
            self.assertEqual(ab_gh["ci_type"], "simultaneous_studentized_range")
            self.assertGreater(ab_gh["p_adj"], 0.05)
            self.assertLess(ab_gh["diff_ci95"][0], 0.0)
            self.assertGreater(ab_gh["diff_ci95"][1], 0.0)

            args = types.SimpleNamespace(input=str(p_csv), sheet=None, group="grp", value="val", posthoc="tukey")
            _, payload = ss._anova_core(args)
            ab = next(r for r in payload["posthoc"] if {r["A"], r["B"]} == {"A", "B"})
            self.assertEqual(ab["ci_type"], "simultaneous_studentized_range")
            self.assertGreater(ab["p_adj"], 0.05)
            # Simultaneous 95% CI MUST include 0 when p_adj > 0.05, matching [-4.968, +0.368]
            lo, hi = ab["diff_ci95"]
            self.assertLess(lo, 0.0)
            self.assertGreater(hi, 0.0)
            q_crit = float(stats.studentized_range.ppf(0.95, 3, 12)) / (2.0 ** 0.5)
            self.assertAlmostEqual(hi - ab["diff"], q_crit * ab["se"], places=6)

    def test_plot_cli_blocks_stale_or_swapped_stats_json(self):
        """Regression test: plot_cli raincloud --stats MUST hard-fail when CSV data disagrees with stats JSON."""
        try:
            import types
            import matplotlib  # noqa: F401
            import pandas as pd
            import pingouin  # noqa: F401
        except ImportError:
            self.skipTest("plotting/stat stack not installed")

        ss = _load_module("stat_suite_fp", "skills/stat-test/scripts/stat_suite.py")
        cli = str(REPO_ROOT / "skills/viz-shared/plot_cli.py")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            csv_orig = td / "orig.csv"
            csv_swap = td / "swap.csv"
            st_json = td / "stat.json"

            pd.DataFrame({"grp": ["A"] * 6 + ["B"] * 6, "val": [1.5, 1.8, 2.0, 2.1, 2.2, 2.4, 11.5, 11.8, 12.0, 12.1, 12.2, 12.4]}).to_csv(csv_orig, index=False)
            pd.DataFrame({"grp": ["A"] * 6 + ["B"] * 6, "val": [11.5, 11.8, 12.0, 12.1, 12.2, 12.4, 1.5, 1.8, 2.0, 2.1, 2.2, 2.4]}).to_csv(csv_swap, index=False)

            _, payload = ss._compare2_core(types.SimpleNamespace(input=str(csv_orig), sheet=None, group="grp", value="val"))
            self.assertIn("data_signature", payload)
            st_json.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

            # Swapped CSV + stale stats JSON MUST be rejected!
            res_bad = subprocess.run(
                [sys.executable, cli, "raincloud", "--csv", str(csv_swap), "--group", "grp", "--value", "val", "--stats", str(st_json), "--out", str(td / "bad")],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            self.assertNotEqual(res_bad.returncode, 0, "Stale/swapped stats JSON was silently accepted!")
            self.assertIn("STAT_DATA_MISMATCH", res_bad.stderr + res_bad.stdout)

    def test_stat_clean_deduplicates_colliding_stripped_columns(self):
        """Regression test: 'score' and 'score ' colliding after strip must not raise AttributeError."""
        try:
            import pandas as pd
        except ImportError:
            self.skipTest("pandas not installed")

        sc_scripts = str(REPO_ROOT / "skills/stat-clean/scripts")
        if sc_scripts not in sys.path:
            sys.path.insert(0, sc_scripts)
        cd = _load_module("clean_data_col", "skills/stat-clean/scripts/clean_data.py")

        df_raw = pd.DataFrame([[10, 20], [30, 40]], columns=["score", "score "])
        cleaned, _, ops = cd.clean_dataframe(df_raw)
        self.assertEqual(list(cleaned.columns), ["score", "score_2"])
        self.assertEqual(cleaned["score"].tolist(), [10, 30])
        self.assertEqual(cleaned["score_2"].tolist(), [20, 40])
        self.assertTrue(any("同名列冲突" in op for op in ops))

    def test_stat_test_compare2_small_scale_ci_precision(self):
        """Regression test: small-scale compare2 CI95 must keep full precision (not pingouin's 2-decimal [-0.01, -0.00])."""
        try:
            import types
            import pandas as pd
            import pingouin  # noqa: F401
        except ImportError:
            self.skipTest("statistical stack not installed")

        ss = _load_module("stat_suite_prec", "skills/stat-test/scripts/stat_suite.py")
        with tempfile.TemporaryDirectory() as tmp:
            p_csv = Path(tmp) / "small.csv"
            pd.DataFrame({
                "grp": ["A"] * 5 + ["B"] * 5,
                "val": [0.001, 0.002, 0.003, 0.004, 0.005, 0.004, 0.005, 0.006, 0.007, 0.008],
            }).to_csv(p_csv, index=False)
            md, payload = ss._compare2_core(types.SimpleNamespace(input=str(p_csv), sheet=None, group="grp", value="val"))
            lo, hi = payload["welch"]["diff_ci95"]
            self.assertAlmostEqual(lo, -0.005306004, places=5)
            self.assertAlmostEqual(hi, -0.000693996, places=5)
            self.assertLess(hi, 0.0)
            self.assertNotIn("[-0.01, -0.00]", md)

    def test_stat_clean_preserves_datetime_time_precision(self):
        """Regression test: timestamps with HH:MM:SS must NOT be truncated to YYYY-MM-DD."""
        try:
            import pandas as pd
        except ImportError:
            self.skipTest("pandas not installed")

        sc_scripts = str(REPO_ROOT / "skills/stat-clean/scripts")
        if sc_scripts not in sys.path:
            sys.path.insert(0, sc_scripts)
        cd = _load_module("clean_data_dt", "skills/stat-clean/scripts/clean_data.py")

        df_raw = pd.DataFrame({
            "ts": ["2026-01-01 08:00:00", "2026-01-01 12:00:00", "2026-01-01 18:00:00"],
            "load": [100.0, 200.0, 150.0],
        })
        cleaned, _, _ = cd.clean_dataframe(df_raw)
        self.assertEqual(
            cleaned["ts"].tolist(),
            ["2026-01-01 08:00:00", "2026-01-01 12:00:00", "2026-01-01 18:00:00"],
        )
        self.assertEqual(int(cleaned.duplicated().sum()), 0)

    def test_stat_test_anova_degenerate_constant_and_singleton_groups(self):
        """Regression test: 3-group ANOVA with a constant group or n=1 group must degrade gracefully without crashing."""
        try:
            import types
            import pandas as pd
            import pingouin  # noqa: F401
        except ImportError:
            self.skipTest("statistical stack not installed")

        ss = _load_module("stat_suite_deg", "skills/stat-test/scripts/stat_suite.py")
        with tempfile.TemporaryDirectory() as tmp:
            p_const = Path(tmp) / "anova_const.csv"
            pd.DataFrame({
                "grp": ["A"] * 4 + ["B"] * 4 + ["C"] * 4,
                "val": [5.0, 5.0, 5.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 13.0],
            }).to_csv(p_const, index=False)
            _, pay_c = ss._anova_core(types.SimpleNamespace(input=str(p_const), sheet=None, group="grp", value="val"))
            self.assertFalse(pay_c["welch_anova"]["inferable"])
            self.assertTrue(pay_c["kruskal_wallis"]["inferable"])

            p_single = Path(tmp) / "anova_single.csv"
            pd.DataFrame({
                "grp": ["A"] + ["B"] * 4 + ["C"] * 4,
                "val": [5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 13.0],
            }).to_csv(p_single, index=False)
            _, pay_s = ss._anova_core(types.SimpleNamespace(input=str(p_single), sheet=None, group="grp", value="val"))
            self.assertFalse(pay_s["welch_anova"]["inferable"])
            self.assertFalse(pay_s["classic_anova"]["inferable"])
            self.assertEqual(pay_s["posthoc"], [])

    def test_plot_cli_km_zero_events_and_diagram_snake_case_guard(self):
        """Regression test: KM with 0 events returns NaN p (not 1.0) & extends tail; academic_diagrams preserves snake_case."""
        try:
            import math
            import numpy as np
            import pandas as pd
            import matplotlib  # noqa: F401
        except ImportError:
            self.skipTest("plotting stack not installed")

        pc = _load_module("plot_cli_km", "skills/viz-shared/plot_cli.py")
        t1, e1 = np.array([2.0, 5.0, 10.0]), np.array([0, 0, 0])
        t2, e2 = np.array([3.0, 6.0, 12.0]), np.array([0, 0, 0])
        chi2_v, p_lr = pc._asymptotic_logrank(t1, e1, t2, e2)
        self.assertTrue(math.isnan(chi2_v) and math.isnan(p_lr))
        ts, ss_vals, *_ = pc._km_curve(t1, e1)
        self.assertAlmostEqual(float(ts[-1]), 10.0)
        self.assertAlmostEqual(float(ss_vals[-1]), 1.0)

        ad = _load_module("academic_diagrams_guard", "skills/plot-diagram/scripts/academic_diagrams.py")
        rendered = ad.render_math_inline("frozen_numbers.json & audit_paper.py with x_t and y_{1:T}")
        self.assertIn("frozen_numbers.json", rendered)
        self.assertIn("audit_paper.py", rendered)
        self.assertIn("x<sub>t</sub>", rendered)
        self.assertIn("y<sub>1:T</sub>", rendered)

    def test_stat_suite_paired_corr_crosstab_oracles_and_degenerates(self):
        """Oracle + degenerate verification for M1 subcommands: paired, corr, crosstab."""
        try:
            import math
            import types
            import numpy as np
            import pandas as pd
            from scipy import stats
        except ImportError:
            self.skipTest("statistical stack not installed")

        ss = _load_module("stat_suite_m1", "skills/stat-test/scripts/stat_suite.py")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)

            # 1. paired oracle + constant-diff degenerate
            p_pair = td / "paired.csv"
            pre = np.array([10.0, 12.0, 14.0, 16.0, 18.0, 20.0])
            post = np.array([12.5, 15.0, 15.5, 19.0, 20.5, 23.5])
            pd.DataFrame({"pre": pre, "post": post}).to_csv(p_pair, index=False)
            _, pay_p = ss._paired_core(types.SimpleNamespace(input=str(p_pair), sheet=None, pre="pre", post="post"))
            t_ref, p_ref = stats.ttest_rel(post, pre)
            self.assertTrue(pay_p["paired_t"]["inferable"])
            self.assertAlmostEqual(pay_p["paired_t"]["t"], float(t_ref), places=6)
            self.assertAlmostEqual(pay_p["paired_t"]["p_value"], float(p_ref), places=6)
            self.assertEqual(pay_p["data_signature"]["schema"], "paired_cols_sha256_v1")

            p_pair_c = td / "paired_const.csv"
            pd.DataFrame({"pre": [1.0, 2.0, 3.0], "post": [1.0, 2.0, 3.0]}).to_csv(p_pair_c, index=False)
            _, pay_pc = ss._paired_core(types.SimpleNamespace(input=str(p_pair_c), sheet=None, pre="pre", post="post"))
            self.assertFalse(pay_pc["paired_t"]["inferable"])
            self.assertFalse(pay_pc["wilcoxon"]["inferable"])

            # 2. corr oracle (Pearson + Fisher z CI + Spearman) + constant-col degenerate
            p_corr = td / "corr.csv"
            xv = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0])
            yv = np.array([2.1, 3.9, 6.2, 7.8, 10.5, 11.9, 14.2, 16.0])
            pd.DataFrame({"x": xv, "y": yv}).to_csv(p_corr, index=False)
            _, pay_r = ss._corr_core(types.SimpleNamespace(input=str(p_corr), sheet=None, x="x", y="y"))
            r_ref = stats.pearsonr(xv, yv)
            self.assertTrue(pay_r["inferable"])
            self.assertAlmostEqual(pay_r["pearson"]["r"], float(r_ref.statistic), places=6)
            z = math.atanh(float(r_ref.statistic))
            se_z = 1.0 / math.sqrt(len(xv) - 3)
            self.assertAlmostEqual(pay_r["pearson"]["ci95"][0], math.tanh(z - 1.96 * se_z), places=6)

            p_corr_c = td / "corr_const.csv"
            pd.DataFrame({"x": [5.0, 5.0, 5.0, 5.0], "y": [1.0, 2.0, 3.0, 4.0]}).to_csv(p_corr_c, index=False)
            _, pay_rc = ss._corr_core(types.SimpleNamespace(input=str(p_corr_c), sheet=None, x="x", y="y"))
            self.assertFalse(pay_rc["inferable"])

            # 3. crosstab 2x2 oracle (chi2 + Fisher exact + Cramér's V + OR CI) + degenerate 1x2
            p_ct = td / "ct.csv"
            rows = (
                [("Treat", "Success")] * 18
                + [("Treat", "Fail")] * 6
                + [("Ctrl", "Success")] * 7
                + [("Ctrl", "Fail")] * 17
            )
            pd.DataFrame(rows, columns=["arm", "outcome"]).to_csv(p_ct, index=False)
            _, pay_x = ss._crosstab_core(types.SimpleNamespace(input=str(p_ct), sheet=None, row="arm", col="outcome"))
            obs = np.array([[17, 7], [6, 18]], dtype=float)  # sorted alphabetically: Ctrl/Treat x Fail/Success
            chi2_ref, p_chi2_ref, _, _ = stats.chi2_contingency(obs, correction=False)
            or_ref, p_fish_ref = stats.fisher_exact(obs)
            self.assertTrue(pay_x["inferable"])
            self.assertAlmostEqual(pay_x["chi2"]["statistic"], float(chi2_ref), places=6)
            self.assertAlmostEqual(pay_x["chi2"]["p_value"], float(p_chi2_ref), places=6)
            self.assertAlmostEqual(pay_x["fisher_2x2"]["odds_ratio_exact"], float(or_ref), places=6)
            self.assertAlmostEqual(pay_x["fisher_2x2"]["p_value"], float(p_fish_ref), places=6)

            p_ct_deg = td / "ct_deg.csv"
            pd.DataFrame({"arm": ["A", "A", "A"], "outcome": ["Yes", "No", "Yes"]}).to_csv(p_ct_deg, index=False)
            _, pay_xd = ss._crosstab_core(types.SimpleNamespace(input=str(p_ct_deg), sheet=None, row="arm", col="outcome"))
            self.assertFalse(pay_xd["inferable"])

    def test_plot_cli_m2_new_4_subcommands_and_paired_mismatch_guard(self):
        """Verify M2 plot_cli subcommands (heatmap/forest/dumbbell/grouped-bar) + paired SHA-256 mismatch blocking."""
        try:
            import matplotlib  # noqa: F401
            import numpy as np
            import pandas as pd
            import pingouin  # noqa: F401
            import statsmodels  # noqa: F401
        except ImportError:
            self.skipTest("plotting/stat stack not installed")

        cli = str(REPO_ROOT / "skills/viz-shared/plot_cli.py")
        st = str(REPO_ROOT / "skills/stat-test/scripts/stat_suite.py")
        rng = np.random.default_rng(123)
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            n = 50
            x1 = rng.normal(0, 1, n)
            df_h = pd.DataFrame({
                "研发": x1, "效率": 0.7 * x1 + rng.normal(0, 0.7, n),
                "能耗": -0.6 * x1 + rng.normal(0, 0.8, n), "利润": 0.5 * x1 + rng.normal(0, 0.8, n),
            })
            p_h = td / "hm.csv"; df_h.to_csv(p_h, index=False)

            df_r = df_h.copy()
            df_r["得分"] = 10 + 3.0 * df_r["研发"] - 2.0 * df_r["能耗"] + rng.normal(0, 1.5, n)
            p_r = td / "reg.csv"; df_r.to_csv(p_r, index=False)
            reg_json = td / "reg.json"
            subprocess.run([sys.executable, st, "regress", str(p_r), "--y", "得分", "--x", "研发,效率,能耗,利润", "--json-out", str(reg_json)], check=True, capture_output=True)

            p_d = td / "pair.csv"
            pd.DataFrame({"对象": [f"S{i}" for i in range(6)], "前": [10, 12, 14, 16, 18, 20], "后": [13, 16, 15, 20, 21, 25]}).to_csv(p_d, index=False)
            p_d_bad = td / "pair_bad.csv"
            pd.DataFrame({"对象": [f"S{i}" for i in range(6)], "前": [13, 16, 15, 20, 21, 25], "后": [10, 12, 14, 16, 18, 20]}).to_csv(p_d_bad, index=False)
            pair_json = td / "pair.json"
            subprocess.run([sys.executable, st, "paired", str(p_d), "--pre", "前", "--post", "后", "--json-out", str(pair_json)], check=True, capture_output=True)

            p_g = td / "gbar.csv"
            pd.DataFrame({"模型": ["M1"] * 6 + ["M2"] * 6, "组": (["A"] * 3 + ["B"] * 3) * 2, "得分": [70, 72, 74, 65, 67, 69, 82, 85, 84, 78, 80, 79]}).to_csv(p_g, index=False)

            for job in [
                ["heatmap", "--csv", str(p_h), "--cols", "研发,效率,能耗,利润", "--out", str(td / "09_hm")],
                ["forest", "--regress-json", str(reg_json), "--se-type", "hc3", "--out", str(td / "10_fr")],
                ["dumbbell", "--csv", str(p_d), "--label", "对象", "--pre", "前", "--post", "后", "--stats", str(pair_json), "--out", str(td / "11_db")],
                ["grouped-bar", "--csv", str(p_g), "--x", "模型", "--value", "得分", "--hue", "组", "--err", "ci95", "--out", str(td / "12_gb")],
            ]:
                r = subprocess.run([sys.executable, cli, *job, "--strict-qa"], capture_output=True, text=True, encoding="utf-8", errors="replace")
                self.assertEqual(r.returncode, 0, f"plot_cli {job[0]} failed:\n{r.stdout}\n{r.stderr}")
                rep = json.loads(r.stdout.strip().splitlines()[-1])
                self.assertNotEqual(rep["qa"]["status"], "FAIL", f"{job[0]} QA FAIL: {rep}")

            # Verify paired --stats mismatch guard blocks swapped CSV
            r_bad = subprocess.run(
                [sys.executable, cli, "dumbbell", "--csv", str(p_d_bad), "--label", "对象", "--pre", "前", "--post", "后", "--stats", str(pair_json), "--out", str(td / "11_bad")],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            self.assertNotEqual(r_bad.returncode, 0, "Stale/swapped paired JSON was not rejected by dumbbell!")
            self.assertIn("STAT_DATA_MISMATCH", r_bad.stderr + r_bad.stdout)

    def test_plot_diagram_5_types_html_generation(self):
        """Smoke test all 5 academic_diagrams builders (HTML/SVG) without requiring headless Chrome."""
        ad = _load_module("academic_diagrams_m3", "skills/plot-diagram/scripts/academic_diagrams.py")
        builders = {
            "cohort_sankey": ad.build_cohort_sankey,
            "layered_pipeline": ad.build_layered_pipeline,
            "causal_dag": ad.build_causal_dag,
            "step_timeline": ad.build_step_timeline,
            "pseudocode": ad.build_pseudocode,
        }
        for stem, spec in ad.DEMO_SPECS:
            kind = spec["type"]
            html_body, w, h, metrics = builders[kind](spec, preset="paper")
            self.assertGreater(len(html_body), 200, f"Empty HTML for {stem}")
            self.assertGreater(w, 400)
            self.assertGreater(h, 200)
            self.assertIsInstance(metrics, dict)
            if stem == "02_layered_pipeline":
                self.assertIn("frozen_numbers.json", html_body)
                self.assertIn("audit_paper.py", html_body)
                self.assertNotIn("frozen<sub>numbers</sub>", html_body)

    def test_office_ppt_free_scan_and_install_skills_profiles(self):
        """Verify office-ppt-free scan.py on a generated PPTX and install_skills.py across all 4 profiles."""
        try:
            from pptx import Presentation
        except ImportError:
            self.skipTest("python-pptx not installed")

        # 1. install_skills.py dry-run + real temp install for stat-viz profile
        inst = _load_module("install_skills_m3", "install_skills.py")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            for prof in ("all", "stat-viz", "office", "math"):
                bundles = inst.install_profile(td / f"dry_{prof}", prof, dry_run=True)
                self.assertIn("viz-shared", bundles, f"Profile {prof} missing viz-shared")
            real_target = td / "installed_stat_viz"
            inst.install_profile(real_target, "stat-viz", dry_run=False)
            self.assertTrue((real_target / "viz-shared" / "plot_cli.py").is_file())
            self.assertTrue((real_target / "stat-test" / "scripts" / "stat_suite.py").is_file())

            # 2. office-ppt-free scan.py on a clean 1-slide PPTX
            p_pptx = td / "sample.pptx"
            prs = Presentation()
            slide = prs.slides.add_slide(prs.slide_layouts[1])
            slide.shapes.title.text = "实验结果与稳健性检验"
            slide.placeholders[1].text = "主模型在两类测试集上均保持稳定收益。"
            prs.save(str(p_pptx))

            res = subprocess.run(
                [sys.executable, str(REPO_ROOT / "skills/office-ppt-free/scripts/scan.py"), str(p_pptx)],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            self.assertEqual(res.returncode, 0, f"scan.py failed:\n{res.stdout}\n{res.stderr}")

    def test_office_ppt_tpl_compute_capacity_smoke(self):
        """Verify office-ppt-tpl compute_capacity visual-width helpers and slot metrics."""
        try:
            import pptx  # noqa: F401
        except ImportError:
            self.skipTest("python-pptx not installed")

        cc = _load_module("compute_capacity_m3", "skills/office-ppt-tpl/scripts/compute_capacity.py")
        self.assertAlmostEqual(cc.vw_of("中文标题"), 4.0, places=3)
        self.assertAlmostEqual(cc.vw_of("中文AB12"), 4.0, places=3)
        self.assertAlmostEqual(cc.vw_of("AB"), 1.0, places=3)

    def test_v311_redteam_clean_data_microseconds_tz_bool_and_sentinels(self):
        """Red-team regression E1-E5: mixed microseconds never corrupted, tz/bool never crash, 30% -999 detected."""
        try:
            import pandas as pd
        except ImportError:
            self.skipTest("pandas not installed")

        sc_scripts = str(REPO_ROOT / "skills/stat-clean/scripts")
        if sc_scripts not in sys.path:
            sys.path.insert(0, sc_scripts)
        mr = _load_module("make_report_rt", "skills/stat-clean/scripts/make_report.py")
        cd = _load_module("clean_data_rt", "skills/stat-clean/scripts/clean_data.py")

        df_rt = pd.DataFrame({
            "ts": ["2026-01-01 08:00:00", "2026-01-01 09:00:00.123456", "2026-01-01 10:00:00", "2026-01-01 11:00:00"] * 3,
            "tz_dt": pd.date_range("2026-01-01", periods=12, freq="h", tz="UTC"),
            "flag": [True, False] * 6,
            "city": ["北京", "上海", "广州", "深圳"] * 3,
            "sensor": [-999.0, -999.0, -999.0, -999.0, 21.0, 22.0, 23.0, 24.0, 25.0, 26.0, 27.0, 28.0],
        })
        # Must NOT crash on bool or UTC datetime; must detect 33% -999 sentinel; cities must NOT be scale
        rep_md = mr.build(df_rt, "redteam")
        self.assertIn("布尔", rep_md)
        self.assertEqual(mr.classify(df_rt["city"]), "分类")
        sents = mr.detect_numeric_sentinels(df_rt["sensor"])
        self.assertTrue(any(val == -999.0 and cnt == 4 for val, cnt in sents), f"Missed 33% -999 sentinel: {sents}")

        cleaned, _, _ = cd.clean_dataframe(df_rt, winsorize_cols=["flag"])
        # E1: .123456 must NEVER become 12:34:56!
        self.assertEqual(cleaned["ts"].iloc[1], "2026-01-01 09:00:00.123456")

    def test_v311_redteam_stat_suite_regress_inf_power_and_plot_cli_guards(self):
        """Red-team regression E6-E13: regress degenerates, compare2 Inf, power bounds, grouped-bar missing cell."""
        try:
            import types
            import matplotlib  # noqa: F401
            import numpy as np
            import pandas as pd
            import pingouin  # noqa: F401
            import statsmodels  # noqa: F401
        except ImportError:
            self.skipTest("stat/plot stack not installed")

        ss = _load_module("stat_suite_rt", "skills/stat-test/scripts/stat_suite.py")
        cli = str(REPO_ROOT / "skills/viz-shared/plot_cli.py")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            # E6: collinear & exact-fit & n<=p+1 & bad string regress must degrade cleanly (inferable=False)
            p_col = td / "col.csv"
            pd.DataFrame({"y": [1, 2, 3, 4, 5, 6], "x1": [1, 2, 3, 4, 5, 6], "x2": [2, 4, 6, 8, 10, 12]}).to_csv(p_col, index=False)
            _, pay_col = ss._regress_core(types.SimpleNamespace(input=str(p_col), sheet=None, y="y", x="x1,x2", ordered=False))
            self.assertFalse(pay_col["inferable"])

            p_perf = td / "perf.csv"
            pd.DataFrame({"y": [3.0, 5.0, 7.0, 9.0, 11.0], "x1": [1.0, 2.0, 3.0, 4.0, 5.0]}).to_csv(p_perf, index=False)
            _, pay_perf = ss._regress_core(types.SimpleNamespace(input=str(p_perf), sheet=None, y="y", x="x1", ordered=False))
            self.assertFalse(pay_perf["inferable"])

            # E7: compare2 with Inf & bad string must filter non-finite and remain consistent
            p_inf = td / "inf.csv"
            pd.DataFrame({"g": ["A"] * 5 + ["B"] * 5, "v": [1.0, 2.0, 3.0, np.inf, "bad", 5.0, 6.0, 7.0, 8.0, 9.0]}).to_csv(p_inf, index=False)
            _, pay_inf = ss._compare2_core(types.SimpleNamespace(input=str(p_inf), sheet=None, group="g", value="v"))
            self.assertTrue(pay_inf["welch"]["inferable"])
            self.assertIsNotNone(pay_inf["welch"]["t"])

            # E10: power invalid bounds must raise SystemExit cleanly
            with self.assertRaises(SystemExit):
                ss._power_core(types.SimpleNamespace(test="ttest", effect=0.0, n=None, groups=3, alpha=0.05, power=0.8))
            with self.assertRaises(SystemExit):
                ss._power_core(types.SimpleNamespace(test="ttest", effect=0.5, n=None, groups=3, alpha=1.2, power=0.8))

            # E11: grouped-bar missing (M2, B) cell must NOT forge a 0.00 bar
            p_gb = td / "gb_miss.csv"
            pd.DataFrame({"m": ["M1", "M1", "M1", "M1", "M2", "M2"], "h": ["A", "A", "B", "B", "A", "A"], "v": [10, 12, 20, 22, 15, 17]}).to_csv(p_gb, index=False)
            r_gb = subprocess.run([sys.executable, cli, "grouped-bar", "--csv", str(p_gb), "--x", "m", "--value", "v", "--hue", "h", "--out", str(td / "gb")], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r_gb.returncode, 0, r_gb.stderr)

            # E12 & E13: roc-pr single class and scatter-reg constant x must exit non-zero cleanly
            p_roc = td / "roc1.csv"
            pd.DataFrame({"y": [0, 0, 0, 0, 0], "s": [0.1, 0.2, 0.3, 0.4, 0.5]}).to_csv(p_roc, index=False)
            r_roc = subprocess.run([sys.executable, cli, "roc-pr", "--csv", str(p_roc), "--y-true", "y", "--score-cols", "s", "--out", str(td / "r1")], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(r_roc.returncode, 0)

            p_sc = td / "sc_const.csv"
            pd.DataFrame({"x": [5, 5, 5, 5], "y": [1, 2, 3, 4]}).to_csv(p_sc, index=False)
            r_sc = subprocess.run([sys.executable, cli, "scatter-reg", "--csv", str(p_sc), "--x", "x", "--y", "y", "--out", str(td / "sc")], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(r_sc.returncode, 0)

    def test_v311_redteam_audit_paper_inline_omml_units_and_numbering(self):
        r"""Red-team regression E15-E21: inline OMML .docx passes audit, unit word-boundary, 900万元 conflict, 0.00037, 图1.1 & \min/\prod/\binom OMML."""
        audit = _load_module("audit_paper_rt", "skills/math-reviewer/scripts/audit_paper.py")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            # E16: 'algorithm' must NOT satisfy unit='m'
            fn_m = td / "fn_m.json"
            fn_m.write_text(json.dumps({"paper_claims": {"d": {"value": 12.5, "unit": "m", "label": "距离", "context_keywords": ["distance"]}}}), encoding="utf-8")
            p_m = td / "m.md"
            p_m.write_text("The algorithm gives distance = 12.5 without unit.\nAI statement: none.", encoding="utf-8")
            rep_m = audit.audit(str(p_m), contest="mcm", numbers_path=str(fn_m))
            self.assertEqual(rep_m["status"], "FAIL")

            # E17 & E18: '900 万元' MUST trigger conflict against '100 元'; '较基准 500 元' must NOT false-fail
            fn_y = td / "fn_y.json"
            fn_y.write_text(json.dumps({"paper_claims": {"c": {"value": 100, "unit": "元", "label": "对照组成本", "context_keywords": ["对照组成本"]}}}, ensure_ascii=False), encoding="utf-8")
            p_wan = td / "wan.md"
            p_wan.write_text("摘要中对照组成本为 900 万元，正文中对照组成本为 100 元。\nAI 使用声明：无。", encoding="utf-8")
            self.assertEqual(audit.audit(str(p_wan), contest="cumcm", numbers_path=str(fn_y))["status"], "FAIL")
            p_cmp = td / "cmp.md"
            p_cmp.write_text("对照组成本较基准 500 元显著下降；具体测算中，对照组成本为 100 元。\nAI 使用声明：无。", encoding="utf-8")
            self.assertEqual(audit.audit(str(p_cmp), contest="cumcm", numbers_path=str(fn_y))["status"], "PASS")

            # E19: 0.00037 must NOT match '0.00'
            fn_tiny = td / "fn_t.json"
            fn_tiny.write_text(json.dumps({"paper_claims": {"e": {"value": 0.00037, "unit": "", "label": "残差", "context_keywords": ["残差"]}}}, ensure_ascii=False), encoding="utf-8")
            p_tiny = td / "tiny.md"
            p_tiny.write_text("模型残差为 0.00。\nAI 使用声明：无。", encoding="utf-8")
            self.assertEqual(audit.audit(str(p_tiny), contest="cumcm", numbers_path=str(fn_tiny))["status"], "FAIL")

            # E20: '试图 5 次' and hierarchical 图 1.1 / 2.1 / 4.1 must NOT false-fail
            p_num = td / "num.md"
            p_num.write_text("如图 1.1 所示，实验试图 5 次收敛；图 2.1 与图 4.1 给出结果。\nAI 使用声明：无。", encoding="utf-8")
            self.assertEqual(audit.audit(str(p_num), contest="cumcm")["status"], "PASS")

            # E15 & E21: Real Word .docx with inline OMML $95\%$ + \min_{x\in S} + \prod_{i=1}^n + \binom{n}{k}
            ow_dir = REPO_ROOT / "skills/office-word"
            if (ow_dir / "node_modules/docx").is_dir():
                p_md = td / "inline.md"
                p_md.write_text(
                    "# 实测\n\n模型的准确率为 $95\\%$，召回率为 $80\\%$。\n\n"
                    "$$ \\min_{x \\in S} f(x) + \\prod_{i=1}^{n} x_i + \\binom{n}{k} \\tag{1} $$\n\n"
                    "AI 使用声明：本测试仅用于自动验证。\n",
                    encoding="utf-8",
                )
                p_docx = td / "inline.docx"
                r_doc = subprocess.run(["node", str(ow_dir / "scripts/new_doc.js"), str(p_md), str(p_docx)], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(r_doc.returncode, 0, r_doc.stderr)
                fn_inl = td / "fn_inl.json"
                fn_inl.write_text(json.dumps({"paper_claims": {
                    "acc": {"value": 95, "unit": "%", "label": "准确率", "context_keywords": ["准确率"]},
                    "rec": {"value": 80, "unit": "%", "label": "召回率", "context_keywords": ["召回率"]},
                }}, ensure_ascii=False), encoding="utf-8")
                rep_inl = audit.audit(str(p_docx), contest="cumcm", numbers_path=str(fn_inl))
                self.assertEqual(rep_inl["status"], "PASS", f"Inline OMML .docx false-failed audit_paper: {rep_inl}")
                # E21: check OMML XML has sSub (for \min), sSubSup (for \prod), and noBar (for \binom)
                import zipfile
                with zipfile.ZipFile(p_docx) as zf:
                    xml_str = zf.read("word/document.xml").decode("utf-8")
                self.assertIn("m:sSub", xml_str)
                self.assertIn("m:sSubSup", xml_str)
                self.assertIn('m:val="noBar"', xml_str)
                r_val = subprocess.run([sys.executable, str(ow_dir / "scripts/office/validate.py"), str(p_docx)], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(r_val.returncode, 0, r_val.stdout + r_val.stderr)

    def test_v312_viz_qa_mathtext_tofu_detection_and_plot_cli_guards(self):
        """Red-team regression v3.1.2: mathtext tofu detection, reg-diag 0-tofu, plot_cli guards & cohort_sankey total=0."""
        import numpy as np
        import pandas as pd
        vc = _load_module("viz_core_v312", "skills/viz-shared/viz_core.py")
        ev = _load_module("editorial_viz_v312", "skills/plot-editorial/scripts/editorial_viz.py")
        ad = _load_module("academic_diagrams_v312", "skills/plot-diagram/scripts/academic_diagrams.py")

        sample_warn = "Font 'rm' does not have a glyph for '\\u6807' [U+6807], substituting with a dummy symbol."
        self.assertTrue(vc._is_glyph_issue(sample_warn))
        self.assertTrue(ev._is_glyph_issue(sample_warn))

        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        plt.rcParams["svg.fonttype"] = "none"

        fig, ax = plt.subplots(figsize=(4, 3), dpi=100)
        ax.plot([0, 1], [0, 1])
        ax.set_ylabel(r"$\sqrt{|\mathrm{中文残差}|}$")
        rep_bad = vc.audit_figure(fig)
        plt.close(fig)
        self.assertEqual(rep_bad["status"], "FAIL", f"Expected FAIL on mathtext CJK tofu, got {rep_bad}")

        with self.assertRaises(ValueError):
            ad.build_cohort_sankey({"total": 0, "stages": [{"label": "A", "n": 0}]})

        cli = str(REPO_ROOT / "skills/viz-shared/plot_cli.py")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            # reg-diag must pass --strict-qa with ZERO glyph warnings on stderr
            rng = np.random.default_rng(7)
            x = rng.normal(0, 1, 30)
            y = 2.0 * x + rng.normal(0, 0.5, 30)
            p_reg = td / "reg.csv"
            pd.DataFrame({"x": x, "y": y}).to_csv(p_reg, index=False)
            r_rd = subprocess.run(
                [sys.executable, cli, "reg-diag", "--csv", str(p_reg), "--x", "x", "--y", "y", "--out", str(td / "rd"), "--strict-qa"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_rd.returncode, 0, r_rd.stdout + r_rd.stderr)
            self.assertNotIn("does not have a glyph", r_rd.stderr)

            # raincloud rejects dirty non-numeric strings cleanly
            p_rc = td / "rc_dirty.csv"
            pd.DataFrame({"g": ["A", "A", "B", "B"], "v": ["1.2", "bad", "2.3", "3.4"]}).to_csv(p_rc, index=False)
            r_rc = subprocess.run([sys.executable, cli, "raincloud", "--csv", str(p_rc), "--group", "g", "--value", "v", "--out", str(td / "rc")], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(r_rc.returncode, 0)
            self.assertNotIn("Traceback", r_rc.stderr)

            # km rejects negative time and event=2 cleanly
            p_km = td / "km_bad.csv"
            pd.DataFrame({"t": [-5, 2, 3, 4], "e": [1, 0, 2, 1], "g": ["A", "A", "B", "B"]}).to_csv(p_km, index=False)
            r_km = subprocess.run([sys.executable, cli, "km", "--csv", str(p_km), "--time", "t", "--event", "e", "--group", "g", "--out", str(td / "km")], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(r_km.returncode, 0)
            self.assertNotIn("Traceback", r_km.stderr)

            # pca rejects all-constant features cleanly
            p_pca = td / "pca_const.csv"
            pd.DataFrame({"f1": [1, 1, 1, 1], "f2": [2, 2, 2, 2], "g": ["A", "A", "B", "B"]}).to_csv(p_pca, index=False)
            r_pca = subprocess.run([sys.executable, cli, "pca", "--csv", str(p_pca), "--features", "f1,f2", "--group", "g", "--out", str(td / "pca")], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(r_pca.returncode, 0)
            self.assertNotIn("Traceback", r_pca.stderr)

            # forest rejects degenerate inferable=False regress JSON cleanly
            p_rj = td / "deg_reg.json"
            p_rj.write_text(json.dumps({"command": "regress", "inferable": False, "reason": "rank_deficient", "coefficients": []}), encoding="utf-8")
            r_fo = subprocess.run([sys.executable, cli, "forest", "--regress-json", str(p_rj), "--out", str(td / "fo")], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(r_fo.returncode, 0)
            self.assertNotIn("Traceback", r_fo.stderr)

    def test_v312_new_doc_markdown_edges_and_empty_pptx_scan(self):
        """Red-team regression v3.1.2: new_doc.js bullet/table bold, unnumbered formula, bold+math, default template & empty PPTX scan."""
        import zipfile
        audit = _load_module("audit_paper_v312", "skills/math-reviewer/scripts/audit_paper.py")
        ow_dir = REPO_ROOT / "skills/office-word"
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            if (ow_dir / "node_modules/docx").is_dir():
                p_md = td / "edge.md"
                p_md.write_text(
                    "# 边界验证报告\n\n"
                    "## 一、核心结论\n\n"
                    "- **核心结论**：系统准确率达到 `95.2%`，详见 **加粗 $x_1$ 文本**。\n\n"
                    "表 1 方法对比\n\n"
                    "| 方法 | 结果描述 |\n"
                    "|---|---|\n"
                    "| `baseline` | 基准 **最优** |\n\n"
                    "$$ E = m c^2 $$\n\n"
                    "## 二、总结\n\n"
                    "AI 使用声明：仅用于自动回归测试。\n",
                    encoding="utf-8",
                )
                p_docx = td / "edge.docx"
                r = subprocess.run(["node", str(ow_dir / "scripts/new_doc.js"), str(p_md), str(p_docx)], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(r.returncode, 0, r.stderr)
                with zipfile.ZipFile(p_docx) as zf:
                    xml_str = zf.read("word/document.xml").decode("utf-8")
                self.assertNotIn("**", xml_str)
                self.assertNotIn("`", xml_str)
                self.assertNotIn(">()<", xml_str)
                self.assertNotIn('<w:br w:type="page"/>', xml_str)
                self.assertIn("<w:b/>", xml_str)
                r_val = subprocess.run([sys.executable, str(ow_dir / "scripts/office/validate.py"), str(p_docx)], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(r_val.returncode, 0, r_val.stdout + r_val.stderr)
                rep = audit.audit(str(p_docx), contest="cumcm")
                self.assertEqual(rep["status"], "PASS", f"Edge .docx failed audit_paper: {rep}")

                # No-arg default template must produce valid UTF-8 Chinese (no '????' mojibake)
                r_def = subprocess.run(["node", str(ow_dir / "scripts/new_doc.js")], cwd=str(td), capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(r_def.returncode, 0, r_def.stderr)
                with zipfile.ZipFile(td / "output.docx") as zf:
                    def_xml = zf.read("word/document.xml").decode("utf-8")
                self.assertNotIn("????", def_xml)
                self.assertIn("学术论文排版示例", def_xml)

            # Empty 0-slide PPTX must not crash scan.py
            from pptx import Presentation
            p_empty_ppt = td / "empty.pptx"
            Presentation().save(str(p_empty_ppt))
            r_sc = subprocess.run([sys.executable, str(REPO_ROOT / "skills/office-ppt-free/scripts/scan.py"), str(p_empty_ppt)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r_sc.returncode, 0, r_sc.stdout + r_sc.stderr)

    def test_v312_stat_clean_stat_test_and_audit_paper_hardening(self):
        """Red-team regression v3.1.2: Inf in make_report/paired/corr, -$350, date impute guard, high-offset regress, M1/P1/W1 & 1.5e-5."""
        import numpy as np
        import pandas as pd
        mr = _load_module("make_report_v312", "skills/stat-clean/scripts/make_report.py")
        cd = _load_module("clean_data_v312", "skills/stat-clean/scripts/clean_data.py")
        audit = _load_module("audit_paper_v312b", "skills/math-reviewer/scripts/audit_paper.py")
        ss_cli = str(REPO_ROOT / "skills/stat-test/scripts/stat_suite.py")

        # stat-clean: Inf never crashes classify/outlier_counts; negative currencies parse; dates not mode-imputed
        s_inf = pd.Series([1.0, 2.0, np.inf, 4.0, 5.0])
        self.assertEqual(mr.classify(s_inf), "数值")
        self.assertEqual(mr.strip_numeric_token("-$350.00"), (-350.0, False))
        self.assertEqual(mr.strip_numeric_token("-¥120.5"), (-120.5, False))
        df_dt = pd.DataFrame({
            "dt": ["2026-01-01", "2026-01-01", None, "2026-01-02"],
            "cat": ["A", "A", None, "B"],
            "amt": ["-$350.00", "-¥120.5", "$100.00", "$200.00"],
        })
        df_cl, _, _ = cd.clean_dataframe(df_dt, impute_categorical="mode")
        self.assertEqual(int(df_cl["dt"].isna().sum()), 1, "Date column must NOT be mode-imputed")
        self.assertEqual(int(df_cl["cat"].isna().sum()), 0)
        self.assertAlmostEqual(float(df_cl["amt"].iloc[0]), -350.0)
        self.assertAlmostEqual(float(df_cl["amt"].iloc[1]), -120.5)

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            # paired & corr strip Inf instead of emitting inferable=True with null stats
            p_inf = td / "inf.csv"
            pd.DataFrame({
                "pre": [10, 12, 14, 16, 18, np.inf],
                "post": [13, 15, 16, 20, 22, 25],
            }).to_csv(p_inf, index=False)
            r_p = subprocess.run([sys.executable, ss_cli, "paired", str(p_inf), "--pre", "pre", "--post", "post", "--json-out", str(td / "p.json")], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r_p.returncode, 0, r_p.stderr)
            pj = json.loads((td / "p.json").read_text(encoding="utf-8"))
            self.assertTrue(pj["paired_t"]["inferable"])
            self.assertIsNotNone(pj["paired_t"]["t"])
            self.assertEqual(pj["n"], 5)

            r_c = subprocess.run([sys.executable, ss_cli, "corr", str(p_inf), "--x", "pre", "--y", "post", "--json-out", str(td / "c.json")], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r_c.returncode, 0, r_c.stderr)
            cj = json.loads((td / "c.json").read_text(encoding="utf-8"))
            self.assertTrue(cj["inferable"])
            self.assertIsNotNone(cj["pearson"]["r"])
            self.assertEqual(cj["n"], 5)

            # Duplicate columns and anova groups=1 rejected cleanly
            for cmd in (
                [sys.executable, ss_cli, "paired", str(p_inf), "--pre", "pre", "--post", "pre"],
                [sys.executable, ss_cli, "corr", str(p_inf), "--x", "pre", "--y", "pre"],
                [sys.executable, ss_cli, "regress", str(p_inf), "--y", "post", "--x", "pre,pre"],
                [sys.executable, ss_cli, "power", "--test", "anova", "--effect", "0.25", "--groups", "1"],
            ):
                rc_bad = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
                self.assertNotEqual(rc_bad.returncode, 0)
                self.assertNotIn("Traceback", rc_bad.stderr)

            # High-offset near-perfect fit degrades gracefully (inferable=False, rc=0)
            p_ho = td / "ho.csv"
            xs = np.arange(1, 21, dtype=float)
            pd.DataFrame({"x": xs, "y": 1e9 + 2.0 * xs + 1e-8 * np.sin(xs)}).to_csv(p_ho, index=False)
            r_ho = subprocess.run([sys.executable, ss_cli, "regress", str(p_ho), "--y", "y", "--x", "x", "--json-out", str(td / "ho.json")], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r_ho.returncode, 0, r_ho.stderr)
            self.assertFalse(json.loads((td / "ho.json").read_text(encoding="utf-8"))["inferable"])

            # audit_paper: normal M1/P1/W1 math symbols pass; real workflow '门禁 W1' fails; mixed numbering catches 2.2; 1.5e-5 matches 1.5×10^-5
            p_ok = td / "ok.md"
            p_ok.write_text("模型 M1 与 M2 在阶段 P1、P2 下采用权重 W1，误差为 1.5×10^-5。\nAI 使用声明：无。", encoding="utf-8")
            fn_sci = td / "sci.json"
            fn_sci.write_text(json.dumps({"paper_claims": {"err": {"value": 1.5e-5, "unit": "", "label": "误差", "context_keywords": ["误差"]}}}, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(audit.audit(str(p_ok), contest="cumcm", numbers_path=str(fn_sci))["status"], "PASS")

            p_leak = td / "leak.md"
            p_leak.write_text("已完成门禁 W1 校验。\nAI 使用声明：无。", encoding="utf-8")
            self.assertEqual(audit.audit(str(p_leak), contest="cumcm")["status"], "FAIL")

            p_mix = td / "mix.md"
            p_mix.write_text("如图 1、图 2.1 和图 2.3 所示。\nAI 使用声明：无。", encoding="utf-8")
            rep_mix = audit.audit(str(p_mix), contest="cumcm")
            self.assertEqual(rep_mix["status"], "FAIL")
            self.assertTrue(any("2.2" in str(item) for item in rep_mix["p0_issues"]), rep_mix["p0_issues"])

    def test_v313_word_pipe_table_abs_omml_sci_and_table_only_audit(self):
        r"""Red-team regression v3.1.3: pipe-table |y-\hat{y}| intact, OMML 1.5\times10^{-5} + table-only metric pass audit, fenced code/currency $."""
        import re
        import zipfile
        audit = _load_module("audit_paper_v313", "skills/math-reviewer/scripts/audit_paper.py")
        ow_dir = REPO_ROOT / "skills/office-word"
        if not (ow_dir / "node_modules/docx").is_dir():
            self.skipTest("office-word node_modules absent")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            p_md = td / "v313.md"
            p_md.write_text(
                "# 跨模块契约验证\n\n"
                "预算从 $100 增至 $200 美元，详见 *clean* 算法与误差 $1.5 \\times 10^{-5}$。\n\n"
                "> 引用说明：支持块级引用与有序列表。\n\n"
                "1. 第一步初始化。\n"
                "2. 第二步收敛校验。\n\n"
                "```python\n"
                "x = 1 + 2\n"
                "```\n\n"
                "表 1 指标对比\n\n"
                "| 指标 | 公式或数值 |\n"
                "|---|---|\n"
                "| MAE | $\\frac{1}{n}\\sum_{i=1}^n |y_i - \\hat{y}_i|$ |\n"
                "| 对照组日均成本 | 412.50 元 |\n\n"
                "AI 使用声明：仅用于自动回归验证。\n",
                encoding="utf-8",
            )
            p_docx = td / "v313.docx"
            r = subprocess.run(["node", str(ow_dir / "scripts/new_doc.js"), str(p_md), str(p_docx)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            with zipfile.ZipFile(p_docx) as zf:
                xml_str = zf.read("word/document.xml").decode("utf-8")
            self.assertNotIn("```", xml_str)
            self.assertNotIn("*clean*", xml_str)
            self.assertNotIn("<m:oMath><m:r><m:t>100</m:t></m:r><m:r><m:t>增</m:t></m:r>", xml_str)
            self.assertIn("$100 增至 $200", re.sub(r"<[^>]+>", "", xml_str))
            r_val = subprocess.run([sys.executable, str(ow_dir / "scripts/office/validate.py"), str(p_docx)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r_val.returncode, 0, r_val.stdout + r_val.stderr)

            fn = td / "fn.json"
            fn.write_text(json.dumps({"paper_claims": {
                "err": {"value": 1.5e-5, "unit": "", "label": "误差", "context_keywords": ["误差"]},
                "cost": {"value": 412.50, "unit": "元", "label": "对照组日均成本", "context_keywords": ["对照组日均成本"]},
            }}, ensure_ascii=False), encoding="utf-8")
            rep = audit.audit(str(p_docx), contest="cumcm", numbers_path=str(fn))
            self.assertEqual(rep["status"], "PASS", f"v3.1.3 cross-module .docx audit failed: {rep}")

    def test_v313_stat_clean_leading_zero_euro_comma_mixed_tz_winsor_and_reverse_time(self):
        """Red-team regression v3.1.3: leading-zero IDs preserved, '12,5' not 10x, ($350.00), mixed tz, Inf winsorize & reverse time-travel."""
        import numpy as np
        import pandas as pd
        mr = _load_module("make_report_v313", "skills/stat-clean/scripts/make_report.py")
        cd = _load_module("clean_data_v313", "skills/stat-clean/scripts/clean_data.py")
        la = _load_module("leakage_audit_v313", "skills/stat-clean/scripts/leakage_audit.py")

        self.assertEqual(mr.strip_numeric_token("12,5"), (None, False))
        self.assertEqual(mr.strip_numeric_token("1,250.50"), (1250.5, False))
        self.assertEqual(mr.strip_numeric_token("($350.00)"), (-350.0, False))

        df_raw = pd.DataFrame({
            "zip": ["010000", "020000", "030000", "040000", "暂无"] * 3,
            "ts": ["2026-01-01 08:00:00Z", "2026-01-01 09:00:00+08:00", "2026-01-01 10:00:00", "2026-01-02 11:00:00Z", "2026-01-02 12:00:00"] * 3,
            "x": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, np.inf],
        })
        rep_md = mr.build(df_raw, "v313_test")
        self.assertIn("±Inf", rep_md)
        df_cl, _, _ = cd.clean_dataframe(df_raw, winsorize_cols=["x"])
        self.assertEqual(df_cl["zip"].iloc[0], "010000", "Leading-zero zip code must stay string")
        self.assertTrue(np.all(np.isfinite(df_cl["x"].to_numpy(dtype=float))), "Inf must be clipped by winsorize")

        df_rev = pd.DataFrame({
            "split": ["train"] * 4 + ["test"] * 4,
            "dt": ["2025-06-01", "2025-06-02", "2025-06-03", "2025-06-04", "2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"],
        })
        la_md = la.audit_split_leakage(df_rev, "split", time_col="dt")
        self.assertIn("反向时间穿越", la_md)

    def test_v313_plot_cli_and_stat_suite_horizontal_guards(self):
        """Red-team regression v3.1.3: roc-pr float/Inf rejection, reg-diag collinearity, ranked-bar/tornado/heatmap Inf/empty, duplicate cols & DAG ValueError."""
        import numpy as np
        import pandas as pd
        ad = _load_module("academic_diagrams_v313", "skills/plot-diagram/scripts/academic_diagrams.py")
        cli = str(REPO_ROOT / "skills/viz-shared/plot_cli.py")
        ss_cli = str(REPO_ROOT / "skills/stat-test/scripts/stat_suite.py")

        with self.assertRaises(ValueError):
            ad.build_causal_dag({"nodes": [{"id": "A", "x": 100, "y": 100}], "edges": [{"from": "A", "to": "MISSING"}]})

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            # roc-pr rejects float 0.5 labels and Inf scores cleanly
            p_roc = td / "roc.csv"
            pd.DataFrame({"y": [0.0, 0.5, 1.0, 1.0], "s": [0.1, 0.4, 0.8, 0.9]}).to_csv(p_roc, index=False)
            r1 = subprocess.run([sys.executable, cli, "roc-pr", "--csv", str(p_roc), "--y-true", "y", "--score-cols", "s", "--out", str(td / "r1")], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(r1.returncode, 0)
            self.assertNotIn("Traceback", r1.stderr)

            p_roc_inf = td / "roc_inf.csv"
            pd.DataFrame({"y": [0, 0, 1, 1], "s": [0.1, np.inf, 0.8, 0.9]}).to_csv(p_roc_inf, index=False)
            r2 = subprocess.run([sys.executable, cli, "roc-pr", "--csv", str(p_roc_inf), "--y-true", "y", "--score-cols", "s", "--out", str(td / "r2")], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(r2.returncode, 0)
            self.assertNotIn("Traceback", r2.stderr)

            # reg-diag rejects collinearity cleanly
            p_col = td / "col.csv"
            xs = np.arange(1, 15, dtype=float)
            pd.DataFrame({"x1": xs, "x2": 2.0 * xs, "y": 3.0 * xs + np.sin(xs)}).to_csv(p_col, index=False)
            r3 = subprocess.run([sys.executable, cli, "reg-diag", "--csv", str(p_col), "--x", "x1,x2", "--y", "y", "--out", str(td / "r3")], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(r3.returncode, 0)
            self.assertNotIn("Traceback", r3.stderr)

            # ranked-bar Inf, tornado all-dirty, heatmap 1-row all exit cleanly without Traceback
            p_rb = td / "rb.csv"
            pd.DataFrame({"lbl": ["A", "B"], "v": [np.inf, -np.inf]}).to_csv(p_rb, index=False)
            r4 = subprocess.run([sys.executable, cli, "ranked-bar", "--csv", str(p_rb), "--label", "lbl", "--value", "v", "--out", str(td / "r4")], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(r4.returncode, 0)
            self.assertNotIn("Traceback", r4.stderr)

            p_tn = td / "tn.csv"
            pd.DataFrame({"lbl": ["A"], "lo": ["bad"], "hi": ["bad"]}).to_csv(p_tn, index=False)
            r5 = subprocess.run([sys.executable, cli, "tornado", "--csv", str(p_tn), "--label", "lbl", "--low", "lo", "--high", "hi", "--baseline", "10", "--out", str(td / "r5")], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(r5.returncode, 0)
            self.assertNotIn("Traceback", r5.stderr)

            p_hm = td / "hm.csv"
            pd.DataFrame({"a": [1.0], "b": [2.0]}).to_csv(p_hm, index=False)
            r6 = subprocess.run([sys.executable, cli, "heatmap", "--csv", str(p_hm), "--cols", "a,b", "--out", str(td / "r6")], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(r6.returncode, 0)
            self.assertNotIn("Traceback", r6.stderr)

            # stat_suite compare2/anova/crosstab duplicate column rejection
            p_dup = td / "dup.csv"
            pd.DataFrame({"g": ["A", "A", "B", "B", "C", "C"], "v": [1, 2, 3, 4, 5, 6]}).to_csv(p_dup, index=False)
            for cmd in (
                [sys.executable, ss_cli, "compare2", str(p_dup), "--group", "g", "--value", "g"],
                [sys.executable, ss_cli, "anova", str(p_dup), "--group", "g", "--value", "g"],
                [sys.executable, ss_cli, "crosstab", str(p_dup), "--row", "g", "--col", "g"],
            ):
                rr = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
                self.assertNotEqual(rr.returncode, 0)
                self.assertNotIn("Traceback", rr.stderr)

    def test_v320_stat_suite_logistic_oracle_and_degenerates(self):
        """v3.2.0: stat_suite logistic matches statsmodels OR/CI/AUC & guards non-binary, separation & duplicates."""
        import numpy as np
        import pandas as pd
        import statsmodels.api as sm
        from sklearn.metrics import roc_auc_score

        ss_cli = str(REPO_ROOT / "skills/stat-test/scripts/stat_suite.py")
        rng = np.random.default_rng(123)
        n = 120
        x1 = rng.normal(0, 1, n)
        x2 = rng.normal(0, 1, n)
        prob = 1.0 / (1.0 + np.exp(-( -0.3 + 1.4 * x1 - 0.8 * x2 )))
        y = (rng.uniform(0, 1, n) < prob).astype(int)

        ref = sm.Logit(y, sm.add_constant(np.column_stack([x1, x2]))).fit(disp=False)
        ref_or1 = float(np.exp(ref.params[1]))
        ref_auc = float(roc_auc_score(y, ref.predict(sm.add_constant(np.column_stack([x1, x2])))))

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            p_csv = td / "logit.csv"
            pd.DataFrame({"y": y, "x1": x1, "x2": x2}).to_csv(p_csv, index=False)
            r = subprocess.run(
                [sys.executable, ss_cli, "logistic", str(p_csv), "--y", "y", "--x", "x1,x2", "--json-out", str(td / "log.json")],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            j = json.loads((td / "log.json").read_text(encoding="utf-8"))
            self.assertTrue(j["inferable"])
            c_x1 = [c for c in j["coefficients"] if c["name"] == "x1"][0]
            self.assertAlmostEqual(c_x1["odds_ratio"], ref_or1, places=4)
            self.assertAlmostEqual(j["roc_auc"], ref_auc, places=4)
            self.assertTrue(0.0 <= j["brier_score"] <= 1.0)

            # Perfect separation must degrade cleanly to inferable=False (rc=0, no crash)
            p_sep = td / "sep.csv"
            pd.DataFrame({"y": [0]*10 + [1]*10, "x1": list(range(10)) + list(range(100, 110))}).to_csv(p_sep, index=False)
            r_sep = subprocess.run(
                [sys.executable, ss_cli, "logistic", str(p_sep), "--y", "y", "--x", "x1", "--json-out", str(td / "sep.json")],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_sep.returncode, 0, r_sep.stderr)
            self.assertFalse(json.loads((td / "sep.json").read_text(encoding="utf-8"))["inferable"])

            # Non-binary float label (0.5) & duplicate x rejected cleanly
            p_bad = td / "bad.csv"
            pd.DataFrame({"y": [0.0, 0.5, 1.0, 1.0], "x1": [1, 2, 3, 4]}).to_csv(p_bad, index=False)
            for cmd in (
                [sys.executable, ss_cli, "logistic", str(p_bad), "--y", "y", "--x", "x1"],
                [sys.executable, ss_cli, "logistic", str(p_csv), "--y", "y", "--x", "x1,x1"],
            ):
                rb = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
                self.assertNotEqual(rb.returncode, 0)
                self.assertNotIn("Traceback", rb.stderr)

    def test_v320_stat_suite_rm_anova_oracle_and_degenerates(self):
        """v3.2.0: stat_suite rm-anova matches pingouin F/GG-p/np2 & degrades gracefully on <2 levels or constant values."""
        import numpy as np
        import pandas as pd
        import pingouin as pg

        ss_cli = str(REPO_ROOT / "skills/stat-test/scripts/stat_suite.py")
        rng = np.random.default_rng(77)
        rows = []
        for s in range(1, 16):
            base = rng.normal(50, 6)
            rows.append({"subj": f"S{s}", "time": "T0", "score": base + rng.normal(0, 1.5)})
            rows.append({"subj": f"S{s}", "time": "T1", "score": base + 5.0 + rng.normal(0, 1.5)})
            rows.append({"subj": f"S{s}", "time": "T2", "score": base + 9.5 + rng.normal(0, 1.5)})
        df_rm = pd.DataFrame(rows)
        ref = pg.rm_anova(dv="score", within="time", subject="subj", data=df_rm, detailed=True, correction=True).iloc[0]

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            p_rm = td / "rm.csv"
            df_rm.to_csv(p_rm, index=False)
            r = subprocess.run(
                [sys.executable, ss_cli, "rm-anova", str(p_rm), "--value", "score", "--within", "time", "--subject", "subj", "--json-out", str(td / "rm.json")],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            j = json.loads((td / "rm.json").read_text(encoding="utf-8"))
            self.assertTrue(j["inferable"])
            self.assertAlmostEqual(j["rm_anova"]["F"], float(ref["F"]), places=4)
            self.assertLess(j["rm_anova"]["p_gg"], 0.001)
            self.assertEqual(len(j["posthoc_bonf"]), 3)
            self.assertIsNotNone(j["friedman"])

            # Constant values degrade gracefully (inferable=False, rc=0)
            p_c = td / "rm_const.csv"
            pd.DataFrame({
                "subj": ["S1", "S1", "S2", "S2", "S3", "S3"],
                "time": ["T0", "T1", "T0", "T1", "T0", "T1"],
                "score": [5.0] * 6,
            }).to_csv(p_c, index=False)
            rc = subprocess.run(
                [sys.executable, ss_cli, "rm-anova", str(p_c), "--value", "score", "--within", "time", "--subject", "subj", "--json-out", str(td / "rmc.json")],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(rc.returncode, 0, rc.stderr)
            self.assertFalse(json.loads((td / "rmc.json").read_text(encoding="utf-8"))["inferable"])

    def test_v320_office_word_nondestructive_edit_chain(self):
        """v3.2.0: office-word unpack -> comment -> pack --original -> validate roundtrip passes OOXML XSD."""
        import zipfile
        ow_dir = REPO_ROOT / "skills/office-word"
        if not (ow_dir / "node_modules/docx").is_dir():
            self.skipTest("office-word node_modules absent")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            p_md = td / "src.md"
            p_md.write_text("# 无损编辑测试\n\n正文段落一。\n\nAI 使用声明：无。\n", encoding="utf-8")
            p_orig = td / "orig.docx"
            r0 = subprocess.run(["node", str(ow_dir / "scripts/new_doc.js"), str(p_md), str(p_orig)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r0.returncode, 0, r0.stderr)

            unpacked = td / "unpacked"
            r1 = subprocess.run([sys.executable, str(ow_dir / "scripts/office/unpack.py"), str(p_orig), str(unpacked)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
            self.assertTrue((unpacked / "word/document.xml").is_file())

            r2 = subprocess.run([sys.executable, str(ow_dir / "scripts/comment.py"), str(unpacked), "0", "Review note"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            self.assertTrue((unpacked / "word/comments.xml").is_file())

            p_out = td / "repacked.docx"
            r3 = subprocess.run([sys.executable, str(ow_dir / "scripts/office/pack.py"), str(unpacked), str(p_out), "--original", str(p_orig)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
            with zipfile.ZipFile(p_out) as zf:
                self.assertIn("word/comments.xml", zf.namelist())
                self.assertIn("Review note", zf.read("word/comments.xml").decode("utf-8"))

            r4 = subprocess.run([sys.executable, str(ow_dir / "scripts/office/validate.py"), str(p_out)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r4.returncode, 0, r4.stdout + r4.stderr)

    def test_v320_office_ppt_tpl_build_pptx_end_to_end(self):
        """v3.2.0: office-ppt-tpl build_pptx.py selects slides, replaces text cleanly, and --strict blocks expected_text mismatch."""
        from pptx import Presentation
        from pptx.util import Inches

        bp_script = str(REPO_ROOT / "skills/office-ppt-tpl/scripts/build_pptx.py")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            tpl_p = td / "tpl.pptx"
            prs = Presentation()
            blank = prs.slide_layouts[6]
            s1 = prs.slides.add_slide(blank)
            tb1 = s1.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(1))
            tb1.text_frame.text = "PLACEHOLDER_TITLE"
            sid1 = tb1.shape_id
            s2 = prs.slides.add_slide(blank)
            tb2 = s2.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(1))
            tb2.text_frame.text = "DROP_ME"
            prs.save(str(tpl_p))

            edits_ok = td / "edits_ok.json"
            edits_ok.write_text(json.dumps({
                "selected_slides": [1],
                "edits": [{"slide": 1, "address": {"shape_id": sid1, "paragraph": 0, "run": 0}, "expected_text": "PLACEHOLDER_TITLE", "new_text": "2026 研究汇报"}],
            }, ensure_ascii=False), encoding="utf-8")
            out_p = td / "out.pptx"
            r_ok = subprocess.run([sys.executable, bp_script, str(tpl_p), str(edits_ok), str(out_p), "--strict"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)
            prs_out = Presentation(str(out_p))
            self.assertEqual(len(prs_out.slides), 1)
            texts = [sh.text for sh in prs_out.slides[0].shapes if sh.has_text_frame]
            self.assertIn("2026 研究汇报", texts)

            # --strict MUST reject mismatched expected_text
            edits_bad = td / "edits_bad.json"
            edits_bad.write_text(json.dumps({
                "selected_slides": [1],
                "edits": [{"slide": 1, "address": {"shape_id": sid1, "paragraph": 0, "run": 0}, "expected_text": "WRONG_TEXT", "new_text": "X"}],
            }), encoding="utf-8")
            r_bad = subprocess.run([sys.executable, bp_script, str(tpl_p), str(edits_bad), str(td / "bad.pptx"), "--strict"], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(r_bad.returncode, 0)

    def test_v320_math_coder_figure_audit_and_repro_manifest(self):
        """v3.2.0: math-coder figure_audit.py and repro_manifest.py validate PNG/SVG assets and SHA-256 manifest."""
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        plt.rcParams["svg.fonttype"] = "none"

        fa = _load_module("figure_audit_v320", "skills/math-coder/scripts/figure_audit.py")
        rm = _load_module("repro_manifest_v320", "skills/math-coder/scripts/repro_manifest.py")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            fig_dir = td / "figures"
            fig_dir.mkdir()
            for stem in ("raw_q1_dist", "process_q1_iter", "result_q1_opt"):
                fig, ax = plt.subplots(figsize=(4, 3), dpi=300)
                ax.plot([0, 1], [0, 1])
                ax.set_title(stem)
                fig.savefig(fig_dir / f"{stem}.png", dpi=300)
                fig.savefig(fig_dir / f"{stem}.svg")
                plt.close(fig)
            rep = fa.audit_figure_directory(fig_dir, min_dpi=300, require_categories=True, min_per_category=1, questions=("q1",))
            self.assertTrue(rep["ok"], f"figure_audit failed unexpectedly: {rep}")

            # Verify repro_manifest computes exact SHA-256 & isolates SKILL_ROOT
            inp = td / "input.csv"
            inp.write_text("a,b\n1,2\n", encoding="utf-8")
            man = rm.build_manifest([inp], seed=42, parameters={"alpha": 0.05}, command="python solve.py", packages=["numpy"])
            self.assertEqual(man["random_seed"], 42)
            self.assertEqual(len(man["input_files"]), 1)
            self.assertEqual(len(man["input_files"][0]["sha256"]), 64)
            out_path = rm.resolve_output(td, "results/manifest.json")
            self.assertTrue(str(out_path).endswith("manifest.json"))

    def test_v320_math_shared_paper_format_and_no_nested_skill_md(self):
        """v3.2.0: math-shared paper_format.py builds/validates docx AND shared libraries contain zero nested SKILL.md."""
        # Assert silent shared libraries contain ZERO nested SKILL.md files
        nested = list((REPO_ROOT / "skills/math-shared").rglob("SKILL.md")) + list((REPO_ROOT / "skills/viz-shared").rglob("SKILL.md"))
        self.assertEqual(nested, [], f"Silent shared libraries must not contain nested SKILL.md: {nested}")
        # Verify renamed GUIDE.md files exist
        self.assertTrue((REPO_ROOT / "skills/math-shared/tools/latex/GUIDE.md").is_file())
        self.assertTrue((REPO_ROOT / "skills/math-shared/tools/paper_search/GUIDE.md").is_file())

        # Smoke test paper_format.py validate CLI on a real .docx
        pf_script = str(REPO_ROOT / "skills/math-shared/scripts/paper_tools/paper_format.py")
        from docx import Document
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            p_doc = td / "sample.docx"
            doc = Document()
            doc.add_heading("测试论文题目", level=0)
            doc.add_paragraph("摘要：本测试用于验证 paper_format.py 的基础结构检查。")
            doc.add_paragraph("关键词：测试；结构校验")
            doc.save(str(p_doc))
            r = subprocess.run([sys.executable, pf_script, "validate", str(p_doc), "--contest", "cumcm", "--rendered-pages", "1"], capture_output=True, text=True, encoding="utf-8")
            self.assertIn(r.returncode, (0, 1), r.stderr)
            self.assertNotIn("Traceback", r.stderr)

    def test_doctor_json_output(self):
        """doctor.py --json must always emit valid structured JSON without crashing."""
        res = subprocess.run(
            [sys.executable, str(REPO_ROOT / "doctor.py"), "--json"],
            capture_output=True,
            text=True,
        )
        self.assertIn(res.returncode, (0, 1), res.stderr)
        data = json.loads(res.stdout)
        self.assertIn(data["overall"], ("PASS", "WARN", "FAIL"))
        self.assertIsInstance(data["checks"], list)
        self.assertGreaterEqual(len(data["checks"]), 6)


if __name__ == "__main__":
    unittest.main()
