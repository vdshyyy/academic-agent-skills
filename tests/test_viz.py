"""Domain-organized unit tests (test_viz)."""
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


class TestVizSkills(unittest.TestCase):
    def test_heatmap_adjusts_only_unique_valid_pairs(self):
        import numpy as np
        cli = _load_module("plot_corr", "skills/viz-shared/plot_cli.py")
        p = np.full((4, 4), np.nan)
        np.fill_diagonal(p, 0)
        idx = np.triu_indices(3, 1)
        p[idx] = p[idx[::-1]] = [0.04, 0.01, 0.2]
        for method, expected in [("bh", [0.06, 0.03, 0.2]), ("holm", [0.08, 0.03, 0.2]),
                                 ("none", [0.04, 0.01, 0.2])]:
            adj, count = cli._adjust_corr_pvalues(p, method)
            self.assertEqual(count, 3)
            np.testing.assert_allclose(adj[idx], expected)
            np.testing.assert_allclose(adj, adj.T)
            self.assertTrue(np.isnan(adj[3, :3]).all())
        self.assertEqual(cli._adjust_corr_pvalues(np.full((2, 2), np.nan), "bh")[1], 0)

    def test_reg_diag_categorical_predictors_match_regress(self):
        import numpy as np
        import pandas as pd
        rng = np.random.default_rng(341)
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            df = pd.DataFrame({"region": ["B", "C", "A"] * 12, "group": [2, 1] * 18,
                               "y": rng.normal(size=36), "x": rng.normal(size=36)})
            src = td / "sample.csv"
            df.to_csv(src, index=False)
            spec = ["--x", "x,region,group", "--y", "y", "--categorical", "group"]
            subprocess.run([sys.executable, str(REPO_ROOT / "skills/stat-test/scripts/stat_suite.py"),
                            "regress", str(src), *spec, "--json-out", str(td / "stats.json")],
                           check=True, capture_output=True)
            ref = json.loads((td / "stats.json").read_text(encoding="utf-8"))
            cmd = [sys.executable, str(REPO_ROOT / "skills/viz-shared/plot_cli.py"),
                   "reg-diag", "--csv", str(src), *spec, "--out", str(td / "fig"), "--strict-qa"]
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            report = json.loads(proc.stdout)
            for key in ("nobs", "categorical_reference_levels", "design_cols"):
                self.assertEqual(report[key], ref[key])
            self.assertEqual(report["categorical_reference_levels"], {"region": "A", "group": "1"})
            df.loc[0, "region"] = "singleton"
            df.to_csv(src, index=False)
            bad = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("杠杆值", bad.stderr)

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
                if job[0] == "heatmap":
                    self.assertEqual((rep["p_adjust"], rep["n_tests"]), ("bh", 6))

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


    def test_v321_plot_cli_forest_and_grouped_bar_sha256_contract(self):
        """v3.2.1: forest --regress-json --csv and grouped-bar --stats enforce SHA-256 data_signature matching."""
        import numpy as np
        import pandas as pd

        cli = str(REPO_ROOT / "skills/viz-shared/plot_cli.py")
        ss_cli = str(REPO_ROOT / "skills/stat-test/scripts/stat_suite.py")
        rng = np.random.default_rng(321)

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            # 1) forest --regress-json --csv matches original CSV and blocks modified CSV
            xs = rng.normal(0, 1, 35)
            ys = 2.0 + 1.8 * xs + rng.normal(0, 0.5, 35)
            p_r1 = td / "r1.csv"
            p_r2 = td / "r2.csv"
            pd.DataFrame({"x": xs, "y": ys}).to_csv(p_r1, index=False)
            pd.DataFrame({"x": xs, "y": ys + 5.0}).to_csv(p_r2, index=False)
            p_rj = td / "reg.json"
            self.assertEqual(subprocess.run([sys.executable, ss_cli, "regress", str(p_r1), "--y", "y", "--x", "x", "--json-out", str(p_rj)], capture_output=True, text=True).returncode, 0)

            ok_f = subprocess.run([sys.executable, cli, "forest", "--regress-json", str(p_rj), "--csv", str(p_r1), "--out", str(td / "f_ok"), "--strict-qa"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(ok_f.returncode, 0, ok_f.stderr)
            bad_f = subprocess.run([sys.executable, cli, "forest", "--regress-json", str(p_rj), "--csv", str(p_r2), "--out", str(td / "f_bad")], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(bad_f.returncode, 0)
            self.assertIn("STAT_DATA_MISMATCH", bad_f.stderr)

            # 2) grouped-bar --stats anova.json matches original CSV and blocks altered CSV
            p_a1 = td / "a1.csv"
            p_a2 = td / "a2.csv"
            df_a = pd.DataFrame({
                "g": ["G1"] * 12 + ["G2"] * 12 + ["G3"] * 12,
                "v": np.concatenate([rng.normal(10, 1.5, 12), rng.normal(14, 1.5, 12), rng.normal(18, 1.5, 12)]),
            })
            df_a.to_csv(p_a1, index=False)
            df_a2 = df_a.copy()
            df_a2["v"] = df_a2["v"] + 3.0
            df_a2.to_csv(p_a2, index=False)
            p_aj = td / "anova.json"
            self.assertEqual(subprocess.run([sys.executable, ss_cli, "anova", str(p_a1), "--group", "g", "--value", "v", "--json-out", str(p_aj)], capture_output=True, text=True).returncode, 0)

            ok_g = subprocess.run([sys.executable, cli, "grouped-bar", "--csv", str(p_a1), "--x", "g", "--value", "v", "--stats", str(p_aj), "--out", str(td / "gb_ok"), "--strict-qa"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(ok_g.returncode, 0, ok_g.stderr)
            bad_g = subprocess.run([sys.executable, cli, "grouped-bar", "--csv", str(p_a2), "--x", "g", "--value", "v", "--stats", str(p_aj), "--out", str(td / "gb_bad")], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(bad_g.returncode, 0)
            self.assertIn("STAT_DATA_MISMATCH", bad_g.stderr)


    def test_v330_academic_diagrams_linux_no_sandbox_guard(self):
        """v3.3.0: academic_diagrams._build_chrome_cmd appends --no-sandbox on Linux containers only."""
        ad = _load_module("academic_diagrams_v330", "skills/plot-diagram/scripts/academic_diagrams.py")
        cmd_linux = ad._build_chrome_cmd("chromium", Path("out.png"), Path("in.html"), 1200, 1400, 3, platform_str="linux")
        self.assertIn("--no-sandbox", cmd_linux)
        self.assertIn("--disable-dev-shm-usage", cmd_linux)
        cmd_win = ad._build_chrome_cmd("chrome.exe", Path("out.png"), Path("in.html"), 1200, 1400, 3, platform_str="win32")
        self.assertNotIn("--no-sandbox", cmd_win)


    def test_v340_grouped_bar_compare2_logistic_forest_and_anova_raincloud(self):
        """v3.4.0: grouped-bar reads compare2 'welch', forest renders logistic OR (ref=1) with SHA-256 guard, raincloud handles anova JSON."""
        import numpy as np
        import pandas as pd

        cli = str(REPO_ROOT / "skills/viz-shared/plot_cli.py")
        ss_cli = str(REPO_ROOT / "skills/stat-test/scripts/stat_suite.py")
        rng = np.random.default_rng(340)

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            # 1) grouped-bar --stats compare2.json (verify code reads 'welch' key and renders cleanly)
            df2 = pd.DataFrame({
                "g": ["Ctrl"] * 20 + ["Treat"] * 20,
                "v": np.concatenate([rng.normal(20, 3, 20), rng.normal(26, 3, 20)]),
            })
            p2 = td / "c2.csv"
            df2.to_csv(p2, index=False)
            j2 = td / "c2.json"
            self.assertEqual(subprocess.run([sys.executable, ss_cli, "compare2", str(p2), "--group", "g", "--value", "v", "--json-out", str(j2)], capture_output=True, text=True).returncode, 0)
            r_gb = subprocess.run([sys.executable, cli, "grouped-bar", "--csv", str(p2), "--x", "g", "--value", "v", "--stats", str(j2), "--title", "两组对比", "--out", str(td / "gb2"), "--strict-qa"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r_gb.returncode, 0, r_gb.stderr)

            # 2) forest --regress-json logistic.json --csv (OR scale + SHA-256 mismatch block)
            x1 = rng.normal(0, 1, 80)
            g_cat = rng.choice(["Low", "High"], size=80)
            pr = 1.0 / (1.0 + np.exp(-(-0.2 + 1.1 * x1 + 1.0 * (g_cat == "High"))))
            yb = (rng.uniform(0, 1, 80) < pr).astype(int)
            p_l1, p_l2 = td / "l1.csv", td / "l2.csv"
            pd.DataFrame({"yb": yb, "x1": x1, "grp": g_cat}).to_csv(p_l1, index=False)
            pd.DataFrame({"yb": yb, "x1": x1 + 2.0, "grp": g_cat}).to_csv(p_l2, index=False)
            jl = td / "log.json"
            self.assertEqual(subprocess.run([sys.executable, ss_cli, "logistic", str(p_l1), "--y", "yb", "--x", "x1,grp", "--json-out", str(jl)], capture_output=True, text=True).returncode, 0)
            r_fok = subprocess.run([sys.executable, cli, "forest", "--regress-json", str(jl), "--csv", str(p_l1), "--title", "Logistic OR 森林图", "--out", str(td / "f_or"), "--strict-qa"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r_fok.returncode, 0, r_fok.stderr)
            r_fbad = subprocess.run([sys.executable, cli, "forest", "--regress-json", str(jl), "--csv", str(p_l2), "--out", str(td / "f_bad")], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(r_fbad.returncode, 0)
            self.assertIn("STAT_DATA_MISMATCH", r_fbad.stderr)

            # 3) raincloud --stats anova.json (3 groups)
            df3 = pd.DataFrame({
                "g": ["A"] * 15 + ["B"] * 15 + ["C"] * 15,
                "v": np.concatenate([rng.normal(10, 1.5, 15), rng.normal(14, 1.5, 15), rng.normal(18, 1.5, 15)]),
            })
            p3 = td / "a3.csv"
            df3.to_csv(p3, index=False)
            j3 = td / "a3.json"
            self.assertEqual(subprocess.run([sys.executable, ss_cli, "anova", str(p3), "--group", "g", "--value", "v", "--json-out", str(j3)], capture_output=True, text=True).returncode, 0)
            r_rc3 = subprocess.run([sys.executable, cli, "raincloud", "--csv", str(p3), "--group", "g", "--value", "v", "--stats", str(j3), "--title", "三组分布对比", "--out", str(td / "rc3"), "--strict-qa"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r_rc3.returncode, 0, r_rc3.stderr)


    def test_v401_forest_categorical_nan_whitespace_and_cyclic_dag(self):
        """v4.0.1: forest SHA-256 matches numeric-coded categoricals with NaN & whitespace strings; cyclic DAG rejected."""
        import numpy as np
        import pandas as pd

        cli = str(REPO_ROOT / "skills/viz-shared/plot_cli.py")
        ss_cli = str(REPO_ROOT / "skills/stat-test/scripts/stat_suite.py")
        ad = _load_module("academic_diagrams_v401", "skills/plot-diagram/scripts/academic_diagrams.py")

        # 1) Cyclic causal DAG (self-loop and directed 3-cycle) must raise ValueError
        with self.assertRaisesRegex(ValueError, "self-loop|acyclic"):
            ad.build_causal_dag({
                "nodes": [{"id": "A", "x": 100, "y": 100}],
                "edges": [{"from": "A", "to": "A"}],
            })
        with self.assertRaisesRegex(ValueError, "cycle|acyclic"):
            ad.build_causal_dag({
                "nodes": [
                    {"id": "A", "x": 100, "y": 100},
                    {"id": "B", "x": 200, "y": 100},
                    {"id": "C", "x": 150, "y": 200},
                ],
                "edges": [
                    {"from": "A", "to": "B"},
                    {"from": "B", "to": "C"},
                    {"from": "C", "to": "A"},
                ],
            })

        # 2) forest --regress-json --csv handles numeric-coded categorical with NaN & whitespace text categoricals
        rng = np.random.default_rng(401)
        n = 90
        x1 = rng.normal(0, 1, n)
        tier = rng.choice([1, 2, 3], size=n).astype(float)
        tier[5] = np.nan  # forces float dtype with NaN on numeric-coded categorical
        region = np.array([" East " if i % 3 == 0 else (" West " if i % 3 == 1 else " North") for i in range(n)])
        y = 1.0 + 1.5 * x1 + 2.0 * (np.nan_to_num(tier) == 2) + 1.2 * (np.char.strip(region) == "West") + rng.normal(0, 0.5, n)
        yb = (rng.uniform(0, 1, n) < (1.0 / (1.0 + np.exp(-(-0.2 + 1.1 * x1 + 0.9 * (np.char.strip(region) == "West")))))).astype(int)

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            p1 = td / "cat_nan.csv"
            p2 = td / "cat_nan_tampered.csv"
            df1 = pd.DataFrame({"y": y, "yb": yb, "x1": x1, "tier": tier, "region": region})
            df1.to_csv(p1, index=False)
            df2 = df1.copy()
            df2["y"] = df2["y"] + 2.0
            df2.to_csv(p2, index=False)

            jr = td / "reg.json"
            self.assertEqual(
                subprocess.run(
                    [sys.executable, ss_cli, "regress", str(p1), "--y", "y", "--x", "x1,tier,region", "--categorical", "tier", "--json-out", str(jr)],
                    capture_output=True, text=True, encoding="utf-8",
                ).returncode,
                0,
            )
            ok_r = subprocess.run(
                [sys.executable, cli, "forest", "--regress-json", str(jr), "--csv", str(p1), "--out", str(td / "f_reg_ok"), "--strict-qa"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(ok_r.returncode, 0, ok_r.stderr)
            bad_r = subprocess.run(
                [sys.executable, cli, "forest", "--regress-json", str(jr), "--csv", str(p2), "--out", str(td / "f_reg_bad")],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertNotEqual(bad_r.returncode, 0)
            self.assertIn("STAT_DATA_MISMATCH", bad_r.stderr)

            jl = td / "log.json"
            self.assertEqual(
                subprocess.run(
                    [sys.executable, ss_cli, "logistic", str(p1), "--y", "yb", "--x", "x1,tier,region", "--categorical", "tier", "--json-out", str(jl)],
                    capture_output=True, text=True, encoding="utf-8",
                ).returncode,
                0,
            )
            ok_l = subprocess.run(
                [sys.executable, cli, "forest", "--regress-json", str(jl), "--csv", str(p1), "--out", str(td / "f_log_ok"), "--strict-qa"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(ok_l.returncode, 0, ok_l.stderr)
            self.assertIn("样本内 ROC-AUC", (REPO_ROOT / "skills/viz-shared/plot_cli.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
