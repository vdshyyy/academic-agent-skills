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

Exports standalone HTML (+ inline vector SVG) and trimmed 300-DPI-equivalent PNG
via native headless Chrome/Edge (zero extra Python dependencies).

Usage:
  python scripts/academic_diagrams.py --spec spec.json --out outputs/fig1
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
    # Clean crisp white-paper tints (zero muddy grey)
    "tints": {
        "#264653": "#F1F5F7",
        "#457B9D": "#F1F6FA",
        "#2A9D8F": "#EFF8F6",
        "#D99B26": "#FDF9EE",
        "#C8553D": "#FCF3F0",
        "#6D597A": "#F5F2F7",
        "#8D99AE": "#F4F6F8",
    },
    # Ordered progression for layers & 3–5 step timelines (cool -> warm Editorial B)
    "progression": ["#264653", "#457B9D", "#2A9D8F", "#D99B26", "#C8553D", "#6D597A"],
}

FONT_SANS = "'Segoe UI', 'Microsoft YaHei', 'PingFang SC', 'Helvetica Neue', Arial, sans-serif"
FONT_SERIF = "'Cambria', 'Georgia', 'Times New Roman', 'Songti SC', 'SimSun', serif"
FONT_MONO = "'Consolas', 'JetBrains Mono', monospace"


def esc(s: Any) -> str:
    return html.escape(str(s if s is not None else ""))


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
        (r"\\in\b", "&isin;"),
        (r"\\subseteq", "&sube;"),
        (r"\\subset", "&sub;"),
        (r"\\cup\b", "&cup;"),
        (r"\\cap\b", "&cap;"),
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
        (r"\\int\b", "&int;"),
        (r"\\ell\b", "&#8467;"),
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
        (r"\\mu\b", "&mu;"),
        (r"\\nu\b", "&nu;"),
        (r"\\pi\b", "&pi;"),
        (r"\\Pi\b", "&Pi;"),
        (r"\\lambda", "&lambda;"),
        (r"\\Lambda", "&Lambda;"),
        (r"\\omega", "&omega;"),
        (r"\\Omega", "&Omega;"),
        (r"\\tau\b", "&tau;"),
        (r"\\rho\b", "&rho;"),
        (r"\\phi|\\varphi", "&phi;"),
        (r"\\psi", "&psi;"),
        (r"\\eta\b", "&eta;"),
        (r"\\xi\b", "&xi;"),
        (r"\\chi\b", "&chi;"),
        (r"\\kappa", "&kappa;"),
        (r"\\tilde\{([^}]+)\}", r"\1&#771;"),
        (r"\\hat\{([^}]+)\}", r"\1&#770;"),
        (r"\\bar\{([^}]+)\}", r"\1&#772;"),
        (r"\\mathcal\{([^}]+)\}", r"<i>\1</i>"),
        (r"\\mathbb\{([^}]+)\}", r"<b>\1</b>"),
    ]
    for pat, sub in repl:
        text = re.sub(pat, sub, text)
    # Subscripts & superscripts: x_{1:t}, w_t^{(i)}
    text = re.sub(r"\^\{([^}]+)\}", r"<sup>\1</sup>", text)
    text = re.sub(r"_\{([^}]+)\}", r"<sub>\1</sub>", text)
    text = re.sub(r"\^([A-Za-z0-9*+\-]+)", r"<sup>\1</sup>", text)
    text = re.sub(r"_([A-Za-z0-9]+)", r"<sub>\1</sub>", text)
    # Bold **...** and italic *...*
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<i>\1</i>", text)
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


def trim_whitespace(img: Image.Image, pad_px: int = 18, bg_tol: int = 8) -> Image.Image:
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


