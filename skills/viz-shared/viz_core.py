#!/usr/bin/env python3
"""
viz_core.py — Shared visual & QA foundation across all specialized plotting skills:
  - plot-editorial (magazine-grade general statistical charts)
  - plot-sci      (Nature/SCI multi-panel & classical statistics diagnostics)
  - plot-ml        (ML evaluation, Taylor diagram, SHAP/PDP, sensitivity)
  - plot-multivar   (PCA/PCoA, Clustermap, Mantel network heatmap, Ternary, SEM)
  - plot-network   (Sankey, Chord, UpSet, Community Network, Treemap)

Palette hierarchy (user-locked):
  A (Primary)   : "contrast_vivid" (撞色鲜明 — Klein Blue × Hermès Orange × Mars Green)
  B (Secondary) : "editorial"      (杂志陶青 — Deep Teal × Terracotta × Amber)
  C (Candidate) : "npg"            (Nature/NPG)
  D (Candidate) : "lancet"         (Lancet × AAAS)
  E (Candidate) : "okabe_ito"      (Okabe-Ito × Paul Tol CVD-safe)
  F (Candidate) : "contrast_calm"  (撞色沉稳 — Prussian Blue × Hermès Orange × Mars Green)
"""

from __future__ import annotations

import logging
import math
import warnings
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple, Union

import matplotlib as mpl
import matplotlib.colors as mcolors
import matplotlib.font_manager as fm
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import matplotlib.text as mtext
import numpy as np
from PIL import Image

# ---------------------------------------------------------------------------
# 1. Unified Palette Registry (A primary, B secondary, C/D/E/F candidates)
# ---------------------------------------------------------------------------
PALETTE_REGISTRY: Dict[str, Dict] = {
    "contrast_vivid": {
        "code": "A",
        "tier": "primary",
        "label": "撞色鲜明（克莱因蓝 × 爱马仕橙 × 马尔斯绿）",
        "cat8": ["#002EA6", "#F26D13", "#01847F", "#B3392F", "#6966B6", "#E5A100", "#C84B82", "#46B5AA"],
        "dark8": ["#5E8BFF", "#FF8C3A", "#2EC4BC", "#E55E52", "#9592E8", "#FFC43D", "#EA76A8", "#81D8CF"],
        "semantic": {
            "primary": "#002EA6",
            "accent": "#F26D13",
            "positive": "#01847F",
            "negative": "#B3392F",
            "highlight": "#E5A100",
            "secondary": "#6966B6",
            "tertiary": "#C84B82",
            "neutral": "#738598",
        },
        "seq": ["#FAF8F4", "#D4DDF7", "#94ADF0", "#547CE3", "#2151CA", "#002EA6"],
        "div": ["#002EA6", "#4E74D1", "#A6BCF0", "#F4F2EF", "#FBC8A4", "#F26D13", "#B3392F"],
    },
    "editorial": {
        "code": "B",
        "tier": "secondary",
        "label": "杂志陶青（Editorial 升级 8 色）",
        "cat8": ["#264653", "#C8553D", "#2A9D8F", "#D99B26", "#6D597A", "#457B9D", "#B56576", "#8D99AE"],
        "dark8": ["#4EA8DE", "#E76F51", "#38B2AC", "#F4B942", "#B185DB", "#6CCFF6", "#E5989B", "#9CA3AF"],
        "semantic": {
            "primary": "#264653",
            "accent": "#C8553D",
            "positive": "#2A9D8F",
            "negative": "#C8553D",
            "highlight": "#D99B26",
            "secondary": "#6D597A",
            "tertiary": "#457B9D",
            "neutral": "#8D99AE",
        },
        "seq": ["#EEF2F5", "#C5D9D3", "#7EC2A6", "#379392", "#1E6091", "#143642"],
        "div": ["#1D4E6E", "#4C859D", "#9BC0CA", "#F2F4F7", "#E2A898", "#C85A42", "#7A241E"],
    },
    "npg": {
        "code": "C",
        "tier": "candidate",
        "label": "Nature / NPG 精调 8 色",
        "cat8": ["#3C5488", "#E64B35", "#00A087", "#4DBBD5", "#F39B7F", "#8491B4", "#91D1C2", "#7E6148"],
        "dark8": ["#7293D6", "#F26B58", "#2EC4B6", "#6CE0F5", "#F7B29A", "#A5B2D4", "#A8E6CF", "#B5947B"],
        "semantic": {
            "primary": "#3C5488",
            "accent": "#E64B35",
            "positive": "#00A087",
            "negative": "#E64B35",
            "highlight": "#4DBBD5",
            "secondary": "#8491B4",
            "tertiary": "#F39B7F",
            "neutral": "#7A869A",
        },
        "seq": ["#F1F5F9", "#C6DCE8", "#7FB9D6", "#3B8BBA", "#2B5B84", "#1B365D"],
        "div": ["#2B5B84", "#5A90B8", "#A5C8E1", "#F4F6F8", "#F2A694", "#E64B35", "#9E2A2B"],
    },
    "lancet": {
        "code": "D",
        "tier": "candidate",
        "label": "Lancet × AAAS 沉稳 8 色",
        "cat8": ["#00468B", "#C0392B", "#2E8B57", "#0099B4", "#8E5EA2", "#D4890A", "#8B2635", "#6C7A89"],
        "dark8": ["#4B8DF8", "#E85D4E", "#4CC38A", "#3AC5DD", "#B784CE", "#F2B134", "#D65A6A", "#9AA7B4"],
        "semantic": {
            "primary": "#00468B",
            "accent": "#C0392B",
            "positive": "#2E8B57",
            "negative": "#C0392B",
            "highlight": "#D4890A",
            "secondary": "#8E5EA2",
            "tertiary": "#0099B4",
            "neutral": "#6C7A89",
        },
        "seq": ["#EFF3F8", "#BDD0E7", "#7BA5D2", "#3B75B5", "#00468B", "#00264D"],
        "div": ["#00468B", "#4B7EB8", "#A3C1E0", "#F3F4F6", "#E5A199", "#C0392B", "#7A1C15"],
    },
    "okabe_ito": {
        "code": "E",
        "tier": "candidate",
        "label": "Okabe-Ito × Paul Tol 色盲铁律 8 色",
        "cat8": ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#332288", "#7F7F7F"],
        "dark8": ["#3B9EFF", "#F28430", "#2BC49A", "#E097BF", "#F5B82E", "#7BCBF5", "#7868D6", "#A6A6A6"],
        "semantic": {
            "primary": "#0072B2",
            "accent": "#D55E00",
            "positive": "#009E73",
            "negative": "#D55E00",
            "highlight": "#E69F00",
            "secondary": "#CC79A7",
            "tertiary": "#56B4E9",
            "neutral": "#7F7F7F",
        },
        "seq": ["#F2F4F8", "#C6DBEF", "#6BAED6", "#2171B5", "#08519C", "#08306B"],
        "div": ["#0072B2", "#56B4E9", "#B3D9EE", "#F4F5F7", "#F2C19E", "#D55E00", "#8C3B00"],
    },
    "contrast_calm": {
        "code": "F",
        "tier": "candidate",
        "label": "撞色沉稳（普鲁士蓝 × 爱马仕橙 × 马尔斯绿）",
        "cat8": ["#003153", "#E8630A", "#01847F", "#B3392F", "#6966B6", "#F49227", "#3B9AD9", "#738598"],
        "dark8": ["#4DA3E0", "#FF8533", "#2BB5AE", "#DF5B50", "#918EE0", "#F7B04D", "#6BC0F5", "#9BB2C4"],
        "semantic": {
            "primary": "#003153",
            "accent": "#E8630A",
            "positive": "#01847F",
            "negative": "#B3392F",
            "highlight": "#F49227",
            "secondary": "#6966B6",
            "tertiary": "#3B9AD9",
            "neutral": "#738598",
        },
        "seq": ["#FAF8F4", "#D6E2EC", "#9CBAD2", "#5A89AE", "#235A84", "#003153"],
        "div": ["#003153", "#3E739B", "#9FC0D8", "#F4F2EF", "#FAC7B7", "#E8630A", "#B3392F"],
    },
}

