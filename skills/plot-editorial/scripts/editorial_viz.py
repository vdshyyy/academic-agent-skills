#!/usr/bin/env python3
"""
editorial_viz.py — Core reusable library for the Editorial Stat Viz Skill.

Pure Python / Matplotlib foundation with graceful progressive enhancement for
optional plugins (highlight_text, drawarrow, adjustText, pypalettes, pyfonts).

Three built-in canvas skins:
  - "editorial_white" (DEFAULT): Pure white #FFFFFF for Word reports & papers;
      Editorial_Div midpoint auto-switches to neutral #F2F4F7; supports transparent export.
  - "editorial_warm" : Warm magazine paper #FAF6F0 for PPT/blog/web;
      supports card_border=True (#E2DCD2 0.8pt inset frame for Word embedding).
  - "editorial_dark" : Deep charcoal #1E1E24 with high-contrast dark-adapted palette.
"""

from __future__ import annotations

import io
import logging
import math
import re
import warnings
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple, Union

import matplotlib as mpl
import matplotlib.colors as mcolors
import matplotlib.font_manager as fm
import matplotlib.lines as mlines
import matplotlib.patches as mpatches
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import matplotlib.text as mtext
import numpy as np
from matplotlib.patches import ConnectionPatch, FancyArrowPatch, Rectangle

SKILL_ROOT = Path(__file__).resolve().parent.parent
STYLES_DIR = SKILL_ROOT / "styles"

# ---------------------------------------------------------------------------
# Three-Tier Canvas Skins & Adaptive Palettes
# ---------------------------------------------------------------------------
THEME_TOKENS: Dict[str, Dict[str, str]] = {
    "editorial_white": {
        "name": "editorial_white",
        "bg": "#FFFFFF",
        "panel": "#F7F8FA",
        "ink_primary": "#1A1F1C",
        "ink_secondary": "#525B56",
        "ink_muted": "#7D8580",
        "grid": "#E5E7EB",
        "baseline": "#2C332F",
        "ghost": "#CBD5E1",
        "accent": "#C8553D",
        "card_border_color": "#E2E8F0",
    },
    "editorial_warm": {
        "name": "editorial_warm",
        "bg": "#FAF6F0",
        "panel": "#F2ECE1",
        "ink_primary": "#1F2421",
        "ink_secondary": "#575E5A",
        "ink_muted": "#828884",
        "grid": "#E1D9CC",
        "baseline": "#2F3532",
        "ghost": "#CFC7BA",
        "accent": "#C8553D",
        "card_border_color": "#E2DCD2",
    },
    "editorial_dark": {
        "name": "editorial_dark",
        "bg": "#1E1E24",
        "panel": "#262730",
        "ink_primary": "#F3EFE6",
        "ink_secondary": "#B8B4AC",
        "ink_muted": "#8B8B9A",
        "grid": "#343644",
        "baseline": "#D8D3C8",
        "ghost": "#454758",
        "accent": "#E76F51",
        "card_border_color": "#3A3C4C",
    },
}

# Categorical 6-color palette (colorblind-safe, ordered by visual weight)
PALETTE_CAT6: Dict[str, List[str]] = {
    "editorial_white": ["#264653", "#C8553D", "#2A9D8F", "#D99B26", "#6D597A", "#8D99AE"],
    "editorial_warm":  ["#264653", "#C8553D", "#2A9D8F", "#D99B26", "#6D597A", "#8D99AE"],
    "editorial_dark":  ["#4EA8DE", "#E76F51", "#38B2AC", "#F4B942", "#B185DB", "#9CA3AF"],
}

SEMANTIC_COLORS: Dict[str, Dict[str, str]] = {
    "editorial_white": {
        "primary": "#264653",
        "accent": "#C8553D",
        "positive": "#2A9D8F",
        "negative": "#C8553D",
        "highlight": "#D99B26",
        "secondary": "#6D597A",
        "neutral": "#8D99AE",
    },
    "editorial_warm": {
        "primary": "#264653",
        "accent": "#C8553D",
        "positive": "#2A9D8F",
        "negative": "#C8553D",
        "highlight": "#D99B26",
        "secondary": "#6D597A",
        "neutral": "#8D99AE",
    },
    "editorial_dark": {
        "primary": "#4EA8DE",
        "accent": "#E76F51",
        "positive": "#38B2AC",
        "negative": "#E76F51",
        "highlight": "#F4B942",
        "secondary": "#B185DB",
        "neutral": "#9CA3AF",
    },
}

# Sequential palette (monotonically perceptual luminance)
PALETTE_SEQ_STOPS: Dict[str, List[str]] = {
    "editorial_white": ["#EEF2F5", "#C5D9D3", "#7EC2A6", "#379392", "#1E6091", "#143642"],
    "editorial_warm":  ["#F3E9D2", "#C6DABF", "#82C59B", "#379392", "#1E6091", "#143642"],
    "editorial_dark":  ["#243442", "#285872", "#2E8494", "#5BB49E", "#A7D6A2", "#EFE6B8"],
}

# Diverging palette (0-centered; white skin switches center to neutral #F2F4F7!)
PALETTE_DIV_STOPS: Dict[str, List[str]] = {
    "editorial_white": ["#1D4E6E", "#4C859D", "#9BC0CA", "#F2F4F7", "#E2A898", "#C85A42", "#7A241E"],
    "editorial_warm":  ["#1D4E6E", "#4C859D", "#9BC0CA", "#F4EFE6", "#E2A898", "#C85A42", "#7A241E"],
    "editorial_dark":  ["#4EA8DE", "#387CA8", "#2E4F69", "#2C2E3A", "#7A453B", "#C85A42", "#F08064"],
}

# Static-weight CJK font resolution (explicitly avoids Windows -VF.ttf variable fonts
# whose bold weight collapses to thin 100/200 in Matplotlib FreeType!)
_STATIC_CJK_CANDIDATES = (
    "Source Han Sans SC",
    "Source Han Sans CN",
    "Noto Sans CJK SC",
    "PingFang SC",
    "Microsoft YaHei",
    "SimHei",
    "Heiti SC",
    "WenQuanYi Zen Hei",
)

_EN_SANS_CANDIDATES = ("Segoe UI", "Inter", "Helvetica", "Arial", "DejaVu Sans")
_EN_SERIF_CANDIDATES = ("Georgia", "Palatino Linotype", "Times New Roman", "DejaVu Serif")
_MONO_CANDIDATES = ("Consolas", "JetBrains Mono", "Cascadia Mono", "DejaVu Sans Mono")

_ACTIVE_THEME: str = "editorial_white"


def _font_has_static_bold(font_name: str) -> bool:
    """Return True if Matplotlib indexes a non-VF regular/bold pair for font_name."""
    entries = [f for f in fm.fontManager.ttflist if f.name == font_name]
    if not entries:
        return False
    # Reject pure variable-font files (*-VF.ttf) if they only expose thin weight <= 250
    non_vf = [f for f in entries if "-vf." not in f.fname.lower() and "variable" not in f.fname.lower()]
    if not non_vf:
        return False
    return True


def resolve_font_stacks(lang: str = "zh") -> Dict[str, List[str]]:
    """Build safe sans/serif/mono font stacks avoiding Windows VF bold collapse."""
    available = {f.name for f in fm.fontManager.ttflist}
    cjk_static = [f for f in _STATIC_CJK_CANDIDATES if f in available and _font_has_static_bold(f)]
    if not cjk_static:
        cjk_static = [f for f in _STATIC_CJK_CANDIDATES if f in available]
    if not cjk_static:
        # Final fallback including Noto Sans SC if nothing else exists
        for f in ("Noto Sans SC", "DengXian", "SimSun"):
            if f in available:
                cjk_static.append(f)
                break

    en_sans = [f for f in _EN_SANS_CANDIDATES if f in available]
    en_serif = [f for f in _EN_SERIF_CANDIDATES if f in available]
    mono = [f for f in _MONO_CANDIDATES if f in available]

    if lang == "zh":
        sans_stack = list(dict.fromkeys(cjk_static + en_sans + ["DejaVu Sans"]))
        serif_stack = list(dict.fromkeys(en_serif[:1] + cjk_static + en_serif[1:] + ["DejaVu Serif"]))
        mono_stack = list(dict.fromkeys(mono + cjk_static + ["DejaVu Sans Mono"]))
    else:
        sans_stack = list(dict.fromkeys(en_sans + cjk_static + ["DejaVu Sans"]))
        serif_stack = list(dict.fromkeys(en_serif + cjk_static + ["DejaVu Serif"]))
        mono_stack = list(dict.fromkeys(mono + cjk_static + ["DejaVu Sans Mono"]))

    return {"sans": sans_stack, "serif": serif_stack, "mono": mono_stack}