def wrap_html(title: str, body_html: str, extra_css: str = "", width_px: int = 1120) -> str:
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
    padding: 28px;
    -webkit-font-smoothing: antialiased;
  }}
  .canvas {{
    width: {width_px}px;
    margin: 0 auto;
    background: #FFFFFF;
  }}
  .fig-header {{
    margin-bottom: 18px;
    border-bottom: 1px solid #E2E8F0;
    padding-bottom: 10px;
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 16px;
  }}
  .fig-title {{
    font-size: 18px;
    font-weight: 700;
    color: #0F172A;
    letter-spacing: -0.01em;
  }}
  .fig-subtitle {{
    font-size: 12.5px;
    color: #64748B;
    margin-top: 3px;
  }}
  .fig-tag {{
    font-size: 11px;
    font-weight: 600;
    color: #264653;
    background: #F1F5F7;
    border: 1px solid #CBD5E1;
    padding: 3px 9px;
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


# ===========================================================================
# [1] Proportional Sankey / Cohort Sample Attrition Flow
# ===========================================================================
def build_cohort_sankey(spec: Dict[str, Any]) -> Tuple[str, int, int]:
    """
    Spec format:
    {
      "type": "cohort_sankey",
      "title": "...", "subtitle": "...", "tag": "COHORT FLOW",
      "total": 18450,
      "stages": [
        {"label": "原始登记样本", "sub": "Raw Records", "n": 18450},
        {"label": "完整记录集", "sub": "Complete Cases", "n": 16120,
         "excluded": {"label": "缺失关键协变量", "n": 2330}},
        {"label": "有效分析队列", "sub": "Analytical Cohort", "n": 15240,
         "excluded": {"label": "极端异常值 (IQR > 3)", "n": 880}}
      ],
      "splits": [
        {"label": "训练集 (Training)", "n": 10668, "color": "#2A9D8F"},
        {"label": "验证集 (Validation)", "n": 2286, "color": "#457B9D"},
        {"label": "测试集 (Test)", "n": 2286, "color": "#D99B26"}
      ]
    }
    """
    total = float(spec["total"])
    stages = spec["stages"]
    splits = spec.get("splits", [])

    W = 1080
    has_splits = len(splits) > 0
    n_cols = len(stages) + (1 if has_splits else 0)
    margin_x = 40
    right_pad = 175
    usable_w = W - margin_x - right_pad
    col_xs = [margin_x + i * (usable_w / max(n_cols - 1, 1)) for i in range(n_cols)]

    node_w = 24
    max_h = 225.0
    top_y = 66.0
    excl_y_base = top_y + max_h + 72.0
    H = int(excl_y_base + 115)

    def h_of(n: float) -> float:
        return max(10.0, (float(n) / total) * max_h)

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

    defs = []
    paths = []
    nodes = []
    labels = []

    stage_colors = ["#264653", "#366278", "#2A9D8F", "#264653"]
    # Track main bar geometry for each stage
    bars = []
    for i, st in enumerate(stages):
        bh = h_of(st["n"])
        x = col_xs[i]
        y = top_y
        col = st.get("color") or stage_colors[min(i, len(stage_colors) - 1)]
        bars.append((x, y, bh, col, st))

    # Main stage-to-stage ribbons + exclusion drops
    for i in range(len(bars) - 1):
        x0, y0, h0, c0, st0 = bars[i]
        x1, y1, h1, c1, st1 = bars[i + 1]
        gid = f"g_main_{i}"
        defs.append(
            f'<linearGradient id="{gid}" x1="0%" y1="0%" x2="100%" y2="0%">'
            f'<stop offset="0%" stop-color="{c0}"/><stop offset="100%" stop-color="{c1}"/></linearGradient>'
        )
        # Surviving ribbon from top portion of bar i to full bar i+1
        paths.append(ribbon(x0 + node_w, y0, y0 + h1, x1, y1, y1 + h1, gid, 0.34))

        # Exclusion branch dropping downward to side node
        excl = st1.get("excluded")
        if excl:
            eh = max(8.0, h0 - h1)
            ex_x = x0 + (x1 - x0) * 0.54
            ex_y = excl_y_base + (i % 2) * 10
            egid = f"g_excl_{i}"
            defs.append(
                f'<linearGradient id="{egid}" x1="0%" y1="0%" x2="100%" y2="100%">'
                f'<stop offset="0%" stop-color="{c0}"/><stop offset="100%" stop-color="#C8553D"/></linearGradient>'
            )
            paths.append(ribbon(x0 + node_w, y0 + h1, y0 + h0, ex_x, ex_y, ex_y + eh, egid, 0.36))
            nodes.append(
                f'<rect x="{ex_x:.1f}" y="{ex_y:.1f}" width="16" height="{eh:.1f}" rx="3" fill="#C8553D" />'
            )
            labels.append(
                f'<text x="{ex_x+24:.1f}" y="{ex_y + eh/2 - 3:.1f}" font-size="12" font-weight="600" fill="#9A3412">{esc(excl["label"])}</text>'
                f'<text x="{ex_x+24:.1f}" y="{ex_y + eh/2 + 13:.1f}" font-size="11.5" fill="#64748B">&minus;{int(round(excl["n"])):,} ({float(excl["n"])/total*100:.1f}%)</text>'
            )

    # Terminal splits (Training / Validation / Test)
    if has_splits:
        x0, y0, h0, c0, st_last = bars[-1]
        x_end = col_xs[-1]
        gap = 22.0
        split_hs = [h_of(sp["n"]) for sp in splits]
        total_split_h = sum(split_hs) + gap * (len(splits) - 1)
        cur_src_y = y0
        cur_dst_y = top_y + (h0 - total_split_h) / 2.0
        cur_dst_y = max(top_y - 10.0, cur_dst_y)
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
                f'<text x="{x_end+node_w+12:.1f}" y="{mid_y-3:.1f}" font-size="13" font-weight="700" fill="#0F172A">{esc(sp["label"])}</text>'
                f'<text x="{x_end+node_w+12:.1f}" y="{mid_y+14:.1f}" font-size="12" fill="#475569">{fmt_n(sp["n"])}</text>'
            )
            cur_src_y += src_span
            cur_dst_y += sh + gap

    # Stage bars & top labels
    for i, (x, y, bh, col, st) in enumerate(bars):
        nodes.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{node_w}" height="{bh:.1f}" rx="4" fill="{col}" />'
        )
        anchor = "start" if i == 0 else "middle"
        lx = x if i == 0 else x + node_w / 2.0
        labels.append(
            f'<text x="{lx:.1f}" y="{y-30:.1f}" text-anchor="{anchor}" font-size="13.5" font-weight="700" fill="#0F172A">{esc(st["label"])}</text>'
            f'<text x="{lx:.1f}" y="{y-12:.1f}" text-anchor="{anchor}" font-size="12" font-weight="600" fill="{col}">{fmt_n(st["n"])}</text>'
        )

    svg = f"""
    <svg viewBox="0 0 {W} {H}" width="{W}" height="{H}" xmlns="http://www.w3.org/2000/svg" style="display:block;font-family:{FONT_SANS};">
      <defs>{''.join(defs)}</defs>
      {''.join(paths)}
      {''.join(nodes)}
      {''.join(labels)}
    </svg>
    """
    header = _header_html(spec, "TYPE 1 · SANKEY / COHORT FLOW")
    footer = f'<div style="font-size:11.5px;color:#64748B;margin-top:6px;">注：节点高度与连线带宽严格按样本量比例绘制；侧向下分流节点标注各阶段样本剔除原因与占比。</div>'
    return wrap_html(spec.get("title", "Cohort Flow"), header + svg + footer, width_px=W), W, H + 120