PALETTE_ALIASES: Dict[str, str] = {
    "A": "contrast_vivid",
    "a": "contrast_vivid",
    "vivid": "contrast_vivid",
    "撞色鲜明": "contrast_vivid",
    "B": "editorial",
    "b": "editorial",
    "杂志陶青": "editorial",
    "C": "npg",
    "c": "npg",
    "nature": "npg",
    "D": "lancet",
    "d": "lancet",
    "E": "okabe_ito",
    "e": "okabe_ito",
    "okabe": "okabe_ito",
    "F": "contrast_calm",
    "f": "contrast_calm",
    "calm": "contrast_calm",
    "撞色沉稳": "contrast_calm",
}

CANVAS_SKINS: Dict[str, Dict[str, str]] = {
    "white": {
        "name": "white",
        "bg": "#FFFFFF",
        "panel": "#F7F8FA",
        "ink_primary": "#161B22",
        "ink_secondary": "#4B5563",
        "ink_muted": "#6B7280",
        "spine": "#22272E",
        "grid": "#E5E7EB",
        "ghost": "#D6D4CD",
        "band_warm": "#FAC7B7",
        "band_cool": "#D4DDF7",
    },
    "warm": {
        "name": "warm",
        "bg": "#FAF8F4",  # 玉色
        "panel": "#F2EEE6",
        "ink_primary": "#1D2120",
        "ink_secondary": "#545A58",
        "ink_muted": "#7C8280",
        "spine": "#2D3230",
        "grid": "#E5DDD7",  # 雾灰
        "ghost": "#D8C7B5",  # 浅卡其
        "band_warm": "#FAC7B7",
        "band_cool": "#D6E2EC",
    },
    "dark": {
        "name": "dark",
        "bg": "#1E1E24",
        "panel": "#262730",
        "ink_primary": "#F3EFE6",
        "ink_secondary": "#B8B4AC",
        "ink_muted": "#8B8B9A",
        "spine": "#C9C5BC",
        "grid": "#343644",
        "ghost": "#4B4E60",
        "band_warm": "#5C362C",
        "band_cool": "#283952",
    },
}

# Dual-encoding defaults for grayscale-safe publication plots
LINE_STYLES: List[Union[str, Tuple[int, Tuple[int, ...]]]] = [
    "-", "--", "-.", ":", (0, (5, 1.5, 1, 1.5)), (0, (3, 1, 1, 1, 1, 1)),
]
MARKERS: List[str] = ["o", "s", "^", "D", "v", "P", "X", "*"]
HATCHES: List[str] = ["", "///", "...", "\\\\\\", "xxx", "+++"]

# User-locked 4-Gradient Registry (2 primary + 2 secondary; single unified gradient per figure)
GRADIENT_REGISTRY: Dict[str, List[str]] = {
    "blue_teal":   ["#C5EAE5", "#76CBC2", "#2BA59D", "#0B7D9E", "#0A55B2", "#002EA6"],  # Primary 1: 蓝青渐变
    "pomegranate": ["#F9DFDC", "#EEBCB7", "#DF8B83", "#CC5D53", "#B3392F", "#841E17"],  # Primary 2: 石榴红
    "ink_gray":    ["#E8EAEE", "#C8CBD3", "#9CA1AD", "#6F7582", "#474C57", "#262930"],  # Secondary 1: 烟墨灰
    "forest_gold": ["#EEF0B8", "#C4D984", "#84BE78", "#429E78", "#197868", "#0A4F48"],  # Secondary 2: 绿黄渐变
}

GRADIENT_ALIASES: Dict[str, str] = {
    "G6": "blue_teal", "g6": "blue_teal", "蓝青": "blue_teal",
    "G5": "pomegranate", "g5": "pomegranate", "石榴红": "pomegranate",
    "ink": "ink_gray", "烟墨灰": "ink_gray",
    "G12": "forest_gold", "g12": "forest_gold", "绿黄": "forest_gold",
}

# Standard journal column widths (mm -> inches)
JOURNAL_WIDTHS_MM: Dict[str, Dict[str, float]] = {
    "nature": {"single": 89.0, "1.5col": 135.0, "double": 183.0},
    "science": {"single": 85.0, "1.5col": 120.0, "double": 178.0},
    "ieee": {"single": 88.9, "1.5col": 135.0, "double": 181.6},
    "cn_core": {"single": 80.0, "1.5col": 125.0, "double": 165.0},
}


def mm_to_in(mm: float) -> float:
    return mm / 25.4


def journal_figsize(
    journal: str = "nature",
    col: str = "double",
    height_ratio: float = 0.56,
    scale: float = 1.0,
) -> Tuple[float, float]:
    """Return (width_in, height_in) matched to top journal column specs."""
    spec = JOURNAL_WIDTHS_MM.get(journal, JOURNAL_WIDTHS_MM["nature"])
    w_mm = spec.get(col, spec["double"])
    w_in = mm_to_in(w_mm) * scale
    return (round(w_in, 2), round(w_in * height_ratio, 2))