def _load_shared_viz_core():
    """Optional bridge to sibling ../viz-shared/viz_core.py for unified 5-skill palettes."""
    import sys as _sys
    shared_dir = SKILL_ROOT.parent / "viz-shared"
    if (shared_dir / "viz_core.py").is_file():
        if str(shared_dir) not in _sys.path:
            _sys.path.insert(0, str(shared_dir))
        try:
            import viz_core as _vc  # type: ignore
            return _vc
        except Exception:
            return None
    return None


def get_theme_context(
    theme: Optional[str] = None,
    card_border: bool = False,
    palette: Optional[str] = "contrast_vivid",
) -> Dict:
    """Return full theme context dict (tokens, palettes, colormaps, flags).
    Default palette is A ('contrast_vivid' 撞色鲜明); pass palette='editorial' (or 'B')
    for the secondary warm-teal Editorial magazine palette, or C/D/E/F candidates.
    """
    name = theme or _ACTIVE_THEME
    if name not in THEME_TOKENS:
        raise ValueError(f"Unknown theme '{name}'. Choose from {list(THEME_TOKENS)}")
    tokens = dict(THEME_TOKENS[name])
    cat_list = list(PALETTE_CAT6[name])
    sem_dict = dict(SEMANTIC_COLORS[name])
    seq_stops = list(PALETTE_SEQ_STOPS[name])
    div_stops = list(PALETTE_DIV_STOPS[name])

    resolved_pal = "editorial"
    if palette is not None:
        vc = _load_shared_viz_core()
        if vc is not None:
            skin_map = {"editorial_white": "white", "editorial_warm": "warm", "editorial_dark": "dark"}
            vctx = vc.get_viz_context(palette=palette, skin=skin_map[name])
            resolved_pal = vctx["palette"]
            cat_list = list(vctx["colors"])
            sem_dict = dict(vctx["semantic"])
            seq_stops = list(vctx["seq_stops"])
            div_stops = list(vctx["div_stops"])
            tokens["accent"] = sem_dict.get("accent", tokens["accent"])
            # Preserve dark-canvas midpoint & sequential luminance for dark skin
            if name == "editorial_dark":
                if resolved_pal == "editorial":
                    seq_stops = list(PALETTE_SEQ_STOPS["editorial_dark"])
                    div_stops = list(PALETTE_DIV_STOPS["editorial_dark"])
                else:
                    seq_stops = ["#23283B", "#2A4376", "#3765B3", "#5E8BFF", "#96B7FF", "#D6E4FF"]
                    div_stops = ["#5E8BFF", "#3D62B5", "#2B3B63", "#2C2E3A", "#7A4228", "#D96626", "#FF8C3A"]

    return {
        "name": name,
        "palette": resolved_pal,
        "tokens": tokens,
        "cat6": cat_list[:6],
        "cat8": cat_list,
        "semantic": sem_dict,
        "seq_stops": seq_stops,
        "div_stops": div_stops,
        "seq_cmap": mcolors.LinearSegmentedColormap.from_list(f"{name}_{resolved_pal}_seq", seq_stops, N=256),
        "div_cmap": mcolors.LinearSegmentedColormap.from_list(f"{name}_{resolved_pal}_div", div_stops, N=256),
        "card_border": bool(card_border),
    }


def get_gradient_cmap(gradient: str = "blue_teal") -> mcolors.LinearSegmentedColormap:
    """Return one of the 4 user-locked sequential gradients ('blue_teal', 'pomegranate', 'ink_gray', 'forest_gold')."""
    vc = _load_shared_viz_core()
    if vc is not None:
        return vc.get_gradient_cmap(gradient)
    fallback = {
        "blue_teal":   ["#C5EAE5", "#76CBC2", "#2BA59D", "#0B7D9E", "#0A55B2", "#002EA6"],
        "pomegranate": ["#F9DFDC", "#EEBCB7", "#DF8B83", "#CC5D53", "#B3392F", "#841E17"],
        "ink_gray":    ["#E8EAEE", "#C8CBD3", "#9CA1AD", "#6F7582", "#474C57", "#262930"],
        "forest_gold": ["#EEF0B8", "#C4D984", "#84BE78", "#429E78", "#197868", "#0A4F48"],
    }
    stops = fallback.get(gradient, fallback["blue_teal"])
    return mcolors.LinearSegmentedColormap.from_list(f"grad_{gradient}", stops, N=256)


def sequential_bar_colors(
    values: Sequence[float],
    theme_ctx: Optional[Dict] = None,
    *,
    gradient: Optional[str] = "blue_teal",
    low: float = 0.14,
    high: float = 0.98,
) -> List:
    """Map an ordered single-metric bar series to a monotonic gradient (larger -> deeper)."""
    vc = _load_shared_viz_core()
    if vc is not None:
        return vc.sequential_bar_colors(values, theme_ctx, gradient=gradient, low=low, high=high)
    arr = np.asarray(values, dtype=float)
    if arr.size == 0:
        return []
    vmin, vmax = float(arr.min()), float(arr.max())
    fracs = np.full(arr.size, 0.5 * (low + high)) if vmax <= vmin else low + (arr - vmin) / (vmax - vmin) * (high - low)
    cmap = get_gradient_cmap(gradient) if gradient else (theme_ctx["seq_cmap"] if theme_ctx else get_gradient_cmap("blue_teal"))
    return [cmap(float(f)) for f in fracs]


def contrast_text_color(color, light: str = "#FFFFFF", dark: str = "#1A1F1C") -> str:
    """Pick light or dark label color based on perceptual relative luminance of fill color."""
    r, g, b, _ = mcolors.to_rgba(color)
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    return light if lum < 0.56 else dark


def sanitize_dataframe(df, **kwargs):
    """Bridge to viz_core.sanitize_dataframe (strips whitespace, drops duplicates/constants, flags outliers)."""
    vc = _load_shared_viz_core()
    if vc is not None:
        return vc.sanitize_dataframe(df, **kwargs)
    return df.copy(), {"warnings": [], "actions": []}


def adaptive_figsize(n_items: int, **kwargs) -> Tuple[float, float]:
    """Bridge to viz_core.adaptive_figsize (scales vertical canvas height cleanly with item count)."""
    vc = _load_shared_viz_core()
    if vc is not None:
        return vc.adaptive_figsize(n_items, **kwargs)
    h = min(max(n_items * 0.27 + 1.8, 4.8), 13.5)
    return (round(kwargs.get("base_width", 9.6), 2), round(h, 2))


def aggregate_long_tail(df, label_col: str, value_col: str, **kwargs):
    """Bridge to viz_core.aggregate_long_tail (Top-K + '其余 N 项合计')."""
    vc = _load_shared_viz_core()
    if vc is not None:
        return vc.aggregate_long_tail(df, label_col, value_col, **kwargs)
    return df.sort_values(value_col, ascending=False), 0


def load_optional_pypalette(name: str, cmap_type: str = "continuous", reverse: bool = False):
    """Bridge to pypalettes.load_cmap if installed; returns None if unavailable."""
    try:
        from pypalettes import load_cmap  # type: ignore
        return load_cmap(name, cmap_type=cmap_type, reverse=reverse)
    except Exception:
        return None


