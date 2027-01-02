"""Domain-organized unit tests (test_office)."""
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


class TestOfficeAndInfraSkills(unittest.TestCase):
    def test_office_ppt_free_renderer_target_exists(self):
        """Regression test: office-ppt-free must point to office-ppt-tpl, not legacy gorden-ppt-skill."""
        src = (REPO_ROOT / "skills/office-ppt-free/scripts/render_slides.py").read_text(encoding="utf-8")
        self.assertNotIn("gorden-ppt-skill", src)
        self.assertIn("office-ppt-tpl", src)
        target = REPO_ROOT / "skills/office-ppt-tpl/scripts/render_slides.py"
        self.assertTrue(target.is_file(), f"Missing shared renderer: {target}")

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


    def test_v321_office_ppt_free_pptx_build_direct(self):
        """v3.2.1: direct test of office-ppt-free pptx_build.py JSON -> PPTX multi-layout build & scan.py."""
        from pptx import Presentation

        pb = str(REPO_ROOT / "skills/office-ppt-free/scripts/pptx_build.py")
        sc = str(REPO_ROOT / "skills/office-ppt-free/scripts/scan.py")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            spec_p = td / "deck.json"
            spec_p.write_text(json.dumps({
                "theme": {"name": "academic", "primary": "#002EA6", "accent": "#F26D13"},
                "slides": [
                    {"kind": "cover", "kicker": "学术工作台", "title": "研究进展汇报", "subtitle": "确定性脚本验证", "meta": "2027"},
                    {"kind": "bullets", "kicker": "核心结果", "title": "误差较基准明显收敛", "bullets": ["**关键发现**：测试覆盖率达标", "全部双平台校验通过"]},
                    {"kind": "table", "kicker": "对比表", "title": "方案指标汇总", "headers": ["方案", "误差"], "rows": [["基准", "0.18"], ["改进", "0.05"]]},
                ],
            }, ensure_ascii=False), encoding="utf-8")
            out_ppt = td / "deck.pptx"
            r = subprocess.run([sys.executable, pb, str(spec_p), str(out_ppt)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            prs = Presentation(str(out_ppt))
            self.assertEqual(len(prs.slides), 3)
            r_sc = subprocess.run([sys.executable, sc, str(out_ppt)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r_sc.returncode, 0, r_sc.stdout + r_sc.stderr)


if __name__ == "__main__":
    unittest.main()