# ---------------------------------------------------------------------------
# 2. Static-Weight CJK Font Resolution (Avoids Windows *-VF.ttf bold collapse)
# ---------------------------------------------------------------------------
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
_CJK_SERIF_CANDIDATES = ("SimSun", "Songti SC", "Source Han Serif SC", "Noto Serif CJK SC")
_EN_SANS_CANDIDATES = ("Arial", "Helvetica", "Segoe UI", "DejaVu Sans")
_EN_SERIF_CANDIDATES = ("Times New Roman", "Georgia", "DejaVu Serif")
_MONO_CANDIDATES = ("Consolas", "DejaVu Sans Mono")


def _font_has_static_bold(font_name: str) -> bool:
    entries = [f for f in fm.fontManager.ttflist if f.name == font_name]
    if not entries:
        return False
    non_vf = [f for f in entries if "-vf." not in f.fname.lower() and "variable" not in f.fname.lower()]
    return bool(non_vf)


def resolve_font_stacks(lang: str = "zh") -> Dict[str, List[str]]:
    available = {f.name for f in fm.fontManager.ttflist}
    cjk_sans = [f for f in _STATIC_CJK_CANDIDATES if f in available and _font_has_static_bold(f)]
    if not cjk_sans:
        cjk_sans = [f for f in _STATIC_CJK_CANDIDATES if f in available]
    if not cjk_sans:
        for f in ("DengXian", "SimSun"):
            if f in available:
                cjk_sans.append(f)
                break
    cjk_serif = [f for f in _CJK_SERIF_CANDIDATES if f in available]
    en_sans = [f for f in _EN_SANS_CANDIDATES if f in available]
    en_serif = [f for f in _EN_SERIF_CANDIDATES if f in available]
    mono = [f for f in _MONO_CANDIDATES if f in available]

    if lang == "zh":
        # CJK static-bold font MUST come first in Matplotlib to prevent tofu boxes on Chinese glyphs
        sans = list(dict.fromkeys(cjk_sans + en_sans + ["DejaVu Sans"]))
        serif = list(dict.fromkeys(cjk_serif + cjk_sans + en_serif + ["DejaVu Serif"]))
        mono_s = list(dict.fromkeys(mono + cjk_sans + ["DejaVu Sans Mono"]))
    else:
        sans = list(dict.fromkeys(en_sans + cjk_sans + ["DejaVu Sans"]))
        serif = list(dict.fromkeys(en_serif + cjk_serif + cjk_sans + ["DejaVu Serif"]))
        mono_s = list(dict.fromkeys(mono + cjk_sans + ["DejaVu Sans Mono"]))
    return {"sans": sans, "serif": serif, "mono": mono_s}


# ---------------------------------------------------------------------------
# 3. Context & Style Application
# ---------------------------------------------------------------------------
def resolve_palette_name(palette: str = "contrast_vivid") -> str:
    key = PALETTE_ALIASES.get(palette, palette)
    if key not in PALETTE_REGISTRY:
        raise ValueError(f"Unknown palette '{palette}'. Choose from {list(PALETTE_REGISTRY)}")
    return key


def get_viz_context(
    palette: str = "contrast_vivid",
    skin: str = "white",
) -> Dict:
    pkey = resolve_palette_name(palette)
    if skin not in CANVAS_SKINS:
        raise ValueError(f"Unknown skin '{skin}'. Choose from {list(CANVAS_SKINS)}")
    pdef = PALETTE_REGISTRY[pkey]
    tok = dict(CANVAS_SKINS[skin])
    colors = list(pdef["dark8"] if skin == "dark" else pdef["cat8"])
    sem = dict(pdef["semantic"])
    if skin == "dark":
        sem["primary"] = colors[0]
        sem["accent"] = colors[1]
        sem["positive"] = colors[2]
        sem["negative"] = colors[3]
        sem["secondary"] = colors[4]
        sem["highlight"] = colors[5]
    return {
        "palette": pkey,
        "palette_code": pdef["code"],
        "palette_label": pdef["label"],
        "skin": skin,
        "tokens": tok,
        "colors": colors,
        "semantic": sem,
        "seq_stops": list(pdef["seq"]),
        "div_stops": list(pdef["div"]),
        "seq_cmap": mcolors.LinearSegmentedColormap.from_list(f"{pkey}_seq", pdef["seq"], N=256),
        "div_cmap": mcolors.LinearSegmentedColormap.from_list(f"{pkey}_div", pdef["div"], N=256),
        "linestyles": list(LINE_STYLES),
        "markers": list(MARKERS),
        "hatches": list(HATCHES),
    }


def apply_sci_theme(
    palette: str = "contrast_vivid",
    *,
    skin: str = "white",
    lang: str = "zh",
    family: str = "sans",
    base_fontsize: float = 9.0,
) -> Dict:
    """Apply crisp Nature/SCI publication rcParams + static CJK bold fonts."""
    ctx = get_viz_context(palette=palette, skin=skin)
    tok = ctx["tokens"]
    stacks = resolve_font_stacks(lang=lang)
    mpl.rcdefaults()
    mpl.rcParams.update({
        "figure.facecolor": tok["bg"],
        "axes.facecolor": tok["bg"],
        "savefig.facecolor": tok["bg"],
        "axes.edgecolor": tok["spine"],
        "axes.linewidth": 0.85,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": False,
        "grid.color": tok["grid"],
        "grid.linewidth": 0.6,
        "grid.alpha": 0.85,
        "axes.prop_cycle": mpl.cycler(color=ctx["colors"]),
        "font.family": "serif" if family == "serif" else "sans-serif",
        "font.sans-serif": stacks["sans"],
        "font.serif": stacks["serif"],
        "font.monospace": stacks["mono"],
        "font.size": base_fontsize,
        "axes.titlesize": base_fontsize + 1.0,
        "axes.titleweight": "bold",
        "axes.titlepad": 7.0,
        "axes.labelsize": base_fontsize,
        "axes.labelcolor": tok["ink_primary"],
        "axes.labelpad": 4.5,
        "xtick.labelsize": base_fontsize - 0.8,
        "ytick.labelsize": base_fontsize - 0.8,
        "xtick.color": tok["ink_secondary"],
        "ytick.color": tok["ink_secondary"],
        "xtick.direction": "out",
        "ytick.direction": "out",
        "xtick.major.size": 3.5,
        "ytick.major.size": 3.5,
        "xtick.major.width": 0.8,
        "ytick.major.width": 0.8,
        "legend.frameon": False,
        "legend.fontsize": base_fontsize - 0.8,
        "legend.handlelength": 1.8,
        "legend.handletextpad": 0.5,
        "lines.linewidth": 1.6,
        "lines.markersize": 4.8,
        "text.color": tok["ink_primary"],
        "axes.unicode_minus": False,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        "mathtext.fontset": "dejavusans" if family != "serif" else "stix",
    })
    return ctx