def apply_theme(
    theme: str = "editorial_white",
    *,
    palette: Optional[str] = "contrast_vivid",
    lang: str = "zh",
    card_border: bool = False,
    figsize: Optional[Tuple[float, float]] = None,
) -> Dict:
    """
    Load one of the 3 editorial .mplstyle files, configure static CJK/EN fonts,
    and apply a unified viz-shared palette:
      - A (DEFAULT): 'contrast_vivid' (撞色鲜明 — Klein Blue × Hermès Orange × Mars Green)
      - B (Secondary): 'editorial' (杂志陶青 — Deep Teal × Terracotta × Amber)
      - C/D/E/F (Candidates): 'npg', 'lancet', 'okabe_ito', 'contrast_calm'
    Returns the active theme context dictionary.
    """
    global _ACTIVE_THEME
    if theme not in THEME_TOKENS:
        raise ValueError(f"Unknown theme '{theme}'. Choose from {list(THEME_TOKENS)}")
    _ACTIVE_THEME = theme

    style_file = STYLES_DIR / f"{theme}.mplstyle"
    if style_file.is_file():
        plt.style.use(str(style_file))
    else:
        raise FileNotFoundError(f"Missing stylesheet: {style_file}")

    stacks = resolve_font_stacks(lang=lang)
    mpl.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": stacks["sans"],
        "font.serif": stacks["serif"],
        "font.monospace": stacks["mono"],
        "mathtext.fontset": "dejavusans",
        "axes.unicode_minus": False,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
    })
    if figsize is not None:
        mpl.rcParams["figure.figsize"] = list(figsize)

    ctx = get_theme_context(theme, card_border=card_border, palette=palette)
    mpl.rcParams["axes.prop_cycle"] = mpl.cycler(color=ctx["cat8"])
    ctx["fonts"] = stacks
    ctx["lang"] = lang
    return ctx


# ---------------------------------------------------------------------------
# 3-Tier Editorial Header & Footer (highlight_text with native multi-color fallback)
# ---------------------------------------------------------------------------
_TAG_SPLIT_RE = re.compile(r"(<[^<>]+>)")


def _parse_highlighted_segments(
    text: str,
    highlights: Optional[Sequence[Dict]],
    default_color: str,
    default_weight: str = "bold",
) -> List[Tuple[str, str, str]]:
    """Parse '<keyword>' markup into [(segment_text, color, weight), ...]."""
    if not highlights or "<" not in text:
        return [(text, default_color, default_weight)]
    parts = _TAG_SPLIT_RE.split(text)
    segs: List[Tuple[str, str, str]] = []
    hi_idx = 0
    for part in parts:
        if not part:
            continue
        if part.startswith("<") and part.endswith(">"):
            inner = part[1:-1]
            spec = highlights[hi_idx] if hi_idx < len(highlights) else {}
            hi_idx += 1
            segs.append((
                inner,
                spec.get("color", default_color),
                spec.get("weight", spec.get("fontweight", "bold")),
            ))
        else:
            segs.append((part, default_color, default_weight))
    return segs


def _is_ascii_alnum(ch: str) -> bool:
    return bool(ch) and ch.isascii() and ch.isalnum()


def _is_cjk(ch: str) -> bool:
    if not ch:
        return False
    o = ord(ch)
    return (0x4E00 <= o <= 0x9FFF) or (0x3400 <= o <= 0x4DBF)


def _draw_rich_fig_line(
    fig: plt.Figure,
    x: float,
    y: float,
    text: str,
    *,
    highlights: Optional[Sequence[Dict]] = None,
    fontsize: float = 16.0,
    color: str = "#1A1F1C",
    weight: str = "bold",
    fontfamily: str = "sans-serif",
    max_x: Optional[float] = None,
    line_step: Optional[float] = None,
) -> int:
    """
    Render colored title via highlight_text if installed, else native multi-segment Text
    with CJK-Latin boundary micro-spacing and automatic right-margin line wrapping.
    Returns number of rendered visual lines.
    """
    if highlights and "<" in text:
        try:
            from highlight_text import fig_text  # type: ignore
            fig_text(
                x=x,
                y=y,
                s=text,
                fontsize=fontsize,
                color=color,
                fontweight=weight,
                fontfamily=fontfamily,
                highlight_textprops=list(highlights),
                ha="left",
                va="top",
                fig=fig,
            )
            return max(1, len(text.splitlines()))
        except Exception:
            pass

    segs = _parse_highlighted_segments(text, highlights, default_color=color, default_weight=weight)
    if len(segs) == 1:
        fig.text(
            x, y, segs[0][0],
            fontsize=fontsize, color=segs[0][1], fontweight=segs[0][2],
            fontfamily=fontfamily, ha="left", va="top", zorder=20,
        )
        return 1

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    fig_w = max(float(fig.bbox.width), 1.0)
    right_limit = (1.0 - x) if max_x is None else max_x
    step_y = ((fontsize / 360.0) * 1.18) if line_step is None else line_step

    cur_x = x
    cur_y = y
    lines_used = 1
    prev_last = ""

    for seg_txt, seg_col, seg_wt in segs:
        if not seg_txt:
            continue
        first_ch = seg_txt[0]
        # Add subtle CJK-Latin transition breathing space when segments abut directly
        extra_gap = 0.0
        if prev_last and cur_x > x:
            if (_is_ascii_alnum(prev_last) and _is_cjk(first_ch)) or (_is_cjk(prev_last) and _is_ascii_alnum(first_ch)):
                extra_gap = 0.0032
            else:
                extra_gap = 0.0010

        t = fig.text(
            cur_x + extra_gap, cur_y, seg_txt,
            fontsize=fontsize, color=seg_col, fontweight=seg_wt,
            fontfamily=fontfamily, ha="left", va="top", zorder=20,
        )
        bb = t.get_window_extent(renderer=renderer)
        seg_w = bb.width / fig_w

        # Auto-wrap segment onto next line if overflowing right margin
        if cur_x > x and (cur_x + extra_gap + seg_w) > right_limit + 0.005:
            cur_x = x
            cur_y -= step_y
            lines_used += 1
            t.set_position((cur_x, cur_y))
            bb = t.get_window_extent(renderer=renderer)
            seg_w = bb.width / fig_w
            cur_x += seg_w
        else:
            cur_x += extra_gap + seg_w
        prev_last = seg_txt[-1]

    return lines_used


def add_editorial_header(
    fig: plt.Figure,
    title: str,
    subtitle: str = "",
    *,
    theme_ctx: Optional[Dict] = None,
    accent_bar: bool = True,
    top_rule: bool = True,
    highlights: Optional[Sequence[Dict]] = None,
    subtitle_highlights: Optional[Sequence[Dict]] = None,
    x: float = 0.055,
    y_top: float = 0.962,
    title_size: float = 16.5,
    subtitle_size: float = 10.2,
    accent_color: Optional[str] = None,
) -> float:
    """
    Add a 3-tier Economist/FT-inspired editorial masthead to a Figure.
    Supports '<keyword>' colored highlighting in title/subtitle to replace legend boxes.
    Returns recommended top y-coordinate for the plot area.
    """
    ctx = theme_ctx or get_theme_context()
    tok = ctx["tokens"]
    bar_col = accent_color or tok["accent"]
    # Keep header vertical spacing physically consistent on tall adaptive_figsize canvases
    fig_h = max(float(fig.get_figheight()), 4.5)
    h_scale = min(1.0, 6.0 / fig_h)

    cur_y = y_top if fig_h <= 7.0 else max(y_top, 1.0 - 0.24 / fig_h)
    if top_rule:
        fig.lines.append(
            mlines.Line2D(
                [x, 1.0 - x], [cur_y + 0.005 * h_scale, cur_y + 0.005 * h_scale],
                transform=fig.transFigure, color=tok["grid"], linewidth=0.9, zorder=18,
            )
        )
    if accent_bar:
        fig.patches.append(
            mpatches.Rectangle(
                (x, cur_y + 0.002 * h_scale), 0.055, 0.009 * h_scale,
                transform=fig.transFigure, facecolor=bar_col, edgecolor="none", zorder=20,
            )
        )
        cur_y -= 0.015 * h_scale

    # Support multi-line titles cleanly (including auto-wrapped rich lines)
    title_lines = title.splitlines()
    title_step = (title_size / 360.0) * 1.18 * h_scale
    for idx, line in enumerate(title_lines):
        n_used = _draw_rich_fig_line(
            fig, x, cur_y, line,
            highlights=highlights if idx == 0 else None,
            fontsize=title_size, color=tok["ink_primary"], weight="bold",
            max_x=1.0 - x, line_step=title_step,
        )
        cur_y -= title_step * n_used

    if subtitle:
        cur_y -= 0.008 * h_scale
        sub_step = (subtitle_size / 360.0) * 1.15 * h_scale
        for idx, sline in enumerate(subtitle.splitlines()):
            n_used = _draw_rich_fig_line(
                fig, x, cur_y, sline,
                highlights=subtitle_highlights if idx == 0 else None,
                fontsize=subtitle_size, color=tok["ink_secondary"], weight="normal",
                max_x=1.0 - x, line_step=sub_step,
            )
            cur_y -= sub_step * n_used

    return max(cur_y - 0.025 * h_scale, 0.72)


