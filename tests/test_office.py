"""Domain-organized unit tests (test_office)."""
from __future__ import annotations
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests._test_helpers import REPO_ROOT, load_module as _load_module


class TestOfficeAndInfraSkills(unittest.TestCase):
    def test_install_skills_all_profiles(self):
        """Verify install_skills.py across all 4 profiles (18 active + 2 shared bundles in 'all')."""
        inst = _load_module("install_skills_v330", "install_skills.py")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            for prof in ("all", "stat-viz", "office", "math"):
                bundles = inst.install_profile(td / f"dry_{prof}", prof, dry_run=True)
                for skill in ("stat-ml", "stat-survey", "stat-research"):
                    self.assertEqual(skill in bundles, prof != "office")
                self.assertIn("viz-shared", bundles, f"Profile {prof} missing viz-shared")
            all_bundles = inst.install_profile(td / "dry_all_check", "all", dry_run=True)
            self.assertEqual(len(all_bundles), 20)
            self.assertNotIn("office-ppt-tpl", all_bundles)
            self.assertNotIn("office-ppt-free", all_bundles)

            real_target = td / "installed_stat_viz"
            inst.install_profile(real_target, "stat-viz", dry_run=False)
            self.assertTrue((real_target / "viz-shared" / "plot_cli.py").is_file())
            self.assertTrue((real_target / "stat-test" / "scripts" / "stat_suite.py").is_file())

    def test_v312_new_doc_markdown_edges(self):
        """Red-team regression v3.1.2: new_doc.js bullet/table bold, unnumbered formula, bold+math & default template."""
        import zipfile
        audit = _load_module("audit_paper_v312", "skills/math-reviewer/scripts/audit_paper.py")
        ow_dir = REPO_ROOT / "skills/office-word"
        if not (ow_dir / "node_modules/docx").is_dir():
            self.skipTest("office-word node_modules absent")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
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

    def test_v330_new_doc_star_math_and_citation_guards(self):
        """v3.3.0: explicit $f^*(x)$/$a*b$ stay intact; array a[1], [0,1] & interval 区间[1,2] are NOT superscripted while 文献[1,2] IS."""
        import zipfile
        import xml.etree.ElementTree as ET
        ow_dir = REPO_ROOT / "skills/office-word"
        if not (ow_dir / "node_modules/docx").is_dir():
            self.skipTest("office-word node_modules absent")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            p_md = td / "guards.md"
            p_md.write_text(
                "# 边界护栏验证\n\n"
                "最优函数 $f^*(x)$ 与卷积 $a * b$ 以及最优值函数 Q* 均正常渲染。\n\n"
                "数组元素 a[1] 取值位于区间[1,2] 与范围 [0, 1] 内，详见既往研究[1,2] 与文献[3]。\n\n"
                "AI 使用声明：仅用于自动回归测试。\n",
                encoding="utf-8",
            )
            p_docx = td / "guards.docx"
            r = subprocess.run(["node", str(ow_dir / "scripts/new_doc.js"), str(p_md), str(p_docx)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)

            r_val = subprocess.run([sys.executable, str(ow_dir / "scripts/office/validate.py"), str(p_docx)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r_val.returncode, 0, r_val.stdout + r_val.stderr)

            w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            with zipfile.ZipFile(p_docx) as zf:
                root = ET.fromstring(zf.read("word/document.xml"))
            sup_texts = []
            for r_el in root.iter(f"{w_ns}r"):
                rpr = r_el.find(f"{w_ns}rPr")
                va = rpr.find(f"{w_ns}vertAlign") if rpr is not None else None
                if va is not None and va.attrib.get(f"{w_ns}val") == "superscript":
                    sup_texts.append("".join(t.text or "" for t in r_el.iter(f"{w_ns}t")))
            self.assertIn("[1,2]", sup_texts)
            self.assertIn("[3]", sup_texts)
            # Only the 2 real citations should be superscripted (NOT a[1], 区间[1,2], or [0, 1])
            self.assertEqual(sup_texts, ["[1,2]", "[3]"])

    def test_v331_new_doc_no_toc_and_portrait_diagram_height(self):
        """v3.3.1: new_doc.js --no-toc suppresses standalone TOC page, and tall portrait diagrams preserve >400px height."""
        import zipfile
        import xml.etree.ElementTree as ET
        from PIL import Image

        ow_dir = REPO_ROOT / "skills/office-word"
        if not (ow_dir / "node_modules/docx").is_dir():
            self.skipTest("office-word node_modules absent")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            # Create a tall portrait PNG (800 x 1100, ratio 1.375 > 0.9)
            tall_png = td / "tall_diag.png"
            Image.new("RGB", (800, 1100), color=(240, 245, 248)).save(tall_png)

            p_md = td / "short.md"
            p_md.write_text(
                "# 短篇课程实证报告\n\n"
                "## 摘要\n\n"
                "本报告测试短文关闭目录页以及纵向框架图防压糊高度上限。\n\n"
                "关键词：实验报告；纵图高度；无目录开关\n\n"
                "## 一、方法框架\n\n"
                "![图 1 纵向方法框架图](tall_diag.png)\n"
                "图 1 纵向方法框架图\n",
                encoding="utf-8",
            )
            p_docx = td / "short_notoc.docx"
            r = subprocess.run(
                ["node", str(ow_dir / "scripts/new_doc.js"), str(p_md), str(p_docx), "--no-toc"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            with zipfile.ZipFile(p_docx) as zf:
                xml_str = zf.read("word/document.xml").decode("utf-8")
            self.assertNotIn("TOC ", xml_str, "--no-toc should suppress Word TOC field")
            self.assertNotIn("目  录", xml_str)

            # Check image extent cy > 450 px (1 px = 9525 EMU -> 450*9525 = 4286250 EMU; 640 px = 6096000 EMU)
            wp_ns = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
            root = ET.fromstring(xml_str.encode("utf-8"))
            extents = [int(el.attrib["cy"]) for el in root.iter(f"{wp_ns}extent") if "cy" in el.attrib]
            self.assertTrue(extents, "Expected drawing extent in docx")
            self.assertGreater(max(extents), 500 * 9525, f"Tall portrait diagram was crushed: {extents}")

    def test_v340_new_doc_adaptive_wide_table_column_widths(self):
        """v3.4.0: >=3-column pipe tables allocate content-weighted column widths (wide CI col > narrow VIF col)."""
        import zipfile
        import xml.etree.ElementTree as ET

        ow_dir = REPO_ROOT / "skills/office-word"
        if not (ow_dir / "node_modules/docx").is_dir():
            self.skipTest("office-word node_modules absent")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            p_md = td / "wide_tbl.md"
            p_md.write_text(
                "# 回归表自适应列宽测试\n\n"
                "表 1 回归系数汇总\n\n"
                "| 变量 | B | OLS 95% CI | HC3 95% CI | p | VIF |\n"
                "|---|---|---|---|---|---|\n"
                "| `region[West]` | +2.4102 | [+2.1105, +2.7099] | [+2.0912, +2.7292] | <0.001 | 1.12 |\n",
                encoding="utf-8",
            )
            p_docx = td / "wide_tbl.docx"
            r = subprocess.run(["node", str(ow_dir / "scripts/new_doc.js"), str(p_md), str(p_docx)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            with zipfile.ZipFile(p_docx) as zf:
                root = ET.fromstring(zf.read("word/document.xml"))
            tbls = list(root.iter(f"{w_ns}tbl"))
            self.assertTrue(tbls)
            grid_ws = [int(gc.attrib[f"{w_ns}w"]) for gc in tbls[0].iter(f"{w_ns}gridCol")]
            self.assertEqual(len(grid_ws), 6)
            self.assertEqual(sum(grid_ws), 9070)
            # Column 2 (OLS 95% CI) must be strictly wider than Column 5 (VIF)
            self.assertGreater(grid_ws[2], grid_ws[5] * 1.4, f"Expected wide CI col > 1.4x VIF col, got {grid_ws}")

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