# ---------------------------------------------------------------------------
# 4. Scientific Annotation & Layout Helpers
# ---------------------------------------------------------------------------
def style_sci_axes(
    ax: mpl.axes.Axes,
    ctx: Dict,
    *,
    grid_axis: Optional[str] = "y",
    despine: bool = True,
) -> None:
    tok = ctx["tokens"]
    if despine:
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
    for side in ("left", "bottom"):
        if side in ax.spines:
            ax.spines[side].set_color(tok["spine"])
            ax.spines[side].set_linewidth(0.85)
    ax.set_axisbelow(True)
    if grid_axis in ("x", "y", "both"):
        ax.grid(True, axis=grid_axis, color=tok["grid"], linewidth=0.6, linestyle="-", alpha=0.85)
    else:
        ax.grid(False)


def add_panel_label(
    ax: mpl.axes.Axes,
    label: str,
    ctx: Optional[Dict] = None,
    *,
    x: float = -0.14,
    y: float = 1.07,
    fontsize: float = 11.5,
) -> mtext.Text:
    """Add bold lowercase Nature-style panel tag (a, b, c, d) in axes fraction coords."""
    color = ctx["tokens"]["ink_primary"] if ctx else "#161B22"
    return ax.text(
        x, y, label,
        transform=ax.transAxes,
        fontsize=fontsize,
        fontweight="bold",
        color=color,
        va="bottom",
        ha="left",
    )


def apply_text_halo(
    texts: Sequence[mtext.Text],
    ctx: Dict,
    linewidth: float = 2.4,
) -> None:
    bg = ctx["tokens"]["bg"]
    for t in texts:
        t.set_path_effects([pe.withStroke(linewidth=linewidth, foreground=bg)])


def get_gradient_cmap(gradient: str = "blue_teal") -> mcolors.LinearSegmentedColormap:
    key = GRADIENT_ALIASES.get(gradient, gradient)
    if key not in GRADIENT_REGISTRY:
        raise ValueError(f"Unknown gradient '{gradient}'. Choose from {list(GRADIENT_REGISTRY)}")
    return mcolors.LinearSegmentedColormap.from_list(f"grad_{key}", GRADIENT_REGISTRY[key], N=256)


def sequential_bar_colors(
    values: Sequence[float],
    ctx: Optional[Dict] = None,
    *,
    gradient: Optional[str] = "blue_teal",
    low: float = 0.14,
    high: float = 0.98,
) -> List:
    """Map an ordered single-metric bar series to a monotonic gradient (larger -> deeper).
    Defaults to G6 'blue_teal' (Klein Blue -> Mars Teal); pass gradient=None to use active palette seq_cmap.
    """
    arr = np.asarray(values, dtype=float)
    if arr.size == 0:
        return []
    vmin, vmax = float(arr.min()), float(arr.max())
    if vmax <= vmin:
        fracs = np.full(arr.size, (low + high) / 2.0)
    else:
        fracs = low + (arr - vmin) / (vmax - vmin) * (high - low)
    cmap = get_gradient_cmap(gradient) if gradient else ctx["seq_cmap"]
    return [cmap(float(f)) for f in fracs]


def format_p_value(p: float, stars_only: bool = False) -> str:
    if p < 0.001:
        stars = "***"
        p_txt = "p < 0.001"
    elif p < 0.01:
        stars = "**"
        p_txt = f"p = {p:.3f}"
    elif p < 0.05:
        stars = "*"
        p_txt = f"p = {p:.3f}"
    else:
        stars = "ns"
        p_txt = f"p = {p:.2f}"
    return stars if stars_only else f"{stars} ({p_txt})"


def add_sig_bracket(
    ax: mpl.axes.Axes,
    x1: float,
    x2: float,
    y: float,
    h: float,
    text: str,
    ctx: Dict,
    fontsize: float = 8.0,
) -> None:
    """Draw a crisp publication significance bracket between x1 and x2 at height y."""
    ink = ctx["tokens"]["ink_primary"]
    ax.plot([x1, x1, x2, x2], [y, y + h, y + h, y], color=ink, lw=0.85, clip_on=False)
    ax.text(
        (x1 + x2) / 2.0,
        y + h + h * 0.22,
        text,
        ha="center",
        va="bottom",
        fontsize=fontsize,
        color=ink,
        clip_on=False,
    )


