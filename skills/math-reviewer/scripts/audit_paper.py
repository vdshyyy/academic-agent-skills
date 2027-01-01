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
    r"(?:门禁|质检|检查点|审查|评审|复核|验证|交付|里程碑|节点)\s*(?:M1|P1|P2|W1|W2)\b|\b(?:M1|P1|P2|W1|W2)\s*(?:门禁|质检|检查点|审查|回执|简报|大纲|冻结)",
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

LATEX_FORMULA_LEAK_RE = re.compile(
    r"(?:\\(?:frac|dfrac|tfrac|min|max|sup|inf|lim|sum|int|prod|mathbf|boldsymbol|mathcal|mathbb|mathrm|text|textbf|operatorname|left|right|sqrt|cdot|times|pm|mp|alpha|beta|gamma|delta|theta|sigma|lambda|varepsilon|epsilon|mu|nu|pi|rho|tau|phi|psi|omega|in|notin|le|leq|ge|geq|ne|neq|approx|sim|propto|to|rightarrow|leftarrow|implies|iff|qquad|quad|nolimits|limits|hat|bar|tilde|vec|overline|underline)\b)"
    r"|<merror\b|Temml\s+parse\s+error|KaTeX\s+parse\s+error|ParseError:",
    re.IGNORECASE,
)

NESTED_META_KEYS = {
    "schema_version", "test_no", "seed", "seeds", "index", "idx", "id",
    "port", "pid", "exit_code", "returncode", "status_code", "clear_misses",
    "total_clear_misses", "count", "n_samples", "n_trials", "version",
}


def extract_docx(path):
    paragraphs = []
    math_runs = []
    meta = {}
    w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    m_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
    with zipfile.ZipFile(path, "r") as z:
        # Core properties metadata
        if "docProps/core.xml" in z.namelist():
            root = ET.fromstring(z.read("docProps/core.xml"))
            for elem in root.iter():
                tag = elem.tag.split("}")[-1]
                if tag in ("creator", "lastModifiedBy", "title", "subject", "keywords") and elem.text:
                    meta[tag] = elem.text.strip()
        # Document body & headers/footers XML
        xml_targets = [n for n in z.namelist() if n in ("word/document.xml",) or re.match(r"word/(header|footer)\d+\.xml$", n)]
        for name in xml_targets:
            root = ET.fromstring(z.read(name))
            base = os.path.basename(name)
            def _p_text(p_el):
                return "".join(
                    el.text
                    for el in p_el.iter()
                    if el.tag in (f"{w_ns}t", f"{m_ns}t") and el.text
                ).strip()

            container = root.find(f"{w_ns}body")
            if container is None:
                container = root
            for child in list(container):
                if child.tag == f"{w_ns}p":
                    line = _p_text(child)
                    if line:
                        paragraphs.append(f"[{base}] {line}" if name != "word/document.xml" else line)
                elif child.tag == f"{w_ns}tbl":
                    # Join each table row's cells on ONE line so table-only metrics keep their row label in context!
                    for tr in child.findall(f"{w_ns}tr"):
                        cell_strs = []
                        for tc in tr.findall(f"{w_ns}tc"):
                            c_lines = [_p_text(p) for p in tc.findall(f"{w_ns}p")]
                            c_txt = " ".join(x for x in c_lines if x).strip()
                            if c_txt:
                                cell_strs.append(c_txt)
                        row_line = " | ".join(cell_strs).strip()
                        if row_line:
                            paragraphs.append(f"[{base}] {row_line}" if name != "word/document.xml" else row_line)
                else:
                    for p in child.iter(f"{w_ns}p"):
                        line = _p_text(p)
                        if line:
                            paragraphs.append(f"[{base}] {line}" if name != "word/document.xml" else line)
            # Extract all OMML <m:oMath> formulas via <m:t> nodes for formula-leak auditing
            for om in root.iter(f"{m_ns}oMath"):
                m_texts = [mt.text for mt in om.iter(f"{m_ns}t") if mt.text]
                m_str = "".join(m_texts).strip()
                if m_str:
                    math_runs.append({"source": base, "text": m_str})
    return "\n".join(paragraphs), meta, math_runs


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
    return "\n".join(pages), meta, []


