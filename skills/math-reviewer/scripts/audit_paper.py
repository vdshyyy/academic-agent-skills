#!/usr/bin/env python3
"""
Deterministic pre-submission auditor for mathematical modeling papers
(.docx, .pdf, .tex, .md). Zero extra third-party dependencies beyond stdlib
(+ optional pymupdf for .pdf).

Checks:
1. Anonymity leaks (Word core metadata, absolute user paths, university/name patterns, custom banned words)
2. Internal workflow / agent term leaks (M1/P1/P2/W1/W2, Subagent, 复现清单, 门禁, Checkpoint...)
3. High-frequency AIGC boilerplate phrases density & context snippets
4. Markdown / placeholder residuals (**, ```, $...$, [待补充], TODO, TBD)
5. Figure / Table numbering continuity & orphan detection (图1/表1 / Figure 1/Table 1)
6. AI usage disclosure section presence check
"""

import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter


INTERNAL_LEAK_PATTERNS = [
    r"\b(?:M1|P1|P2|W1|W2)\b",
    r"Subagent",
    r"复现清单",
    r"证据大纲",
    r"质检简报",
    r"质检回执",
    r"阶段内独立门禁",
    r"内容冻结",
    r"Checkpoint\s*V?\d*",
    r"Claim-Evidence",
    r"math-modeler|math-coder|math-writer|math-reviewer",
    r"frozen_numbers\.json|进度快照\.md",
]

AIGC_PHRASES_ZH = [
    "综上所述", "总而言之", "值得注意的是", "显而易见", "不难发现",
    "毋庸置疑", "由此可见", "显著提升", "有效缓解", "深度融合",
    "赋能", "抓手", "闭环", "全方位", "多维度", "卓有成效",
    "至关重要", "极大地", "完美地", "不言而喻",
]

AIGC_PHRASES_EN = [
    "in conclusion, it is worth noting", "delve into", "tapestry",
    "pivotal role", "seamless integration", "underscores the importance",
    "comprehensive framework", "paramount importance", "testament to",
]

PLACEHOLDER_PATTERNS = [
    (r"\[待补充\]|\[TODO[^\]]*\]|\bTODO\b|\bTBD\b|待填写|待完善|XXX", "占位符残留"),
    (r"\*\*[^*\n]{1,60}\*\*", "Markdown 粗体残留 (**...**)"),
    (r"```", "Markdown 代码块围栏残留 (```)"),
    (r"(?m)^\s*#{1,6}\s+\S+", "Markdown 标题符号残留 (# )"),
    (r"\$\$[^$\n]{1,120}\$\$", "未转换的 LaTeX 块级公式定界符 ($$...$$)"),
]

ANONYMITY_REGEXES = [
    (r"[A-Za-z]:\\Users\\[^\\\s\"'<>|]+", "Windows 本机绝对路径泄露"),
    (r"/Users/[^/\s\"'<>|]+|/home/[^/\s\"'<>|]+", "Unix 本机绝对路径泄露"),
    (r"(?:[\u4e00-\u9fa5]{2,10}(?:大学|学院|职业技术学院))", "疑似高校/学院名称（核查是否属于赛题背景，切忌泄露参赛队单位）"),
    (r"(?:指导老?师|指导教师|队员|参赛队员|学号)\s*[:：]\s*\S+", "疑似参赛人员/指导老师信息泄露"),
]


def extract_docx(path):
    paragraphs = []
    meta = {}
    with zipfile.ZipFile(path, "r") as z:
        # Core properties metadata
        if "docProps/core.xml" in z.namelist():
            root = ET.fromstring(z.read("docProps/core.xml"))
            for elem in root.iter():
                tag = elem.tag.split("}")[-1]
                if tag in ("creator", "lastModifiedBy", "title", "subject", "keywords") and elem.text:
                    meta[tag] = elem.text.strip()
        # Document body XML
        xml_targets = [n for n in z.namelist() if n in ("word/document.xml",) or re.match(r"word/(header|footer)\d+\.xml$", n)]
        for name in xml_targets:
            root = ET.fromstring(z.read(name))
            ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            for p in root.iter(f"{ns}p"):
                texts = [t.text for t in p.iter(f"{ns}t") if t.text]
                line = "".join(texts).strip()
                if line:
                    paragraphs.append(f"[{os.path.basename(name)}] {line}" if name != "word/document.xml" else line)
    return "\n".join(paragraphs), meta


