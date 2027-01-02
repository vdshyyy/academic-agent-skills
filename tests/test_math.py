"""Domain-organized unit tests (test_math)."""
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


class TestMathAndAuditSkills(unittest.TestCase):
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


    def test_v321_latex_paper_security_and_path_isolation(self):
        """v3.2.1: direct unit test of math-shared latex_paper.py path containment, comment stripping & doctor JSON."""
        lp = _load_module("latex_paper_v321", "skills/math-shared/tools/latex/scripts/latex_paper.py")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp).resolve()
            safe = lp._inside(td / "sub/main.tex", td)
            self.assertTrue(str(safe).startswith(str(td)))
            with self.assertRaises(ValueError):
                lp._inside(td / "../outside.tex", td)
            stripped = lp._strip_comments("real text % hidden comment\n100\\% valid")
            self.assertNotIn("hidden comment", stripped)
            self.assertIn("100\\% valid", stripped)
            # doctor CLI must run cleanly without crashing even if xelatex is absent
            lp_cli = str(REPO_ROOT / "skills/math-shared/tools/latex/scripts/latex_paper.py")
            r = subprocess.run([sys.executable, lp_cli, "doctor", "--engine", "xelatex", "--bibliography-backend", "none"], capture_output=True, text=True, encoding="utf-8")
            self.assertIn(r.returncode, (0, 1), r.stderr)
            self.assertNotIn("Traceback", r.stderr)


    def test_v330_audit_paper_stat_phrase_and_skill_mutual_exclusion(self):
        """v3.3.0: legitimate '显著提升' is not flagged as AIGC fluff; all 18 active skills declare mutual-exclusion boundaries."""
        audit = _load_module("audit_paper_v330", "skills/math-reviewer/scripts/audit_paper.py")
        self.assertNotIn("显著提升", audit.AIGC_PHRASES_ZH)

        skill_mds = sorted((REPO_ROOT / "skills").glob("*/SKILL.md"))
        self.assertEqual(len(skill_mds), 18, f"Expected 18 active SKILL.md files, found {[p.parent.name for p in skill_mds]}")
        for sm in skill_mds:
            head = sm.read_text(encoding="utf-8")[:1200]
            self.assertIn("Do NOT use for", head, f"{sm.parent.name}/SKILL.md missing 'Do NOT use for'")


if __name__ == "__main__":
    unittest.main()
