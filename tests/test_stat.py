"""Domain-organized unit tests (test_stat)."""
from __future__ import annotations
import json
import math
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

from tests._test_helpers import REPO_ROOT, load_module as _load_module


class TestStatSkills(unittest.TestCase):
    def test_rm_anova_duplicate_cell_warning_and_mean(self):
        import pandas as pd
        suite = _load_module("rm_duplicates", "skills/stat-test/scripts/stat_suite.py")
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "rm.csv"
            args = types.SimpleNamespace(input=str(data), sheet=None, value="y", within="t", subject="id")
            df = pd.DataFrame({"id": [1, 1, 2, 2, 3, 3, 4, 4],
                               "t": [0, 1] * 4, "y": [2, 3, 1, 5, 3, 4, 1, 3]})
            df.to_csv(data, index=False)
            _, ref = suite._rm_anova_core(args)
            # The three values 2, 1, 3 have mean 2. Missing scores are not observations.
            extra = pd.DataFrame({"id": [1, 1, 2], "t": [0, 0, 1], "y": [1, 3, None]})
            for original in (df, df.iloc[:4]):
                pd.concat([original, extra]).to_csv(data, index=False)
                md, result = suite._rm_anova_core(args)
                self.assertEqual(result["duplicate_cells"], 1)
                self.assertIn("3 条有效记录", result["warnings"][0])
                self.assertIn(result["warnings"][0], md)
                if len(original) == len(df):
                    self.assertAlmostEqual(result["rm_anova"]["F"], ref["rm_anova"]["F"])
                    self.assertEqual(result["data_signature"], ref["data_signature"])
                else:
                    self.assertFalse(result["inferable"])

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
            self.assertEqual(j["metrics_scope"], "in_sample")
            self.assertIn("样本内", r.stdout)
            self.assertIn("独立测试集", j["metrics_note"])
            self.assertIn("交叉验证", r.stdout)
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
            self.assertEqual(j["warnings"], [])
            self.assertEqual(j["duplicate_cells"], 0)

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


    def test_v321_assumption_checks_and_universal_data_signature(self):
        """v3.2.1: direct assumption_checks.py diagnostics + SHA-256 data_signature across all 8 data subcommands."""
        import numpy as np
        import pandas as pd
        import statsmodels.api as sm

        ac = _load_module("assumption_checks_v321", "skills/stat-test/scripts/assumption_checks.py")
        ss_cli = str(REPO_ROOT / "skills/stat-test/scripts/stat_suite.py")
        rng = np.random.default_rng(2027)
        df_g = pd.DataFrame({
            "g": ["A"] * 20 + ["B"] * 20,
            "v": np.concatenate([rng.normal(10, 2, 20), rng.normal(14, 2, 20)]),
        })
        chk = ac.comprehensive_assumption_check(df_g, "v", "g", plot=False)
        self.assertIn("normality_per_group", chk)
        self.assertIn("homogeneity", chk)

        xs = rng.normal(0, 1, 40)
        ys = 1.5 + 2.2 * xs + rng.normal(0, 0.5, 40)
        ols = sm.OLS(ys, sm.add_constant(xs)).fit()
        rdiag = ac.check_regression_diagnostics(ols, plot=False, ordered=True)
        self.assertIn("heteroscedasticity", rdiag)
        self.assertIn("max_vif", rdiag)
        self.assertIsNotNone(rdiag["autocorrelation"]["statistic"])

        # Verify regress, logistic, rm-anova, corr, crosstab ALL emit SHA-256 data_signature
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            p_reg = td / "reg.csv"
            pd.DataFrame({"y": ys, "x": xs, "yb": (ys > np.median(ys)).astype(int), "cat": ["C1", "C2"] * 20}).to_csv(p_reg, index=False)
            for cmd, jf in (
                ([sys.executable, ss_cli, "regress", str(p_reg), "--y", "y", "--x", "x", "--json-out", str(td / "r.json")], td / "r.json"),
                ([sys.executable, ss_cli, "logistic", str(p_reg), "--y", "yb", "--x", "x", "--json-out", str(td / "l.json")], td / "l.json"),
                ([sys.executable, ss_cli, "corr", str(p_reg), "--x", "x", "--y", "y", "--json-out", str(td / "c.json")], td / "c.json"),
                ([sys.executable, ss_cli, "crosstab", str(p_reg), "--row", "cat", "--col", "yb", "--json-out", str(td / "x.json")], td / "x.json"),
            ):
                rr = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(rr.returncode, 0, rr.stderr)
                js = json.loads(jf.read_text(encoding="utf-8"))
                self.assertEqual(len(js["data_signature"]["sha256"]), 64, js)

            p_rm = td / "rm.csv"
            pd.DataFrame({
                "s": [f"S{i}" for i in range(1, 9) for _ in range(3)],
                "t": ["T0", "T1", "T2"] * 8,
                "v": [10 + i + k * 3 + rng.normal(0, 0.4) for i in range(1, 9) for k in range(3)],
            }).to_csv(p_rm, index=False)
            r_rm = subprocess.run([sys.executable, ss_cli, "rm-anova", str(p_rm), "--value", "v", "--within", "t", "--subject", "s", "--json-out", str(td / "rm.json")], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r_rm.returncode, 0, r_rm.stderr)
            j_rm = json.loads((td / "rm.json").read_text(encoding="utf-8"))
            self.assertEqual(len(j_rm["data_signature"]["sha256"]), 64)
            self.assertIn("posthoc_warning", j_rm)


    def test_v330_leakage_audit_tr_word_boundary(self):
        """v3.3.0: leakage_audit.py must NOT misclassify 'control'/'extra'/'strict' as train via 'tr' substring."""
        import pandas as pd
        la = str(REPO_ROOT / "skills/stat-clean/scripts/leakage_audit.py")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            # 'control' split strictly AFTER 'test' split must NOT trigger false reverse time-travel
            p_fp = td / "fp.csv"
            pd.DataFrame({
                "split": ["test", "test", "control", "control", "extra", "extra"],
                "dt": ["2025-01-01", "2025-01-02", "2025-06-01", "2025-06-02", "2025-08-01", "2025-08-02"],
            }).to_csv(p_fp, index=False)
            out_fp = td / "fp_rep.md"
            r_fp = subprocess.run([sys.executable, la, str(p_fp), "--split-col", "split", "--time-col", "dt", "--out", str(out_fp)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r_fp.returncode, 0, r_fp.stderr)
            self.assertNotIn("反向时间穿越", out_fp.read_text(encoding="utf-8"))

            # Real 'tr_1' split strictly AFTER 'val_1' MUST still trigger reverse time-travel
            p_tp = td / "tp.csv"
            pd.DataFrame({
                "split": ["val_1", "val_1", "tr_1", "tr_1"],
                "dt": ["2025-01-01", "2025-01-02", "2025-06-01", "2025-06-02"],
            }).to_csv(p_tp, index=False)
            out_tp = td / "tp_rep.md"
            r_tp = subprocess.run([sys.executable, la, str(p_tp), "--split-col", "split", "--time-col", "dt", "--out", str(out_tp)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r_tp.returncode, 0, r_tp.stderr)
            self.assertIn("反向时间穿越", out_tp.read_text(encoding="utf-8"))


    def test_v332_stat_suite_ts_diag_oracle_and_degenerates(self):
        """v3.3.2: stat_suite ts-diag validates ADF+KPSS joint stationarity, I(1) diff1 recovery, AR(1) Ljung-Box & degenerate guards."""
        import numpy as np
        import pandas as pd

        ss_cli = str(REPO_ROOT / "skills/stat-test/scripts/stat_suite.py")
        rng = np.random.default_rng(332)
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            # 1) Stationary Gaussian white noise -> stationary, d=0, Ljung-Box white noise, 64-char SHA-256
            n = 180
            wn = rng.normal(0.0, 1.0, n)
            p_wn = td / "wn.csv"
            pd.DataFrame({"t": pd.date_range("2025-01-01", periods=n, freq="D"), "y": wn}).to_csv(p_wn, index=False)
            r_wn = subprocess.run([sys.executable, ss_cli, "ts-diag", str(p_wn), "--value", "y", "--time", "t", "--json-out", str(td / "wn.json")], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r_wn.returncode, 0, r_wn.stderr)
            j_wn = json.loads((td / "wn.json").read_text(encoding="utf-8"))
            self.assertTrue(j_wn["inferable"])
            self.assertEqual(len(j_wn["data_signature"]["sha256"]), 64)
            self.assertEqual(j_wn["level"]["verdict"], "stationary")
            self.assertEqual(j_wn["recommended_d"], 0)
            self.assertTrue(j_wn["ljung_box"]["is_white_noise_05"])

            # 2) Pure random walk I(1) -> non_stationary at level, stationary after diff1, recommended_d == 1
            rw = np.cumsum(rng.normal(0.0, 1.0, n))
            p_rw = td / "rw.csv"
            pd.DataFrame({"y": rw}).to_csv(p_rw, index=False)
            r_rw = subprocess.run([sys.executable, ss_cli, "ts-diag", str(p_rw), "--value", "y", "--json-out", str(td / "rw.json")], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r_rw.returncode, 0, r_rw.stderr)
            j_rw = json.loads((td / "rw.json").read_text(encoding="utf-8"))
            self.assertEqual(j_rw["level"]["verdict"], "non_stationary")
            self.assertIsNotNone(j_rw["diff1"])
            self.assertEqual(j_rw["diff1"]["verdict"], "stationary")
            self.assertEqual(j_rw["recommended_d"], 1)
            self.assertFalse(j_rw["ljung_box"]["is_white_noise_05"])

            # 3) Stationary AR(1) phi=0.75 -> strongly rejects white noise & lag-1 PACF ~ 0.75
            ar1 = np.zeros(n)
            eps = rng.normal(0.0, 1.0, n)
            for i in range(1, n):
                ar1[i] = 0.75 * ar1[i - 1] + eps[i]
            p_ar = td / "ar1.csv"
            pd.DataFrame({"y": ar1}).to_csv(p_ar, index=False)
            r_ar = subprocess.run([sys.executable, ss_cli, "ts-diag", str(p_ar), "--value", "y", "--json-out", str(td / "ar.json")], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r_ar.returncode, 0, r_ar.stderr)
            j_ar = json.loads((td / "ar.json").read_text(encoding="utf-8"))
            self.assertFalse(j_ar["ljung_box"]["is_white_noise_05"])
            self.assertLess(j_ar["ljung_box"]["final_p_value"], 1e-6)
            self.assertIn(1, j_ar["acf_pacf"]["significant_pacf_lags"])
            self.assertGreater(j_ar["acf_pacf"]["pacf"][1], 0.5)

            # 4) Constant & short series degrade gracefully (inferable=False, rc=0)
            for name, vals in (("const", [3.14] * 25), ("short", [1.0, 2.0, 3.0, 4.0, 5.0])):
                p_deg = td / f"{name}.csv"
                pd.DataFrame({"y": vals}).to_csv(p_deg, index=False)
                r_d = subprocess.run([sys.executable, ss_cli, "ts-diag", str(p_deg), "--value", "y", "--json-out", str(td / f"{name}.json")], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(r_d.returncode, 0, r_d.stderr)
                self.assertFalse(json.loads((td / f"{name}.json").read_text(encoding="utf-8"))["inferable"])


    def test_v340_categorical_regress_logistic_and_ts_diag_diff1_irregular(self):
        """v3.4.0: regress/logistic auto & explicit --categorical dummies; ts-diag diff1 ACF/PACF & irregular time warning."""
        import numpy as np
        import pandas as pd

        ss_cli = str(REPO_ROOT / "skills/stat-test/scripts/stat_suite.py")
        rng = np.random.default_rng(340)
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            n = 90
            x_num = rng.normal(0, 1, n)
            reg_cat = rng.choice(["East", "North", "West"], size=n)
            tier_num = rng.choice([1, 2], size=n)
            y_cont = 2.0 + 1.5 * x_num + 2.5 * (reg_cat == "West") - 1.0 * (tier_num == 2) + rng.normal(0, 0.5, n)
            logits = -0.3 + 1.2 * x_num + 1.4 * (reg_cat == "West")
            probs = 1.0 / (1.0 + np.exp(-logits))
            y_bin = (rng.uniform(0, 1, n) < probs).astype(int)

            p_cat = td / "cat_reg.csv"
            pd.DataFrame({"y": y_cont, "yb": y_bin, "x": x_num, "region": reg_cat, "tier": tier_num}).to_csv(p_cat, index=False)

            # 1) regress with string factor + explicit --categorical numeric factor
            r_reg = subprocess.run(
                [sys.executable, ss_cli, "regress", str(p_cat), "--y", "y", "--x", "x,region,tier", "--categorical", "tier", "--json-out", str(td / "reg.json")],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_reg.returncode, 0, r_reg.stderr)
            jr = json.loads((td / "reg.json").read_text(encoding="utf-8"))
            self.assertTrue(jr["inferable"])
            self.assertEqual(jr["categorical_reference_levels"]["region"], "East")
            self.assertEqual(jr["categorical_reference_levels"]["tier"], "1")
            coef_names = {c["name"] for c in jr["coefficients"]}
            self.assertIn("region[West]", coef_names)
            self.assertIn("tier[2]", coef_names)
            self.assertEqual(len(jr["data_signature"]["sha256"]), 64)

            # 2) logistic with auto-detected string categorical factor
            r_log = subprocess.run(
                [sys.executable, ss_cli, "logistic", str(p_cat), "--y", "yb", "--x", "x,region", "--json-out", str(td / "log.json")],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_log.returncode, 0, r_log.stderr)
            jl = json.loads((td / "log.json").read_text(encoding="utf-8"))
            self.assertTrue(jl["inferable"])
            self.assertEqual(jl["categorical_reference_levels"]["region"], "East")
            self.assertIn("region[West]", {c["name"] for c in jl["coefficients"]})

            # 3) ts-diag on I(1) series with irregular time gap -> diff1_ljung_box + irregular warning
            dates = list(pd.date_range("2025-01-01", periods=100, freq="D"))
            dates = dates[:40] + dates[55:]  # inject 15-day gap
            rw = np.cumsum(rng.normal(0.0, 1.0, len(dates)))
            p_ts = td / "ts_gap.csv"
            pd.DataFrame({"dt": dates, "val": rw}).to_csv(p_ts, index=False)
            r_ts = subprocess.run(
                [sys.executable, ss_cli, "ts-diag", str(p_ts), "--value", "val", "--time", "dt", "--json-out", str(td / "ts.json")],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_ts.returncode, 0, r_ts.stderr)
            jts = json.loads((td / "ts.json").read_text(encoding="utf-8"))
            self.assertTrue(any("不等间隔" in w for w in jts["warnings"]), jts["warnings"])
            self.assertIsNotNone(jts["diff1_ljung_box"])
            self.assertIsNotNone(jts["diff1_acf_pacf"])
            self.assertTrue(jts["diff1_ljung_box"]["is_white_noise_05"])


    def test_v401_unit_leverage_hc3_guard_zero_cell_or_and_ts_dropna_gap(self):
        """v4.0.1: regress unit-leverage HC3 block, 2x2 zero-cell Haldane OR clarity, and ts-diag post-dropna gap warning."""
        import numpy as np
        import pandas as pd

        ss_cli = str(REPO_ROOT / "skills/stat-test/scripts/stat_suite.py")
        plot_cli = str(REPO_ROOT / "skills/viz-shared/plot_cli.py")
        rng = np.random.default_rng(401)
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            # 1) Unit leverage (singleton category: 24, 25, 1) -> OLS reported, HC3 blocked (None), inferable=False regardless of row order
            x = rng.normal(0, 1, 50)
            cat = ["A"] * 24 + ["B"] * 25 + ["Rare"]
            y = 1.0 + 2.0 * x + np.where(np.array(cat) == "B", 1.5, 0.0) + rng.normal(0, 0.4, 50)
            df_u1 = pd.DataFrame({"y": y, "x": x, "cat": cat})
            df_u2 = df_u1.sample(frac=1.0, random_state=99).reset_index(drop=True)
            for tag, dfu in (("orig", df_u1), ("perm", df_u2)):
                p_u = td / f"u_{tag}.csv"
                j_u = td / f"u_{tag}.json"
                dfu.to_csv(p_u, index=False)
                r = subprocess.run(
                    [sys.executable, ss_cli, "regress", str(p_u), "--y", "y", "--x", "x,cat", "--json-out", str(j_u)],
                    capture_output=True, text=True, encoding="utf-8",
                )
                self.assertEqual(r.returncode, 0, r.stderr)
                ju = json.loads(j_u.read_text(encoding="utf-8"))
                self.assertTrue(ju["ols_inferable"])
                self.assertFalse(ju["hc3_inferable"])
                self.assertFalse(ju["inferable"])
                self.assertTrue(ju["unit_leverage_detected"])
                self.assertGreaterEqual(ju["max_leverage"], 1.0 - 1e-10)
                for c in ju["coefficients"]:
                    self.assertIsNone(c["hc3_se"])
                    self.assertIsNone(c["hc3_p"])
                    self.assertIsNone(c["hc3_ci95"])
            # forest plot refuses HC3-blocked regress JSON cleanly
            r_f = subprocess.run(
                [sys.executable, plot_cli, "forest", "--regress-json", str(td / "u_orig.json"), "--out", str(td / "f_u")],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertNotEqual(r_f.returncode, 0)
            self.assertNotIn("Traceback", r_f.stderr)

            # 2) 2x2 zero-cell crosstab [[0, 6], [4, 2]] clearly distinguishes raw OR=0 vs Haldane (+0.5) OR & Woolf CI
            p_ct = td / "ct_zero.csv"
            rows_ct = [{"r": "R0", "c": "C1"}] * 6 + [{"r": "R1", "c": "C0"}] * 4 + [{"r": "R1", "c": "C1"}] * 2
            pd.DataFrame(rows_ct).to_csv(p_ct, index=False)
            j_ct = td / "ct_zero.json"
            r_ct = subprocess.run(
                [sys.executable, ss_cli, "crosstab", str(p_ct), "--row", "r", "--col", "c", "--json-out", str(j_ct)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_ct.returncode, 0, r_ct.stderr)
            jct = json.loads(j_ct.read_text(encoding="utf-8"))
            f2 = jct["fisher_2x2"]
            self.assertTrue(f2["zero_cell"])
            self.assertTrue(f2["haldane_correction"])
            self.assertEqual(f2["ci_method"], "woolf_haldane_0.5")
            self.assertEqual(f2["odds_ratio_exact"], 0.0)
            self.assertGreater(f2["odds_ratio_woolf"], 0.0)
            self.assertLess(f2["or_ci95"][0], f2["odds_ratio_woolf"])
            self.assertGreater(f2["or_ci95"][1], f2["odds_ratio_woolf"])
            self.assertIn("原始 OR", r_ct.stdout)
            self.assertIn("Haldane (+0.5) 校正 OR", r_ct.stdout)

            # 3) ts-diag with regular daily dates but NaN value in middle warns about post-dropna time gap & uses accurate band wording
            n_ts = 80
            vals_ts = rng.normal(0.0, 1.0, n_ts).tolist()
            vals_ts[30] = np.nan
            p_ts = td / "ts_na.csv"
            j_ts = td / "ts_na.json"
            pd.DataFrame({"dt": pd.date_range("2025-01-01", periods=n_ts, freq="D"), "y": vals_ts}).to_csv(p_ts, index=False)
            r_ts = subprocess.run(
                [sys.executable, ss_cli, "ts-diag", str(p_ts), "--value", "y", "--time", "dt", "--json-out", str(j_ts)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_ts.returncode, 0, r_ts.stderr)
            jts = json.loads(j_ts.read_text(encoding="utf-8"))
            self.assertTrue(any("缺失" in w or "不等间隔" in w for w in jts["warnings"]), jts["warnings"])
            self.assertIn("白噪声大样本 95% 参考带", r_ts.stdout)
            self.assertNotIn("Bartlett 95%", r_ts.stdout)


if __name__ == "__main__":
    unittest.main()