def extract_pdf(path):
    try:
        import fitz  # pymupdf
    except ImportError:
        raise RuntimeError("读取 PDF 需要 pymupdf (fitz)，当前环境未安装。")
    doc = fitz.open(path)
    meta = {k: v for k, v in (doc.metadata or {}).items() if v}
    pages = [page.get_text("text") for page in doc]
    meta["page_count"] = len(pages)
    doc.close()
    return "\n".join(pages), meta


def extract_text_file(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read(), {}


def load_document(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        return extract_docx(path), "docx"
    if ext == ".pdf":
        return extract_pdf(path), "pdf"
    if ext in (".tex", ".md", ".txt"):
        return extract_text_file(path), ext.lstrip(".")
    raise ValueError(f"不支持的文件类型: {ext}（支持 .docx / .pdf / .tex / .md）")


def find_snippets(text, pattern, flags=0, max_hits=5):
    hits = []
    for m in re.finditer(pattern, text, flags):
        start = max(0, m.start() - 25)
        end = min(len(text), m.end() + 25)
        snippet = text[start:end].replace("\n", " ").strip()
        hits.append({"match": m.group(0), "context": snippet})
        if len(hits) >= max_hits:
            break
    total = sum(1 for _ in re.finditer(pattern, text, flags))
    return total, hits


def check_numbering(text, label_zh, label_en):
    # Matches 图 1 / 图1 / Figure 1 / Fig. 1 (integer main numbers)
    pat = rf"(?:{label_zh}\s*(\d+)(?:\.\d+)?|(?:{label_en})\.?\s*(\d+)(?:\.\d+)?)"
    nums = []
    for m in re.finditer(pat, text, re.IGNORECASE):
        n = m.group(1) or m.group(2)
        if n and int(n) < 200:
            nums.append(int(n))
    if not nums:
        return {"count": 0, "unique": [], "missing": [], "single_mention_suspects": []}
    counts = Counter(nums)
    uniq = sorted(counts.keys())
    expected = list(range(1, max(uniq) + 1))
    missing = [x for x in expected if x not in counts]
    # Usually a figure/table appears at least twice: once in caption + once in body citation
    single_mentions = sorted([k for k, v in counts.items() if v == 1])
    return {
        "total_mentions": len(nums),
        "unique_count": len(uniq),
        "max_num": max(uniq),
        "missing": missing,
        "single_mention_suspects": single_mentions,
    }


def check_frozen_numbers(text, numbers_path):
    """Cross-check canonical numbers from results/frozen_numbers.json against paper text."""
    with open(numbers_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    missing = []
    matched = []
    unit_warnings = []

    # Normalize comma-formatted numbers in text for comparison (e.g., 1,234.5 -> 1234.5)
    norm_text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)

    for key, spec in data.items():
        if isinstance(spec, bool):
            continue
        if isinstance(spec, (int, float)):
            val, unit, label = spec, "", key
        elif isinstance(spec, dict) and "value" in spec:
            val = spec.get("value")
            unit = (spec.get("unit") or "").strip()
            label = spec.get("label") or key
        else:
            continue
        if val is None:
            continue

        # Build candidate string representations (exact, 1..4 decimals, integer if whole)
        candidates = set()
        if isinstance(val, (int, float)):
            candidates.add(str(val))
            fval = float(val)
            if fval.is_integer():
                candidates.add(str(int(fval)))
            for dec in (1, 2, 3, 4):
                candidates.add(f"{fval:.{dec}f}")
                candidates.add(f"{fval:.{dec}f}".rstrip("0").rstrip("."))
        else:
            candidates.add(str(val).strip())

        found_str = None
        for cand in sorted(candidates, key=len, reverse=True):
            if not cand:
                continue
            # Ensure numeric boundaries so '14.2' does not spuriously match '14.28' or '214.2'
            pat = rf"(?<![\d.]){re.escape(cand)}(?![\d.])"
            if re.search(pat, norm_text):
                found_str = cand
                break

        if found_str is not None:
            matched.append({"key": key, "label": label, "value": val, "matched_as": found_str})
            if unit and unit not in text:
                unit_warnings.append({
                    "category": "数值冻结-单位缺失",
                    "detail": f"冻结指标 `{label}` ({val}{unit}) 的数值已出现，但全文未检出单位 `{unit}`，请核对单位口径是否一致",
                })
        else:
            missing.append({"key": key, "label": label, "value": val, "unit": unit})

    return matched, missing, unit_warnings


def audit(path, contest="cumcm", extra_banned=None, numbers_path=None):
    (text, meta), doc_type = load_document(path)
    p0_issues = []
    p1_warnings = []
    info = {
        "file": os.path.abspath(path),
        "doc_type": doc_type,
        "contest": contest,
        "char_count": len(text),
        "zh_char_count": len(re.findall(r"[\u4e00-\u9fa5]", text)),
        "en_word_count": len(re.findall(r"\b[A-Za-z]{2,}\b", text)),
        "metadata": meta,
    }

    # 1. Anonymity metadata check
    for field in ("creator", "lastModifiedBy", "author"):
        val = (meta.get(field) or "").strip()
        if val and val.lower() not in ("", "unknown", "user", "anonymous", "author", "python-docx", "docx"):
            p0_issues.append({
                "category": "匿名性-元数据",
                "detail": f"文档属性 `{field}` 包含非匿名值: `{val}`（交卷前请在 Word 文件->信息->检查文档中清除个人属性）",
            })

    # 1b. Anonymity text patterns
    for pat, label in ANONYMITY_REGEXES:
        total, hits = find_snippets(text, pat)
        if total > 0:
            sev_list = p0_issues if "路径" in label or "参赛" in label else p1_warnings
            sev_list.append({
                "category": "匿名性-正文",
                "detail": f"{label}（命中 {total} 处）",
                "samples": hits[:3],
            })

    # 1c. User custom banned strings
    for term in (extra_banned or []):
        term = term.strip()
        if not term:
            continue
        total, hits = find_snippets(text, re.escape(term), re.IGNORECASE)
        if total > 0:
            p0_issues.append({
                "category": "匿名性-自定义禁词",
                "detail": f"命中敏感词 `{term}` 共 {total} 处",
                "samples": hits[:3],
            })

    # 2. Internal workflow leaks (Zero tolerance)
    for pat in INTERNAL_LEAK_PATTERNS:
        total, hits = find_snippets(text, pat)
        if total > 0:
            p0_issues.append({
                "category": "内部流程词泄露",
                "detail": f"正文/附录混入内部流程词 `{pat}`（命中 {total} 处）",
                "samples": hits[:3],
            })

    # 3. Markdown / placeholder residuals (skip markdown check on raw .md files for headings/bold)
    for pat, label in PLACEHOLDER_PATTERNS:
        if doc_type == "md" and "Markdown" in label:
            continue
        if doc_type == "tex" and "LaTeX" in label:
            continue
        total, hits = find_snippets(text, pat)
        if total > 0:
            p0_issues.append({
                "category": "格式与占位符残留",
                "detail": f"{label}（命中 {total} 处）",
                "samples": hits[:3],
            })

    # 4. AIGC boilerplate density
    aigc_hits = {}
    phrases = AIGC_PHRASES_ZH if contest == "cumcm" else (AIGC_PHRASES_EN + AIGC_PHRASES_ZH)
    for phrase in phrases:
        total, hits = find_snippets(text, re.escape(phrase), re.IGNORECASE, max_hits=2)
        if total > 0:
            aigc_hits[phrase] = {"count": total, "samples": hits}
    total_aigc = sum(v["count"] for v in aigc_hits.values())
    if total_aigc >= 8:
        p1_warnings.append({
            "category": "AIGC 高频套话偏高",
            "detail": f"共命中 {total_aigc} 处高频套话（涉及 {len(aigc_hits)} 个词），建议对照《去AI味与美赛规范》逐条改写为定量因果句",
            "top_phrases": sorted([(k, v["count"]) for k, v in aigc_hits.items()], key=lambda x: -x[1])[:8],
        })

    # 5. Figure & Table numbering continuity
    fig_check = check_numbering(text, "图", r"Fig(?:ure)?")
    tab_check = check_numbering(text, "表", r"Table")
    if fig_check.get("missing"):
        p0_issues.append({
            "category": "图编号断号",
            "detail": f"图编号缺失: {fig_check['missing']}（最大图号 {fig_check['max_num']}）",
        })
    if tab_check.get("missing"):
        p0_issues.append({
            "category": "表编号断号",
            "detail": f"表编号缺失: {tab_check['missing']}（最大表号 {tab_check['max_num']}）",
        })
    if fig_check.get("single_mention_suspects"):
        p1_warnings.append({
            "category": "疑似孤儿图（仅出现 1 次）",
            "detail": f"图号 {fig_check['single_mention_suspects']} 在全文仅被提及 1 次，请确认是否漏了正文引用或题注",
        })
    if tab_check.get("single_mention_suspects"):
        p1_warnings.append({
            "category": "疑似孤儿表（仅出现 1 次）",
            "detail": f"表号 {tab_check['single_mention_suspects']} 在全文仅被提及 1 次，请确认是否漏了正文引用或题注",
        })

    # 6. AI usage disclosure check
    has_ai_disclosure = bool(re.search(
        r"AI\s*Use\s*Report|人工智能工具使用|AI\s*工具使用|AI\s*使用声明|大模型使用说明",
        text,
        re.IGNORECASE,
    ))
    if not has_ai_disclosure:
        p1_warnings.append({
            "category": "AI 使用声明核查",
            "detail": "未在文中检测到 AI 工具使用声明/AI Use Report 章节（如当届规则要求独立提交或附于文末，请务必核对官网要求）",
        })

    # 7. Canonical frozen numbers cross-check (optional)
    frozen_summary = None
    if numbers_path:
        matched_nums, missing_nums, unit_warns = check_frozen_numbers(text, numbers_path)
        frozen_summary = {
            "total": len(matched_nums) + len(missing_nums),
            "matched": len(matched_nums),
            "missing": len(missing_nums),
        }
        for m in missing_nums:
            p0_issues.append({
                "category": "数值冻结一致性",
                "detail": f"冻结指标 `{m['label']}` (`{m['key']}` = {m['value']}{m['unit']}) 未在论文中匹配到，疑似代码重跑后论文未同步更新或四舍五入口径不一致",
            })
        p1_warnings.extend(unit_warns)

    status = "PASS" if len(p0_issues) == 0 else "FAIL"
    return {
        "status": status,
        "info": info,
        "summary": {
            "p0_count": len(p0_issues),
            "p1_count": len(p1_warnings),
            "aigc_phrase_total": total_aigc,
            "figures": fig_check,
            "tables": tab_check,
            "has_ai_disclosure": has_ai_disclosure,
            "frozen_numbers": frozen_summary,
        },
        "p0_issues": p0_issues,
        "p1_warnings": p1_warnings,
        "aigc_hits": aigc_hits,
    }


def print_report(rep):
    s = rep["summary"]
    info = rep["info"]
    print("=" * 68)
    print(f"[math-reviewer | audit_paper.py] 结论: {rep['status']}  (P0={s['p0_count']}, P1={s['p1_count']})")
    print(f"文件: {info['file']} ({info['doc_type']}, contest={info['contest']})")
    print(f"字数统计: 总字符 {info['char_count']} | 中文字符 {info['zh_char_count']} | 英文词数 {info['en_word_count']}")
    print(f"图表统计: 独立图号 {s['figures'].get('unique_count', 0)} 个 | 独立表号 {s['tables'].get('unique_count', 0)} 个 | AI声明={'有' if s['has_ai_disclosure'] else '未检出'}")
    if s.get("frozen_numbers"):
        fn = s["frozen_numbers"]
        print(f"冻结数值核对: {fn['matched']}/{fn['total']} 命中（缺失/冲突 {fn['missing']} 项）")
    print("=" * 68)

    if rep["p0_issues"]:
        print("\n[P0 致命硬伤 — 交卷前必改]")
        for i, item in enumerate(rep["p0_issues"], 1):
            print(f"  {i}. [{item['category']}] {item['detail']}")
            for sm in item.get("samples", []):
                print(f"     -> ...{sm['context']}...")
    else:
        print("\n[P0 致命硬伤] 0 项（通过）")

    if rep["p1_warnings"]:
        print("\n[P1 提分预警 — 建议逐条核对]")
        for i, item in enumerate(rep["p1_warnings"], 1):
            print(f"  {i}. [{item['category']}] {item['detail']}")
            if "top_phrases" in item:
                print(f"     -> 高频词: {item['top_phrases']}")
            for sm in item.get("samples", []):
                print(f"     -> ...{sm['context']}...")
    else:
        print("\n[P1 提分预警] 0 项")


def main():
    parser = argparse.ArgumentParser(description="Deterministic pre-submission auditor for math modeling papers.")
    parser.add_argument("path", help="Path to .docx / .pdf / .tex / .md file")
    parser.add_argument("--contest", choices=["cumcm", "mcm"], default="cumcm", help="Contest mode (cumcm or mcm)")
    parser.add_argument("--extra-banned", default="", help="Comma-separated custom anonymity terms (school, names)")
    parser.add_argument("--numbers", default="", help="Optional path to results/frozen_numbers.json for canonical value cross-check")
    parser.add_argument("--json-out", default="", help="Optional path to save JSON report")
    args = parser.parse_args()

    extra = [x.strip() for x in args.extra_banned.split(",") if x.strip()]
    rep = audit(args.path, contest=args.contest, extra_banned=extra, numbers_path=(args.numbers or None))
    print_report(rep)

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
        print(f"\nJSON 审计报告已写入: {args.json_out}")

    sys.exit(0 if rep["status"] == "PASS" else 2)


if __name__ == "__main__":
    main()