# ===========================================================================
# [2] Layered Pipeline Architecture (Palette B Editorial)
# ===========================================================================
def build_layered_pipeline(spec: Dict[str, Any]) -> Tuple[str, int, int]:
    """
    Spec format:
    {
      "type": "layered_pipeline",
      "title": "...", "subtitle": "...",
      "layers": [
        {
          "code": "LAYER 1", "title": "多源数据接入与质量审计", "color": "#264653",
          "modules": [
            {"name": "原始表接入", "detail": "面板 CSV / 传感器时序"},
            ...
          ]
        }
      ]
    }
    """
    layers = spec["layers"]
    prog = PALETTE_B["progression"]
    W = 1080
    blocks = []

    for idx, ly in enumerate(layers):
        col = ly.get("color") or prog[idx % len(prog)]
        tint = PALETTE_B["tints"].get(col, "#F8FAFC")
        mods = ly.get("modules", [])
        n_cols = min(max(len(mods), 1), 4)
        mod_cards = []
        for m in mods:
            badge = f'<span class="lp-badge" style="color:{col};border-color:{col}33;background:{tint};">{esc(m["tag"])}</span>' if m.get("tag") else ""
            mod_cards.append(
                f'<div class="lp-mod">'
                f'  <div class="lp-mod-top"><span class="lp-mod-name">{render_math_inline(m["name"])}</span>{badge}</div>'
                f'  <div class="lp-mod-detail">{render_math_inline(m.get("detail", ""))}</div>'
                f'</div>'
            )

        blocks.append(f"""
        <div class="lp-layer" style="border-left: 4px solid {col}; background: {tint};">
          <div class="lp-layer-head">
            <span class="lp-pill" style="background:{col};">{esc(ly.get("code", f"LAYER {idx+1}"))}</span>
            <span class="lp-layer-title" style="color:{col};">{render_math_inline(ly["title"])}</span>
            <span class="lp-layer-note">{render_math_inline(ly.get("note", ""))}</span>
          </div>
          <div class="lp-grid" style="grid-template-columns: repeat({n_cols}, minmax(0, 1fr));">
            {''.join(mod_cards)}
          </div>
        </div>
        """)

        if idx < len(layers) - 1:
            arrow_label = esc(ly.get("out_label", ""))
            blocks.append(f"""
            <div class="lp-conn">
              <svg width="26" height="22" viewBox="0 0 26 22" xmlns="http://www.w3.org/2000/svg">
                <line x1="13" y1="0" x2="13" y2="16" stroke="#64748B" stroke-width="1.5"/>
                <polygon points="8,14 18,14 13,21" fill="#64748B"/>
              </svg>
              {f'<span class="lp-conn-lbl">{arrow_label}</span>' if arrow_label else ''}
            </div>
            """)

    css = """
    .lp-layer {
      border: 1px solid #CBD5E1;
      border-radius: 8px;
      padding: 13px 16px 14px 16px;
    }
    .lp-layer-head {
      display: flex;
      align-items: center;
      gap: 10px;
      margin-bottom: 10px;
    }
    .lp-pill {
      color: #FFFFFF;
      font-size: 10.5px;
      font-weight: 700;
      letter-spacing: 0.04em;
      padding: 2px 8px;
      border-radius: 4px;
      white-space: nowrap;
    }
    .lp-layer-title {
      font-size: 14px;
      font-weight: 700;
    }
    .lp-layer-note {
      margin-left: auto;
      font-size: 11.5px;
      color: #64748B;
    }
    .lp-grid {
      display: grid;
      gap: 10px;
    }
    .lp-mod {
      background: #FFFFFF;
      border: 1px solid #E2E8F0;
      border-radius: 6px;
      padding: 9px 12px;
    }
    .lp-mod-top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      margin-bottom: 4px;
    }
    .lp-mod-name {
      font-size: 13px;
      font-weight: 700;
      color: #0F172A;
    }
    .lp-badge {
      font-size: 10px;
      font-weight: 600;
      padding: 1px 6px;
      border-radius: 4px;
      border: 1px solid;
      white-space: nowrap;
    }
    .lp-mod-detail {
      font-size: 11.8px;
      color: #475569;
      line-height: 1.45;
    }
    .lp-conn {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      height: 24px;
    }
    .lp-conn-lbl {
      font-size: 11px;
      color: #64748B;
      background: #F8FAFC;
      border: 1px solid #E2E8F0;
      padding: 1px 8px;
      border-radius: 999px;
    }
    """
    header = _header_html(spec, "TYPE 2 · LAYERED PIPELINE")
    return wrap_html(spec.get("title", "Layered Pipeline"), header + "".join(blocks), extra_css=css, width_px=W), W, 900