# ---------------------------------------------------------------------------
# 4.5 Pre-Plot Data Hygiene, Adaptive Sizing & Long-Tail Aggregation
# ---------------------------------------------------------------------------
def sanitize_dataframe(
    df,
    *,
    group_col: Optional[str] = None,
    value_cols: Optional[Sequence[str]] = None,
    drop_duplicates: bool = True,
    drop_constant: bool = True,
    missing_warn_thresh: float = 0.50,
) -> Tuple:
    """Clean common real-world dirty-table traps before plotting and return (clean_df, report).
    Handles:
      - Leading/trailing whitespace splitting categories ('方案B ' vs '方案B')
      - Comma-formatted numbers & string missing tokens ('1,234', 'N/A', '—', '缺失')
      - Exact duplicate rows
      - Zero-variance constant columns (which blow NaN crosses in correlation matrices)
      - High-missingness (>50%), extreme outliers (>5*IQR), heavy skew, and tiny groups (n<10)
    """
    import pandas as pd

    clean = df.copy()
    report: Dict = {
        "rows_in": int(len(df)),
        "duplicates_dropped": 0,
        "stripped_cols": [],
        "coerced_junk_counts": {},
        "dropped_constant_cols": [],
        "high_missing_cols": {},
        "extreme_outlier_cols": {},
        "skewed_cols": {},
        "tiny_groups": {},
        "warnings": [],
        "actions": [],
    }

    # 1. Strip whitespace on string/object columns
    for col in clean.columns:
        if pd.api.types.is_object_dtype(clean[col]) or pd.api.types.is_string_dtype(clean[col]):
            orig = clean[col].astype(str)
            stripped = orig.str.strip()
            if (orig != stripped).any():
                # Preserve true NaNs
                mask_na = clean[col].isna()
                clean[col] = stripped.mask(mask_na, np.nan)
                report["stripped_cols"].append(col)

    # 2. Coerce numeric value_cols (handles '1,234', 'N/A', '—', '缺失', '')
    if value_cols is not None:
        for col in value_cols:
            if col not in clean.columns:
                continue
            if not pd.api.types.is_numeric_dtype(clean[col]):
                pre_nonnull = int(clean[col].notna().sum())
                cleaned_str = clean[col].astype(str).str.replace(",", "", regex=False).str.strip()
                cleaned_str = cleaned_str.replace({"": np.nan, "nan": np.nan, "None": np.nan})
                num = pd.to_numeric(cleaned_str, errors="coerce")
                junk_cnt = max(0, pre_nonnull - int(num.notna().sum()))
                if junk_cnt > 0:
                    report["coerced_junk_counts"][col] = junk_cnt
                    report["warnings"].append(f"列 '{col}' 中 {junk_cnt} 个非数值脏文本已转为 NaN")
                clean[col] = num

    # 3. Drop exact duplicates
    if drop_duplicates:
        before = len(clean)
        clean = clean.drop_duplicates().reset_index(drop=True)
        dup = before - len(clean)
        if dup > 0:
            report["duplicates_dropped"] = int(dup)
            report["warnings"].append(f"已去除 {dup} 条完全重复记录")

    # 4. Inspect numeric columns for constant / high-missing / outliers / skew
    num_cols = [c for c in clean.columns if pd.api.types.is_numeric_dtype(clean[c])]
    for col in num_cols:
        s = clean[col]
        miss_rate = float(s.isna().mean()) if len(s) > 0 else 0.0
        if miss_rate > missing_warn_thresh:
            report["high_missing_cols"][col] = round(miss_rate, 3)
            report["warnings"].append(f"列 '{col}' 缺失率达 {miss_rate:.1%}（>{missing_warn_thresh:.0%}），相关性或均值不可靠")
            report["actions"].append(f"drop_or_flag_missing:{col}")

        valid = s.dropna().to_numpy(dtype=float)
        if valid.size == 0 or np.unique(valid).size <= 1:
            if drop_constant:
                clean = clean.drop(columns=[col])
                report["dropped_constant_cols"].append(col)
                report["warnings"].append(f"已剔除零方差常量列 '{col}'（避免相关矩阵产生全 NaN 行列）")
            continue

        if valid.size >= 8:
            q1, q3 = np.percentile(valid, [25, 75])
            iqr = float(q3 - q1)
            if iqr > 0:
                ext_mask = (valid < q1 - 5.0 * iqr) | (valid > q3 + 5.0 * iqr)
                n_ext = int(ext_mask.sum())
                if n_ext > 0:
                    report["extreme_outlier_cols"][col] = n_ext
                    report["warnings"].append(f"列 '{col}' 检出 {n_ext} 个极端离群值（>5×IQR），直接线性绘图会压扁主体")
                    report["actions"].append(f"robust_scale_or_callout:{col}")

            std = float(np.std(valid))
            if std > 0:
                skew = float(np.mean(((valid - np.mean(valid)) / std) ** 3))
                pos_span = (float(valid.max()) / float(valid.min())) if valid.min() > 0 else 1.0
                if abs(skew) > 2.5 or pos_span > 50.0:
                    report["skewed_cols"][col] = round(skew, 2)
                    report["actions"].append(f"use_log_or_spearman:{col}")

    # 5. Check tiny group counts
    if group_col and group_col in clean.columns:
        vc_cnts = clean[group_col].dropna().value_counts()
        for gname, cnt in vc_cnts.items():
            if int(cnt) < 10:
                report["tiny_groups"][str(gname)] = int(cnt)
        if report["tiny_groups"]:
            report["warnings"].append(f"存在小样本组（n<10）：{report['tiny_groups']}，建议叠加原始散点而非裸箱线/小提琴")

    report["rows_out"] = int(len(clean))
    return clean, report


def adaptive_figsize(
    n_items: int,
    *,
    base_width: float = 8.2,
    row_height: float = 0.27,
    min_height: float = 4.8,
    max_height: float = 13.5,
    overhead: float = 1.7,
) -> Tuple[float, float]:
    """Scale figure height dynamically with item count (for ranked bars, SHAP, UpSet, clustermaps)."""
    h = min(max(n_items * row_height + overhead, min_height), max_height)
    return (round(base_width, 2), round(h, 2))


def aggregate_long_tail(
    df,
    label_col: str,
    value_col: str,
    *,
    top_k: int = 15,
    min_share: float = 0.0,
    mode: str = "mean",
    cv_thresh: float = 0.45,
    span_ratio_thresh: float = 0.14,
    other_label: Optional[str] = None,
) -> Tuple:
    """Sort descending by value_col and collapse long-tail items beyond top_k / below min_share.
    - mode='mean' (DEFAULT for ranking/scores/SHAP): collapses tail into their MEAN so the
      '其他' bar stays cleanly at the bottom of the rank without distorting the scale, PROVIDED
      tail items are reasonably homogeneous (CV <= cv_thresh OR tail span <= span_ratio_thresh * max).
      If tail is NOT homogeneous, returns meta['recommended']=False so caller can use adaptive_figsize
      instead of misleadingly averaging heterogeneous items.
    - mode='sum' (for additive composition like Treemap / stacked share): sums tail into '其余 N 项合计'.
    Returns (result_df, meta_dict).
    """
    import pandas as pd

    ordered = df.sort_values(value_col, ascending=False).reset_index(drop=True)
    vals_all = ordered[value_col].to_numpy(dtype=float)
    total = float(np.abs(vals_all).sum()) or 1.0
    vmax = float(np.max(np.abs(vals_all))) if vals_all.size else 1.0

    keep_mask = np.arange(len(ordered)) < top_k
    if min_share > 0.0:
        keep_mask = keep_mask & ((np.abs(vals_all) / total) >= min_share)
    kept = ordered[keep_mask].copy()
    tail = ordered[~keep_mask]
    n_merged = int(len(tail))

    meta: Dict = {
        "n_merged": n_merged,
        "mode": mode,
        "tail_homogeneous": True,
        "recommended": True,
        "tail_mean": None,
        "tail_min": None,
        "tail_max": None,
        "tail_cv": None,
        "warning": None,
    }
    if n_merged <= 1:
        return ordered, {**meta, "n_merged": 0}

    tvals = tail[value_col].to_numpy(dtype=float)
    t_mean = float(np.mean(tvals))
    t_std = float(np.std(tvals))
    t_min, t_max = float(np.min(tvals)), float(np.max(tvals))
    t_cv = (t_std / abs(t_mean)) if abs(t_mean) > 1e-12 else 0.0
    span_ratio = (t_max - t_min) / max(vmax, 1e-12)
    homogeneous = (t_cv <= cv_thresh) or (span_ratio <= span_ratio_thresh)

    meta.update({
        "tail_mean": t_mean,
        "tail_min": t_min,
        "tail_max": t_max,
        "tail_cv": round(t_cv, 3),
        "tail_span_ratio": round(span_ratio, 3),
        "tail_homogeneous": homogeneous,
    })

    if mode == "mean":
        if not homogeneous:
            meta["recommended"] = False
            meta["warning"] = (
                f"尾部 {n_merged} 项内部差异较大（CV={t_cv:.2f}, 跨度占峰值 {span_ratio:.0%}），"
                f"不宜合并求均值，建议用 adaptive_figsize 拉高画布全量展示或分栏"
            )
            return ordered, meta
        lbl_tpl = other_label or "其余 {n} 项均值"
        agg_val = t_mean
    else:
        lbl_tpl = other_label or "其余 {n} 项合计"
        agg_val = float(np.sum(tvals))

    tail_row = {c: np.nan for c in ordered.columns}
    tail_row[label_col] = lbl_tpl.format(n=n_merged)
    tail_row[value_col] = agg_val
    kept = pd.concat([kept, pd.DataFrame([tail_row])], ignore_index=True)
    return kept, meta


