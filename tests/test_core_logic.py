#!/usr/bin/env python3
"""Core behavioral unit tests for academic-agent-skills (run in CI and locally)."""
from __future__ import annotations

import importlib.util
import json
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

    def test_audit_paper_omml_leak_and_context_swap(self):
        """Verify OMML raw LaTeX detection and context_keywords swap detection."""
        audit = _load_module("audit_paper", "skills/math-reviewer/scripts/audit_paper.py")

        # 1. OMML leak scanner catches raw LaTeX control sequences in <m:t>
        omml_hits, _ = audit.check_formula_leaks(
            "正文无残留。",
            [{"source": "word/document.xml", "text": r"\min_{\mathbf{s}} \frac{1}{2}"}],
            "docx",
        )
        self.assertGreaterEqual(len(omml_hits), 1)

        # 2. Context-keyword check catches swapped metrics (Accuracy 95% vs Recall 80%)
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
            # Deliberately put 200+ filler chars between swapped metrics so window doesn't cross-match
            swapped_text = "模型最终评估结果：准确率达到 80%。" + ("测试段落占位文本。" * 25) + "同时模型召回率为 95%。"
            mode, matched, missing, warnings = audit.check_frozen_numbers(swapped_text, str(fn))
            self.assertEqual(mode, "explicit")
            self.assertEqual(len(missing), 0)
            ctx_warns = [w for w in warnings if w["category"] == "数值冻结-上下文错位"]
            self.assertEqual(len(ctx_warns), 2, f"Expected 2 context swap warnings, got: {warnings}")

    def test_stat_clean_missing_mechanism_rigor(self):
        """Verify missing_mechanism never claims proven MCAR and distinguishes MCAR rejection."""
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

        # Case 3: Strongly associated missingness -> reject MCAR, mention both MAR and MNAR
        y_dep = np.concatenate([rng.normal(10, 1, 40), rng.normal(0, 1, 160)])
        df_dep = pd.DataFrame({"x": x, "y_dep": y_dep})
        msg_dep = mr.missing_mechanism(df_dep, "x")
        self.assertIsNotNone(msg_dep)
        self.assertIn("拒绝 MCAR", msg_dep)
        self.assertIn("MNAR", msg_dep)

    def test_stat_test_compare2_opposite_direction_counterexample(self):
        """Regression test: A=[1,2,3,4,50] vs B=[5,6,7,8,9] has positive mean diff (+5) but negative r_rb (-0.6)."""
        try:
            import numpy as np  # noqa: F401
            import pandas as pd
            import pingouin  # noqa: F401
        except ImportError:
            self.skipTest("pandas/pingouin not installed")

        stat_scripts = str(REPO_ROOT / "skills/stat-test/scripts")
        if stat_scripts not in sys.path:
            sys.path.insert(0, stat_scripts)
        ss = _load_module("stat_suite", "skills/stat-test/scripts/stat_suite.py")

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
            self.assertNotIn("方向及显著性结论一致", report)
            self.assertNotIn("稳健性复核方向一致", report)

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