def add_editorial_footer(
    fig: plt.Figure,
    source: str = "",
    note: str = "",
    *,
    theme_ctx: Optional[Dict] = None,
    x: float = 0.055,
    y: float = 0.028,
    fontsize: float = 8.2,
    divider: bool = True,
) -> None:
    """Add bottom thin divider and source/methodology attribution line."""
    ctx = theme_ctx or get_theme_context()
    tok = ctx["tokens"]

    if divider:
        fig.lines.append(
            mlines.Line2D(
                [x, 1.0 - x], [y + 0.024, y + 0.024],
                transform=fig.transFigure, color=tok["grid"], linewidth=0.75, zorder=15,
            )
        )
    if source:
        fig.text(
            x, y, source,
            fontsize=fontsize, color=tok["ink_muted"], ha="left", va="center", zorder=20,
        )
    if note:
        fig.text(
            1.0 - x, y, note,
            fontsize=fontsize, color=tok["ink_muted"], ha="right", va="center", zorder=20,
        )


# ---------------------------------------------------------------------------
# High-Craft Editorial Visual Components
# ---------------------------------------------------------------------------
def add_curved_callout(
    ax: plt.Axes,
    text: str,
    xy: Tuple[float, float],
    xytext: Tuple[float, float],
    *,
    rad: float = 0.22,
    theme_ctx: Optional[Dict] = None,
    color: Optional[str] = None,
    fontsize: float = 8.8,
    fontweight: str = "normal",
    ha: str = "left",
    va: str = "center",
    lw: float = 0.95,
) -> None:
    """
    Add a smooth curved arrow annotation (uses drawarrow if installed,
    otherwise falls back seamlessly to FancyArrowPatch).
    """
    ctx = theme_ctx or get_theme_context()
    tok = ctx["tokens"]
    col = color or tok["ink_primary"]

    txt = ax.text(
        xytext[0], xytext[1], text,
        fontsize=fontsize, fontweight=fontweight, color=col,
        ha=ha, va=va, linespacing=1.32, zorder=12,
    )

    # Compute exact arrow tail on the outer perimeter of the rendered text bbox
    # so curved callout arrows NEVER cross through their own label text.
    tail_xy = xytext
    try:
        fig = ax.figure
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        bb = txt.get_window_extent(renderer=renderer)
        cx, cy = 0.5 * (bb.x0 + bb.x1), 0.5 * (bb.y0 + bb.y1)
        tx, ty = ax.transData.transform(xy)
        dx, dy = tx - cx, ty - cy
        hx = 0.5 * bb.width + 6.0
        hy = 0.5 * bb.height + 4.0
        if abs(dx) > 1e-6 or abs(dy) > 1e-6:
            scale = min(
                hx / abs(dx) if abs(dx) > 1e-6 else float("inf"),
                hy / abs(dy) if abs(dy) > 1e-6 else float("inf"),
            )
            exit_disp = (cx + dx * scale, cy + dy * scale)
            tail_xy = tuple(ax.transData.inverted().transform(exit_disp))
    except Exception:
        tail_xy = xytext

    try:
        from drawarrow import ax_arrow  # type: ignore
        ax_arrow(
            tail_position=tail_xy,
            head_position=xy,
            ax=ax,
            color=col,
            width=lw,
            head_width=2.2,
            head_length=5.0,
            radius=rad,
        )
        return
    except Exception:
        pass

    arrow = FancyArrowPatch(
        tail_xy, xy,
        connectionstyle=f"arc3,rad={rad}",
        arrowstyle="-|>,head_length=5.0,head_width=2.5",
        color=col,
        linewidth=lw,
        shrinkA=2,
        shrinkB=5,
        zorder=11,
    )
    ax.add_patch(arrow)


def apply_text_halo(
    texts: Union[mtext.Text, Iterable[mtext.Text]],
    *,
    theme_ctx: Optional[Dict] = None,
    linewidth: float = 2.2,
    color: Optional[str] = None,
) -> None:
    """
    Apply a subtle background-colored outline stroke (halo) to one or more Matplotlib
    Text objects so labels stay razor-sharp even when crossing gridlines or reference lines.
    """
    ctx = theme_ctx or get_theme_context()
    bg_col = color or ctx["tokens"]["bg"]
    effects = [pe.withStroke(linewidth=linewidth, foreground=bg_col), pe.Normal()]
    if isinstance(texts, mtext.Text):
        texts.set_path_effects(effects)
    else:
        for t in texts:
            t.set_path_effects(effects)


