#!/usr/bin/env python3
"""
academic_diagrams.py — Publication-grade 5-type Academic Visual Design Engine
for Statistics, Computational Statistics, and Mathematical Modeling.

Replaces generic "box + diamond + arrow" flowcharts with 5 specialized academic
diagram types using locked Palette B (杂志陶青) & JASA/Biometrika minimalist styles:
  1. cohort_sankey     — Proportional Sankey / Cohort Sample Attrition Flow
  2. layered_pipeline  — Layered Pipeline Architecture (Palette B cards)
  3. causal_dag        — Causal DAG / Probabilistic Graphical Model / State-Space
  4. step_timeline     — Minimalist 3–5 Step Timeline Cards (Palette B progressive)
  5. pseudocode        — Academic 3-Line Algorithm Box (booktabs / JASA style)

A4 Print-Legibility Guarantee (--preset paper, default):
  Maps logical canvas widths (740–820 px) and CSS typography to A4 15 cm body width
  (425.2 pt) so body text prints at >= 8.0–8.9 pt and badges/comments at >= 7.2–8.0 pt.
  Runs automatic density & A4 physical-size QA on every render.

Usage:
  python scripts/academic_diagrams.py --spec spec.json --out outputs/fig1
  python scripts/academic_diagrams.py --spec spec.json --out outputs/fig1 --preset paper
  python scripts/academic_diagrams.py --demo-all --out-dir showcase
"""
from __future__ import annotations

import argparse
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

# ---------------------------------------------------------------------------
# Locked Palette B (杂志陶青 — synced with viz-shared/viz_core.py)
# ---------------------------------------------------------------------------
PALETTE_B = {
    "teal_deep":   "#264653",  # primary
    "terracotta":  "#C8553D",  # accent / exclusion
    "jade":        "#2A9D8F",  # positive / final analytical
    "amber":       "#D99B26",  # highlight
    "plum":        "#6D597A",  # secondary
    "steel":       "#457B9D",  # tertiary
    "rose":        "#B56576",
    "slate":       "#8D99AE",  # neutral
    "tints": {
        "#264653": "#F1F5F7",
        "#457B9D": "#F1F6FA",
        "#2A9D8F": "#EFF8F6",
        "#D99B26": "#FDF9EE",
        "#C8553D": "#FCF3F0",
        "#6D597A": "#F5F2F7",
        "#8D99AE": "#F4F6F8",
    },
    "progression": ["#264653", "#457B9D", "#2A9D8F", "#D99B26", "#C8553D", "#6D597A"],
}

FONT_SANS = "'Segoe UI', 'Microsoft YaHei', 'PingFang SC', 'Helvetica Neue', Arial, sans-serif"
FONT_SERIF = "'Cambria', 'Georgia', 'Times New Roman', 'Microsoft YaHei', 'SimSun', serif"

A4_BODY_WIDTH_CM = 15.0
PT_PER_CM = 28.3464567
A4_BODY_WIDTH_PT = A4_BODY_WIDTH_CM * PT_PER_CM  # 425.2 pt


def esc(s: Any) -> str:
    return html.escape(str(s if s is not None else ""))


def _plain_len(s: str) -> int:
    """Approximate visual character count (strip simple LaTeX/Markdown markup)."""
    t = re.sub(r"\*\*|\*|\\[A-Za-z]+|\{|\}|_|\^", "", str(s or ""))
    return len(t.strip())


def render_math_inline(s: str) -> str:
    """Lightweight HTML math formatter supporting simple _{sub}, ^{sup}, and common LaTeX tokens."""
    text = esc(s)
    repl = [
        (r"\\triangleright", "&#9657;"),
        (r"\\rightarrow|\\to", "&rarr;"),
        (r"\\leftarrow", "&larr;"),
        (r"\\leftrightarrow", "&harr;"),
        (r"\\Rightarrow", "&rArr;"),
        (r"\\propto", "&prop;"),
        (r"\\sim", "&sim;"),
        (r"\\approx", "&approx;"),
        (r"\\equiv", "&equiv;"),
        (r"\\leq|\\le", "&le;"),
        (r"\\geq|\\ge", "&ge;"),
        (r"\\neq|\\ne", "&ne;"),
        (r"\\notin", "&notin;"),
        (r"\\in(?![A-Za-z])", "&isin;"),
        (r"\\subseteq", "&sube;"),
        (r"\\subset", "&sub;"),
        (r"\\cup(?![A-Za-z])", "&cup;"),
        (r"\\cap(?![A-Za-z])", "&cap;"),
        (r"\\emptyset|\\varnothing", "&empty;"),
        (r"\\forall", "&forall;"),
        (r"\\exists", "&exist;"),
        (r"\\nabla", "&nabla;"),
        (r"\\partial", "&part;"),
        (r"\\times", "&times;"),
        (r"\\cdot", "&middot;"),
        (r"\\pm", "&plusmn;"),
        (r"\\infty", "&infin;"),
        (r"\\ldots|\\cdots|\\dots", "&hellip;"),
        (r"\\sum", "&sum;"),
        (r"\\prod", "&prod;"),
        (r"\\int(?![A-Za-z])", "&int;"),
        (r"\\ell(?![A-Za-z])", "&#8467;"),
        (r"\\theta", "&theta;"),
        (r"\\Theta", "&Theta;"),
        (r"\\alpha", "&alpha;"),
        (r"\\beta", "&beta;"),
        (r"\\gamma", "&gamma;"),
        (r"\\Gamma", "&Gamma;"),
        (r"\\delta", "&delta;"),
        (r"\\Delta", "&Delta;"),
        (r"\\epsilon|\\varepsilon", "&varepsilon;"),
        (r"\\sigma", "&sigma;"),
        (r"\\Sigma", "&Sigma;"),
        (r"\\mu(?![A-Za-z])", "&mu;"),
        (r"\\nu(?![A-Za-z])", "&nu;"),
        (r"\\pi(?![A-Za-z])", "&pi;"),
        (r"\\Pi(?![A-Za-z])", "&Pi;"),
        (r"\\lambda", "&lambda;"),
        (r"\\Lambda", "&Lambda;"),
        (r"\\omega", "&omega;"),
        (r"\\Omega", "&Omega;"),
        (r"\\tau(?![A-Za-z])", "&tau;"),
        (r"\\rho(?![A-Za-z])", "&rho;"),
        (r"\\phi|\\varphi", "&phi;"),
        (r"\\psi", "&psi;"),
        (r"\\eta(?![A-Za-z])", "&eta;"),
        (r"\\xi(?![A-Za-z])", "&xi;"),
        (r"\\chi(?![A-Za-z])", "&chi;"),
        (r"\\kappa", "&kappa;"),
        (r"\\tilde\{([^}]+)\}", r"\1&#771;"),
        (r"\\hat\{([^}]+)\}", r"\1&#770;"),
        (r"\\bar\{([^}]+)\}", r"\1&#772;"),
        (r"\\mathcal\{([^}]+)\}", r"<i>\1</i>"),
        (r"\\mathbb\{([^}]+)\}", r"<b>\1</b>"),
    ]
    # Protect backtick code spans (e.g. `frozen_numbers.json`) from math subscript mangling
    code_stash: list[str] = []
    def _stash_code(m: re.Match) -> str:
        code_stash.append(f"<code>{m.group(1)}</code>")
        return f"\x00CODE{len(code_stash) - 1}\x00"
    text = re.sub(r"`([^`]+)`", _stash_code, text)

    for pat, sub in repl:
        text = re.sub(pat, sub, text)
    text = re.sub(r"\^\{([^}]+)\}", r"<sup>\1</sup>", text)
    text = re.sub(r"_\{([^}]+)\}", r"<sub>\1</sub>", text)
    text = re.sub(r"\^([A-Za-z0-9*+\-]+)", r"<sup>\1</sup>", text)
    # Only convert bare subscripts for short math tokens (e.g. x_0, x_t, ESS_t, Bi_m),
    # never snake_case code filenames like frozen_numbers.json or audit_paper.py.
    text = re.sub(r"(?<![a-z]{3})_([0-9]+|[A-Za-z])(?![A-Za-z0-9_])", r"<sub>\1</sub>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<i>\1</i>", text)
    for idx, snippet in enumerate(code_stash):
        text = text.replace(f"\x00CODE{idx}\x00", snippet)
    return text