# ---------------------------------------------------------------------------
# 5. Automated QA & Publication Export (300 DPI PNG + editable PDF/SVG + Grayscale)
# ---------------------------------------------------------------------------
def _bbox_overlap_frac(b1, b2, pad_px: float = 1.5) -> float:
    """Return intersection area divided by min(area1, area2) after slight edge inset."""
    ix0 = max(b1.x0 + pad_px, b2.x0 + pad_px)
    iy0 = max(b1.y0 + pad_px, b2.y0 + pad_px)
    ix1 = min(b1.x1 - pad_px, b2.x1 - pad_px)
    iy1 = min(b1.y1 - pad_px, b2.y1 - pad_px)
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    inter = (ix1 - ix0) * (iy1 - iy0)
    a1 = max((b1.x1 - b1.x0) * (b1.y1 - b1.y0), 1e-6)
    a2 = max((b2.x1 - b2.x0) * (b2.y1 - b2.y0), 1e-6)
    return inter / min(a1, a2)


def _poly_area_2d(pts: np.ndarray) -> float:
    if pts.shape[0] < 3:
        return 0.0
    x, y = pts[:, 0], pts[:, 1]
    return float(0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def _is_amber_highlight_rgb(rgb: Sequence[float]) -> bool:
    """Detect #E5A100 / #D99B26 / warm amber-gold highlight fills."""
    r, g, b = float(rgb[0]), float(rgb[1]), float(rgb[2])
    ref_ambers = (
        (0.898, 0.631, 0.000),  # #E5A100 (Palette A highlight)
        (0.851, 0.608, 0.149),  # #D99B26 (Palette B highlight)
        (0.902, 0.624, 0.000),  # #E69F00 (Palette E highlight)
        (0.831, 0.537, 0.039),  # #D4890A (Palette D highlight)
    )
    for ar, ag, ab in ref_ambers:
        if math.sqrt((r - ar) ** 2 + (g - ag) ** 2 + (b - ab) ** 2) < 0.16:
            return True
    h, s, v = mcolors.rgb_to_hsv((r, g, b))
    h_deg = h * 360.0
    return (35.0 <= h_deg <= 54.0) and (s >= 0.45) and (v >= 0.65)


_LOCKED_GRADIENT_SAMPLES: Optional[List[np.ndarray]] = None


def _get_locked_gradient_samples() -> List[np.ndarray]:
    global _LOCKED_GRADIENT_SAMPLES
    if _LOCKED_GRADIENT_SAMPLES is None:
        ts = np.linspace(0.0, 1.0, 64)
        bank: List[np.ndarray] = []
        for stops in GRADIENT_REGISTRY.values():
            cm = mcolors.LinearSegmentedColormap.from_list("_chk", stops, N=256)
            bank.append(cm(ts)[:, :3])
        for pdef in PALETTE_REGISTRY.values():
            cm = mcolors.LinearSegmentedColormap.from_list("_chk_seq", pdef["seq"], N=256)
            bank.append(cm(ts)[:, :3])
        _LOCKED_GRADIENT_SAMPLES = bank
    return _LOCKED_GRADIENT_SAMPLES


def _colors_fit_locked_gradient(rgbs: List[Tuple[float, float, float]], tol: float = 0.12) -> bool:
    arr = np.asarray(rgbs, dtype=float)  # (K, 3)
    for curve in _get_locked_gradient_samples():
        # Distance from each bar color to nearest point on this gradient curve
        diffs = arr[:, None, :] - curve[None, :, :]
        min_dists = np.sqrt(np.sum(diffs * diffs, axis=-1)).min(axis=1)
        if float(min_dists.max()) <= tol:
            return True
    return False


def _circular_hue_span_deg(rgbs: List[Tuple[float, float, float]]) -> float:
    hues = sorted(float(mcolors.rgb_to_hsv(c)[0]) * 360.0 for c in rgbs)
    if len(hues) <= 1:
        return 0.0
    gaps = [hues[i + 1] - hues[i] for i in range(len(hues) - 1)]
    gaps.append(360.0 - (hues[-1] - hues[0]))
    return 360.0 - max(gaps)


def audit_visual_aesthetics(fig: mpl.figure.Figure, renderer=None) -> List[str]:
    """Run non-destructive visual aesthetic guardrails (returns WARN messages only):
      1. NONZERO_BAR_BASELINE : all-positive bar/barh grounded at 0 with truncated axis baseline > 0
      2. LARGE_AMBER_FILL     : large PolyCollection filled with highlight amber (#E5A100 / #D99B26)
      3. RAINBOW_BAR_COLORS   : unstacked single-group bar/barh with >=4 rainbow hues outside locked gradients
    """
    warns: List[str] = []
    if renderer is None:
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()

    for ax in fig.axes:
        if not ax.get_visible() or getattr(ax, "name", "") == "polar":
            continue
        if ax.get_label() == "<colorbar>":
            continue

        # --- Check 1: Non-zero baseline on all-positive bar / barh ---
        bar_containers = [c for c in ax.containers if isinstance(c, mpl.container.BarContainer)]
        for orient in ("vertical", "horizontal"):
            oc = []
            for c in bar_containers:
                c_ori = getattr(c, "orientation", None)
                if c_ori == orient:
                    oc.append(c)
                elif c_ori is None and len(c.patches) > 0:
                    # Fallback heuristic when orientation is unset
                    ys0 = [abs(p.get_y()) for p in c.patches if p.get_visible()]
                    xs0 = [abs(p.get_x()) for p in c.patches if p.get_visible()]
                    if orient == "vertical" and ys0 and max(ys0) < 1e-6:
                        oc.append(c)
                    elif orient == "horizontal" and xs0 and max(xs0) < 1e-6:
                        oc.append(c)
            if not oc:
                continue

            has_neg = False
            has_grounded_pos = False
            for c in oc:
                bases = []
                extents = []
                for p in c.patches:
                    if not p.get_visible():
                        continue
                    if orient == "vertical":
                        b0, ext = float(p.get_y()), float(p.get_height())
                    else:
                        b0, ext = float(p.get_x()), float(p.get_width())
                    bases.append(b0)
                    extents.append(ext)
                    if ext < -1e-9 or (b0 < -1e-9 and b0 + ext < -1e-9):
                        has_neg = True
                if bases and max(abs(b0) for b0 in bases) <= 1e-6 and any(e > 1e-9 for e in extents):
                    has_grounded_pos = True

            if has_grounded_pos and not has_neg:
                lo, hi = sorted(ax.get_ylim() if orient == "vertical" else ax.get_xlim())
                axis_tag = "y" if orient == "vertical" else "x"
                if lo > 0.0 and lo / max(abs(hi), 1e-9) > 0.02:
                    warns.append(
                        f"NONZERO_BAR_BASELINE({axis_tag}): 绝对值柱状图非零截断（下限={lo:.4g} > 0）存在视觉夸大风险，"
                        "建议改画相对基线/Oracle 的超额差值柱（从 0 起）或改用点图/哑铃图"
                    )

        # --- Check 2: Large-area amber highlight fill (PolyCollection) ---
        try:
            ax_bb = ax.get_window_extent(renderer=renderer)
            ax_area = max(float(ax_bb.width * ax_bb.height), 1.0)
        except Exception:
            ax_bb, ax_area = None, 1.0

        if ax_bb is not None and ax_area > 100.0:
            amber_area = 0.0
            for coll in ax.collections:
                if not isinstance(coll, mpl.collections.PolyCollection) or not coll.get_visible():
                    continue
                fcs = coll.get_facecolor()
                if fcs is None or len(fcs) == 0:
                    continue
                alpha_override = coll.get_alpha()
                is_amber = False
                for fc in fcs:
                    a_val = float(alpha_override) if alpha_override is not None else float(fc[3])
                    if a_val >= 0.14 and _is_amber_highlight_rgb(fc[:3]):
                        is_amber = True
                        break
                if not is_amber:
                    continue
                trans = coll.get_transform()
                for path in coll.get_paths():
                    verts = path.vertices
                    if verts is None or len(verts) < 3:
                        continue
                    disp = trans.transform(verts)
                    disp = np.column_stack([
                        np.clip(disp[:, 0], ax_bb.x0, ax_bb.x1),
                        np.clip(disp[:, 1], ax_bb.y0, ax_bb.y1),
                    ])
                    amber_area += _poly_area_2d(disp)
            amber_frac = amber_area / ax_area
            if amber_frac >= 0.12:
                warns.append(
                    f"LARGE_AMBER_FILL: 检测到约 {amber_frac:.0%} 坐标区面积使用琥珀黄填充（#E5A100/#D99B26 系）；"
                    "highlight 琥珀黄仅限点缀，大面积填充请改用 T3 浅灰蓝剪影或主色实色+白边"
                )

        # --- Check 3: Rainbow categorical colors on unstacked single-group bar/barh ---
        candidate_patches = []
        if len(bar_containers) == 1 and len(bar_containers[0].patches) >= 4:
            candidate_patches = [p for p in bar_containers[0].patches if p.get_visible()]
        elif len(bar_containers) >= 4 and all(len(c.patches) == 1 for c in bar_containers):
            # Loop-drawn single-bar containers at distinct grounded positions (not stacked)
            single_ps = [c.patches[0] for c in bar_containers if c.patches[0].get_visible()]
            ori0 = getattr(bar_containers[0], "orientation", "vertical")
            bases = [abs(p.get_y() if ori0 == "vertical" else p.get_x()) for p in single_ps]
            pos_keys = [round(p.get_x() if ori0 == "vertical" else p.get_y(), 3) for p in single_ps]
            if bases and max(bases) <= 1e-6 and len(set(pos_keys)) == len(single_ps):
                candidate_patches = single_ps

        if len(candidate_patches) >= 4:
            ori = getattr(bar_containers[0], "orientation", "vertical")
            exts = [float(p.get_height() if ori == "vertical" else p.get_width()) for p in candidate_patches]
            # Skip bidirectional diverging bars (both positive and negative bars)
            if not (any(e > 1e-9 for e in exts) and any(e < -1e-9 for e in exts)):
                distinct_rgbs: List[Tuple[float, float, float]] = []
                for p in candidate_patches:
                    fc = p.get_facecolor()
                    if fc is None or len(fc) < 4 or float(fc[3]) < 0.05:
                        continue
                    rgb = (float(fc[0]), float(fc[1]), float(fc[2]))
                    _, s, v = mcolors.rgb_to_hsv(rgb)
                    if s < 0.16 or v < 0.12:
                        continue
                    if all(
                        math.sqrt((rgb[0] - d[0]) ** 2 + (rgb[1] - d[1]) ** 2 + (rgb[2] - d[2]) ** 2) >= 0.10
                        for d in distinct_rgbs
                    ):
                        distinct_rgbs.append(rgb)
                if (
                    len(distinct_rgbs) >= 4
                    and not _colors_fit_locked_gradient(distinct_rgbs)
                    and _circular_hue_span_deg(distinct_rgbs) > 65.0
                ):
                    warns.append(
                        f"RAINBOW_BAR_COLORS: 同组无堆叠柱状图使用了 {len(distinct_rgbs)} 种高区分度杂色且不属于 4 套锁定渐变；"
                        "排序/消融柱状图应改用 sequential_bar_colors 单向渐变（blue_teal/pomegranate/ink_gray/forest_gold）"
                    )

    return warns


def _is_glyph_issue(msg: str) -> bool:
    """Return True only for real missing-glyph / tofu issues, ignoring benign Linux weight fallbacks."""
    low = msg.lower()
    if "findfont:" in low and "falling back" in low:
        return False
    return (
        ("missing from font" in low)
        or ("does not have a glyph" in low)
        or ("substituting with a dummy symbol" in low)
        or ("glyph" in low and "missing" in low)
    )


def audit_figure(
    fig: mpl.figure.Figure,
    *,
    tight_bbox: bool = True,
    check_text_overlap: bool = True,
    overlap_frac: float = 0.14,
    check_aesthetics: bool = True,
) -> Dict:
    """Run automated layout, glyph & visual-aesthetic QA:
      - FAIL: missing font glyphs (tofu boxes)
      - WARN: free-text pairwise collisions (TEXT_OVERLAP), adjacent in-range tick overlap,
              canvas clipping (skipped for margin labels when tight_bbox=True),
              and 3 visual guardrails (NONZERO_BAR_BASELINE, LARGE_AMBER_FILL, RAINBOW_BAR_COLORS).
    """
    issues: List[str] = []
    warnings_list: List[str] = []

    log_records: List[str] = []

    class _Cap(logging.Handler):
        def emit(self, record):
            log_records.append(self.format(record))

    cap = _Cap()
    mpl_logger = logging.getLogger("matplotlib")
    mpl_logger.addHandler(cap)
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            fig.canvas.draw()
            for w in caught:
                msg = str(w.message)
                if _is_glyph_issue(msg):
                    issues.append(f"MISSING_GLYPH: {msg}")
    finally:
        mpl_logger.removeHandler(cap)

    for rec in log_records:
        if _is_glyph_issue(rec):
            issues.append(f"MISSING_GLYPH_LOG: {rec}")

    renderer = fig.canvas.get_renderer()
    fig_bbox = fig.get_window_extent(renderer=renderer)
    pad = 4.0

    # Collect tick IDs so we don't double-check them as free text
    tick_ids = {
        id(tl)
        for ax in fig.axes
        for tl in (*ax.get_xticklabels(), *ax.get_yticklabels())
    }

    # 1. Clipping check (only meaningful when NOT exporting with bbox_inches='tight')
    if not tight_bbox:
        for txt in fig.findobj(mtext.Text):
            if id(txt) in tick_ids or not txt.get_visible() or not txt.get_text().strip():
                continue
            try:
                bb = txt.get_window_extent(renderer=renderer)
            except Exception:
                continue
            if bb.width <= 0 or bb.height <= 0:
                continue
            if (
                bb.x0 < fig_bbox.x0 - pad
                or bb.x1 > fig_bbox.x1 + pad
                or bb.y0 < fig_bbox.y0 - pad
                or bb.y1 > fig_bbox.y1 + pad
            ):
                warnings_list.append(f"CLIPPED_TEXT: '{txt.get_text().strip()[:32]}'")

    # 2. In-range adjacent tick overlap check
    for ax in fig.axes:
        if not ax.get_visible() or getattr(ax, "name", "") == "polar":
            continue
        xlo, xhi = sorted(ax.get_xlim())
        ylo, yhi = sorted(ax.get_ylim())
        for axis_name, ticks, locs, lo, hi in (
            ("x", ax.get_xticklabels(), ax.get_xticks(), xlo, xhi),
            ("y", ax.get_yticklabels(), ax.get_yticks(), ylo, yhi),
        ):
            bbs = []
            for t, loc in zip(ticks, locs):
                if not t.get_visible() or not t.get_text().strip():
                    continue
                if loc < lo - 1e-6 or loc > hi + 1e-6:
                    continue
                try:
                    bb = t.get_window_extent(renderer=renderer)
                    if bb.width > 0 and bb.height > 0:
                        bbs.append((t.get_text().strip(), bb))
                except Exception:
                    pass
            if len(bbs) >= 2:
                bbs.sort(key=lambda item: item[1].x0 if axis_name == "x" else item[1].y0)
                for i in range(len(bbs) - 1):
                    if _bbox_overlap_frac(bbs[i][1], bbs[i + 1][1], pad_px=1.0) > 0.08:
                        warnings_list.append(f"TICK_OVERLAP({axis_name}): '{bbs[i][0]}' vs '{bbs[i+1][0]}'")
                        break

    # 3. Free-text pairwise collision check (catches crowded bars, spaghetti labels, dense networks, treemaps)
    if check_text_overlap:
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
        n_free = len(free_boxes)
        for i in range(n_free):
            lbl1, b1 = free_boxes[i]
            for j in range(i + 1, n_free):
                lbl2, b2 = free_boxes[j]
                if _bbox_overlap_frac(b1, b2, pad_px=1.5) >= overlap_frac:
                    overlaps.append(f"'{lbl1}' vs '{lbl2}'")
        if overlaps:
            sample = "; ".join(overlaps[:5])
            extra = f" (+{len(overlaps) - 5} more)" if len(overlaps) > 5 else ""
            warnings_list.append(f"TEXT_OVERLAP({len(overlaps)}): {sample}{extra}")

    # 4. Non-destructive visual aesthetic guardrails
    if check_aesthetics:
        warnings_list.extend(audit_visual_aesthetics(fig, renderer=renderer))

    status = "FAIL" if issues else ("WARN" if warnings_list else "PASS")
    return {"status": status, "issues": issues, "warnings": warnings_list}


def save_pub_fig(
    fig: mpl.figure.Figure,
    out_stem: Union[str, Path],
    *,
    formats: Sequence[str] = ("png", "pdf"),
    dpi: int = 300,
    transparent: bool = False,
    grayscale_preview: bool = False,
    run_qa: bool = True,
    ctx: Optional[Dict] = None,
) -> Dict:
    """Audit and export publication figure to PNG/PDF/SVG (+ optional grayscale QA copy)."""
    stem = Path(out_stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    qa = audit_figure(fig, tight_bbox=True) if run_qa else {"status": "SKIPPED", "issues": [], "warnings": []}

    bg = ctx["tokens"]["bg"] if ctx else fig.get_facecolor()
    files: Dict[str, str] = {}
    for fmt in formats:
        ext = fmt.lower().lstrip(".")
        target = stem.with_suffix(f".{ext}")
        fig.savefig(
            target,
            dpi=dpi,
            facecolor="none" if transparent else bg,
            edgecolor="none",
            transparent=transparent,
            bbox_inches="tight",
            pad_inches=0.08,
        )
        files[ext] = str(target)

    if grayscale_preview and "png" in files:
        gray_path = stem.parent / f"{stem.name}_grayscale.png"
        Image.open(files["png"]).convert("L").save(gray_path)
        files["grayscale"] = str(gray_path)

    return {"files": files, "qa": qa}