def repel_labels(
    ax: plt.Axes,
    texts: List[mtext.Text],
    x: Optional[Sequence[float]] = None,
    y: Optional[Sequence[float]] = None,
    *,
    theme_ctx: Optional[Dict] = None,
    arrow_color: Optional[str] = None,
    arrow_lw: float = 0.6,
    expand: Tuple[float, float] = (1.30, 1.42),
    point_sizes: Optional[Sequence[float]] = None,
    avoid_curve: Optional[Tuple[Sequence[float], Sequence[float]]] = None,
    halo: bool = True,
    halo_lw: float = 2.2,
    dense_step_boost: float = 1.0,
    min_leader_px: float = 7.0,
) -> None:
    """
    Prevent label overlaps in scatter plots, with dense-region step boosting,
    optional regression-curve avoidance, fine low-saturation 0.6pt leader lines,
    and background-color text halo strokes (patheffects.withStroke).
    """
    if not texts:
        return
    ctx = theme_ctx or get_theme_context()
    tok = ctx["tokens"]
    is_dark = (ctx["name"] == "editorial_dark")
    acol = arrow_color or ("#8F96A8" if is_dark else "#9CA3AF")

    if halo:
        apply_text_halo(texts, theme_ctx=ctx, linewidth=halo_lw)

    try:
        from adjustText import adjust_text  # type: ignore
        adjust_text(
            texts,
            x=x,
            y=y,
            ax=ax,
            expand=expand,
            force_text=(0.75 * dense_step_boost, 0.95 * dense_step_boost),
            force_points=(0.45 * dense_step_boost, 0.60 * dense_step_boost),
            arrowprops=dict(arrowstyle="-", color=acol, lw=arrow_lw, alpha=0.82, shrinkA=3, shrinkB=4),
        )
        return
    except Exception:
        pass

    # Pure-Matplotlib deterministic 2D bbox repulsion + dense-zone boosting + curve avoidance
    fig = ax.figure
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    ax_bb = ax.get_window_extent(renderer=renderer)
    inv = ax.transData.inverted()
    px_per_pt = fig.dpi / 72.0

    orig_data = [t.get_position() for t in texts]
    orig_disp = [np.asarray(ax.transData.transform(pt), dtype=float) for pt in orig_data]

    pts_disp = None
    pts_radii = None
    if x is not None and y is not None:
        pts_disp = ax.transData.transform(np.column_stack([np.asarray(x, dtype=float), np.asarray(y, dtype=float)]))
        if point_sizes is not None:
            pts_radii = np.sqrt(np.asarray(point_sizes, dtype=float) / math.pi) * px_per_pt
        else:
            pts_radii = np.full(len(pts_disp), 4.5, dtype=float)

    curve_disp = None
    if avoid_curve is not None:
        cx_arr, cy_arr = np.asarray(avoid_curve[0], dtype=float), np.asarray(avoid_curve[1], dtype=float)
        step = max(1, len(cx_arr) // 70)
        curve_disp = ax.transData.transform(np.column_stack([cx_arr[::step], cy_arr[::step]]))

    box_sizes = []
    for t in texts:
        bb = t.get_window_extent(renderer=renderer)
        box_sizes.append(np.array([max(bb.width * expand[0], 22.0), max(bb.height * expand[1], 13.0)]))

    # Compute local crowding density around each labeled anchor to boost step in dense regions
    cur_disp = []
    local_boosts = []
    for i, anc in enumerate(orig_disp):
        neighbors = 0
        centroid = anc.copy()
        if pts_disp is not None:
            dists = np.hypot(pts_disp[:, 0] - anc[0], pts_disp[:, 1] - anc[1])
            near_mask = dists < 58.0
            neighbors = int(np.sum(near_mask))
            if neighbors > 1:
                centroid = np.mean(pts_disp[near_mask], axis=0)
        crowd_factor = 1.0 + min(neighbors / 7.0, 1.45)
        boost = crowd_factor * dense_step_boost
        local_boosts.append(boost)

        # Pick initial direction pointing away from regression curve and/or dense cluster centroid
        init_vec = np.zeros(2, dtype=float)
        if curve_disp is not None:
            c_diffs = anc - curve_disp
            c_dists = np.hypot(c_diffs[:, 0], c_diffs[:, 1])
            ci = int(np.argmin(c_dists))
            if c_dists[ci] < 45.0:
                away_c = c_diffs[ci]
                if np.hypot(away_c[0], away_c[1]) > 1.5:
                    init_vec += (away_c / np.hypot(away_c[0], away_c[1])) * 1.4
                else:
                    # Point sits directly on the curve: alternate cleanly above / below
                    init_vec += np.array([-0.25 if i % 2 == 0 else 0.25, 1.0 if i % 2 == 0 else -1.0])
        if np.hypot(init_vec[0], init_vec[1]) < 0.2:
            away_cl = anc - centroid
            if np.hypot(away_cl[0], away_cl[1]) > 2.5:
                init_vec = away_cl / np.hypot(away_cl[0], away_cl[1])
            else:
                ang = (i % 8) * (math.pi / 4.0) + 0.55
                init_vec = np.array([math.cos(ang), math.sin(ang)], dtype=float)
        else:
            init_vec = init_vec / np.hypot(init_vec[0], init_vec[1])

        init_dist = (19.0 + 10.0 * min(neighbors / 6.0, 1.5)) * dense_step_boost
        cur_disp.append(anc + init_vec * init_dist)

    pad = 7.0
    for _ in range(150):
        moved = False
        # 1. Text-vs-text repulsion
        for i in range(len(texts)):
            for j in range(i + 1, len(texts)):
                dx = cur_disp[i][0] - cur_disp[j][0]
                dy = cur_disp[i][1] - cur_disp[j][1]
                min_x = 0.5 * (box_sizes[i][0] + box_sizes[j][0]) + pad
                min_y = 0.5 * (box_sizes[i][1] + box_sizes[j][1]) + pad
                if abs(dx) < min_x and abs(dy) < min_y:
                    ov_x = min_x - abs(dx)
                    ov_y = min_y - abs(dy)
                    step_mult = 0.58 * max(local_boosts[i], local_boosts[j], 1.0)
                    if ov_y <= ov_x:
                        push = (ov_y * step_mult + 1.5) * (1.0 if dy >= 0 else -1.0)
                        cur_disp[i][1] += push
                        cur_disp[j][1] -= push
                    else:
                        push = (ov_x * step_mult + 1.5) * (1.0 if dx >= 0 else -1.0)
                        cur_disp[i][0] += push
                        cur_disp[j][0] -= push
                    moved = True

        # 2. Text-vs-data-point repulsion (respecting scatter point radii)
        if pts_disp is not None and pts_radii is not None:
            for i in range(len(texts)):
                hw = box_sizes[i][0] * 0.5 + pts_radii + 4.5
                hh = box_sizes[i][1] * 0.5 + pts_radii + 4.5
                diffs = cur_disp[i] - pts_disp
                hits = (np.abs(diffs[:, 0]) < hw) & (np.abs(diffs[:, 1]) < hh)
                if np.any(hits):
                    d_hit = diffs[hits]
                    norms = np.hypot(d_hit[:, 0], d_hit[:, 1]) + 1e-3
                    push = np.sum((d_hit / norms[:, None]) * (3.8 * local_boosts[i]), axis=0)
                    if np.hypot(push[0], push[1]) < 1.0:
                        push = np.array([0.0, 4.5 * (1.0 if i % 2 == 0 else -1.0)])
                    cur_disp[i] += push
                    moved = True

        # 3. Text-vs-fitted-curve repulsion (keeps labels off trendlines / CI centerlines)
        if curve_disp is not None:
            for i in range(len(texts)):
                hw = box_sizes[i][0] * 0.5 + 4.0
                hh = box_sizes[i][1] * 0.5 + 7.5
                diffs = cur_disp[i] - curve_disp
                hits = (np.abs(diffs[:, 0]) < hw) & (np.abs(diffs[:, 1]) < hh)
                if np.any(hits):
                    d_hit = diffs[hits]
                    norms = np.hypot(d_hit[:, 0], d_hit[:, 1]) + 1e-3
                    push = np.mean(d_hit / norms[:, None], axis=0) * (5.2 * local_boosts[i])
                    if abs(push[1]) < 1.5:
                        push[1] = 5.5 * (1.0 if (cur_disp[i][1] >= orig_disp[i][1]) else -1.0)
                    cur_disp[i] += push
                    moved = True

        # 4. Very gentle tether toward anchor + clamp inside axes bounds
        for i in range(len(texts)):
            anchor = orig_disp[i]
            cur_disp[i] = cur_disp[i] + 0.008 * (anchor - cur_disp[i])
            hw, hh = box_sizes[i][0] * 0.55, box_sizes[i][1] * 0.55
            cur_disp[i][0] = np.clip(cur_disp[i][0], ax_bb.x0 + hw + 5, ax_bb.x1 - hw - 5)
            cur_disp[i][1] = np.clip(cur_disp[i][1], ax_bb.y0 + hh + 5, ax_bb.y1 - hh - 5)

        if not moved:
            break

    # Apply final positions and draw crisp 0.6pt leader lines from label box edge to point rim
    for t, anc_data, anc_dp, new_dp in zip(texts, orig_data, orig_disp, cur_disp):
        new_data = inv.transform(new_dp)
        t.set_position((new_data[0], new_data[1]))
        t.set_ha("center")
        t.set_va("center")
        t.set_zorder(14)

        dist_px = math.hypot(new_dp[0] - anc_dp[0], new_dp[1] - anc_dp[1])
        if dist_px > min_leader_px:
            # Start leader cleanly outside the text bbox along ray toward anchor
            fig.canvas.draw()
            t_bb = t.get_window_extent(renderer=renderer)
            cx, cy = 0.5 * (t_bb.x0 + t_bb.x1), 0.5 * (t_bb.y0 + t_bb.y1)
            dx, dy = anc_dp[0] - cx, anc_dp[1] - cy
            hx, hy = 0.5 * t_bb.width + 2.5, 0.5 * t_bb.height + 2.0
            if abs(dx) > 1e-6 or abs(dy) > 1e-6:
                sc = min(
                    hx / abs(dx) if abs(dx) > 1e-6 else float("inf"),
                    hy / abs(dy) if abs(dy) > 1e-6 else float("inf"),
                )
                start_dp = (cx + dx * min(sc, 0.92), cy + dy * min(sc, 0.92))
                start_data = inv.transform(start_dp)
            else:
                start_data = new_data

            ax.annotate(
                "",
                xy=anc_data,
                xytext=(start_data[0], start_data[1]),
                arrowprops=dict(
                    arrowstyle="-", color=acol, lw=arrow_lw, alpha=0.82,
                    shrinkA=0, shrinkB=4.5,
                ),
                zorder=10,
            )


def place_bubble_labels(
    ax: plt.Axes,
    x: Sequence[float],
    y: Sequence[float],
    sizes: Sequence[float],
    labels: Sequence[str],
    *,
    theme_ctx: Optional[Dict] = None,
    fontsize: float = 8.5,
    fontweight: str = "bold",
    color: Optional[str] = None,
    pad_px: float = 5.0,
    avoid_hlines: Optional[Sequence[float]] = None,
    avoid_vlines: Optional[Sequence[float]] = None,
    preferred_angles: Optional[Dict[str, float]] = None,
    halo: bool = True,
    halo_lw: float = 2.2,
) -> List[mtext.Text]:
    """
    Place bubble-chart labels with offset computed dynamically from each bubble's
    rendered radius sqrt(size / pi), preventing overlap with bubbles, sibling labels,
    reference crosshairs (avoid_hlines/avoid_vlines), and axes edges.
    """
    ctx = theme_ctx or get_theme_context()
    tok = ctx["tokens"]
    col = color or tok["ink_primary"]

    x_arr = np.asarray(x, dtype=float)
    y_arr = np.asarray(y, dtype=float)
    s_arr = np.asarray(sizes, dtype=float)
    n = len(labels)
    if n == 0:
        return []

    fig = ax.figure
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    ax_bb = ax.get_window_extent(renderer=renderer)
    inv = ax.transData.inverted()
    px_per_pt = fig.dpi / 72.0

    centers = ax.transData.transform(np.column_stack([x_arr, y_arr]))
    # Exact bubble radius in display pixels proportional to sqrt(size)
    radii_px = np.sqrt(np.maximum(s_arr, 1.0) / math.pi) * px_per_pt

    # Convert reference lines to display coordinates
    hline_ys = [float(ax.transData.transform((x_arr[0], hv))[1]) for hv in (avoid_hlines or [])]
    vline_xs = [float(ax.transData.transform((vv, y_arr[0]))[0]) for vv in (avoid_vlines or [])]

    # Measure each text box once
    created: List[mtext.Text] = []
    text_dims: List[Tuple[float, float]] = []
    for xi, yi, lab in zip(x_arr, y_arr, labels):
        t = ax.text(xi, yi, lab, fontsize=fontsize, fontweight=fontweight, color=col,
                    ha="center", va="center", zorder=14)
        created.append(t)
    if halo:
        apply_text_halo(created, theme_ctx=ctx, linewidth=halo_lw)

    fig.canvas.draw()
    for t in created:
        bb = t.get_window_extent(renderer=renderer)
        text_dims.append((bb.width, bb.height))

    # Place larger bubbles first so smaller nearby bubbles cleanly adapt around them
    order = sorted(range(n), key=lambda idx: float(radii_px[idx]), reverse=True)
    placed_boxes: List[Tuple[float, float, float, float]] = []  # (x0, y0, x1, y1)

    # 16 compass angles (in radians) favoring clean top/right/left/bottom aesthetics
    base_angles = [
        math.radians(a) for a in (
            90, 45, 135, 0, 180, -45, -135, -90,
            68, 112, 22, 158, -22, -158, -68, -112,
        )
    ]

    pref_map = preferred_angles or {}

    for idx in order:
        cx, cy = float(centers[idx, 0]), float(centers[idx, 1])
        r = float(radii_px[idx])
        tw, th = text_dims[idx]
        hw, hh = 0.5 * tw, 0.5 * th

        cand_angles = list(base_angles)
        if labels[idx] in pref_map:
            cand_angles.insert(0, math.radians(pref_map[labels[idx]]))

        best_pos = (cx, cy + r + pad_px + hh)
        best_cost = float("inf")

        for extra_ring in (0.0, 6.0):
            for ang in cand_angles:
                ux, uy = math.cos(ang), math.sin(ang)
                # Distance along ray from bubble center to label center so box stays strictly outside circle
                # Using support function of rectangle (hw, hh): |ux|*hw + |uy|*hh guarantees zero corner touch
                rect_reach = abs(ux) * hw + abs(uy) * hh
                # Blend toward exact axis reach for clean tight spacing while never touching circle
                box_dist = r + pad_px + extra_ring + max(
                    rect_reach * 0.92,
                    math.hypot(ux * hw, uy * hh),
                )
                lx = cx + ux * box_dist
                ly = cy + uy * box_dist
                bx0, by0, bx1, by1 = lx - hw, ly - hh, lx + hw, ly + hh

                cost = extra_ring * 2.5
                # Slight preference for preferred angle if specified
                if labels[idx] in pref_map and abs(ang - math.radians(pref_map[labels[idx]])) < 1e-6:
                    cost -= 3.0

                # 1. Heavy penalty for clipping outside axes bounds
                margin = 6.0
                if bx0 < ax_bb.x0 + margin:
                    cost += 2000.0 + (ax_bb.x0 + margin - bx0) * 40.0
                if bx1 > ax_bb.x1 - margin:
                    cost += 2000.0 + (bx1 - (ax_bb.x1 - margin)) * 40.0
                if by0 < ax_bb.y0 + margin:
                    cost += 2000.0 + (ax_bb.y0 + margin - by0) * 40.0
                if by1 > ax_bb.y1 - margin:
                    cost += 2000.0 + (by1 - (ax_bb.y1 - margin)) * 40.0

                # 2. Penalty for overlapping ANY bubble circle (including own & neighbors)
                for j in range(n):
                    jx, jy = float(centers[j, 0]), float(centers[j, 1])
                    jr = float(radii_px[j]) + 3.5
                    # Closest point on candidate box to circle j center
                    px = min(max(jx, bx0), bx1)
                    py = min(max(jy, by0), by1)
                    d = math.hypot(jx - px, jy - py)
                    if d < jr:
                        cost += 900.0 + (jr - d) * 60.0

                # 3. Penalty for overlapping already-placed sibling labels
                for ox0, oy0, ox1, oy1 in placed_boxes:
                    if (bx0 - 4.0) < ox1 and (bx1 + 4.0) > ox0 and (by0 - 4.0) < oy1 and (by1 + 4.0) > oy0:
                        ov_x = min(bx1 + 4.0, ox1) - max(bx0 - 4.0, ox0)
                        ov_y = min(by1 + 4.0, oy1) - max(by0 - 4.0, oy0)
                        cost += 1200.0 + ov_x * ov_y * 2.0

                # 4. Penalty for intersecting horizontal / vertical reference lines
                for hy in hline_ys:
                    if (by0 - 4.5) <= hy <= (by1 + 4.5):
                        cost += 350.0
                for vx in vline_xs:
                    if (bx0 - 4.5) <= vx <= (bx1 + 4.5):
                        cost += 260.0

                if cost < best_cost:
                    best_cost = cost
                    best_pos = (lx, ly)

        lx, ly = best_pos
        placed_boxes.append((lx - hw, ly - hh, lx + hw, ly + hh))
        data_xy = inv.transform((lx, ly))
        created[idx].set_position((data_xy[0], data_xy[1]))

    return created


def add_direct_end_labels(
    ax: plt.Axes,
    items: Sequence[Tuple[str, float, str]],
    x_end: float,
    *,
    x_offset_frac: float = 0.018,
    min_sep_frac: float = 0.062,
    fontsize: float = 8.8,
    fontweight: str = "bold",
    connector: bool = True,
) -> List[mtext.Text]:
    """
    Place right-end direct series labels with monotonic 1D collision resolution.
    items: [(label_text, y_value, color), ...]
    """
    if not items:
        return []
    ymin, ymax = ax.get_ylim()
    xmin, xmax = ax.get_xlim()
    yrange = max(ymax - ymin, 1e-9)
    xrange = max(xmax - xmin, 1e-9)
    min_sep = yrange * min_sep_frac
    x_text = x_end + xrange * x_offset_frac

    # Sort bottom-to-top and push apart if closer than min_sep
    indexed = sorted(enumerate(items), key=lambda kv: kv[1][1])
    ys = [kv[1][1] for kv in indexed]

    for _ in range(30):
        changed = False
        for i in range(1, len(ys)):
            gap = ys[i] - ys[i - 1]
            if gap < min_sep:
                delta = 0.5 * (min_sep - gap) + 1e-6
                ys[i - 1] -= delta
                ys[i] += delta
                changed = True
        # Keep softly within axis y-window
        if ys[0] < ymin + yrange * 0.02:
            shift = (ymin + yrange * 0.02) - ys[0]
            ys = [v + shift for v in ys]
        if ys[-1] > ymax - yrange * 0.02:
            shift = ys[-1] - (ymax - yrange * 0.02)
            ys = [v - shift for v in ys]
        if not changed:
            break

    created: List[mtext.Text] = []
    for (orig_i, (label, orig_y, col)), adj_y in zip(indexed, ys):
        if connector and abs(adj_y - orig_y) > yrange * 0.015:
            ax.plot(
                [x_end + xrange * 0.004, x_text - xrange * 0.004],
                [orig_y, adj_y],
                color=col, lw=0.7, alpha=0.65, clip_on=False, zorder=9,
            )
        t = ax.text(
            x_text, adj_y, label,
            color=col, fontsize=fontsize, fontweight=fontweight,
            ha="left", va="center", clip_on=False, zorder=12,
        )
        created.append(t)
    return created


def fill_over_baseline(
    ax: plt.Axes,
    x: Sequence[float],
    y: Sequence[float],
    *,
    baseline: Union[float, Sequence[float]] = 0.0,
    theme_ctx: Optional[Dict] = None,
    pos_color: Optional[str] = None,
    neg_color: Optional[str] = None,
    line_color: Optional[str] = None,
    alpha: float = 0.28,
    lw: float = 1.9,
) -> None:
    """
    Fill area above/below a scalar or dynamic baseline curve in two semantic colors,
    with exact linear crossing interpolation (`interpolate=True`).
    """
    ctx = theme_ctx or get_theme_context()
    sem = ctx["semantic"]
    tok = ctx["tokens"]
    x_arr = np.asarray(x)
    y_arr = np.asarray(y, dtype=float)
    b_arr = np.full_like(y_arr, float(baseline)) if np.isscalar(baseline) else np.asarray(baseline, dtype=float)

    pcol = pos_color or sem["positive"]
    ncol = neg_color or sem["negative"]
    lcol = line_color or tok["ink_primary"]

    ax.fill_between(x_arr, b_arr, y_arr, where=(y_arr >= b_arr), interpolate=True,
                    color=pcol, alpha=alpha, edgecolor="none", zorder=2)
    ax.fill_between(x_arr, b_arr, y_arr, where=(y_arr <= b_arr), interpolate=True,
                    color=ncol, alpha=alpha, edgecolor="none", zorder=2)
    ax.plot(x_arr, b_arr, color=tok["baseline"], lw=1.0, ls="--", alpha=0.75, zorder=3)
    ax.plot(x_arr, y_arr, color=lcol, lw=lw, zorder=4)


def place_polar_labels(
    ax: plt.Axes,
    angles: Sequence[float],
    radii: Sequence[float],
    labels: Sequence[str],
    *,
    theme_ctx: Optional[Dict] = None,
    fontsize: float = 8.2,
    color: Optional[str] = None,
    pad: float = 0.0,
    fontweight: str = "normal",
) -> List[mtext.Text]:
    """
    Place radial labels around a polar plot while automatically flipping orientation
    in the left hemisphere so no text is ever upside-down.
    Respects ax.get_theta_offset() and ax.get_theta_direction().
    """
    ctx = theme_ctx or get_theme_context()
    col = color or ctx["tokens"]["ink_primary"]
    offset = ax.get_theta_offset()
    direction = ax.get_theta_direction()

    placed: List[mtext.Text] = []
    for ang, rad, lab in zip(angles, radii, labels):
        screen_rad = (offset + direction * ang) % (2.0 * math.pi)
        deg = math.degrees(screen_rad)
        if 90.0 < deg < 270.0:
            rot = deg - 180.0
            ha = "right"
        else:
            rot = deg
            ha = "left"
        t = ax.text(
            ang, rad + pad, lab,
            rotation=rot, rotation_mode="anchor",
            ha=ha, va="center",
            fontsize=fontsize, fontweight=fontweight, color=col,
            zorder=12,
        )
        placed.append(t)
    return placed


def add_panel_labels(
    axes: Iterable[plt.Axes],
    labels: Optional[Sequence[str]] = None,
    *,
    theme_ctx: Optional[Dict] = None,
    x_offset_pt: float = -6.0,
    y_offset_pt: float = 4.0,
    fontsize: float = 10.0,
) -> None:
    """Align panel labels (a, b, c...) identically in offset-points across subplots (from dsh)."""
    ctx = theme_ctx or get_theme_context()
    axes_list = list(axes)
    labs = list(labels) if labels is not None else [chr(97 + i) for i in range(len(axes_list))]
    for ax, lab in zip(axes_list, labs):
        ax.annotate(
            lab,
            xy=(0, 1),
            xycoords="axes fraction",
            xytext=(x_offset_pt, y_offset_pt),
            textcoords="offset points",
            ha="right",
            va="bottom",
            fontsize=fontsize,
            fontweight="bold",
            color=ctx["tokens"]["ink_primary"],
            annotation_clip=False,
        )


def add_zoom_connector(
    fig: plt.Figure,
    ax_main: plt.Axes,
    ax_zoom: plt.Axes,
    bbox_data: Tuple[float, float, float, float],
    *,
    color: str = "#264653",
    lw: float = 0.9,
    ls: str = "--",
) -> None:
    """Rougier-style Rectangle + ConnectionPatch linking an overview region to a zoom inset."""
    x0, y0, x1, y1 = bbox_data
    rect = Rectangle(
        (x0, y0), x1 - x0, y1 - y0,
        edgecolor=color, facecolor=color, alpha=0.10, linewidth=0, zorder=2,
    )
    rect_edge = Rectangle(
        (x0, y0), x1 - x0, y1 - y0,
        edgecolor=color, facecolor="none", linestyle=ls, linewidth=lw, zorder=8,
    )
    ax_main.add_patch(rect)
    ax_main.add_patch(rect_edge)

    con = ConnectionPatch(
        xyA=(x1, 0.5 * (y0 + y1)), coordsA=ax_main.transData,
        xyB=(-0.095, 0.5), coordsB=ax_zoom.transAxes,
        linestyle=ls, linewidth=lw, color=color, alpha=0.82,
        arrowstyle="-|>,head_length=5,head_width=2.6",
        mutation_scale=1.0,
    )
    fig.add_artist(con)


def style_minimal_axes(
    ax: plt.Axes,
    *,
    theme_ctx: Optional[Dict] = None,
    grid_axis: str = "y",
    bottom_spine: bool = True,
    left_spine: bool = False,
) -> None:
    """Apply consistent minimalist editorial spine & hairline grid styling."""
    ctx = theme_ctx or get_theme_context()
    tok = ctx["tokens"]
    ax.set_facecolor(tok["bg"])
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(left_spine)
    ax.spines["bottom"].set_visible(bottom_spine)
    if bottom_spine:
        ax.spines["bottom"].set_color(tok["ink_muted"])
        ax.spines["bottom"].set_linewidth(0.8)
    if left_spine:
        ax.spines["left"].set_color(tok["ink_muted"])
        ax.spines["left"].set_linewidth(0.8)
    ax.grid(False)
    if grid_axis in ("x", "y", "both"):
        ax.grid(axis=grid_axis, color=tok["grid"], linewidth=0.65, linestyle="-", zorder=0)
    ax.set_axisbelow(True)


# ---------------------------------------------------------------------------
# Programmatic Visual QA (absorbed from dsh/visual_qa.py + modelviz)
# ---------------------------------------------------------------------------
_GLYPH_MARKERS = ("missing from", "Glyph", "findfont")
_BENIGN_FONT_WARNINGS = ("Failed to find font weight",)


def _is_glyph_issue(msg: str) -> bool:
    """True for real missing-glyph / missing-font-family warnings; ignores harmless weight fallbacks (e.g. Linux WenQuanYi weight 500)."""
    if any(b in msg for b in _BENIGN_FONT_WARNINGS):
        return False
    return any(k in msg for k in _GLYPH_MARKERS)


def audit_figure(fig: plt.Figure, clip_tol_px: float = 3.0, overlap_tol_px: float = 1.5) -> List[Tuple[str, str]]:
    """
    Deterministic pre-export QA:
      - FAIL: missing font glyphs (Chinese tofu / missing minus sign)
      - WARN: user text clipped outside figure canvas
      - WARN: overlapping adjacent x/y tick labels
    """
    issues: List[Tuple[str, str]] = []
    glyph_msgs: List[str] = []

    class _Handler(logging.Handler):
        def emit(self, record):
            msg = record.getMessage()
            if _is_glyph_issue(msg):
                glyph_msgs.append(msg)

    h = _Handler()
    mpl_logger = logging.getLogger("matplotlib")
    prev_lvl = mpl_logger.level
    mpl_logger.setLevel(logging.WARNING)
    mpl_logger.addHandler(h)
    try:
        with warnings.catch_warnings(record=True) as wlist:
            warnings.simplefilter("always")
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=100, facecolor=fig.get_facecolor())
            buf.close()
        for w in wlist:
            s = str(w.message)
            if _is_glyph_issue(s):
                glyph_msgs.append(s)
    finally:
        mpl_logger.removeHandler(h)
        mpl_logger.setLevel(prev_lvl)

    uniq_glyphs = list(dict.fromkeys(glyph_msgs))
    if uniq_glyphs:
        issues.append(("FAIL", f"Missing glyphs detected: {' | '.join(uniq_glyphs[:3])}"))

    renderer = fig.canvas.get_renderer()
    W, H = float(fig.bbox.width), float(fig.bbox.height)
    tick_ids = {
        id(tl)
        for ax in fig.axes
        for tl in (*ax.get_xticklabels(), *ax.get_yticklabels())
    }

    clipped = []
    for t in fig.findobj(mtext.Text):
        if id(t) in tick_ids:
            continue
        try:
            if not t.get_visible() or not t.get_text().strip():
                continue
            bb = t.get_window_extent(renderer=renderer)
        except Exception:
            continue
        if bb.x0 < -clip_tol_px or bb.y0 < -clip_tol_px or bb.x1 > W + clip_tol_px or bb.y1 > H + clip_tol_px:
            clipped.append(t.get_text().strip().replace("\n", " ")[:24])
    if clipped:
        issues.append(("WARN", f"Text near/outside canvas edge: {list(dict.fromkeys(clipped))[:4]}"))

    # Tick overlap check (skip polar plots where circular ticks follow custom geometry)
    for ax in fig.axes:
        if getattr(ax, "name", "") == "polar":
            continue
        for axis_name, labels in (("x", ax.get_xticklabels()), ("y", ax.get_yticklabels())):
            boxes = []
            for tl in labels:
                try:
                    if tl.get_visible() and tl.get_text().strip():
                        boxes.append(tl.get_window_extent(renderer=renderer))
                except Exception:
                    continue
            if len(boxes) < 2:
                continue
            if axis_name == "x":
                boxes.sort(key=lambda b: b.x0)
                if any(a.x1 - b.x0 > overlap_tol_px for a, b in zip(boxes, boxes[1:])):
                    issues.append(("WARN", "Overlapping x-axis tick labels detected"))
                    break
            else:
                boxes.sort(key=lambda b: b.y0)
                if any(a.y1 - b.y0 > overlap_tol_px for a, b in zip(boxes, boxes[1:])):
                    issues.append(("WARN", "Overlapping y-axis tick labels detected"))
                    break

    # Free-text pairwise collision check (catches crowded bar labels, spaghetti labels, dense annotations)
    free_boxes = []
    for ax in fig.axes:
        if not ax.get_visible():
            continue
        for t in ax.texts:
            if not t.get_visible() or not t.get_text().strip():
                continue
            try:
                bb = t.get_window_extent(renderer=renderer)
            except Exception:
                continue
            if bb.width > 1.0 and bb.height > 1.0:
                free_boxes.append((t.get_text().strip().replace("\n", " ")[:22], bb))
    overlaps = []
    for i in range(len(free_boxes)):
        lbl1, b1 = free_boxes[i]
        for j in range(i + 1, len(free_boxes)):
            lbl2, b2 = free_boxes[j]
            ix0, iy0 = max(b1.x0 + 1.5, b2.x0 + 1.5), max(b1.y0 + 1.5, b2.y0 + 1.5)
            ix1, iy1 = min(b1.x1 - 1.5, b2.x1 - 1.5), min(b1.y1 - 1.5, b2.y1 - 1.5)
            if ix1 > ix0 and iy1 > iy0:
                inter = (ix1 - ix0) * (iy1 - iy0)
                min_a = max(min((b1.x1 - b1.x0) * (b1.y1 - b1.y0), (b2.x1 - b2.x0) * (b2.y1 - b2.y0)), 1e-6)
                if inter / min_a >= 0.14:
                    overlaps.append(f"'{lbl1}' vs '{lbl2}'")
    if overlaps:
        sample = "; ".join(overlaps[:4])
        extra = f" (+{len(overlaps) - 4} more)" if len(overlaps) > 4 else ""
        issues.append(("WARN", f"Overlapping text labels ({len(overlaps)}): {sample}{extra}"))

    # Shared visual aesthetic guardrails from viz-shared/viz_core.py (non-destructive WARN)
    try:
        import sys as _sys
        _vs = str(SKILL_ROOT.parent / "viz-shared")
        if _vs not in _sys.path:
            _sys.path.insert(0, _vs)
        import viz_core as _vc
        for _w in _vc.audit_visual_aesthetics(fig, renderer=renderer):
            issues.append(("WARN", _w))
    except Exception:
        pass

    return issues