def find_chrome() -> str:
    candidates = [
        os.environ.get("ARCHIFY_CHROME", ""),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    for cmd in ("google-chrome", "chromium", "chrome", "msedge"):
        found = shutil.which(cmd)
        if found:
            return found
    raise FileNotFoundError("Chrome/Edge executable not found for headless PNG rendering.")


def trim_whitespace(img: Image.Image, pad_px: int = 16, bg_tol: int = 8) -> Image.Image:
    rgb = img.convert("RGB")
    arr = np.asarray(rgb, dtype=np.int16)
    white = np.array([255, 255, 255], dtype=np.int16)
    mask = np.max(np.abs(arr - white), axis=2) > bg_tol
    if not mask.any():
        return rgb
    ys, xs = np.where(mask)
    y0, y1 = max(int(ys.min()) - pad_px, 0), min(int(ys.max()) + pad_px + 1, arr.shape[0])
    x0, x1 = max(int(xs.min()) - pad_px, 0), min(int(xs.max()) + pad_px + 1, arr.shape[1])
    return rgb.crop((x0, y0, x1, y1))


def wrap_html(title: str, body_html: str, extra_css: str = "", width_px: int = 780) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{esc(title)}</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: #FFFFFF;
    color: #1E293B;
    font-family: {FONT_SANS};
    padding: 20px;
    -webkit-font-smoothing: antialiased;
  }}
  .canvas {{
    width: {width_px}px;
    margin: 0 auto;
    background: #FFFFFF;
  }}
  .fig-header {{
    margin-bottom: 14px;
    border-bottom: 1.2px solid #E2E8F0;
    padding-bottom: 8px;
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 12px;
  }}
  .fig-title {{
    font-size: 19px;
    font-weight: 700;
    color: #0F172A;
    letter-spacing: -0.01em;
  }}
  .fig-subtitle {{
    font-size: 13.5px;
    color: #64748B;
    margin-top: 3px;
  }}
  .fig-tag {{
    font-size: 11.5px;
    font-weight: 600;
    color: #264653;
    background: #F1F5F7;
    border: 1px solid #CBD5E1;
    padding: 2px 9px;
    border-radius: 999px;
    white-space: nowrap;
  }}
  {extra_css}
</style>
</head>
<body>
  <div class="canvas">
    {body_html}
  </div>