def extract_text_file(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read(), {}, []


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
    # Exclude common Chinese compound words containing 图/表 (e.g. 试图 5 次, 代表 3 类)
    zh_neg = r"(?<![试力企妄意构绘蓝版地截配插视草])" if label_zh == "图" else r"(?<![代发列报制填查外仪手])"
    pat = rf"(?:{zh_neg}{label_zh}\s*(\d+(?:\.\d+)?)|(?<![A-Za-z])(?:{label_en})\.?\s*(\d+(?:\.\d+)?))"
    flat_nums = []
    hier_groups = {}
    all_keys = []
    for m in re.finditer(pat, text, re.IGNORECASE):
        raw = m.group(1) or m.group(2)
        if not raw:
            continue
        if "." in raw:
            ch_s, sub_s = raw.split(".", 1)
            ch_i, sub_i = int(ch_s), int(sub_s)
            if ch_i < 200 and sub_i < 200:
                hier_groups.setdefault(ch_i, []).append(sub_i)
                all_keys.append(raw)
        else:
            val_i = int(raw)
            if val_i < 200:
                flat_nums.append(val_i)
                all_keys.append(str(val_i))
    if not all_keys:
        return {"count": 0, "unique": [], "missing": [], "single_mention_suspects": []}

    missing = []
    if flat_nums:
        flat_counts = Counter(flat_nums)
        missing.extend(x for x in range(1, max(flat_counts) + 1) if x not in flat_counts)
    if hier_groups:
        # Hierarchical chapter numbering (e.g. 图 1.1, 图 2.1, 图 4.1): check continuity within each chapter
        for ch_i in sorted(hier_groups):
            sub_cnts = Counter(hier_groups[ch_i])
            for sub_i in range(1, max(sub_cnts) + 1):
                if sub_i not in sub_cnts:
                    missing.append(f"{ch_i}.{sub_i}")
    counts = Counter(all_keys)
    max_num = max(all_keys, key=lambda s: tuple(int(x) for x in s.split(".")))
    if "." not in max_num:
        max_num = int(max_num)
    single_mentions = sorted([str(k) for k, v in counts.items() if v == 1])
    return {
        "total_mentions": len(all_keys),
        "unique_count": len(counts),
        "max_num": max_num,
        "missing": missing,
        "single_mention_suspects": single_mentions,
    }


def _build_numeric_candidates(val, key_hint="", decimals=None):
    candidates = set()
    if isinstance(val, (int, float)):
        fval = float(val)
        values_to_fmt = [fval]
        if decimals is None and 0.0 < abs(fval) <= 1.0 and re.search(r"ratio|rate|pct|prob|share|prop|coverage|acc|auc", key_hint, re.I):
            values_to_fmt.append(fval * 100.0)
        for v in values_to_fmt:
            if decimals is not None:
                candidates.add(f"{v:.{int(decimals)}f}")
                continue
            candidates.add(str(v))
            if v.is_integer():
                candidates.add(str(int(v)))
                decs = (0, 1, 2, 3, 4)
            elif abs(v) < 1.0:
                frac = f"{v:.6f}".rstrip("0").split(".")
                raw_dec = len(frac[1]) if len(frac) == 2 else 0
                decs = (1, 2, 3, 4) if raw_dec <= 1 else (2, 3, 4)
            else:
                decs = (1, 2, 3, 4)
            for dec in decs:
                s = f"{v:.{dec}f}"
                # Never allow a non-zero number (e.g. 0.00037) to collapse to '0.00' / '0.000'
                if v != 0.0 and float(s) == 0.0:
                    continue
                candidates.add(s)
                if "." in s:
                    trimmed = s.rstrip("0").rstrip(".")
                    if trimmed and (trimmed not in ("0", "-0") or v == 0.0):
                        candidates.add(trimmed)
            # Scientific notation forms (e.g. 1.5e-5 -> 1.5×10^-5, 1.5×10⁻⁵, 1.5\times 10^{-5})
            if v != 0.0 and (abs(v) < 1e-3 or abs(v) >= 1e5):
                _sup_map = str.maketrans("0123456789-+", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺")
                for m_dec in (1, 2, 3):
                    sci_raw = f"{v:.{m_dec}e}"
                    m_part, e_part = sci_raw.split("e")
                    e_int = int(e_part)
                    e_str = str(e_int)
                    e_sup = e_str.translate(_sup_map)
                    m_variants = {m_part}
                    if "." in m_part:
                        m_trim = m_part.rstrip("0").rstrip(".")
                        if m_trim:
                            m_variants.add(m_trim)
                    for mv in m_variants:
                        candidates.add(f"{mv}e{e_str}")
                        candidates.add(f"{mv}E{e_str}")
                        candidates.add(f"{mv}×10^{e_str}")
                        candidates.add(f"{mv}×10^{{{e_str}}}")
                        candidates.add(f"{mv}×10{e_sup}")
                        candidates.add(f"{mv}×10{e_str}")
                        candidates.add(f"{mv}×10{e_str.replace('-', '−')}")
                        candidates.add(f"{mv} × 10^{e_str}")
                        candidates.add(f"{mv}*10^{e_str}")
                        candidates.add(f"{mv}\\times 10^{{{e_str}}}")
    else:
        candidates.add(str(val).strip())
    return [c for c in sorted(candidates, key=len, reverse=True) if c]


def _extract_nested_numeric_entries(obj, prefix=""):
    """Recursively flatten meaningful numeric leaf values from nested frozen_numbers.json."""
    entries = []
    if isinstance(obj, dict):
        if "value" in obj and isinstance(obj["value"], (int, float, str)) and not isinstance(obj["value"], bool):
            entries.append({
                "key": prefix or "value",
                "value": obj["value"],
                "unit": (obj.get("unit") or "").strip(),
                "label": obj.get("label") or prefix or "value",
            })
            return entries
        for k, v in obj.items():
            kl = k.lower()
            if kl in NESTED_META_KEYS:
                continue
            path = f"{prefix}.{k}" if prefix else k
            entries.extend(_extract_nested_numeric_entries(v, path))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            if isinstance(item, dict):
                tag = item.get("case_code") or item.get("variant") or item.get("problem") or str(idx)
                entries.extend(_extract_nested_numeric_entries(item, f"{prefix}[{tag}]"))
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        if obj not in (0, 0.0):
            leaf_key = prefix.split(".")[-1]
            entries.append({"key": prefix, "value": obj, "unit": "", "label": prefix or leaf_key})
    return entries


def check_frozen_numbers(text, numbers_path):
    """Cross-check canonical numbers from results/frozen_numbers.json against paper text."""
    with open(numbers_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    mode = "explicit"
    entries = []

    if isinstance(data, dict):
        claims_obj = data.get("paper_claims") or data.get("frozen_claims")
        source_dict = claims_obj if isinstance(claims_obj, dict) else data
        for key, spec in source_dict.items():
            if isinstance(spec, bool):
                continue
            if isinstance(spec, (int, float)):
                entries.append({"key": key, "value": spec, "unit": "", "label": key, "context_keywords": []})
            elif isinstance(spec, dict) and "value" in spec and spec["value"] is not None:
                raw_kw = spec.get("context_keywords") or spec.get("keywords") or []
                if isinstance(raw_kw, str):
                    raw_kw = [raw_kw]
                kws = [str(k).strip() for k in raw_kw if str(k).strip()]
                entries.append({
                    "key": key,
                    "value": spec["value"],
                    "unit": (spec.get("unit") or "").strip(),
                    "label": spec.get("label") or key,
                    "context_keywords": kws,
                    "decimals": spec.get("decimals"),
                })

        if not entries and len(data) > 0:
            mode = "nested"
            entries = _extract_nested_numeric_entries(data)

    missing = []
    matched = []
    unit_warnings = []

    norm_text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)

    def _clause_window(pos_s, pos_e):
        left_bound = max(0, pos_s - 80)
        right_bound = min(len(norm_text), pos_e + 40)
        left_seg = norm_text[left_bound:pos_s]
        right_seg = norm_text[pos_e:right_bound]
        left_breaks = [m.end() for m in re.finditer(r"[。！？；，,\n]", left_seg)]
        c_start = left_bound + (left_breaks[-1] if left_breaks else 0)
        right_m = re.search(r"[。！？；，,\n]", right_seg)
        c_end = pos_e + (right_m.start() if right_m else len(right_seg))
        return norm_text[c_start:c_end]

    _SCALE_PREFIX_CHARS = set("万千亿百十兆毫微纳公kKMGTmμµcd")
    _DIMENSIONLESS_UNITS = frozenset({
        "", "-", "—", "–", "/", "无", "无量纲", "无单位", "量纲一",
        "dimensionless", "unitless", "none", "n/a", "na",
    })

    def _unit_present(u_str, segment):
        if not u_str or not segment:
            return False
        ascii_word = u_str.isascii() and u_str.isalpha()
        for m_u in re.finditer(re.escape(u_str), segment):
            pos, end = m_u.start(), m_u.end()
            if pos > 0 and segment[pos - 1] in _SCALE_PREFIX_CHARS:
                continue
            if ascii_word:
                if pos > 0 and segment[pos - 1].isalpha():
                    continue
                if end < len(segment) and segment[end].isalpha():
                    continue
            return True
        return False

    def _preceding_table_header(pos_s):
        line_start = norm_text.rfind("\n", 0, pos_s)
        if line_start <= 0:
            return ""
        hdr_start = max(0, line_start - 180)
        return norm_text[hdr_start:line_start]

    all_clauses = [cl.strip() for cl in re.split(r"[。！？；，,\n]+", norm_text) if cl.strip()]

    for entry in entries:
        key = entry["key"]
        val = entry["value"]
        raw_unit = str(entry.get("unit", "") or "").strip()
        unit = "" if raw_unit.lower() in _DIMENSIONLESS_UNITS else raw_unit
        label = entry.get("label", key)
        kws = entry.get("context_keywords") or []
        decimals = entry.get("decimals")

        cands = _build_numeric_candidates(val, key_hint=key, decimals=decimals)
        found_str = None
        found_spans = []
        for cand in cands:
            if cand.startswith(("-", "−")):
                pat = rf"(?<![\d.])[-−]{re.escape(cand[1:])}(?![\d.])"
                hits = list(re.finditer(pat, norm_text))
            else:
                pat = rf"(?<![\d.]){re.escape(cand)}(?![\d.])"
                hits = [
                    m for m in re.finditer(pat, norm_text)
                    if not (
                        m.start() > 0
                        and norm_text[m.start() - 1] in ("-", "−")
                        and not (m.start() >= 2 and norm_text[m.start() - 2].isdigit())
                    )
                ]
            if hits:
                found_str = cand
                found_spans = [(m.start(), m.end()) for m in hits]
                break

        if found_str is not None:
            matched.append({"key": key, "label": label, "value": val, "matched_as": found_str})
            if kws:
                in_ctx = any(
                    any(kw in _clause_window(s, e) for kw in kws)
                    for s, e in found_spans
                )
                if not in_ctx:
                    unit_warnings.append({
                        "category": "数值冻结-上下文错位",
                        "detail": (
                            f"冻结指标 `{label}` ({val}{unit}) 的数值 `{found_str}` 虽出现在全文中，"
                            f"但未出现在预期关键词 {kws} 的同子句上下文内，请核对是否存在相邻指标张冠李戴"
                        ),
                    })
                # Cross-section conflict check: reject when another clause mentioning the SAME keyword assigns a conflicting value
                cand_set = set(cands)
                conflict_samples = []
                for cl in all_clauses:
                    if not any(kw in cl for kw in kws):
                        continue
                    # Skip clauses that already contain the valid canonical number
                    if any(
                        re.search(
                            (rf"(?<![\d.])[-−]{re.escape(c[1:])}(?![\d.])" if c.startswith(("-", "−")) else rf"(?<![\d.]){re.escape(c)}(?![\d.])"),
                            cl,
                        )
                        for c in cand_set
                    ):
                        continue
                    if unit:
                        # Look for `<num> [scale_prefix?]<unit>` — catches both `900 元` AND `900 万元` when canonical is `100 元`
                        u_esc = re.escape(unit)
                        scale_cls = "".join(re.escape(ch) for ch in _SCALE_PREFIX_CHARS)
                        comparative_re = re.compile(r"(?:较基准|比基准|相比于|相比|相较于|相较|较|比|原为|原先|从)\s*$")
                        for m_num in re.finditer(rf"(?<![\d.])([-−]?\d+(?:\.\d+)?)\s*([{scale_cls}]?{u_esc})", cl):
                            pre_ctx = cl[max(0, m_num.start() - 10):m_num.start()]
                            if comparative_re.search(pre_ctx):
                                continue
                            bad_val = m_num.group(1)
                            matched_u = m_num.group(2)
                            if matched_u != unit or bad_val not in cand_set:
                                conflict_samples.append(f"`{bad_val}{matched_u}`（子句：{cl[:40]}）")
                                break
                    else:
                        kw_pat = "|".join(re.escape(k) for k in kws)
                        m_assign = re.search(rf"(?:{kw_pat})[^。\n]{{0,12}}?(?:为|是|降至|升至|达到|等于|=|：|:)\s*([-−]?\d+(?:\.\d+)?)", cl)
                        if m_assign and m_assign.group(1) not in cand_set:
                            conflict_samples.append(f"`{m_assign.group(1)}`（子句：{cl[:40]}）")
                if conflict_samples:
                    unit_warnings.append({
                        "category": "数值冻结-跨处数值冲突",
                        "detail": (
                            f"冻结指标 `{label}` ({val}{unit}) 虽在别处匹配到 `{found_str}`，"
                            f"但在同关键词子句中检出冲突数值：{'；'.join(conflict_samples[:3])}"
                        ),
                    })
            if unit:
                unit_bound = any(
                    _unit_present(unit, _clause_window(s, e)) or _unit_present(unit, _preceding_table_header(s))
                    for s, e in found_spans
                )
                if not unit_bound:
                    unit_warnings.append({
                        "category": "数值冻结-单位缺失或错配",
                        "detail": f"冻结指标 `{label}` ({val}{unit}) 的数值 `{found_str}` 同子句及紧邻表头均未检出精确单位 `{unit}`（已防倍乘前缀如 万元/km 误匹配），请核对单位口径",
                    })
        else:
            missing.append({"key": key, "label": label, "value": val, "unit": unit})

    return mode, matched, missing, unit_warnings


def check_formula_leaks(text, math_runs, doc_type):
    """Detect raw LaTeX control sequences or MathML parse errors in OMML <m:t> and body text."""
    omml_hits = []
    for item in math_runs:
        s = item["text"]
        if LATEX_FORMULA_LEAK_RE.search(s):
            omml_hits.append({"source": item["source"], "context": s[:120]})

    body_hits = []
    if doc_type in ("docx", "pdf"):
        for ln in text.splitlines():
            s = ln.strip()
            if not s:
                continue
            if re.match(r"^(?:import |from |def |class |return |print\(|#|%|function )", s):
                continue
            if LATEX_FORMULA_LEAK_RE.search(s):
                body_hits.append({"source": "body_text", "context": s[:120]})
    return omml_hits, body_hits


def audit(path, contest="cumcm", extra_banned=None, numbers_path=None, strict_nested=False):
    (text, meta, math_runs), doc_type = load_document(path)
    p0_issues = []
    p1_warnings = []
    info = {
        "file": os.path.abspath(path),
        "doc_type": doc_type,
        "contest": contest,
        "char_count": len(text),
        "zh_char_count": len(re.findall(r"[\u4e00-\u9fa5]", text)),
        "en_word_count": len(re.findall(r"\b[A-Za-z]{2,}\b", text)),
        "omml_count": len(math_runs),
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

    # 3b. OMML <m:t> & body raw LaTeX / <merror> formula leak detection (Zero tolerance)
    omml_leaks, body_latex_leaks = check_formula_leaks(text, math_runs, doc_type)
    if omml_leaks:
        p0_issues.append({
            "category": "OMML 公式源码/解析错误残留",
            "detail": f"检测到 {len(omml_leaks)} 处 OMML 数学节点 (<m:t>) 包含未渲染的 LaTeX 控制序列或解析报错（典型原因：temml 解析失败回退为 MathRun）",
            "samples": [{"context": x["context"]} for x in omml_leaks[:5]],
        })
    if body_latex_leaks:
        p0_issues.append({
            "category": "正文 LaTeX 公式源码残留",
            "detail": f"检测到 {len(body_latex_leaks)} 处非代码正文包含未转换的 LaTeX 控制序列",
            "samples": [{"context": x["context"]} for x in body_latex_leaks[:5]],
        })

    # 7. Canonical frozen numbers cross-check (optional; searches both body text and OMML <m:t>)
    frozen_summary = None
    if numbers_path:
        search_corpus = text + "\n" + "\n".join(r["text"] for r in math_runs)
        fn_mode, matched_nums, missing_nums, unit_warns = check_frozen_numbers(search_corpus, numbers_path)
        total_nums = len(matched_nums) + len(missing_nums)
        cov_pct = round((len(matched_nums) / total_nums * 100.0), 1) if total_nums > 0 else 0.0
        frozen_summary = {
            "mode": fn_mode,
            "total": total_nums,
            "matched": len(matched_nums),
            "missing": len(missing_nums),
            "coverage_pct": cov_pct,
        }
        if total_nums == 0:
            p0_issues.append({
                "category": "数值冻结账本异常",
                "detail": f"传入了 `--numbers {os.path.basename(numbers_path)}`，但未解析出任何可核对数值（禁止 0/0 假绿灯，请检查 JSON 结构）",
            })
        elif fn_mode == "explicit" or strict_nested:
            for m in missing_nums:
                p0_issues.append({
                    "category": "数值冻结一致性",
                    "detail": f"冻结指标 `{m['label']}` (`{m['key']}` = {m['value']}{m['unit']}) 未在论文中匹配到，疑似代码重跑后论文未同步更新或四舍五入口径不一致",
                })
        else:
            if cov_pct < 25.0:
                p0_issues.append({
                    "category": "嵌套冻结数值覆盖率过低",
                    "detail": f"嵌套账本仅命中 {len(matched_nums)}/{total_nums} ({cov_pct}%) < 25%，疑似论文与最新实验结果严重脱节",
                })
            elif missing_nums:
                preview = ", ".join(f"{m['key']}={m['value']}" for m in missing_nums[:8])
                p1_warnings.append({
                    "category": "嵌套冻结数值抽检提示",
                    "detail": f"嵌套账本命中 {len(matched_nums)}/{total_nums} ({cov_pct}%)；以下 {len(missing_nums)} 项未在正文检出（中间诊断量可忽略，若为核心指标请核对；可用 `paper_claims` 节点或 `--strict-nested` 升级为 P0）：{preview}",
                })
        if fn_mode == "explicit":
            p0_issues.extend(unit_warns)
        else:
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
    print(f"图表统计: 独立图号 {s['figures'].get('unique_count', 0)} 个 | 独立表号 {s['tables'].get('unique_count', 0)} 个 | OMML公式 {info.get('omml_count', 0)} 个 | AI声明={'有' if s['has_ai_disclosure'] else '未检出'}")
    if s.get("frozen_numbers"):
        fn = s["frozen_numbers"]
        mode_lbl = "显式严格" if fn.get("mode") == "explicit" else "嵌套递归"
        print(f"冻结数值核对（{mode_lbl}）: {fn['matched']}/{fn['total']} 命中 ({fn.get('coverage_pct', 0)}%)，未命中 {fn['missing']} 项")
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
    parser.add_argument("--strict-nested", action="store_true", help="Treat all unmatched entries in nested frozen_numbers.json as P0 errors")
    parser.add_argument("--json-out", default="", help="Optional path to save JSON report")
    args = parser.parse_args()

    extra = [x.strip() for x in args.extra_banned.split(",") if x.strip()]
    rep = audit(args.path, contest=args.contest, extra_banned=extra, numbers_path=(args.numbers or None), strict_nested=args.strict_nested)
    print_report(rep)

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
        print(f"\nJSON 审计报告已写入: {args.json_out}")

    sys.exit(0 if rep["status"] == "PASS" else 2)


if __name__ == "__main__":
    main()