# ===========================================================================
# [3] Causal DAG / Probabilistic Graphical Model (JASA / Biometrika style)
# ===========================================================================
def build_causal_dag(spec: Dict[str, Any]) -> Tuple[str, int, int]:
    """
    Spec format:
    {
      "type": "causal_dag",
      "title": "...", "subtitle": "...",
      "width": 980, "height": 390,
      "nodes": [
        {"id": "Z", "x": 110, "y": 235, "symbol": "Z", "name": "工具变量", "role": "instrument"},
        {"id": "X", "x": 310, "y": 235, "symbol": "X", "name": "处理/暴露", "role": "exposure"},
        {"id": "M", "x": 540, "y": 235, "symbol": "M", "name": "中介变量", "role": "mediator"},
        {"id": "Y", "x": 790, "y": 235, "symbol": "Y", "name": "核心结局", "role": "outcome"},
        {"id": "C", "x": 540, "y": 78,  "symbol": "C", "name": "观测混杂", "role": "confounder"},
        {"id": "U", "x": 310, "y": 78,  "symbol": "U", "name": "未观测异质性", "role": "unobserved"}
      ],
      "edges": [
        {"from": "Z", "to": "X", "kind": "causal", "label": "第一阶段"},
        {"from": "X", "to": "M", "kind": "causal", "label": "a"},
        {"from": "M", "to": "Y", "kind": "causal", "label": "b"},
        {"from": "X", "to": "Y", "kind": "causal", "curve": 78, "label": "直接效应 c'"},
        {"from": "C", "to": "X", "kind": "confound"},
        {"from": "C", "to": "Y", "kind": "confound"},
        {"from": "U", "to": "X", "kind": "unobserved"},
        {"from": "U", "to": "Y", "kind": "unobserved", "curve": -48}
      ],
      "notes": [
        "识别条件 (Backdoor Criterion)：控制 {C} 可阻断 X ← C → Y 后门路径；若存在 U，则借助工具变量 Z 识别局部平均处理效应 (LATE)。",
        "总效应分解：TE = Direct (c') + Indirect (a × b)"
      ]
    }
    """
    W = int(spec.get("width", 960))
    H = int(spec.get("height", 380))
    nodes = spec["nodes"]
    edges = spec["edges"]
    nmap = {n["id"]: n for n in nodes}

    R_DEFAULT = 30.0

    # Role styling: JASA / Biometrika crisp monochrome + restrained Palette B slate accents
    role_style = {
        "exposure":   {"fill": "#F1F5F7", "stroke": "#264653", "sw": 2.4, "dash": ""},
        "outcome":    {"fill": "#F1F5F7", "stroke": "#264653", "sw": 2.4, "dash": ""},
        "observed":   {"fill": "#E2E8F0", "stroke": "#0F172A", "sw": 2.0, "dash": ""},
        "latent":     {"fill": "#FFFFFF", "stroke": "#0F172A", "sw": 2.0, "dash": ""},
        "mediator":   {"fill": "#FFFFFF", "stroke": "#0F172A", "sw": 1.9, "dash": ""},
        "confounder": {"fill": "#FFFFFF", "stroke": "#475569", "sw": 1.8, "dash": ""},
        "instrument": {"fill": "#FFFFFF", "stroke": "#457B9D", "sw": 1.9, "dash": ""},
        "unobserved": {"fill": "#FFFFFF", "stroke": "#64748B", "sw": 1.7, "dash": "5,4"},
    }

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
            stroke, sw, dash, marker = "#0F172A", 2.0, "", "url(#arrow_solid)"
        elif kind == "confound":
            stroke, sw, dash, marker = "#475569", 1.7, "6,4", "url(#arrow_slate)"
        else:  # unobserved / bias
            stroke, sw, dash, marker = "#C8553D", 1.6, "4,4", "url(#arrow_accent)"

        dx, dy = x2 - x1, y2 - y1
        dist = math.hypot(dx, dy) or 1.0
        ux, uy = dx / dist, dy / dist

        if abs(curve) < 1e-3:
            sx, sy = x1 + ux * (r1 + 3), y1 + uy * (r1 + 3)
            tx, ty = x2 - ux * (r2 + 8), y2 - uy * (r2 + 8)
            d_path = f"M {sx:.1f},{sy:.1f} L {tx:.1f},{ty:.1f}"
            lx, ly = (sx + tx) / 2.0, (sy + ty) / 2.0 - 9
        else:
            # Quadratic curve perpendicular offset
            nx, ny = -uy, ux
            mx, my = (x1 + x2) / 2.0 + nx * curve, (y1 + y2) / 2.0 + ny * curve
            # Compute tangent at start & end toward control point
            d1 = math.hypot(mx - x1, my - y1) or 1.0
            sx, sy = x1 + (mx - x1) / d1 * (r1 + 3), y1 + (my - y1) / d1 * (r1 + 3)
            d2 = math.hypot(x2 - mx, y2 - my) or 1.0
            tx, ty = x2 - (x2 - mx) / d2 * (r2 + 8), y2 - (y2 - my) / d2 * (r2 + 8)
            d_path = f"M {sx:.1f},{sy:.1f} Q {mx:.1f},{my:.1f} {tx:.1f},{ty:.1f}"
            # Point at t=0.5 on quadratic Bezier
            lx = 0.25 * sx + 0.5 * mx + 0.25 * tx
            ly = 0.25 * sy + 0.5 * my + 0.25 * ty + (14 if curve > 0 else -10)

        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        edge_svg.append(
            f'<path d="{d_path}" fill="none" stroke="{stroke}" stroke-width="{sw}"{dash_attr} marker-end="{marker}" />'
        )
        if e.get("label"):
            edge_svg.append(
                f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" font-size="12.5" font-style="italic" '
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
            f'<text x="{x:.1f}" y="{y+6:.1f}" text-anchor="middle" font-size="19" font-weight="700" '
            f'font-style="italic" font-family="{FONT_SERIF}" fill="#0F172A">{render_math_inline(n["symbol"])}</text>'
        )
        if n.get("name"):
            pos = n.get("label_pos", "bottom")
            ly = y - r - 10 if pos == "top" else y + r + 18
            node_svg.append(
                f'<text x="{x:.1f}" y="{ly:.1f}" text-anchor="middle" font-size="12" font-weight="600" '
                f'fill="#334155">{esc(n["name"])}</text>'
            )

    # Legend strip inside top-right (ample right margin for CJK text)
    legend = f"""
    <g transform="translate({W-356}, 16)" font-size="11.5" fill="#475569">
      <line x1="0" y1="7" x2="26" y2="7" stroke="#0F172A" stroke-width="2" marker-end="url(#arrow_solid)"/>
      <text x="34" y="11">因果 / 结构路径</text>
      <line x1="136" y1="7" x2="162" y2="7" stroke="#475569" stroke-width="1.7" stroke-dasharray="5,3" marker-end="url(#arrow_slate)"/>
      <text x="170" y="11">混杂路径</text>
      <line x1="234" y1="7" x2="260" y2="7" stroke="#C8553D" stroke-width="1.6" stroke-dasharray="4,3" marker-end="url(#arrow_accent)"/>
      <text x="268" y="11">隐变量偏倚</text>
    </g>
    """

    svg = f"""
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
      {legend if spec.get("show_legend", True) else ""}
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
      border-top: 1px solid #CBD5E1;
      border-bottom: 1px solid #CBD5E1;
      background: #F8FAFC;
      padding: 10px 14px;
      font-size: 12.2px;
      color: #1E293B;
      line-height: 1.55;
    }}
    .dag-note-line + .dag-note-line {{ margin-top: 4px; }}
    """
    header = _header_html(spec, "TYPE 3 · CAUSAL DAG / PGM")
    return wrap_html(spec.get("title", "Causal DAG"), header + svg + notes_html, extra_css=css, width_px=W), W, H + 150