</body>
</html>
"""


def audit_density(spec: Dict[str, Any]) -> List[str]:
    """Check anti-verbosity density rules so cards never become walls of tiny text."""
    warnings: List[str] = []
    dtype = spec.get("type", "")
    if dtype == "layered_pipeline":
        layers = spec.get("layers", [])
        if len(layers) > 5:
            warnings.append(f"layered_pipeline 有 {len(layers)} 层（建议 ≤ 5 层以防单页过长）")
        for i, ly in enumerate(layers, 1):
            mods = ly.get("modules", [])
            if len(mods) > 3:
                warnings.append(f"第 {i} 层有 {len(mods)} 张卡（A4 论文建议每层 2–3 张，否则单卡过窄）")
            for m in mods:
                dlen = _plain_len(m.get("detail", ""))
                tlen = _plain_len(m.get("tag", ""))
                if dlen > 36:
                    warnings.append(f"第 {i} 层卡片「{m.get('name','')}」正文 {dlen} 字（建议 ≤ 32 字，控制在 1–2 行极简短语）")
                if tlen > 22:
                    warnings.append(f"第 {i} 层卡片「{m.get('name','')}」tag 长 {tlen} 字符（建议 ≤ 18 字符，防徽章挤压标题）")
    elif dtype == "step_timeline":
        for i, st in enumerate(spec.get("steps", []), 1):
            for b in st.get("bullets", []):
                blen = _plain_len(b)
                if blen > 20:
                    warnings.append(f"步骤 {i} 要点「{b[:14]}...」长 {blen} 字（建议 ≤ 16 字）")
    elif dtype == "pseudocode":
        lines = spec.get("lines", [])
        if len(lines) > 18:
            warnings.append(f"pseudocode 共 {len(lines)} 行（建议 ≤ 16 行，避免 A4 单页过高）")
        for idx, ln in enumerate(lines, 1):
            clen = _plain_len(ln.get("code", ""))
            mlen = _plain_len(ln.get("comment", ""))
            if clen + mlen > 66:
                warnings.append(f"伪代码第 {idx} 行（代码+注释≈{clen+mlen}字）偏长，注意目检是否折行挤压")
    return warnings


# ===========================================================================
# [1] Proportional Sankey / Cohort Sample Attrition Flow
# ===========================================================================
def build_cohort_sankey(spec: Dict[str, Any], preset: str = "paper") -> Tuple[str, int, int, Dict[str, float]]:
    total = float(spec["total"])
    if not math.isfinite(total) or total <= 0:
        raise ValueError(f"cohort_sankey requires finite total > 0, got {spec.get('total')!r}")
    stages = spec["stages"]
    splits = spec.get("splits", [])

    W = 840 if preset == "paper" else 1060
    has_splits = len(splits) > 0
    n_cols = len(stages) + (1 if has_splits else 0)
    margin_x = 30
    right_pad = 190 if preset == "paper" else 200
    usable_w = W - margin_x - right_pad
    col_xs = [margin_x + i * (usable_w / max(n_cols - 1, 1)) for i in range(n_cols)]

    node_w = 22
    max_h = 205.0 if preset == "paper" else 225.0
    top_y = 66.0
    excl_y_base = top_y + max_h + 68.0
    H = int(excl_y_base + 108)

    fs_title = 16.2 if preset == "paper" else 14.5
    fs_num = 15.2 if preset == "paper" else 13.0
    fs_excl = 14.8 if preset == "paper" else 12.8
    fs_excl_n = 14.2 if preset == "paper" else 12.2

    def h_of(n: float) -> float:
        return max(11.0, (float(n) / total) * max_h)

    def fmt_n(n: float) -> str:
        pct = float(n) / total * 100.0
        return f"N = {int(round(n)):,} ({pct:.1f}%)"

    def ribbon(x0, y0_t, y0_b, x1, y1_t, y1_b, fill_id, opacity=0.36):
        dx = (x1 - x0) * 0.52
        d = (
            f"M {x0:.1f},{y0_t:.1f} "
            f"C {x0+dx:.1f},{y0_t:.1f} {x1-dx:.1f},{y1_t:.1f} {x1:.1f},{y1_t:.1f} "
            f"L {x1:.1f},{y1_b:.1f} "
            f"C {x1-dx:.1f},{y1_b:.1f} {x0+dx:.1f},{y0_b:.1f} {x0:.1f},{y0_b:.1f} Z"
        )
        return f'<path d="{d}" fill="url(#{fill_id})" opacity="{opacity}" />'

    defs, paths, nodes, labels = [], [], [], []
    stage_colors = ["#264653", "#366278", "#2A9D8F", "#264653"]
    bars = []
    for i, st in enumerate(stages):
        bh = h_of(st["n"])
        x = col_xs[i]
        y = top_y
        col = st.get("color") or stage_colors[min(i, len(stage_colors) - 1)]
        bars.append((x, y, bh, col, st))

    for i in range(len(bars) - 1):
        x0, y0, h0, c0, st0 = bars[i]
        x1, y1, h1, c1, st1 = bars[i + 1]
        gid = f"g_main_{i}"
        defs.append(
            f'<linearGradient id="{gid}" x1="0%" y1="0%" x2="100%" y2="0%">'
            f'<stop offset="0%" stop-color="{c0}"/><stop offset="100%" stop-color="{c1}"/></linearGradient>'
        )
        paths.append(ribbon(x0 + node_w, y0, y0 + h1, x1, y1, y1 + h1, gid, 0.34))

        excl = st1.get("excluded")
        if excl:
            eh = max(10.0, h0 - h1)
            ex_x = x0 + (x1 - x0) * 0.45
            ex_y = excl_y_base + (i % 2) * 8
            egid = f"g_excl_{i}"
            defs.append(
                f'<linearGradient id="{egid}" x1="0%" y1="0%" x2="100%" y2="100%">'
                f'<stop offset="0%" stop-color="{c0}"/><stop offset="100%" stop-color="#C8553D"/></linearGradient>'
            )
            paths.append(ribbon(x0 + node_w, y0 + h1, y0 + h0, ex_x, ex_y, ex_y + eh, egid, 0.36))
            nodes.append(
                f'<rect x="{ex_x:.1f}" y="{ex_y:.1f}" width="15" height="{eh:.1f}" rx="3" fill="#C8553D" />'
            )
            labels.append(
                f'<text x="{ex_x+22:.1f}" y="{ex_y + eh/2 - 3:.1f}" font-size="{fs_excl}" font-weight="600" fill="#9A3412">{esc(excl["label"])}</text>'
                f'<text x="{ex_x+22:.1f}" y="{ex_y + eh/2 + 15:.1f}" font-size="{fs_excl_n}" fill="#475569">&minus;{int(round(excl["n"])):,} ({float(excl["n"])/total*100:.1f}%)</text>'
            )

    if has_splits:
        x0, y0, h0, c0, st_last = bars[-1]
        x_end = col_xs[-1]
        gap = 24.0
        split_hs = [h_of(sp["n"]) for sp in splits]
        total_split_h = sum(split_hs) + gap * (len(splits) - 1)
        cur_src_y = y0
        cur_dst_y = max(top_y - 8.0, top_y + (h0 - total_split_h) / 2.0)
        default_split_cols = ["#2A9D8F", "#457B9D", "#D99B26", "#6D597A"]

        for j, sp in enumerate(splits):
            sh = split_hs[j]
            sc = sp.get("color") or default_split_cols[j % len(default_split_cols)]
            sgid = f"g_sp_{j}"
            defs.append(
                f'<linearGradient id="{sgid}" x1="0%" y1="0%" x2="100%" y2="0%">'
                f'<stop offset="0%" stop-color="{c0}"/><stop offset="100%" stop-color="{sc}"/></linearGradient>'
            )
            src_span = h0 * (float(sp["n"]) / float(st_last["n"]))
            paths.append(ribbon(x0 + node_w, cur_src_y, cur_src_y + src_span, x_end, cur_dst_y, cur_dst_y + sh, sgid, 0.36))
            nodes.append(
                f'<rect x="{x_end:.1f}" y="{cur_dst_y:.1f}" width="{node_w}" height="{sh:.1f}" rx="4" fill="{sc}" />'
            )
            mid_y = cur_dst_y + sh / 2.0
            labels.append(
                f'<text x="{x_end+node_w+11:.1f}" y="{mid_y-3:.1f}" font-size="{fs_title}" font-weight="700" fill="#0F172A">{esc(sp["label"])}</text>'
                f'<text x="{x_end+node_w+11:.1f}" y="{mid_y+16:.1f}" font-size="{fs_num}" fill="#475569">{fmt_n(sp["n"])}</text>'
            )
            cur_src_y += src_span
            cur_dst_y += sh + gap

    for i, (x, y, bh, col, st) in enumerate(bars):
        nodes.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{node_w}" height="{bh:.1f}" rx="4" fill="{col}" />'
        )
        anchor = "start" if i == 0 else "middle"
        lx = x if i == 0 else x + node_w / 2.0
        labels.append(
            f'<text x="{lx:.1f}" y="{y-33:.1f}" text-anchor="{anchor}" font-size="{fs_title}" font-weight="700" fill="#0F172A">{esc(st["label"])}</text>'
            f'<text x="{lx:.1f}" y="{y-13:.1f}" text-anchor="{anchor}" font-size="{fs_num}" font-weight="600" fill="{col}">{fmt_n(st["n"])}</text>'
        )

    svg = f"""
    <svg viewBox="0 0 {W} {H}" width="{W}" height="{H}" xmlns="http://www.w3.org/2000/svg" style="display:block;font-family:{FONT_SANS};">
      <defs>{''.join(defs)}</defs>
      {''.join(paths)}
      {''.join(nodes)}
      {''.join(labels)}
    </svg>
    """
    header = _header_html(spec, "TYPE 1 · COHORT FLOW")
    footer = "" if spec.get("hide_footer") else f'<div style="font-size:13.5px;color:#475569;margin-top:4px;">注：节点高度与连线带宽按样本量比例绘制；侧向下分流标注剔除原因与占比。</div>'
    typo = {"canvas_w": float(W), "body_px": fs_num, "min_px": fs_excl_n}
    return wrap_html(spec.get("title", "Cohort Flow"), header + svg + footer, width_px=W), W, H + 120, typo


# ===========================================================================
# [2] Layered Pipeline Architecture (Palette B Editorial — A4 Print-Tuned)
# ===========================================================================
def build_layered_pipeline(spec: Dict[str, Any], preset: str = "paper") -> Tuple[str, int, int, Dict[str, float]]:
    layers = spec["layers"]
    prog = PALETTE_B["progression"]
    is_paper = (preset == "paper")
    W = int(spec.get("width", 780 if is_paper else 1060))

    # A4 15cm (425.2 pt) @ 780 px => 0.545 pt/px -> 15.2 px = 8.3 pt, 16.2 px = 8.8 pt, 13.4 px = 7.3 pt
    fs_layer_title = 17.2 if is_paper else 15.0
    fs_pill = 13.4 if is_paper else 11.5
    fs_note = 13.6 if is_paper else 12.0
    fs_mod_name = 16.2 if is_paper else 14.0
    fs_badge = 13.4 if is_paper else 11.0
    fs_detail = 15.2 if is_paper else 12.8
    fs_conn = 13.8 if is_paper else 12.0

    blocks = []
    for idx, ly in enumerate(layers):
        col = ly.get("color") or prog[idx % len(prog)]
        tint = PALETTE_B["tints"].get(col, "#F8FAFC")
        mods = ly.get("modules", [])
        n_cols = min(max(len(mods), 1), 4)
        mod_cards = []
        for m in mods:
            tag_html = ""
            if m.get("tag"):
                tag_html = (
                    f'<div class="lp-badge-row">'
                    f'  <span class="lp-badge" style="color:{col};border-color:{col}40;background:{tint};">{render_math_inline(m["tag"])}</span>'
                    f'</div>'
                )
            mod_cards.append(
                f'<div class="lp-mod">'
                f'  <div class="lp-mod-name">{render_math_inline(m["name"])}</div>'
                f'  {tag_html}'
                f'  <div class="lp-mod-detail">{render_math_inline(m.get("detail", ""))}</div>'
                f'</div>'
            )

        blocks.append(f"""
        <div class="lp-layer" style="border-left: 4.5px solid {col}; background: {tint};">
          <div class="lp-layer-head">
            <span class="lp-pill" style="background:{col};">{esc(ly.get("code", f"LAYER {idx+1}"))}</span>
            <span class="lp-layer-title" style="color:{col};">{render_math_inline(ly["title"])}</span>
            {f'<span class="lp-layer-note">{render_math_inline(ly["note"])}</span>' if ly.get("note") else ''}
          </div>
          <div class="lp-grid" style="grid-template-columns: repeat({n_cols}, minmax(0, 1fr));">
            {''.join(mod_cards)}
          </div>
        </div>
        """)

        if idx < len(layers) - 1:
            arrow_label = render_math_inline(ly.get("out_label", ""))
            blocks.append(f"""
            <div class="lp-conn">
              <svg width="24" height="22" viewBox="0 0 24 22" xmlns="http://www.w3.org/2000/svg" style="flex-shrink:0;">
                <line x1="12" y1="0" x2="12" y2="15" stroke="#475569" stroke-width="1.8"/>
                <polygon points="7,13 17,13 12,21" fill="#475569"/>
              </svg>
              {f'<span class="lp-conn-lbl">{arrow_label}</span>' if arrow_label else ''}
            </div>
            """)

    css = f"""
    .lp-layer {{
      border: 1.1px solid #CBD5E1;
      border-radius: 7px;
      padding: 10px 12px 11px 13px;
    }}
    .lp-layer-head {{
      display: flex;
      align-items: center;
      gap: 8px;
      margin-bottom: 8px;
    }}
    .lp-pill {{
      color: #FFFFFF;
      font-size: {fs_pill}px;
      font-weight: 700;
      letter-spacing: 0.03em;
      padding: 2px 8px;
      border-radius: 4px;
      white-space: nowrap;
    }}
    .lp-layer-title {{
      font-size: {fs_layer_title}px;
      font-weight: 700;
      line-height: 1.25;
    }}
    .lp-layer-note {{
      margin-left: auto;
      font-size: {fs_note}px;
      font-weight: 600;
      color: #475569;
      white-space: nowrap;
    }}
    .lp-grid {{
      display: grid;
      gap: 9px;
    }}
    .lp-mod {{
      background: #FFFFFF;
      border: 1px solid #CBD5E1;
      border-radius: 6px;
      padding: 8px 10px 9px 10px;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }}
    .lp-mod-name {{
      font-size: {fs_mod_name}px;
      font-weight: 700;
      color: #0F172A;
      line-height: 1.25;
    }}
    .lp-badge-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 4px;
    }}
    .lp-badge {{
      display: inline-block;
      font-size: {fs_badge}px;
      font-weight: 600;
      padding: 1px 6px;
      border-radius: 4px;
      border: 1px solid;
      line-height: 1.3;
    }}
    .lp-mod-detail {{
      font-size: {fs_detail}px;
      color: #334155;
      line-height: 1.4;
    }}
    .lp-conn {{
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      height: 25px;
    }}
    .lp-conn-lbl {{
      font-size: {fs_conn}px;
      font-weight: 600;
      color: #334155;
      background: #F8FAFC;
      border: 1px solid #CBD5E1;
      padding: 1px 9px;
      border-radius: 999px;
      line-height: 1.35;
    }}
    """
    header = _header_html(spec, "TYPE 2 · LAYERED PIPELINE")
    typo = {"canvas_w": float(W), "body_px": fs_detail, "min_px": fs_badge}
    return wrap_html(spec.get("title", "Layered Pipeline"), header + "".join(blocks), extra_css=css, width_px=W), W, 1300, typo


# ===========================================================================
# [3] Causal DAG / Probabilistic Graphical Model (JASA / Biometrika style)
# ===========================================================================
def build_causal_dag(spec: Dict[str, Any], preset: str = "paper") -> Tuple[str, int, int, Dict[str, float]]:
    W = int(spec.get("width", 960))
    H = int(spec.get("height", 405))
    nodes = spec["nodes"]
    edges = spec["edges"]
    nmap = {n["id"]: n for n in nodes}

    # Scale typography relative to W so A4 15cm print font >= 8.0 pt regardless of coordinate box width
    fscale = (W / 760.0) if preset == "paper" else 1.0
    fs_sym = round(20.0 * fscale, 1)
    fs_name = round(14.8 * fscale, 1)
    fs_edge = round(14.8 * fscale, 1)
    fs_leg = round(13.8 * fscale, 1)
    fs_note = round(14.5 * fscale, 1)
    R_DEFAULT = round(31.0 * min(fscale, 1.15), 1)

    role_style = {
        "exposure":   {"fill": "#F1F5F7", "stroke": "#264653", "sw": 2.6, "dash": ""},
        "outcome":    {"fill": "#F1F5F7", "stroke": "#264653", "sw": 2.6, "dash": ""},
        "observed":   {"fill": "#E2E8F0", "stroke": "#0F172A", "sw": 2.2, "dash": ""},
        "latent":     {"fill": "#FFFFFF", "stroke": "#0F172A", "sw": 2.2, "dash": ""},
        "mediator":   {"fill": "#FFFFFF", "stroke": "#0F172A", "sw": 2.1, "dash": ""},
        "confounder": {"fill": "#FFFFFF", "stroke": "#475569", "sw": 2.0, "dash": ""},
        "instrument": {"fill": "#FFFFFF", "stroke": "#457B9D", "sw": 2.1, "dash": ""},
        "unobserved": {"fill": "#FFFFFF", "stroke": "#64748B", "sw": 1.9, "dash": "5,4"},
    }

    # Enforce strict acyclicity (DAG invariant) via Kahn's topological sort
    indeg = {nid: 0 for nid in nmap}
    adj: dict[str, list[str]] = {nid: [] for nid in nmap}
    for e in edges:
        u, v = e.get("from"), e.get("to")
        if u not in nmap:
            raise ValueError(f"causal_dag edge references unknown 'from' node id: {u!r}")
        if v not in nmap:
            raise ValueError(f"causal_dag edge references unknown 'to' node id: {v!r}")
        if u == v:
            raise ValueError(f"causal_dag contains self-loop on node {u!r} (a causal DAG must be acyclic)")
        adj[u].append(v)
        indeg[v] += 1
    queue = [nid for nid, deg in indeg.items() if deg == 0]
    visited = 0
    while queue:
        cur = queue.pop()
        visited += 1
        for nxt in adj[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    if visited != len(nmap):
        cyc = sorted(nid for nid, deg in indeg.items() if deg > 0)
        raise ValueError(f"causal_dag contains a directed cycle involving nodes {cyc} (a causal DAG must be acyclic)")

    edge_svg = []
    for e in edges:
        a = nmap[e["from"]]
        b = nmap[e["to"]]
        x1, y1 = float(a["x"]), float(a["y"])
        x2, y2 = float(b["x"]), float(b["y"])
        r1 = float(a.get("r", R_DEFAULT))
        r2 = float(b.get("r", R_DEFAULT))
        curve = float(e.get("curve", 0.0))
        kind = e.get("kind", "causal")

        if kind == "causal":
            stroke, sw, dash, marker = "#0F172A", 2.2, "", "url(#arrow_solid)"
        elif kind == "confound":
            stroke, sw, dash, marker = "#475569", 1.9, "6,4", "url(#arrow_slate)"
        else:
            stroke, sw, dash, marker = "#C8553D", 1.8, "4,4", "url(#arrow_accent)"

        dx, dy = x2 - x1, y2 - y1
        dist = math.hypot(dx, dy) or 1.0
        ux, uy = dx / dist, dy / dist

        if abs(curve) < 1e-3:
            sx, sy = x1 + ux * (r1 + 3), y1 + uy * (r1 + 3)
            tx, ty = x2 - ux * (r2 + 8), y2 - uy * (r2 + 8)
            d_path = f"M {sx:.1f},{sy:.1f} L {tx:.1f},{ty:.1f}"
            lx, ly = (sx + tx) / 2.0, (sy + ty) / 2.0 - 11
        else:
            nx, ny = -uy, ux
            mx, my = (x1 + x2) / 2.0 + nx * curve, (y1 + y2) / 2.0 + ny * curve
            d1 = math.hypot(mx - x1, my - y1) or 1.0
            sx, sy = x1 + (mx - x1) / d1 * (r1 + 3), y1 + (my - y1) / d1 * (r1 + 3)
            d2 = math.hypot(x2 - mx, y2 - my) or 1.0
            tx, ty = x2 - (x2 - mx) / d2 * (r2 + 8), y2 - (y2 - my) / d2 * (r2 + 8)
            d_path = f"M {sx:.1f},{sy:.1f} Q {mx:.1f},{my:.1f} {tx:.1f},{ty:.1f}"
            lx = 0.25 * sx + 0.5 * mx + 0.25 * tx
            ly = 0.25 * sy + 0.5 * my + 0.25 * ty + (18 if curve > 0 else -12)

        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        edge_svg.append(
            f'<path d="{d_path}" fill="none" stroke="{stroke}" stroke-width="{sw}"{dash_attr} marker-end="{marker}" />'
        )
        if e.get("label"):
            edge_svg.append(
                f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" font-size="{fs_edge}" font-style="italic" '
                f'font-family="{FONT_SERIF}" fill="{stroke}">{render_math_inline(e["label"])}</text>'
            )

    node_svg = []
    for n in nodes:
        x, y = float(n["x"]), float(n["y"])
        r = float(n.get("r", R_DEFAULT))
        st = role_style.get(n.get("role", "mediator"), role_style["mediator"])
        dash_attr = f' stroke-dasharray="{st["dash"]}"' if st["dash"] else ""
        node_svg.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{st["fill"]}" '
            f'stroke="{st["stroke"]}" stroke-width="{st["sw"]}"{dash_attr} />'
        )
        node_svg.append(
            f'<text x="{x:.1f}" y="{y + fs_sym*0.32:.1f}" text-anchor="middle" font-size="{fs_sym}" font-weight="700" '
            f'font-style="italic" font-family="{FONT_SERIF}" fill="#0F172A">{render_math_inline(n["symbol"])}</text>'
        )
        if n.get("name"):
            pos = n.get("label_pos", "bottom")
            ly = y - r - 11 if pos == "top" else y + r + int(fs_name * 1.25)
            node_svg.append(
                f'<text x="{x:.1f}" y="{ly:.1f}" text-anchor="middle" font-size="{fs_name}" font-weight="600" '
                f'fill="#1E293B">{esc(n["name"])}</text>'
            )

    legend_bar = ""
    if spec.get("show_legend", True):
        legend_bar = f"""
        <div class="dag-legend-bar" style="display:flex;justify-content:flex-end;align-items:center;gap:18px;margin-bottom:6px;font-size:{fs_leg}px;color:#334155;">
          <span style="display:inline-flex;align-items:center;gap:6px;">
            <svg width="28" height="12" viewBox="0 0 28 12"><line x1="0" y1="6" x2="22" y2="6" stroke="#0F172A" stroke-width="2.2"/><polygon points="20,2 28,6 20,10" fill="#0F172A"/></svg>
            因果 / 结构路径
          </span>
          <span style="display:inline-flex;align-items:center;gap:6px;">
            <svg width="28" height="12" viewBox="0 0 28 12"><line x1="0" y1="6" x2="22" y2="6" stroke="#475569" stroke-width="1.9" stroke-dasharray="5,3"/><polygon points="20,2 28,6 20,10" fill="#475569"/></svg>
            混杂路径
          </span>
          <span style="display:inline-flex;align-items:center;gap:6px;">
            <svg width="28" height="12" viewBox="0 0 28 12"><line x1="0" y1="6" x2="22" y2="6" stroke="#C8553D" stroke-width="1.8" stroke-dasharray="4,3"/><polygon points="20,2 28,6 20,10" fill="#C8553D"/></svg>
            隐变量偏倚
          </span>
        </div>
        """

    svg = f"""
    {legend_bar}
    <svg viewBox="0 0 {W} {H}" width="{W}" height="{H}" xmlns="http://www.w3.org/2000/svg" style="display:block;font-family:{FONT_SANS};">
      <defs>
        <marker id="arrow_solid" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
          <path d="M 0 1.5 L 10 5 L 0 8.5 z" fill="#0F172A"/>
        </marker>
        <marker id="arrow_slate" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
          <path d="M 0 1.5 L 10 5 L 0 8.5 z" fill="#475569"/>
        </marker>
        <marker id="arrow_accent" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
          <path d="M 0 1.5 L 10 5 L 0 8.5 z" fill="#C8553D"/>
        </marker>
      </defs>
      {''.join(edge_svg)}
      {''.join(node_svg)}
    </svg>
    """

    notes = spec.get("notes", [])
    notes_html = ""
    if notes:
        items = "".join(f'<div class="dag-note-line">{render_math_inline(n)}</div>' for n in notes)
        notes_html = f'<div class="dag-notes">{items}</div>'

    css = f"""
    .dag-notes {{
      margin-top: 8px;
      border-top: 1.2px solid #CBD5E1;
      border-bottom: 1.2px solid #CBD5E1;
      background: #F8FAFC;
      padding: 10px 14px;
      font-size: {fs_note}px;
      color: #1E293B;
      line-height: 1.52;
    }}
    .dag-note-line + .dag-note-line {{ margin-top: 5px; }}
    """
    header = _header_html(spec, "TYPE 3 · CAUSAL DAG / PGM")
    typo = {"canvas_w": float(W), "body_px": fs_name, "min_px": fs_leg}
    return wrap_html(spec.get("title", "Causal DAG"), header + svg + notes_html, extra_css=css, width_px=W), W, H + 180, typo


# ===========================================================================
# [4] Minimalist Step Timeline Cards (3–5 steps, Palette B progressive)
# ===========================================================================
def build_step_timeline(spec: Dict[str, Any], preset: str = "paper") -> Tuple[str, int, int, Dict[str, float]]:
    steps = spec["steps"]
    if not (2 <= len(steps) <= 5):
        raise ValueError(f"step_timeline expects 2–5 steps (got {len(steps)}). Use layered_pipeline for larger workflows.")
    prog = PALETTE_B["progression"]
    is_paper = (preset == "paper")
    W = int(spec.get("width", 780 if is_paper else 1060))

    fs_num = 24.5 if is_paper else 26.0
    fs_phase = 13.0 if is_paper else 10.5
    fs_title = 16.2 if is_paper else 14.5
    fs_bullet = 15.0 if is_paper else 12.5

    items = []
    for i, st in enumerate(steps):
        col = st.get("color") or prog[i % len(prog)]
        tint = PALETTE_B["tints"].get(col, "#F8FAFC")
        num = st.get("num") or f"{i+1:02d}"
        bullets = "".join(
            f'<li><span class="st-dot" style="background:{col};"></span><span>{render_math_inline(b)}</span></li>'
            for b in st.get("bullets", [])
        )
        items.append(f"""
        <div class="st-card" style="border-top: 4px solid {col};">
          <div class="st-top">
            <span class="st-num" style="color:{col};">{esc(num)}</span>
            <span class="st-phase" style="color:{col};background:{tint};">{esc(st.get("phase", f"STEP {i+1}"))}</span>
          </div>
          <div class="st-title">{render_math_inline(st["title"])}</div>
          <ul class="st-list">{bullets}</ul>
        </div>
        """)
        if i < len(steps) - 1:
            items.append("""
            <div class="st-arrow">
              <svg width="18" height="18" viewBox="0 0 18 18" xmlns="http://www.w3.org/2000/svg">
                <line x1="1" y1="9" x2="12" y2="9" stroke="#64748B" stroke-width="1.7"/>
                <polygon points="10,5 17,9 10,13" fill="#64748B"/>
              </svg>
            </div>
            """)

    css = f"""
    .st-row {{
      display: flex;
      align-items: stretch;
      gap: 3px;
    }}
    .st-card {{
      flex: 1 1 0;
      background: #FFFFFF;
      border: 1px solid #CBD5E1;
      border-radius: 7px;
      padding: 12px 11px 13px 11px;
      display: flex;
      flex-direction: column;
    }}
    .st-top {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 4px;
      margin-bottom: 8px;
      flex-wrap: wrap;
    }}
    .st-num {{
      font-size: {fs_num}px;
      font-weight: 800;
      line-height: 1;
      letter-spacing: -0.03em;
    }}
    .st-phase {{
      font-size: {fs_phase}px;
      font-weight: 700;
      letter-spacing: 0.02em;
      padding: 2px 6px;
      border-radius: 4px;
      white-space: nowrap;
    }}
    .st-title {{
      font-size: {fs_title}px;
      font-weight: 700;
      color: #0F172A;
      margin-bottom: 8px;
      padding-bottom: 7px;
      border-bottom: 1px solid #E2E8F0;
      line-height: 1.25;
    }}
    .st-list {{
      list-style: none;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }}
    .st-list li {{
      display: flex;
      align-items: flex-start;
      gap: 6px;
      font-size: {fs_bullet}px;
      color: #334155;
      line-height: 1.4;
    }}
    .st-dot {{
      width: 5px;
      height: 5px;
      border-radius: 50%;
      margin-top: 7px;
      flex-shrink: 0;
    }}
    .st-arrow {{
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }}
    """
    header = _header_html(spec, "TYPE 4 · STEP TIMELINE")
    typo = {"canvas_w": float(W), "body_px": fs_bullet, "min_px": fs_phase}
    return wrap_html(spec.get("title", "Step Timeline"), header + f'<div class="st-row">{"".join(items)}</div>', extra_css=css, width_px=W), W, 460, typo


# ===========================================================================
# [5] Academic Pseudocode Box (booktabs / JASA 3-Line Algorithm Box)
# ===========================================================================
def build_pseudocode(spec: Dict[str, Any], preset: str = "paper") -> Tuple[str, int, int, Dict[str, float]]:
    is_paper = (preset == "paper")
    W = int(spec.get("width", 760 if is_paper else 920))
    alg_num = spec.get("alg_num", 1)
    title = spec["title"]
    inp = spec.get("input", "")
    outp = spec.get("output", "")
    lines = spec["lines"]

    # A4 15cm (425.2 pt) @ 760 px => 0.5595 pt/px -> 15.2 px = 8.5 pt, 13.8 px = 7.7 pt
    fs_head = 17.5 if is_paper else 16.5
    fs_meta = 14.8 if is_paper else 14.0
    fs_code = 15.2 if is_paper else 14.5
    fs_ln = 13.5 if is_paper else 12.5
    fs_comm = 13.8 if is_paper else 12.5
    indent_step = 18 if is_paper else 22

    rows = []
    for idx, ln in enumerate(lines, 1):
        indent_px = int(ln.get("indent", 0)) * indent_step
        code_html = render_math_inline(ln["code"])
        comm = ln.get("comment", "")
        comm_html = f'<td class="alg-comm">&#9657; {render_math_inline(comm)}</td>' if comm else '<td class="alg-comm"></td>'
        rows.append(
            f'<tr>'
            f'  <td class="alg-ln">{idx}:</td>'
            f'  <td class="alg-code" style="padding-left:{indent_px}px;">{code_html}</td>'
            f'  {comm_html}'
            f'</tr>'
        )

    io_rows = []
    if inp:
        io_rows.append(f'<div class="alg-io"><strong>Input:</strong> {render_math_inline(inp)}</div>')
    if outp:
        io_rows.append(f'<div class="alg-io"><strong>Output:</strong> {render_math_inline(outp)}</div>')

    body = f"""
    <div class="alg-box">
      <div class="alg-head">
        <strong>Algorithm {esc(alg_num)}</strong>&nbsp;&nbsp;{render_math_inline(title)}
      </div>
      <div class="alg-meta">
        {''.join(io_rows)}
      </div>
      <table class="alg-table">
        <tbody>
          {''.join(rows)}
        </tbody>
      </table>
    </div>
    """

    css = f"""
    .alg-box {{
      border-top: 2.5px solid #111827;
      border-bottom: 2.2px solid #111827;
      background: #FFFFFF;
      font-family: {FONT_SERIF};
      color: #111827;
    }}
    .alg-head {{
      padding: 9px 6px;
      font-size: {fs_head}px;
      line-height: 1.3;
      border-bottom: 1.2px solid #111827;
    }}
    .alg-meta {{
      padding: 8px 6px 8px 8px;
      font-size: {fs_meta}px;
      line-height: 1.48;
      border-bottom: 0.9px solid #CBD5E1;
      background: #FAFBFC;
    }}
    .alg-io + .alg-io {{ margin-top: 3px; }}
    .alg-table {{
      width: 100%;
      border-collapse: collapse;
      margin: 6px 0;
    }}
    .alg-table td {{
      padding: 4px 5px;
      vertical-align: baseline;
      font-size: {fs_code}px;
      line-height: 1.44;
    }}
    .alg-ln {{
      width: 30px;
      text-align: right;
      color: #64748B;
      font-size: {fs_ln}px;
      font-family: {FONT_SANS};
      padding-right: 10px !important;
      user-select: none;
      white-space: nowrap;
    }}
    .alg-code {{
      color: #0F172A;
    }}
    .alg-code strong {{
      font-weight: 700;
      color: #0F172A;
    }}
    .alg-comm {{
      text-align: right;
      color: #264653;
      font-family: {FONT_SANS};
      font-size: {fs_comm}px;
      white-space: nowrap;
      padding-left: 14px !important;
    }}
    """
    typo = {"canvas_w": float(W), "body_px": fs_code, "min_px": fs_ln}
    return wrap_html(f"Algorithm {alg_num}: {title}", body, extra_css=css, width_px=W), W, max(620, 180 + len(lines) * 34), typo


def _header_html(spec: Dict[str, Any], default_tag: str) -> str:
    if spec.get("hide_header"):
        return ""
    title = spec.get("title", "")
    sub = spec.get("subtitle", "")
    tag = spec.get("tag", default_tag)
    if not title and not sub:
        return ""
    return f"""
    <div class="fig-header">
      <div>
        <div class="fig-title">{render_math_inline(title)}</div>
        {f'<div class="fig-subtitle">{render_math_inline(sub)}</div>' if sub else ''}
      </div>
      <span class="fig-tag">{esc(tag)}</span>
    </div>
    """


BUILDERS = {
    "cohort_sankey": build_cohort_sankey,
    "layered_pipeline": build_layered_pipeline,
    "causal_dag": build_causal_dag,
    "step_timeline": build_step_timeline,
    "pseudocode": build_pseudocode,
}


def _build_chrome_cmd(
    chrome: str,
    png_path: Path,
    html_path: Path,
    win_w: int,
    win_h: int,
    dpr: int,
    platform_str: Optional[str] = None,
) -> List[str]:
    plat = platform_str if platform_str is not None else sys.platform
    cmd = [
        chrome,
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
    ]
    if plat.startswith("linux"):
        cmd.extend(["--no-sandbox", "--disable-dev-shm-usage"])
    cmd.extend([
        f"--force-device-scale-factor={dpr}",
        f"--window-size={win_w},{win_h}",
        "--virtual-time-budget=1500",
        f"--screenshot={str(png_path.resolve())}",
        html_path.resolve().as_uri(),
    ])
    return cmd


def render_diagram(spec: Dict[str, Any], out_stem: Path, dpr: int = 3, preset: str = "paper") -> Dict[str, Any]:
    dtype = spec.get("type", "").strip()
    if dtype not in BUILDERS:
        raise ValueError(f"Unsupported diagram type '{dtype}'. Valid types: {list(BUILDERS.keys())}")
    effective_preset = spec.get("preset", preset)
    density_warnings = audit_density(spec)

    html_str, w_hint, h_hint, typo = BUILDERS[dtype](spec, preset=effective_preset)
    out_stem = Path(out_stem)
    out_stem.parent.mkdir(parents=True, exist_ok=True)
    html_path = out_stem.with_suffix(".html")
    png_path = out_stem.with_suffix(".png")
    html_path.write_text(html_str, encoding="utf-8")

    chrome = find_chrome()
    win_w = max(w_hint + 120, 1080)
    win_h = max(h_hint + 320, 1400)
    cmd = _build_chrome_cmd(chrome, png_path, html_path, win_w, win_h, dpr)
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if res.returncode != 0 or not png_path.is_file():
        raise RuntimeError(f"Headless capture failed for {html_path}: {res.stderr.strip()}")

    with Image.open(png_path) as im:
        trimmed = trim_whitespace(im.copy(), pad_px=20)
    trimmed.save(png_path, dpi=(300, 300))

    # Compute exact A4 15cm print metrics
    a4_scale = A4_BODY_WIDTH_PT / typo["canvas_w"]
    body_pt = round(typo["body_px"] * a4_scale, 2)
    min_pt = round(typo["min_px"] * a4_scale, 2)
    height_at_15cm = round(A4_BODY_WIDTH_CM * (trimmed.height / trimmed.width), 2)

    qa = {
        "preset": effective_preset,
        "a4_15cm_body_pt": body_pt,
        "a4_15cm_min_pt": min_pt,
        "a4_height_at_15cm_cm": height_at_15cm,
        "density_warnings": density_warnings,
    }
    if min_pt < 6.8:
        qa["density_warnings"].append(f"最小印刷字号 {min_pt} pt < 6.8 pt，建议减小 width 或切换 --preset paper")
    return {"html": str(html_path), "png": str(png_path), "size": f"{trimmed.width}x{trimmed.height}", "qa": qa}


# ---------------------------------------------------------------------------
# Built-in 5 Academic Demo Specs (A4-paper-ready showcase)
# ---------------------------------------------------------------------------
DEMO_SPECS: List[Tuple[str, Dict[str, Any]]] = [
    ("01_cohort_sankey", {
        "type": "cohort_sankey",
        "title": "临床研究样本清洗、剔除与建模数据集划分",
        "subtitle": "Proportional Cohort Attrition & Train / Validation / Test Splitting (N = 18,450)",
        "total": 18450,
        "stages": [
            {"label": "原始登记样本", "n": 18450},
            {"label": "完整协变量集", "n": 16120, "excluded": {"label": "剔除：核心字段缺失", "n": 2330}},
            {"label": "有效分析队列", "n": 15240, "excluded": {"label": "剔除：极端异常值 (IQR > 3)", "n": 880}},
        ],
        "splits": [
            {"label": "训练集 (Training)", "n": 10668, "color": "#2A9D8F"},
            {"label": "验证集 (Validation)", "n": 2286, "color": "#457B9D"},
            {"label": "测试集 (Test)", "n": 2286, "color": "#D99B26"},
        ],
    }),
    ("02_layered_pipeline", {
        "type": "layered_pipeline",
        "title": "端到端统计建模与稳健性诊断分层管道架构",
        "subtitle": "Layered Pipeline Architecture — A4 Print-Ready Palette B",
        "layers": [
            {
                "code": "LAYER 1", "title": "多源数据接入与质量审计", "note": "stat-clean",
                "out_label": "结构化净表 + 逐列清洗留痕日志",
                "modules": [
                    {"name": "原始面板接入", "tag": "CSV / XLSX", "detail": "核对主键、时间范围与物理量纲"},
                    {"name": "缺失与哨兵体检", "tag": "MCAR / MAR", "detail": "识别 -999 伪值、异常值与脏文本"},
                    {"name": "防泄漏切分审计", "tag": "Time-Split", "detail": "实体无重叠、按时间严格切分"},
                ],
            },
            {
                "code": "LAYER 2", "title": "特征工程与统计前提诊断", "note": "stat-test",
                "out_label": "通过假设诊断的特征矩阵 X",
                "modules": [
                    {"name": "正态与方差齐检验", "tag": "Shapiro / Levene", "detail": "自动路由参数、Welch 与非参"},
                    {"name": "共线性与变换敏感", "tag": "VIF < 5", "detail": "对比原值、log1p 与 Yeo-Johnson"},
                    {"name": "滞后与交互特征", "tag": "Domain-Driven", "detail": "保留可解释统计量与量纲"},
                ],
            },
            {
                "code": "LAYER 3", "title": "核心模型求解与不确定性量化", "note": "cvxpy / scipy",
                "out_label": "冻结核心指标 frozen_numbers.json",
                "modules": [
                    {"name": "统计推断 / 规划求解", "tag": "CVXPY + HiGHS", "detail": "记录最优终止状态、效应量与 95% CI"},
                    {"name": "序贯蒙特卡洛仿真", "tag": "SMC / Bootstrap", "detail": "固定随机种子，验证 N 增大收敛性"},
                ],
            },
            {
                "code": "LAYER 4", "title": "灵敏度检验与论文证据闭环", "note": "plot-* & reviewer",
                "modules": [
                    {"name": "参数扰动与影子价格", "tag": "±10% / ±20%", "detail": "龙卷风敏感性图与边际增益"},
                    {"name": "残差与外推泛化检验", "tag": "Q-Q / RMSE", "detail": "四联回归诊断与基线定量对比"},
                    {"name": "数值冻结与去 AI 终检", "tag": "audit_paper.py", "detail": "自动核对摘要、表与正文零冲突"},
                ],
            },
        ],
    }),
    ("03_causal_dag", {
        "type": "causal_dag",
        "title": "因果识别机制与混杂控制有向无环图 (Causal DAG)",
        "subtitle": "JASA / Biometrika Minimalist Style — IV & Mediation Structure",
        "width": 960, "height": 420,
        "nodes": [
            {"id": "Z", "x": 115, "y": 235, "symbol": "Z", "name": "工具变量 (IV)", "role": "instrument"},
            {"id": "X", "x": 315, "y": 235, "symbol": "X", "name": "处理 / 暴露", "role": "exposure"},
            {"id": "M", "x": 545, "y": 235, "symbol": "M", "name": "中介变量", "role": "mediator"},
            {"id": "Y", "x": 785, "y": 235, "symbol": "Y", "name": "核心结局", "role": "outcome"},
            {"id": "C", "x": 545, "y": 85,  "symbol": "C", "name": "观测混杂", "role": "confounder", "label_pos": "top"},
            {"id": "U", "x": 315, "y": 85,  "symbol": "U", "name": "未观测异质性", "role": "unobserved", "label_pos": "top"},
        ],
        "edges": [
            {"from": "Z", "to": "X", "kind": "causal", "label": "γ"},
            {"from": "X", "to": "M", "kind": "causal", "label": "α"},
            {"from": "M", "to": "Y", "kind": "causal", "label": "β"},
            {"from": "X", "to": "Y", "kind": "causal", "curve": 162, "label": "Direct Effect (c')"},
            {"from": "C", "to": "X", "kind": "confound"},
            {"from": "C", "to": "Y", "kind": "confound"},
            {"from": "U", "to": "X", "kind": "unobserved"},
            {"from": "U", "to": "Y", "kind": "unobserved", "curve": -44},
        ],
        "notes": [
            "**识别边界 (Backdoor / IV)**：无未观测混杂 U 时控制 {C} 阻断 X ← C → Y；若存在 U，单工具变量 Z 仅可识别总因果效应 (LATE)。",
            "**中介分解前提**：TE = Direct (c') + Indirect (\\alpha \\times \\beta) 需满足无未观测混杂 U 与序贯可忽略性假设。",
        ],
    }),
    ("04_step_timeline", {
        "type": "step_timeline",
        "title": "实证研究四阶段推进路线",
        "subtitle": "Minimalist Step Timeline Cards — A4 Paper & Defense Slides",
        "steps": [
            {
                "num": "01", "phase": "PHASE 1", "title": "数据体检清洗",
                "bullets": ["识别缺失与哨兵伪值", "输出逐列清洗日志", "核定样本与时间边界"],
            },
            {
                "num": "02", "phase": "PHASE 2", "title": "统计诊断设模",
                "bullets": ["检验正态齐性与 VIF", "明确因果/状态假设", "定基准与改进模型"],
            },
            {
                "num": "03", "phase": "PHASE 3", "title": "求解与仿真",
                "bullets": ["核查求解最优终止", "验证 SMC 收敛与 ESS", "冻结核心数值与 CI"],
            },
            {
                "num": "04", "phase": "PHASE 4", "title": "验证与交付",
                "bullets": ["绘制敏感性龙卷风图", "目检 Word 原生公式", "核对全文关键数值"],
            },
        ],
    }),
    ("05_pseudocode_smc", {
        "type": "pseudocode",
        "alg_num": 1,
        "title": "Adaptive Resampling Sequential Monte Carlo (Bootstrap PF)",
        "input": "Observations y_{1:T}, particles N, ESS threshold \\tau \\in (0, 1]",
        "output": "Filtered estimates \\hat{x}_{1:T} and log-marginal likelihood \\hat{\\ell}_T",
        "lines": [
            {"indent": 0, "code": "**Initialize** x_0^{(i)} \\sim p(x_0), w_0^{(i)} = 1/N for i = 1..N", "comment": "先验抽样与均权初始化"},
            {"indent": 0, "code": "**for** t = 1 **to** T **do**", "comment": "按时间步序贯推进"},
            {"indent": 1, "code": "**for** i = 1 **to** N **do**", "comment": "传播每个粒子"},
            {"indent": 2, "code": "Draw x_t^{(i)} \\sim q(x_t | x_{t-1}^{(i)}, y_t)", "comment": "提议分布采样"},
            {"indent": 2, "code": "\\tilde{w}_t^{(i)} = w_{t-1}^{(i)} \\cdot p(y_t|x_t^{(i)}) p(x_t^{(i)}|x_{t-1}^{(i)}) / q(\\cdot)", "comment": "重要性权重更新"},
            {"indent": 1, "code": "**end for**"},
            {"indent": 1, "code": "Normalize W_t^{(i)} = \\tilde{w}_t^{(i)} / \\sum_{j} \\tilde{w}_t^{(j)}, update \\hat{\\ell}_t", "comment": "归一化与似然估计"},
            {"indent": 1, "code": "\\hat{x}_t = \\sum_i W_t^{(i)} x_t^{(i)}, ESS_t = 1 / \\sum_i (W_t^{(i)})^2", "comment": "后验均值与 ESS"},
            {"indent": 1, "code": "**if** ESS_t < \\tau N **then**", "comment": "防止粒子退化"},
            {"indent": 2, "code": "SystematicResample({x_t^{(i)}, W_t^{(i)}}) & reset w_t^{(i)} = 1/N", "comment": "系统重采样重置等权"},
            {"indent": 1, "code": "**end if**"},
            {"indent": 0, "code": "**end for**"},
            {"indent": 0, "code": "**return** {\\hat{x}_t}_{t=1}^{T}, \\hat{\\ell}_T", "comment": "输出滤波轨迹与似然"},
        ],
    }),
]


def main() -> None:
    parser = argparse.ArgumentParser(description="5-Type Academic Visual Design Engine (Plot-Diagram)")
    parser.add_argument("--spec", help="Path to diagram JSON spec")
    parser.add_argument("--out", help="Output stem (without extension, writes .html + .png)")
    parser.add_argument("--preset", choices=["paper", "slide"], default="paper", help="Typography preset: paper (A4 15cm, default) or slide (16:9 PPT)")
    parser.add_argument("--demo-all", action="store_true", help="Render all 5 showcase demos")
    parser.add_argument("--out-dir", default="showcase", help="Output directory for --demo-all")
    parser.add_argument("--dpr", type=int, default=3, help="Device scale factor for PNG (default 3)")
    args = parser.parse_args()

    if args.demo_all:
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        for stem, spec in DEMO_SPECS:
            res = render_diagram(spec, out_dir / stem, dpr=args.dpr, preset=args.preset)
            qa = res["qa"]
            print(f"[OK] {stem}: {res['size']} | A4@15cm body={qa['a4_15cm_body_pt']}pt min={qa['a4_15cm_min_pt']}pt h={qa['a4_height_at_15cm_cm']}cm")
            for w in qa["density_warnings"]:
                print(f"     [DENSITY WARN] {w}")
        return

    if not args.spec or not args.out:
        parser.error("Provide either --demo-all or both --spec and --out")
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    res = render_diagram(spec, Path(args.out), dpr=args.dpr, preset=args.preset)
    print(json.dumps(res, ensure_ascii=False))
    for w in res["qa"]["density_warnings"]:
        print(f"[DENSITY WARN] {w}")


if __name__ == "__main__":
    main()
