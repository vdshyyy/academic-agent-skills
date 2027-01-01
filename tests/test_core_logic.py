#!/usr/bin/env python3
"""Core behavioral unit tests for academic-agent-skills (run in CI and locally)."""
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

    def test_audit_paper_integer_zero_not_stripped(self):
        """Regression test: integer trailing zeros (80, 100, 1200) must NEVER be stripped to 8, 1, 12."""
        audit = _load_module("audit_paper", "skills/math-reviewer/scripts/audit_paper.py")
        c80 = audit._build_numeric_candidates(80)
        c100 = audit._build_numeric_candidates(100)
        c1200 = audit._build_numeric_candidates(1200)
        self.assertIn("80", c80)
        self.assertNotIn("8", c80)
        self.assertIn("100", c100)
        self.assertNotIn("1", c100)
        self.assertIn("1200", c1200)
        self.assertNotIn("12", c1200)
        # Decimal trailing zeros still normalize cleanly (12.50 -> 12.5)
        c125 = audit._build_numeric_candidates(12.50)
        self.assertIn("12.5", c125)

        # Paper containing wrong number '8%' must NOT match frozen value 80%
        with tempfile.TemporaryDirectory() as tmp:
            fn = Path(tmp) / "frozen_numbers.json"
            fn.write_text(json.dumps({"paper_claims": {"recall": {"value": 80, "unit": "%", "label": "召回率"}}}), encoding="utf-8")
            _, matched, missing, _ = audit.check_frozen_numbers("模型召回率仅为 8%。", str(fn))
            self.assertEqual(len(matched), 0)
            self.assertEqual(len(missing), 1)

    def test_audit_paper_omml_leak_and_adjacent_context_swap(self):
        """Verify OMML raw LaTeX detection and clause-level adjacent metric swap detection."""
        audit = _load_module("audit_paper", "skills/math-reviewer/scripts/audit_paper.py")

        # 1. OMML leak scanner catches raw LaTeX control sequences in <m:t>
        omml_hits, _ = audit.check_formula_leaks(
            "正文无残留。",
            [{"source": "word/document.xml", "text": r"\min_{\mathbf{s}} \frac{1}{2}"}],
            "docx",
        )
        self.assertGreaterEqual(len(omml_hits), 1)

        # 2. Adjacent clause metric swap (NO filler text between swapped metrics!)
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
            swapped_adjacent = "模型的准确率为 80%，召回率为 95%。"
            mode, matched, missing, warnings = audit.check_frozen_numbers(swapped_adjacent, str(fn))
            self.assertEqual(mode, "explicit")
            self.assertEqual(len(missing), 0)
            ctx_warns = [w for w in warnings if w["category"] == "数值冻结-上下文错位"]
            self.assertEqual(len(ctx_warns), 2, f"Expected 2 adjacent context swap warnings, got: {warnings}")

            # Correctly paired adjacent sentence must pass with 0 context warnings
            correct_adjacent = "模型的准确率为 95%，召回率为 80%。"
            _, _, missing_ok, warns_ok = audit.check_frozen_numbers(correct_adjacent, str(fn))
            self.assertEqual(len(missing_ok), 0)
            self.assertEqual([w for w in warns_ok if w["category"] == "数值冻结-上下文错位"], [])

    def test_stat_clean_missing_mechanism_rigor_and_downstream_advice(self):
        """Verify missing_mechanism never claims proven MCAR and downstream report triggers updated advice."""
        try:
            import numpy as np
            import pandas as pd
            import scipy  # noqa: F401
        except ImportError:
            self.skipTest("numpy/pandas/scipy not installed")

        mr = _load_module("make_report", "skills/stat-clean/scripts/make_report.py")

        # Case 1: Single column (no numeric covariates) -> must NOT assert MCAR
        df_single = pd.DataFrame({"x": [np.nan] * 25 + list(range(40))})
        msg_single = mr.missing_mechanism(df_single, "x")
        self.assertIsNotNone(msg_single)
        self.assertFalse(msg_single.startswith("MCAR"), f"Should not claim MCAR: {msg_single}")
        self.assertIn("无法", msg_single)

        # Case 2: Independent missingness -> must explicitly state cannot prove MCAR / must rule out MNAR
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

        # Case 3: Strongly associated missingness -> reject MCAR AND trigger downstream report suggestion
        y_dep = np.concatenate([rng.normal(10, 1, 40), rng.normal(0, 1, 160)])
        df_dep = pd.DataFrame({"x": x, "y_dep": y_dep})
        msg_dep = mr.missing_mechanism(df_dep, "x")
        self.assertIsNotNone(msg_dep)
        self.assertIn("拒绝 MCAR", msg_dep)
        self.assertIn("MNAR", msg_dep)
        full_md = mr.build(df_dep, "dep_test")
        self.assertIn("已拒绝 MCAR（提示 MAR 或 MNAR）", full_md)

    def test_stat_test_compare2_opposite_direction_and_cohen_d_ci(self):
        """Regression test: opposite-direction counterexample + Cohen's d 95% CI + zero-variance guard."""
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

        # 1. Zero-variance distinct constant groups must NOT return d=0.0
        d_const_diff = ss._signed_cohen_d(np.array([5.0, 5.0, 5.0, 5.0]), np.array([10.0, 10.0, 10.0, 10.0]))
        self.assertTrue(math.isnan(d_const_diff), f"Expected NaN when sp=0 and diff!=0, got {d_const_diff}")
        d_const_same = ss._signed_cohen_d(np.array([5.0, 5.0, 5.0]), np.array([5.0, 5.0, 5.0]))
        self.assertEqual(d_const_same, 0.0)

        # 2. Opposite direction counterexample + Cohen's d 95% CI presence
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "skewed.csv"
            pd.DataFrame(
                {
                    "group": ["A"] * 5 + ["B"] * 5,
                    "val": [1, 2, 3, 4, 50, 5, 6, 7, 8, 9],
                }
            ).to_csv(csv_path, index=False)
            args = types.SimpleNamespace(input=str(csv_path), sheet=None, group="group", value="val")
            report = ss.cmd_compare2(args)
            self.assertIn("方向相反", report)
            self.assertIn("95% CI", report)
            self.assertNotIn("方向及显著性结论一致", report)
            self.assertNotIn("稳健性复核方向一致", report)

    def test_plot_sci_km_logrank_labeled_asymptotic(self):
        """Regression test: chi-square log-rank test in plot-sci must not be mislabeled as Exact."""
        src = (REPO_ROOT / "skills/plot-sci/templates/s5_kaplan_meier_risktable.py").read_text(encoding="utf-8")
        self.assertNotIn("Exact Two-Group Log-Rank", src)
        self.assertNotIn("Exact Mantel-Haenszel", src)
        self.assertIn("Asymptotic", src)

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
