#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
pptx_build.py — ppt-cn 的 python-pptx 构建器

用法:
    python scripts/pptx_build.py spec.json output.pptx
    python scripts/pptx_build.py --demo demo.pptx      # 生成演示稿

spec.json 结构:
{
  "theme": {"name": "academic", "primary": "#306998", "accent": "#B45309"},
  "slides": [
    {"kind": "cover", "kicker": "...", "title": "...", "subtitle": "...", "meta": "..."},
    {"kind": "cards", "kicker": "...", "title": "...", "cards": [{"head": "...", "text": "..."}]},
    ...
  ]
}

支持的 kind: cover / agenda / bullets / cards / process / code / table /
             compare / summary / stats / grid / canvas / closing / quote / timeline

文字里 **加粗** 会用强调色。
"""

import json
import math
import os
import re
import sys

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.oxml.ns import qn

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# ---------------------------------------------------------------- 尺寸常量
W, H = 13.333, 7.5          # 19:9 -> 16:9 页面, 英寸
M = 0.62                    # 左右边距
CONTENT_TOP = 1.86
CONTENT_BOTTOM = 6.78
CONTENT_H = CONTENT_BOTTOM - CONTENT_TOP
FONT = "Microsoft YaHei"    # 中文正文/标题
MONO = "Consolas"           # 代码

# ---------------------------------------------------------------- 主题
THEMES = {
    # 用户锁定首选：杂志陶青 B（与 archify / plot-* 学术白底图表零色差衔接）
    "editorial": {"bg": "FFFFFF", "primary": "264653", "accent": "C8553D",
                  "text": "1A1F1C", "muted": "525B56", "panel": "F4F7F8", "line": "D5DCE0"},
    # 用户锁定备选：撞色鲜明 A（克莱因蓝 × 白底可读压暗爱马仕橙）
    "vivid":     {"bg": "FFFFFF", "primary": "002EA6", "accent": "D95B0A",
                  "text": "161B22", "muted": "4B5563", "panel": "F4F6FA", "line": "D4DDF7"},
    "academic": {"bg": "FFFFFF", "primary": "306998", "accent": "B45309",
                 "text": "1A1A1A", "muted": "5A6572", "panel": "F4F6F8", "line": "D8DEE4"},
    "slate":    {"bg": "F6F7F8", "primary": "37474F", "accent": "B45309",
                 "text": "1A1A1A", "muted": "5F6B75", "panel": "FFFFFF", "line": "D3D9DE"},
    "ink":      {"bg": "FFFFFF", "primary": "1F3864", "accent": "C00000",
                 "text": "1A1A1A", "muted": "5A6572", "panel": "F5F6F8", "line": "D5DAE0"},
    "paper":    {"bg": "FBF9F4", "primary": "5B4636", "accent": "A0522D",
                 "text": "2B241C", "muted": "6E6354", "panel": "F4EFE6", "line": "DDD4C4"},
    "night":    {"bg": "171717", "primary": "E8C547", "accent": "D4AF37",
                 "text": "F2F2F2", "muted": "A8A8A8", "panel": "242424", "line": "3A3A3A"},
    "graphite": {"bg": "EEEEEE", "primary": "2F2F2F", "accent": "6B6B6B",
                 "text": "1A1A1A", "muted": "5A5A5A", "panel": "FFFFFF", "line": "D0D0D0"},
}


def add_picture_fit(slide, src, x, y, w, h, *, fit="contain"):
    """Insert picture into (x, y, w, h) in inches while preserving exact aspect ratio (no stretching)."""
    if fit == "stretch":
        return slide.shapes.add_picture(src, Inches(x), Inches(y), Inches(w), Inches(h))
    try:
        from PIL import Image as _PILImage
        with _PILImage.open(src) as _im:
            iw, ih = _im.size
    except Exception:
        return slide.shapes.add_picture(src, Inches(x), Inches(y), width=Inches(w))
    if iw <= 0 or ih <= 0:
        return slide.shapes.add_picture(src, Inches(x), Inches(y), width=Inches(w))
    scale = min(w / iw, h / ih)
    dw, dh = iw * scale, ih * scale
    dx = x + (w - dw) / 2.0
    dy = y + (h - dh) / 2.0
    return slide.shapes.add_picture(src, Inches(dx), Inches(dy), Inches(dw), Inches(dh))


def hexc(v):
    return RGBColor.from_string(str(v).lstrip("#").upper())


# ---------------------------------------------------------------- 基础工具
def set_run_font(run, name=FONT, size=None, bold=None, color=None, italic=False):
    """设置 run 的字体，同时写入东亚字体槽（否则中文会回退到默认字体）"""
    f = run.font
    if size is not None:
        f.size = Pt(size)
    if bold is not None:
        f.bold = bold
    f.italic = italic
    if name:
        f.name = name
    if color is not None:
        f.color.rgb = hexc(color)
    if name:
        rPr = run._r.get_or_add_rPr()
        for tag in ("a:ea", "a:cs"):
            el = rPr.find(qn(tag))
            if el is None:
                el = rPr.makeelement(qn(tag), {})
                rPr.append(el)
            el.set("typeface", name)


def text_em(text):
    """估算文本宽度（以 em 为单位）：中文 1.0，ASCII 约 0.55"""
    t = str(text)
    t = t.replace("**", "")
    w = 0.0
    for ch in t:
        w += 1.0 if ord(ch) > 0x2E7F else 0.55
    return w


def fit_size(text, box_w_in, box_h_in, base, minimum=10.0, max_lines=None):
    """在给定框内估算不溢出的字号"""
    if not text:
        return base
    avail_w = box_w_in * 72.0
    avail_h = box_h_in * 72.0
    em = text_em(text)
    size = base
    while size > minimum:
        chars_per_line = max(1.0, avail_w / (size * 0.98))
        lines = 0
        for seg in str(text).split("\n"):
            lines += max(1, math.ceil(text_em(seg) / chars_per_line))
        if max_lines:
            lines = max(lines, max_lines)
        if lines * size * 1.34 <= avail_h and lines <= 12:
            return size
        size -= 0.5
    return minimum


def card_need_h(head, text, w_in, pad=0.62):
    """估算一张卡片需要多高（英寸）——让卡片跟着内容收缩，而不是撑满格子"""
    inner = max(0.8, w_in - 0.52)
    h = pad
    if head:
        h += 0.44
    if text:
        chars_per_line = max(1, int(inner * 72 / (13 * 0.98)))
        lines = max(1, math.ceil(text_em(text) / chars_per_line))
        h += 0.10 + lines * 0.245
    return max(1.10, h)


def add_box(slide, x, y, w, h):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    return tb, tf


def rich_runs(p, text, size, color, bold=False, accent=None, mono=False):
    """把 **xxx** 解析成强调色加粗 run"""
    parts = re.split(r"(\*\*.+?\*\*)", str(text))
    for part in parts:
        if not part:
            continue
        run = p.add_run()
        if part.startswith("**") and part.endswith("**"):
            run.text = part[2:-2]
            set_run_font(run, MONO if mono else FONT, size, True, accent or color)
        else:
            run.text = part
            set_run_font(run, MONO if mono else FONT, size, bold, color)


def para(tf, text, size, color, bold=False, align=PP_ALIGN.LEFT,
         space_before=0, space_after=0, line=1.25, accent=None,
         mono=False, first=False):
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    p.alignment = align
    p.space_before = Pt(space_before)
    p.space_after = Pt(space_after)
    p.line_spacing = line
    rich_runs(p, text, size, color, bold, accent, mono)
    return p


def rect(slide, x, y, w, h, fill=None, line=None, line_w=1.0,
         shape=MSO_SHAPE.RECTANGLE, radius=None):
    sh = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill:
        sh.fill.solid()
        sh.fill.fore_color.rgb = hexc(fill)
    else:
        sh.fill.background()
    if line:
        sh.line.color.rgb = hexc(line)
        sh.line.width = Pt(line_w)
    else:
        sh.line.fill.background()
    if radius is not None and shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        try:
            sh.adjustments[0] = radius
        except Exception:
            pass
    sh.shadow.inherit = False
    return sh


def line(slide, x1, y1, x2, y2, color, width=1.0, dash=None):
    from pptx.enum.shapes import MSO_CONNECTOR
    cn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,
                                    Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    cn.line.color.rgb = hexc(color)
    cn.line.width = Pt(width)
    if dash:
        cn.line.dash_style = dash
    return cn


# ---------------------------------------------------------------- 页面骨架
class Deck:
    def __init__(self, theme):
        name = (theme or {}).get("name", "editorial")
        self.t = dict(THEMES.get(name, THEMES["editorial"]))
        for k in ("primary", "accent"):
            if theme and theme.get(k):
                self.t[k] = str(theme[k]).lstrip("#")
        self.prs = Presentation()
        self.prs.slide_width = Inches(W)
        self.prs.slide_height = Inches(H)
        self.blank = self.prs.slide_layouts[6]
        self.n = 0

    def new(self):
        s = self.prs.slides.add_slide(self.blank)
        bg = s.background.fill
        bg.solid()
        bg.fore_color.rgb = hexc(self.t["bg"])
        return s

    def kicker(self, s, text, y=0.40, color=None, size=12.5):
        if not text:
            return
        tb, tf = add_box(s, M, y, 8.0, 0.34)
        tb.name = "Kicker"
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT
        rich_runs(p, text, size, color or self.t["accent"], True)

    def title(self, s, text, y=0.70, size=31, width=None, color=None):
        if not text:
            return
        width = width or (W - 2 * M)
        tb, tf = add_box(s, M, y, width, 0.92)
        tb.name = "Title"
        tf.vertical_anchor = MSO_ANCHOR.TOP
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT
        p.line_spacing = 1.08
        rich_runs(p, text, size, color or self.t["primary"], True)

    def head(self, s, slide, with_rule=True):
        """标准页头：kicker + title + 细分隔线。返回内容区起点 y"""
        self.kicker(s, slide.get("kicker"))
        self.title(s, slide.get("title"))
        if with_rule and slide.get("title"):
            line(s, M, 1.66, W - M, 1.66, self.t["line"], 0.9)
        return CONTENT_TOP

    def footer(self, s, callout=None):
        self.n += 1
        if callout:
            rect(s, M, 6.86, 0.055, 0.30, fill=self.t["accent"])
            tb, tf = add_box(s, M + 0.20, 6.82, W - 2 * M - 1.2, 0.42)
            tb.name = "Callout"
            p = tf.paragraphs[0]
            sz = fit_size(callout, W - 2 * M - 1.2, 0.4, 12.5, 9)
            rich_runs(p, callout, sz, self.t["muted"])
        tb, tf = add_box(s, W - M - 0.9, 6.95, 0.9, 0.32)
        tb.name = "PageNumber"
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.RIGHT
        rich_runs(p, f"{self.n:02d}", 11, self.t["muted"], True)

    # ------------------------------------------------------------ 各 kind
    def cover(self, slide):
        s = self.new()
        if slide.get("meta") is None:
            pass
        # 左侧主色竖带
        rect(s, 0, 0, 0.30, H, fill=self.t["primary"])
        y = 2.05
        if slide.get("kicker"):
            tb, tf = add_box(s, M + 0.30, y - 0.55, 9.5, 0.4)
            tb.name = "Kicker"
            rich_runs(tf.paragraphs[0], slide["kicker"], 13, self.t["accent"], True)
        tb, tf = add_box(s, M + 0.30, y, W - M - 1.6, 1.85)
        tb.name = "Title"
        p = tf.paragraphs[0]
        p.line_spacing = 1.1
        sz = fit_size(slide.get("title", ""), W - M - 1.6, 1.8, 42, 24)
        rich_runs(p, slide.get("title", ""), sz, self.t["primary"], True)

        if slide.get("subtitle"):
            tb, tf = add_box(s, M + 0.30, y + 1.62, W - M - 2.2, 0.9)
            p = tf.paragraphs[0]
            sz = fit_size(slide["subtitle"], W - M - 2.2, 0.85, 19, 13)
            rich_runs(p, slide["subtitle"], sz, self.t["muted"])

        line(s, M + 0.30, 6.10, W - M - 0.8, 6.10, self.t["line"], 0.9)
        if slide.get("meta"):
            tb, tf = add_box(s, M + 0.30, 6.22, W - M - 1.0, 0.4)
            rich_runs(tf.paragraphs[0], slide["meta"], 12.5, self.t["muted"])
        self.footer(s, slide.get("callout"))
        return s

    def agenda(self, slide):
        s = self.new()
        y0 = self.head(s, slide)
        pts = slide.get("points") or []
        n = max(1, len(pts))
        row_h = min(0.92, (CONTENT_H - 0.2) / n)
        for i, it in enumerate(pts):
            y = y0 + i * row_h
            tb, tf = add_box(s, M, y, 0.72, row_h)
            p = tf.paragraphs[0]
            rich_runs(p, f"{i + 1:02d}", 20, self.t["accent"], True)
            tb, tf = add_box(s, M + 0.78, y + 0.06, W - 2 * M - 1.0, row_h - 0.1)
            tf.vertical_anchor = MSO_ANCHOR.TOP
            p = tf.paragraphs[0]
            sz = fit_size(it, W - 2 * M - 1.0, row_h - 0.15, 19, 12)
            rich_runs(p, it, sz, self.t["text"])
            if i < n - 1:
                line(s, M + 0.78, y + row_h - 0.12, W - M, y + row_h - 0.12,
                     self.t["line"], 0.6)
        self.footer(s, slide.get("callout"))
        return s

    def bullets(self, slide):
        s = self.new()
        y0 = self.head(s, slide)
        pts = slide.get("points") or []
        n = max(1, len(pts))
        row_h = (CONTENT_H - 0.1) / n
        for i, it in enumerate(pts):
            if isinstance(it, str):
                it = {"head": it, "text": ""}
            y = y0 + i * row_h
            rect(s, M, y + 0.10, 0.075, 0.075, fill=self.t["accent"],
                 shape=MSO_SHAPE.RECTANGLE)
            tb, tf = add_box(s, M + 0.26, y, W - 2 * M - 0.5, row_h - 0.12)
            sz = fit_size(it.get("head", ""), W - 2 * M - 0.5, 0.4, 18, 12)
            para(tf, it.get("head", ""), sz, self.t["text"], True, first=True, line=1.2)
            if it.get("text"):
                sz2 = fit_size(it["text"], W - 2 * M - 0.5, row_h - 0.55, 14, 10)
                para(tf, it["text"], sz2, self.t["muted"], False,
                     space_before=3, line=1.32)
        self.footer(s, slide.get("callout"))
        return s

    def cards(self, slide):
        s = self.new()
        y0 = self.head(s, slide)
        cards = slide.get("cards") or []
        n = max(1, len(cards))
        cols = 1 if n == 1 else (2 if n <= 2 else (3 if n <= 3 else (2 if n <= 4 else 3)))
        rows = math.ceil(n / cols)
        gap = 0.30
        cw = (W - 2 * M - gap * (cols - 1)) / cols
        # 卡片高度跟着内容走，整组在内容区垂直居中：内容少时不会撑出一片空底色
        need = [card_need_h(c.get("head"), c.get("text"), cw) for c in cards]
        row_need = [0.0] * rows
        for i, hh in enumerate(need):
            row_need[i // cols] = max(row_need[i // cols], hh)
        ch = min(max(row_need),
                 (CONTENT_H - gap * (rows - 1)) / rows)
        total_h = rows * ch + gap * (rows - 1)
        top = y0 + max(0.0, (CONTENT_H - total_h) / 2)
        for i, c in enumerate(cards):
            r, col = divmod(i, cols)
            x = M + col * (cw + gap)
            y = top + r * (ch + gap)
            rect(s, x, y, cw, ch, fill=self.t["panel"], line=self.t["line"], line_w=0.9)
            rect(s, x, y, cw, 0.055, fill=self.t["accent"])
            inner_x, inner_w = x + 0.26, cw - 0.52
            tb, tf = add_box(s, inner_x, y + 0.30, inner_w, ch - 0.50)
            first = True
            if c.get("head"):
                hsz = fit_size(c.get("head", ""), inner_w, 0.5, 17, 11)
                para(tf, c["head"], hsz, self.t["primary"], True, first=first, line=1.18)
                first = False
            if c.get("text"):
                tsz = fit_size(c["text"], inner_w, max(0.6, ch - 1.1), 13, 9)
                para(tf, c["text"], tsz, self.t["muted"], first=first,
                     space_before=(8 if c.get("head") else 0), line=1.34)
        self.footer(s, slide.get("callout"))
        return s

    def process(self, slide):
        s = self.new()
        y0 = self.head(s, slide)
        steps = slide.get("steps") or []
        n = max(1, len(steps))
        gap = 0.26
        sw = (W - 2 * M - gap * (n - 1)) / n
        for i, st in enumerate(steps):
            x = M + i * (sw + gap)
            card_h = 2.30
            cy = y0 + (CONTENT_H - card_h) / 2
            rect(s, x, cy, sw, card_h, fill=self.t["panel"], line=self.t["line"], line_w=0.9)
            rect(s, x, cy, 0.055, card_h, fill=self.t["primary"])
            tb, tf = add_box(s, x + 0.22, cy + 0.26, sw - 0.44, 0.42)
            rich_runs(tf.paragraphs[0], f"{i + 1:02d}", 15, self.t["accent"], True)
            tb, tf = add_box(s, x + 0.22, cy + 0.76, sw - 0.44, 0.52)
            hsz = fit_size(st.get("head", ""), sw - 0.44, 0.48, 16, 10)
            para(tf, st.get("head", ""), hsz, self.t["text"], True, first=True, line=1.2)
            if st.get("text"):
                tb, tf = add_box(s, x + 0.22, cy + 1.34, sw - 0.44, 0.76)
                tsz = fit_size(st["text"], sw - 0.44, 0.72, 11.5, 8.5)
                para(tf, st["text"], tsz, self.t["muted"], first=True, line=1.28)
            if i < n - 1:
                line(s, x + sw + 0.045, cy + card_h / 2, x + sw + gap - 0.045,
                     cy + card_h / 2, self.t["accent"], 1.6)
        self.footer(s, slide.get("callout"))
        return s

    def code(self, slide):
        s = self.new()
        y0 = self.head(s, slide)
        pts = slide.get("points") or []
        has_side = bool(pts)
        code_txt = (slide.get("code") or "").rstrip("\n")
        lines = code_txt.split("\n") if code_txt else [""]
        nlines = max(1, len(lines))
        code_w = (W - 2 * M - 0.40) * (0.62 if has_side else 1.0)
        # 块高跟着行数走：代码短的时候不撑满整页，也不留一大片深色空白
        sz = min(13.5, max(9.0, (CONTENT_H - 1.05) * 72 / nlines / 1.34))
        block_h = min(CONTENT_H, 0.66 + nlines * sz * 1.34 / 72 + 0.26)
        block_y = y0 + (CONTENT_H - block_h) / 2      # 垂直居中，上下留白对称
        rect(s, M, block_y, code_w, block_h, fill="1E2430", line="1E2430")
        # 三颗"交通灯"
        for i, c in enumerate(("FF5F57", "FEBC2E", "28C840")):
            rect(s, M + 0.22 + i * 0.20, block_y + 0.17, 0.11, 0.11, fill=c,
                 shape=MSO_SHAPE.OVAL)
        tb, tf = add_box(s, M + 0.24, block_y + 0.48, code_w - 0.48, block_h - 0.62)
        for i, ln in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = PP_ALIGN.LEFT
            p.line_spacing = 1.30
            run = p.add_run()
            run.text = ln if ln else " "
            set_run_font(run, MONO, sz, False, "E6E6E6")
        if has_side:
            sx = M + code_w + 0.40
            sw = W - M - sx
            tb, tf = add_box(s, sx, y0 + 0.04, sw, CONTENT_H - 0.1)
            for i, it in enumerate(pts):
                if isinstance(it, str):
                    it = {"head": it, "text": ""}
                para(tf, it.get("head", ""), 14, self.t["primary"], True,
                     first=(i == 0), space_before=(0 if i == 0 else 10), line=1.22)
                if it.get("text"):
                    para(tf, it["text"], 11.5, self.t["muted"], space_before=2, line=1.32)
        self.footer(s, slide.get("callout"))
        return s

    def table(self, slide):
        s = self.new()
        y0 = self.head(s, slide)
        data = slide.get("data") or []
        if not data:
            self.footer(s, slide.get("callout"))
            return s
        rows, cols = len(data), max(len(r) for r in data)
        tw = W - 2 * M
        th = min(CONTENT_H - 0.1, 0.52 * rows + 0.16)
        shape = s.shapes.add_table(rows, cols, Inches(M), Inches(y0), Inches(tw), Inches(th))
        tbl = shape.table
        for ci in range(cols):
            tbl.columns[ci].width = Inches(tw / cols)
        for ri, row in enumerate(data):
            tbl.rows[ri].height = Inches(th / rows)
            for ci in range(cols):
                cell = tbl.cell(ri, ci)
                cell.margin_left = Inches(0.10)
                cell.margin_right = Inches(0.10)
                cell.margin_top = Inches(0.04)
                cell.margin_bottom = Inches(0.04)
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                txt = row[ci] if ci < len(row) else ""
                tf = cell.text_frame
                tf.word_wrap = True
                p = tf.paragraphs[0]
                p.alignment = PP_ALIGN.LEFT
                if ri == 0:
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = hexc(self.t["primary"])
                    rich_runs(p, txt, 12.5, "FFFFFF", True)
                else:
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = hexc(
                        self.t["panel"] if ri % 2 else self.t["bg"])
                    rich_runs(p, txt, 11.5, self.t["text"])
        self.footer(s, slide.get("callout"))
        return s

    def compare(self, slide):
        s = self.new()
        y0 = self.head(s, slide)
        gap = 0.34
        cw = (W - 2 * M - gap) / 2
        for idx, side in enumerate(("left", "right")):
            blk = slide.get(side) or {}
            x = M + idx * (cw + gap)
            col = self.t["primary"] if idx == 0 else self.t["accent"]
            rect(s, x, y0, cw, CONTENT_H - 0.05, fill=self.t["panel"],
                 line=self.t["line"], line_w=0.9)
            rect(s, x, y0, cw, 0.06, fill=col)
            tb, tf = add_box(s, x + 0.28, y0 + 0.30, cw - 0.56, 0.52)
            hsz = fit_size(blk.get("head", ""), cw - 0.56, 0.48, 17, 11)
            para(tf, blk.get("head", ""), hsz, col, True, first=True, line=1.2)
            pts = blk.get("points") or []
            tb, tf = add_box(s, x + 0.28, y0 + 0.98, cw - 0.56, CONTENT_H - 1.30)
            for i, pt in enumerate(pts):
                p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                p.space_before = Pt(0 if i == 0 else 8)
                p.line_spacing = 1.30
                r = p.add_run()
                r.text = "· "
                set_run_font(r, FONT, 11, True, col)
                rich_runs(p, pt, 11.5, self.t["text"])
        self.footer(s, slide.get("callout"))
        return s

    def summary(self, slide):
        s = self.new()
        y0 = self.head(s, slide)
        pts = slide.get("points") or []
        n = max(1, len(pts))
        row_h = (CONTENT_H - 0.1) / n
        for i, it in enumerate(pts):
            if isinstance(it, str):
                it = {"head": it, "text": ""}
            y = y0 + i * row_h
            big = (i == 0)
            if big:
                rect(s, M, y, W - 2 * M, row_h - 0.16, fill=self.t["panel"],
                     line=self.t["line"], line_w=0.9)
                rect(s, M, y, 0.06, row_h - 0.16, fill=self.t["accent"])
            tb, tf = add_box(s, M + 0.30, y + (0.16 if big else 0.04),
                             W - 2 * M - 0.6, row_h - 0.24)
            hsz = fit_size(it.get("head", ""), W - 2 * M - 0.6, 0.5,
                           17 if big else 15, 11)
            para(tf, it.get("head", ""), hsz,
                 self.t["primary"] if big else self.t["text"], True,
                 first=True, line=1.2)
            if it.get("text"):
                tsz = fit_size(it["text"], W - 2 * M - 0.6, row_h - 0.7, 12.5, 9)
                para(tf, it["text"], tsz, self.t["muted"], space_before=3, line=1.32)
        self.footer(s, slide.get("callout"))
        return s

    def stats(self, slide):
        s = self.new()
        y0 = self.head(s, slide)
        items = slide.get("stats") or []
        n = max(1, len(items))
        gap = 0.30
        cw = (W - 2 * M - gap * (n - 1)) / n
        for i, it in enumerate(items):
            x = M + i * (cw + gap)
            rect(s, x, y0 + 0.30, cw, CONTENT_H - 0.75, fill=self.t["panel"],
                 line=self.t["line"], line_w=0.9)
            tb, tf = add_box(s, x + 0.20, y0 + 0.75, cw - 0.40, 1.15)
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            val = str(it.get("value", ""))
            unit = str(it.get("unit", ""))
            r = p.add_run()
            r.text = val
            set_run_font(r, FONT, 40, True, self.t["accent"])
            if unit:
                r2 = p.add_run()
                r2.text = " " + unit
                set_run_font(r2, FONT, 15, True, self.t["muted"])
            tb, tf = add_box(s, x + 0.22, y0 + 1.98, cw - 0.44, 1.05)
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            lsz = fit_size(it.get("label", ""), cw - 0.44, 1.0, 13, 9)
            rich_runs(p, it.get("label", ""), lsz, self.t["text"])
        self.footer(s, slide.get("callout"))
        return s

    def grid(self, slide):
        s = self.new()
        y0 = self.head(s, slide)
        rows = slide.get("rows") or []
        nrows = max(1, len(rows))
        gap = 0.24
        rh = (CONTENT_H - gap * (nrows - 1)) / nrows
        for ri, row in enumerate(rows):
            parts = row or []
            ncols = max(1, len(parts))
            spans = [float(p.get("span", 1)) if isinstance(p, dict) else 1.0 for p in parts] or [1.0]
            total = sum(spans)
            cw_total = W - 2 * M - gap * (ncols - 1)
            x = M
            y = y0 + ri * (rh + gap)
            for ci, part in enumerate(parts):
                cw = cw_total * spans[ci] / total
                if isinstance(part, str):
                    part = {"type": "text", "text": part}
                self._grid_part(s, part, x, y, cw, rh)
                x += cw + gap
        self.footer(s, slide.get("callout"))
        return s

    def _grid_part(self, s, part, x, y, w, h):
        t = part.get("type", "text")
        if t == "space":
            return
        if t == "image":
            src = part.get("path") or part.get("src")
            if src and os.path.exists(src):
                cap = part.get("caption")
                cap_h = 0.32 if cap else 0.0
                add_picture_fit(s, src, x, y, w, max(0.4, h - cap_h), fit=part.get("fit", "contain"))
                if cap:
                    tb, tf = add_box(s, x, y + h - cap_h + 0.04, w, cap_h)
                    p = tf.paragraphs[0]
                    p.alignment = PP_ALIGN.CENTER
                    rich_runs(p, cap, 10.0, self.t["muted"])
            return
        if t == "node":
            rect(s, x, y + h * 0.18, w, h * 0.50, fill=self.t["panel"],
                 line=self.t["primary"], line_w=1.1)
            tb, tf = add_box(s, x + 0.12, y + h * 0.18, w - 0.24, h * 0.50)
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            sz = fit_size(part.get("text", ""), w - 0.24, h * 0.46, 13, 9)
            rich_runs(p, part.get("text", ""), sz, self.t["text"], True)
            return
        if t == "icon":
            rect(s, x, y + h * 0.10, min(w, h * 0.55), min(w, h * 0.55),
                 fill=self.t["panel"], line=self.t["line"])
            tb, tf = add_box(s, x, y + h * 0.10, min(w, h * 0.55), min(w, h * 0.55))
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            rich_runs(p, part.get("text", ""), 20, self.t["accent"], True)
            return
        if t == "stat":
            tb, tf = add_box(s, x, y + 0.15, w, 0.85)
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            r = p.add_run()
            r.text = str(part.get("value", ""))
            set_run_font(r, FONT, 34, True, self.t["accent"])
            if part.get("label"):
                tb, tf = add_box(s, x, y + 1.02, w, 0.5)
                p = tf.paragraphs[0]
                p.alignment = PP_ALIGN.CENTER
                rich_runs(p, part["label"], 12, self.t["muted"])
            return
        if t in ("card", "panel"):
            ch2 = min(h, card_need_h(part.get("head"), part.get("text"), w, pad=0.74))
            cy2 = y + (h - ch2) / 2
            rect(s, x, cy2, w, ch2, fill=self.t["panel"], line=self.t["line"], line_w=0.9)
            rect(s, x, cy2, 0.05, ch2, fill=self.t["accent"])
            tb, tf = add_box(s, x + 0.20, cy2 + 0.26, w - 0.36, ch2 - 0.44)
            tf.vertical_anchor = MSO_ANCHOR.TOP
            first = True
            if part.get("head"):
                hsz = fit_size(part["head"], w - 0.36, 0.5, 15, 10)
                para(tf, part["head"], hsz, self.t["primary"], True, first=first, line=1.2)
                first = False
            if part.get("text"):
                tsz = fit_size(part["text"], w - 0.36, max(0.6, ch2 - 0.9), 12, 8.5)
                para(tf, part["text"], tsz, self.t["muted"], first=first,
                     space_before=(8 if part.get("head") else 0), line=1.35)
            return
        if t == "callout":
            rect(s, x, y, w, h, fill=self.t["panel"], line=self.t["accent"], line_w=1.1)
            tb, tf = add_box(s, x + 0.22, y + 0.16, w - 0.44, h - 0.32)
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            sz = fit_size(part.get("text", ""), w - 0.44, h - 0.3, 13, 9)
            rich_runs(tf.paragraphs[0], part.get("text", ""), sz, self.t["text"])
            return
        if t == "bullets":
            tb, tf = add_box(s, x, y + 0.10, w, h - 0.2)
            for i, pt in enumerate(part.get("points") or []):
                p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                p.space_before = Pt(0 if i == 0 else 7)
                p.line_spacing = 1.28
                r = p.add_run()
                r.text = "· "
                set_run_font(r, FONT, 11, True, self.t["accent"])
                rich_runs(p, pt, 11.5, self.t["text"])
            return
        # 默认 text / heading / quote
        tb, tf = add_box(s, x, y + (0.04 if t == "heading" else 0.10), w, h - 0.2)
        txt = part.get("text", "") or part.get("head", "")
        if t == "heading":
            sz = fit_size(txt, w, h - 0.1, 16, 11)
            rich_runs(tf.paragraphs[0], txt, sz, self.t["primary"], True)
        else:
            sz = fit_size(txt, w, h - 0.2, 12.5, 9)
            rich_runs(tf.paragraphs[0], txt, sz, self.t["text"])

    def canvas(self, slide):
        """canvas 用 960x540 设计坐标，这里等比映射到页面"""
        s = self.new()
        y0 = self.head(s, slide)
        sx = W / 960.0
        items = slide.get("items") or []
        nodes = {}
        for it in items:
            if it.get("type") != "node":
                continue
            bx = it.get("box") or [0, 0, 150, 70]
            x, y, w, h = [v * sx for v in bx]
            y = y0 + y
            rect(s, x, y, w, h, fill=self.t["panel"], line=self.t["primary"], line_w=1.1)
            tb, tf = add_box(s, x + 0.08, y, w - 0.16, h)
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            sz = fit_size(it.get("text", ""), w - 0.16, h - 0.1, 12.5, 8.5)
            rich_runs(p, it.get("text", ""), sz, self.t["text"], True)
            nodes[it.get("id")] = (x, y, w, h)
        for it in items:
            if it.get("type") == "edge":
                a, b = nodes.get(it.get("from")), nodes.get(it.get("to"))
                if not a or not b:
                    continue
                x1, y1 = a[0] + a[2], a[1] + a[3] / 2
                x2, y2 = b[0], b[1] + b[3] / 2
                if x2 < x1:
                    x1, y1 = a[0] + a[2] / 2, a[1] + a[3]
                    x2, y2 = b[0] + b[2] / 2, b[1]
                line(s, x1, y1, x2, y2, self.t["accent"], 1.4)
                if it.get("label"):
                    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
                    tb, tf = add_box(s, mx - 0.55, my - 0.34, 1.10, 0.30)
                    p = tf.paragraphs[0]
                    p.alignment = PP_ALIGN.CENTER
                    rich_runs(p, it["label"], 9.5, self.t["muted"])
        for it in items:
            t = it.get("type")
            if t in ("node", "edge"):
                continue
            bx = it.get("box") or [0, 0, 200, 60]
            x, y, w, h = [v * sx for v in bx]
            y = y0 + y
            if t == "image":
                src = it.get("path") or it.get("src")
                if src and os.path.exists(src):
                    add_picture_fit(s, src, x, y, w, h, fit=it.get("fit", "contain"))
                continue
            tb, tf = add_box(s, x, y, w, h)
            txt = it.get("text", "")
            sz = it.get("size") or fit_size(txt, w, h, 12.5, 8.5)
            p = tf.paragraphs[0]
            p.alignment = {"center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}.get(
                it.get("align"), PP_ALIGN.LEFT)
            rich_runs(p, txt, sz, it.get("color") or self.t["text"], it.get("bold", False))
        self.footer(s, slide.get("callout"))
        return s

    def closing(self, slide):
        s = self.new()
        tb, tf = add_box(s, M, 2.75, W - 2 * M, 1.3)
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        rich_runs(p, slide.get("title", ""), 34, self.t["primary"], True)
        if slide.get("subtitle"):
            tb, tf = add_box(s, M, 4.05, W - 2 * M, 0.7)
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            rich_runs(p, slide["subtitle"], 16, self.t["muted"])
        rect(s, W / 2 - 0.45, 4.95, 0.90, 0.05, fill=self.t["accent"])
        self.footer(s, slide.get("callout"))
        return s

    def quote(self, slide):
        s = self.new()
        rect(s, M, 2.10, 0.06, 2.60, fill=self.t["accent"])
        tb, tf = add_box(s, M + 0.42, 2.10, W - 2 * M - 0.8, 2.30)
        sz = fit_size(slide.get("text", ""), W - 2 * M - 0.8, 2.2, 24, 14)
        para(tf, slide.get("text", ""), sz, self.t["primary"], False, first=True,
             line=1.45, accent=self.t["accent"])
        if slide.get("by"):
            tb, tf = add_box(s, M + 0.42, 4.60, W - 2 * M - 0.8, 0.5)
            rich_runs(tf.paragraphs[0], "— " + str(slide["by"]), 13, self.t["muted"])
        self.footer(s, slide.get("callout"))
        return s

    def timeline(self, slide):
        s = self.new()
        y0 = self.head(s, slide)
        steps = slide.get("steps") or []
        n = max(1, len(steps))
        gap = 0.24
        cw = (W - 2 * M - gap * (n - 1)) / n
        axis_y = y0 + 0.72
        line(s, M, axis_y, W - M, axis_y, self.t["line"], 1.4)
        for i, st in enumerate(steps):
            x = M + i * (cw + gap)
            rect(s, x + cw / 2 - 0.09, axis_y - 0.09, 0.18, 0.18,
                 fill=self.t["accent"], shape=MSO_SHAPE.OVAL)
            tb, tf = add_box(s, x, y0 + 0.08, cw, 0.40)
            rich_runs(tf.paragraphs[0], st.get("when", ""), 11.5, self.t["accent"], True)
            tb, tf = add_box(s, x, axis_y + 0.24, cw, 0.52)
            hsz = fit_size(st.get("head", ""), cw - 0.05, 0.5, 14, 10)
            para(tf, st.get("head", ""), hsz, self.t["text"], True, first=True, line=1.2)
            if st.get("text"):
                tb, tf = add_box(s, x, axis_y + 0.80, cw, CONTENT_H - 1.0)
                tsz = fit_size(st["text"], cw - 0.05, CONTENT_H - 1.1, 11, 8.5)
                para(tf, st["text"], tsz, self.t["muted"], first=True, line=1.3)
        self.footer(s, slide.get("callout"))
        return s

    # ------------------------------------------------------------ 分发
    def build(self, spec):
        for slide in spec.get("slides") or []:
            kind = slide.get("kind", "bullets")
            fn = getattr(self, kind, None)
            if fn is None:
                raise SystemExit(f"未知 kind: {kind}")
            fn(slide)
        return self.prs

    def save(self, path):
        self.prs.save(path)
        return path


DEMO = {
    "theme": {"name": "academic", "primary": "#306998", "accent": "#B45309"},
    "slides": [
        {"kind": "cover", "kicker": "示例", "title": "这份文稿用来测版式",
         "subtitle": "覆盖 cover / cards / process / code / grid / stats / compare / closing",
         "meta": "pptx_build.py · 自动生成"},
        {"kind": "agenda", "kicker": "目录", "title": "这份稿子讲什么",
         "points": ["为什么要有构建器", "五类常用版式", "怎么改主题", "出稿前检查什么"]},
        {"kind": "cards", "kicker": "版式", "title": "并列概念",
         "cards": [
             {"head": "cards", "text": "2–6 个并列概念，自动按列数铺开。"},
             {"head": "process", "text": "三到五步顺序流程，带箭头和序号。"},
             {"head": "code", "text": "深色代码块，右侧可放逐行说明。"},
             {"head": "grid", "text": "不写坐标，按行等分，拼链路图。"}]},
        {"kind": "process", "kicker": "流程", "title": "出稿流程",
         "steps": [{"head": "写 JSON", "text": "只描述内容，不摆位置"},
                   {"head": "跑脚本", "text": "python pptx_build.py"},
                   {"head": "看渲染", "text": "转图逐页检查"},
                   {"head": "改文案", "text": "溢出先删字，不缩字号"}],
         "callout": "字号会自动往下压，但压到 9pt 还不合适，就是文案太长。"},
        {"kind": "code", "kicker": "用法", "title": "一条命令", "language": "bash",
         "code": "python scripts/pptx_build.py spec.json out.pptx\n\n# spec.json\n{\"theme\": {\"name\": \"academic\"},\n \"slides\": [{\"kind\": \"cover\",\n   \"title\": \"标题\"}]}",
         "points": [{"head": "输入", "text": "一份 JSON，结构就是幻灯片数组。"},
                    {"head": "输出", "text": "真 .pptx，PowerPoint 里可改。"}]},
        {"kind": "grid", "kicker": "对比", "title": "写法对比", "rows": [[
            {"type": "card", "head": "office_* 工具", "text": "驱动真实 PowerPoint，实时可见，但只在 DSH 桌面版有。"},
            {"type": "card", "head": "python-pptx", "text": "纯文件生成，任何环境都能跑，改完得重新渲染看。"}]]},
        {"kind": "stats", "kicker": "数字", "title": "构建器的范围",
         "stats": [{"value": "15", "unit": "种", "label": "支持的页型"},
                   {"value": "6", "unit": "套", "label": "预设主题"},
                   {"value": "9", "unit": "pt", "label": "字号下限"}],
         "callout": "标题里不写数字——这里放 stats 页，数字归正文。"},
        {"kind": "closing", "title": "到此为止", "subtitle": "版式没问题就该改文案了"},
    ],
}


def main(argv):
    if len(argv) >= 2 and argv[1] == "--demo":
        out = argv[2] if len(argv) > 2 else "demo.pptx"
        Deck(DEMO.get("theme")).build(DEMO).save(out)
        print(f"OK {out}")
        return
    if len(argv) < 3:
        print(__doc__)
        raise SystemExit(2)
    with open(argv[1], "r", encoding="utf-8") as f:
        spec = json.load(f)
    deck = Deck(spec.get("theme"))
    deck.build(spec).save(argv[2])
    print(f"OK {argv[2]}  ({len(deck.prs.slides._sldIdLst)} 页)")


if __name__ == "__main__":
    main(sys.argv)