# ===========================================================================
# [4] Minimalist Step Timeline Cards (3–5 steps, Palette B progressive)
# ===========================================================================
def build_step_timeline(spec: Dict[str, Any]) -> Tuple[str, int, int]:
    """
    Spec format:
    {
      "type": "step_timeline",
      "title": "...", "subtitle": "...",
      "steps": [
        {"num": "01", "phase": "PHASE 1 · DATA", "title": "清洗与画像",
         "bullets": ["缺失机制检验 (MCAR/MAR)", "异常值与哨兵值剥离", "时间切分防泄漏"]},
        ...
      ]
    }
    """
    steps = spec["steps"]
    if not (2 <= len(steps) <= 5):
        raise ValueError(f"step_timeline expects 2–5 steps (got {len(steps)}). Use layered_pipeline for larger workflows.")
    prog = PALETTE_B["progression"]
    W = 1080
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
              <svg width="20" height="20" viewBox="0 0 20 20" xmlns="http://www.w3.org/2000/svg">
                <line x1="2" y1="10" x2="14" y2="10" stroke="#94A3B8" stroke-width="1.6"/>
                <polygon points="12,6 19,10 12,14" fill="#94A3B8"/>
              </svg>
            </div>
            """)

    css = """
    .st-row {
      display: flex;
      align-items: stretch;
      gap: 4px;
    }
    .st-card {
      flex: 1 1 0;
      background: #FFFFFF;
      border: 1px solid #CBD5E1;
      border-radius: 7px;
      padding: 14px 14px 16px 14px;
      display: flex;
      flex-direction: column;
    }
    .st-top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 10px;
    }
    .st-num {
      font-size: 26px;
      font-weight: 800;
      line-height: 1;
      letter-spacing: -0.03em;
    }
    .st-phase {
      font-size: 10px;
      font-weight: 700;
      letter-spacing: 0.04em;
      padding: 2px 7px;
      border-radius: 4px;
      white-space: nowrap;
    }
    .st-title {
      font-size: 14.5px;
      font-weight: 700;
      color: #0F172A;
      margin-bottom: 10px;
      padding-bottom: 8px;
      border-bottom: 1px solid #F1F5F9;
    }
    .st-list {
      list-style: none;
      display: flex;
      flex-direction: column;
      gap: 7px;
    }
    .st-list li {
      display: flex;
      align-items: flex-start;
      gap: 7px;
      font-size: 12px;
      color: #334155;
      line-height: 1.45;
    }
    .st-dot {
      width: 5px;
      height: 5px;
      border-radius: 50%;
      margin-top: 6px;
      flex-shrink: 0;
    }
    .st-arrow {
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    """
    header = _header_html(spec, "TYPE 4 · STEP TIMELINE")
    return wrap_html(spec.get("title", "Step Timeline"), header + f'<div class="st-row">{"".join(items)}</div>', extra_css=css, width_px=W), W, 420


# ===========================================================================
# [5] Academic Pseudocode Box (booktabs / JASA 3-Line Algorithm Box)
# ===========================================================================
def build_pseudocode(spec: Dict[str, Any]) -> Tuple[str, int, int]:
    """
    Spec format:
    {
      "type": "pseudocode",
      "alg_num": 1,
      "title": "Bootstrap Particle Filter (Sequential Monte Carlo)",
      "input": "Observations y_{1:T}, particle count N, ESS threshold \\tau",
      "output": "Filtered state estimates \\hat{x}_{1:T} and log-marginal likelihood \\hat{\\ell}",
      "lines": [
        {"indent": 0, "code": "**Initialize** x_0^{(i)} \\sim p(x_0), w_0^{(i)} = 1/N for i = 1, ..., N", "comment": "先验抽样与均权初始化"},
        {"indent": 0, "code": "**for** t = 1 **to** T **do**", "comment": "时间步序贯推进"},
        {"indent": 1, "code": "**for** i = 1 **to** N **do**"},
        {"indent": 2, "code": "Sample x_t^{(i)} \\sim q(x_t | x_{t-1}^{(i)}, y_t)", "comment": "提议分布采样"},
        ...
      ]
    }
    """
    W = int(spec.get("width", 920))
    alg_num = spec.get("alg_num", 1)
    title = spec["title"]
    inp = spec.get("input", "")
    outp = spec.get("output", "")
    lines = spec["lines"]

    rows = []
    for idx, ln in enumerate(lines, 1):
        indent_px = int(ln.get("indent", 0)) * 22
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
      border-top: 2.4px solid #111827;
      border-bottom: 2.0px solid #111827;
      background: #FFFFFF;
      font-family: {FONT_SERIF};
      color: #111827;
    }}
    .alg-head {{
      padding: 10px 6px;
      font-size: 16px;
      border-bottom: 1.1px solid #111827;
    }}
    .alg-meta {{
      padding: 9px 6px 9px 10px;
      font-size: 14px;
      line-height: 1.55;
      border-bottom: 0.8px solid #CBD5E1;
      background: #FAFBFC;
    }}
    .alg-io + .alg-io {{ margin-top: 3px; }}
    .alg-table {{
      width: 100%;
      border-collapse: collapse;
      margin: 8px 0;
    }}
    .alg-table td {{
      padding: 4.5px 6px;
      vertical-align: baseline;
      font-size: 14.5px;
      line-height: 1.5;
    }}
    .alg-ln {{
      width: 34px;
      text-align: right;
      color: #64748B;
      font-size: 12.5px;
      font-family: {FONT_SANS};
      padding-right: 12px !important;
      user-select: none;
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
      font-size: 12.2px;
      white-space: nowrap;
      padding-left: 18px !important;
    }}
    """
    return wrap_html(f"Algorithm {alg_num}: {title}", body, extra_css=css, width_px=W), W, 620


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


def render_diagram(spec: Dict[str, Any], out_stem: Path, dpr: int = 3) -> Dict[str, str]:
    dtype = spec.get("type", "").strip()
    if dtype not in BUILDERS:
        raise ValueError(f"Unsupported diagram type '{dtype}'. Valid types: {list(BUILDERS.keys())}")
    html_str, w_hint, h_hint = BUILDERS[dtype](spec)
    out_stem = Path(out_stem)
    out_stem.parent.mkdir(parents=True, exist_ok=True)
    html_path = out_stem.with_suffix(".html")
    png_path = out_stem.with_suffix(".png")
    html_path.write_text(html_str, encoding="utf-8")

    chrome = find_chrome()
    win_w = max(w_hint + 120, 1240)
    win_h = max(h_hint + 260, 1100)
    cmd = [
        chrome,
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        f"--force-device-scale-factor={dpr}",
        f"--window-size={win_w},{win_h}",
        "--virtual-time-budget=1500",
        f"--screenshot={str(png_path.resolve())}",
        html_path.resolve().as_uri(),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if res.returncode != 0 or not png_path.is_file():
        raise RuntimeError(f"Headless capture failed for {html_path}: {res.stderr.strip()}")

    with Image.open(png_path) as im:
        trimmed = trim_whitespace(im.copy(), pad_px=22)
    trimmed.save(png_path, dpi=(300, 300))
    return {"html": str(html_path), "png": str(png_path), "size": f"{trimmed.width}x{trimmed.height}"}


# ---------------------------------------------------------------------------
# Built-in 5 Academic Demo Specs (for gallery verification)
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
        "subtitle": "Layered Pipeline Architecture — Palette B Editorial Edition",
        "layers": [
            {
                "code": "LAYER 1", "title": "多源数据接入与质量审计", "note": "data-profile",
                "out_label": "结构化净表 + 清洗留痕日志",
                "modules": [
                    {"name": "原始面板表接入", "tag": "CSV / XLSX", "detail": "时间范围、主键唯一性与量纲核对"},
                    {"name": "缺失与哨兵体检", "tag": "MCAR / MAR", "detail": "识别 -999/9999 伪值与脏文本"},
                    {"name": "防泄漏切分审计", "tag": "Time-Split", "detail": "实体无重叠、严格按时间外推切分"},
                ],
            },
            {
                "code": "LAYER 2", "title": "特征工程与统计前提诊断", "note": "statistical-analysis",
                "out_label": "通过诊断的特征矩阵 X",
                "modules": [
                    {"name": "正态与方差齐性检验", "tag": "Shapiro / Levene", "detail": "自动判定参数 / Welch / 非参路线"},
                    {"name": "共线性与变换敏感性", "tag": "VIF < 5", "detail": "对比原始值、log1p 与 Yeo-Johnson"},
                    {"name": "滞后与交互项构造", "tag": "Domain-Driven", "detail": "保留可解释统计量与业务量纲"},
                ],
            },
            {
                "code": "LAYER 3", "title": "核心模型求解与不确定性量化", "note": "cvxpy / scipy",
                "out_label": "冻结指标 frozen_numbers.json",
                "modules": [
                    {"name": "统计推断 / 规划求解", "tag": "CVXPY + HiGHS", "detail": "记录最优终止状态、效应量与 95% CI"},
                    {"name": "序贯蒙特卡洛仿真", "tag": "SMC / Bootstrap", "detail": "固定随机种子，验证 N 增大收敛性"},
                ],
            },
            {
                "code": "LAYER 4", "title": "灵敏度检验与论文证据闭环", "note": "plot-* & reviewer",
                "modules": [
                    {"name": "参数扰动与影子价格", "tag": "±10% / ±20%", "detail": "龙卷风敏感性图 + 紧约束边际增益"},
                    {"name": "残差与外推泛化检验", "tag": "Q-Q / RMSE", "detail": "四联回归诊断与基线模型定量对比"},
                    {"name": "数值冻结与去 AI 味终检", "tag": "audit_paper.py", "detail": "自动核对摘要/表格/正文零数字冲突"},
                ],
            },
        ],
    }),
    ("03_causal_dag", {
        "type": "causal_dag",
        "title": "因果识别机制与混杂控制有向无环图 (Causal DAG)",
        "subtitle": "JASA / Biometrika Minimalist Style — Instrumental Variable & Mediation Structure",
        "width": 960, "height": 405,
        "nodes": [
            {"id": "Z", "x": 115, "y": 230, "symbol": "Z", "name": "工具变量 (IV)", "role": "instrument"},
            {"id": "X", "x": 315, "y": 230, "symbol": "X", "name": "处理 / 暴露", "role": "exposure"},
            {"id": "M", "x": 545, "y": 230, "symbol": "M", "name": "中介变量", "role": "mediator"},
            {"id": "Y", "x": 785, "y": 230, "symbol": "Y", "name": "核心结局", "role": "outcome"},
            {"id": "C", "x": 545, "y": 82,  "symbol": "C", "name": "观测混杂", "role": "confounder", "label_pos": "top"},
            {"id": "U", "x": 315, "y": 82,  "symbol": "U", "name": "未观测异质性", "role": "unobserved", "label_pos": "top"},
        ],
        "edges": [
            {"from": "Z", "to": "X", "kind": "causal", "label": "γ"},
            {"from": "X", "to": "M", "kind": "causal", "label": "α"},
            {"from": "M", "to": "Y", "kind": "causal", "label": "β"},
            {"from": "X", "to": "Y", "kind": "causal", "curve": 152, "label": "Direct Effect (c')"},
            {"from": "C", "to": "X", "kind": "confound"},
            {"from": "C", "to": "Y", "kind": "confound"},
            {"from": "U", "to": "X", "kind": "unobserved"},
            {"from": "U", "to": "Y", "kind": "unobserved", "curve": -44},
        ],
        "notes": [
            "**后门识别条件 (Backdoor Criterion)**：若不存在未观测混杂 U，控制集合 {C} 可完全阻断后门路径 X ← C → Y；若 U 存在，则利用满足排他性约束的工具变量 Z 识别局部平均处理效应 (LATE)。",
            "**总效应分解 (Effect Decomposition)**：TE = Direct (c') + Indirect (\\alpha \\times \\beta)，中介占比 PM = (\\alpha \\beta) / TE。",
        ],
    }),
    ("04_step_timeline", {
        "type": "step_timeline",
        "title": "实证研究四阶段推进路线",
        "subtitle": "Minimalist Step Timeline Cards — Paper Introduction & Defense Slides",
        "steps": [
            {
                "num": "01", "phase": "PHASE 1 · AUDIT", "title": "数据体检与清洗",
                "bullets": ["识别缺失机制与哨兵伪值", "记录逐列清洗留痕日志", "确认样本量与时间边界"],
            },
            {
                "num": "02", "phase": "PHASE 2 · SPEC", "title": "统计诊断与设模",
                "bullets": ["检验正态、方差齐性与 VIF", "明确因果/状态空间识别假设", "确定基准模型与改进方案"],
            },
            {
                "num": "03", "phase": "PHASE 3 · SOLVE", "title": "求解与仿真实验",
                "bullets": ["CVXPY/HiGHS 核查最优终止", "SMC 抽样检验收敛性与 ESS", "冻结核心数值与 95% CI"],
            },
            {
                "num": "04", "phase": "PHASE 4 · VERIFY", "title": "灵敏度与成稿交付",
                "bullets": ["参数 ±10%/±20% 龙卷风扫描", "Word 原生 OMML 公式与目检", "扫雷脚本确保零数字冲突"],
            },
        ],
    }),
    ("05_pseudocode_smc", {
        "type": "pseudocode",
        "alg_num": 1,
        "title": "Adaptive Resampling Sequential Monte Carlo (Bootstrap Particle Filter)",
        "input": "Observations y_{1:T}, number of particles N, ESS threshold \\tau \\in (0, 1]",
        "output": "Filtered state estimates \\hat{x}_{1:T} and log-marginal likelihood \\hat{\\ell}_T",
        "lines": [
            {"indent": 0, "code": "**Initialize** sample x_0^{(i)} \\sim p(x_0), set weights w_0^{(i)} = 1/N for i = 1, ..., N", "comment": "先验抽样与均权初始化"},
            {"indent": 0, "code": "**for** t = 1 **to** T **do**", "comment": "按时间步序贯推进"},
            {"indent": 1, "code": "**for** i = 1 **to** N **do**", "comment": "并行传播每个粒子"},
            {"indent": 2, "code": "Draw x_t^{(i)} \\sim q(x_t | x_{t-1}^{(i)}, y_t)", "comment": "由提议分布采样新状态"},
            {"indent": 2, "code": "Compute unnormalized weight \\tilde{w}_t^{(i)} = w_{t-1}^{(i)} \\cdot p(y_t | x_t^{(i)}) p(x_t^{(i)} | x_{t-1}^{(i)}) / q(x_t^{(i)} | x_{t-1}^{(i)}, y_t)", "comment": "重要性权重增量更新"},
            {"indent": 1, "code": "**end for**"},
            {"indent": 1, "code": "Normalize W_t^{(i)} = \\tilde{w}_t^{(i)} / \\sum_{j=1}^{N} \\tilde{w}_t^{(j)} and accumulate \\hat{\\ell}_t", "comment": "权重归一化与似然估计"},
            {"indent": 1, "code": "Estimate \\hat{x}_t = \\sum_{i=1}^{N} W_t^{(i)} x_t^{(i)} and compute ESS_t = 1 / \\sum_{i=1}^{N} (W_t^{(i)})^2", "comment": "计算后验均值与有效样本量"},
            {"indent": 1, "code": "**if** ESS_t < \\tau N **then**", "comment": "防止粒子退化"},
            {"indent": 2, "code": "SystematicResample({x_t^{(i)}, W_t^{(i)}}_{i=1}^{N}) and reset w_t^{(i)} = 1/N", "comment": "系统重采样并重置等权"},
            {"indent": 1, "code": "**end if**"},
            {"indent": 0, "code": "**end for**"},
            {"indent": 0, "code": "**return** {\\hat{x}_t}_{t=1}^{T}, \\hat{\\ell}_T", "comment": "输出滤波轨迹与边际似然"},
        ],
    }),
]


def main() -> None:
    parser = argparse.ArgumentParser(description="5-Type Academic Visual Design Engine (Archify)")
    parser.add_argument("--spec", help="Path to diagram JSON spec")
    parser.add_argument("--out", help="Output stem (without extension, writes .html + .png)")
    parser.add_argument("--demo-all", action="store_true", help="Render all 5 showcase demos")
    parser.add_argument("--out-dir", default="showcase", help="Output directory for --demo-all")
    parser.add_argument("--dpr", type=int, default=3, help="Device scale factor for PNG (default 3)")
    args = parser.parse_args()

    if args.demo_all:
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        for stem, spec in DEMO_SPECS:
            res = render_diagram(spec, out_dir / stem, dpr=args.dpr)
            print(f"[OK] {stem}: {res['size']} -> {res['png']}")
        return

    if not args.spec or not args.out:
        parser.error("Provide either --demo-all or both --spec and --out")
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    res = render_diagram(spec, Path(args.out), dpr=args.dpr)
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