# ---------------------------------------------------------------------------
# Unified Publication Exporter (PNG 300 DPI + Editable PDF/SVG + card_border)
# ---------------------------------------------------------------------------
def save_editorial_fig(
    fig: plt.Figure,
    output_stem: Union[str, Path],
    *,
    formats: Sequence[str] = ("png",),
    dpi: int = 300,
    transparent: bool = False,
    card_border: Optional[bool] = None,
    theme_ctx: Optional[Dict] = None,
    run_qa: bool = True,
) -> Dict:
    """
    Export figure in 300 DPI PNG and/or text-editable PDF/SVG.
    - Respects `transparent=True` (ideal when embedding editorial_white in Word/slides).
    - Supports `card_border=True` (adds a crisp 0.8pt #E2DCD2 magazine-card frame around
      editorial_warm figures so warm paper looks intentional on pure-white Word pages).
    """
    ctx = theme_ctx or get_theme_context()
    tok = ctx["tokens"]
    use_border = ctx.get("card_border", False) if card_border is None else bool(card_border)

    border_patch = None
    if use_border and not transparent:
        border_patch = mpatches.Rectangle(
            (0.004, 0.004), 0.992, 0.992,
            transform=fig.transFigure,
            facecolor="none",
            edgecolor=tok["card_border_color"],
            linewidth=0.9,
            zorder=30,
        )
        fig.patches.append(border_patch)

    qa_issues: List[Tuple[str, str]] = audit_figure(fig) if run_qa else []

    stem = Path(output_stem)
    if stem.suffix.lower() in (".png", ".pdf", ".svg"):
        stem = stem.with_suffix("")
    stem.parent.mkdir(parents=True, exist_ok=True)

    saved: Dict[str, str] = {}
    facecolor = "none" if transparent else tok["bg"]

    for fmt in formats:
        ext = fmt.lower().lstrip(".")
        out_path = stem.with_suffix(f".{ext}")
        save_kw = dict(facecolor=facecolor, edgecolor="none", transparent=transparent)
        if ext == "png":
            save_kw["dpi"] = dpi
        fig.savefig(out_path, **save_kw)
        saved[ext] = str(out_path.resolve())

    if border_patch is not None and border_patch in fig.patches:
        fig.patches.remove(border_patch)

    return {
        "files": saved,
        "theme": ctx["name"],
        "card_border": use_border,
        "transparent": transparent,
        "qa_issues": qa_issues,
        "qa_ok": not any(sev == "FAIL" for sev, _ in qa_issues),
    }


__all__ = [
    "SKILL_ROOT",
    "STYLES_DIR",
    "THEME_TOKENS",
    "PALETTE_CAT6",
    "SEMANTIC_COLORS",
    "PALETTE_SEQ_STOPS",
    "PALETTE_DIV_STOPS",
    "apply_theme",
    "get_theme_context",
    "resolve_font_stacks",
    "load_optional_pypalette",
    "add_editorial_header",
    "add_editorial_footer",
    "add_curved_callout",
    "apply_text_halo",
    "repel_labels",
    "place_bubble_labels",
    "add_direct_end_labels",
    "fill_over_baseline",
    "place_polar_labels",
    "add_panel_labels",
    "add_zoom_connector",
    "style_minimal_axes",
    "audit_figure",
    "save_editorial_fig",
]
