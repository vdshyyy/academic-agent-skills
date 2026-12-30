#!/usr/bin/env python3
"""
nf1_sankey_alluvial.py — Pure-Matplotlib Multi-Stage Sankey / Alluvial Flow Diagram.
Smooth cubic Bezier ribbons with exact flow conservation, node percentage labels, and stage headers.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.patches as mpatches
from matplotlib.path import Path as MplPath
import matplotlib.pyplot as plt
import numpy as np
import viz_core as vc

PALETTE = "contrast_vivid"  # A 撞色鲜明
SKIN = "white"


def draw_ribbon(ax, x0: float, y0_bot: float, y0_top: float, x1: float, y1_bot: float, y1_top: float, color, alpha: float = 0.38):
    xm = 0.5 * (x0 + x1)
    verts = [
        (x0, y0_top), (xm, y0_top), (xm, y1_top), (x1, y1_top),
        (x1, y1_bot), (xm, y1_bot), (xm, y0_bot), (x0, y0_bot),
        (x0, y0_top),
    ]
    codes = [
        MplPath.MOVETO, MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4,
        MplPath.LINETO, MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4,
        MplPath.CLOSEPOLY,
    ]
    ax.add_patch(mpatches.PathPatch(MplPath(verts, codes), facecolor=color, edgecolor="none", alpha=alpha, zorder=2))


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.8)
    C = ctx["colors"]
    tok = ctx["tokens"]

    # 3-stage flow dataset (total = 100 units)
    stages = ["一次能源供给", "转换与输配环节", "终端用能部门"]
    stage_nodes = [
        ["风光绿电", "水电核电", "天然气", "传统煤炭"],
        ["电网直供", "储能调峰", "工业热电"],
        ["高端制造", "商业建筑", "交通物流", "居民生活"],
    ]
    flows_01 = [
        ("风光绿电", "电网直供", 22), ("风光绿电", "储能调峰", 12),
        ("水电核电", "电网直供", 18), ("水电核电", "储能调峰", 4),
        ("天然气",   "电网直供", 6),  ("天然气",   "工业热电", 12),
        ("传统煤炭", "电网直供", 8),  ("传统煤炭", "工业热电", 18),
    ]
    flows_12 = [
        ("电网直供", "高端制造", 24), ("电网直供", "商业建筑", 14), ("电网直供", "居民生活", 16),
        ("储能调峰", "高端制造", 6),  ("储能调峰", "交通物流", 10),
        ("工业热电", "高端制造", 16), ("工业热电", "商业建筑", 8),  ("工业热电", "交通物流", 6),
    ]

    # Compute node totals per stage
    node_totals = {}
    for nm in stage_nodes[0]:
        node_totals[nm] = sum(v for s, t, v in flows_01 if s == nm)
    for nm in stage_nodes[1]:
        node_totals[nm] = sum(v for s, t, v in flows_01 if t == nm)
    for nm in stage_nodes[2]:
        node_totals[nm] = sum(v for s, t, v in flows_12 if t == nm)
    grand_total = sum(node_totals[nm] for nm in stage_nodes[0])

    # Assign harmonious colors (stage 0 gets primary palette; stage 1/2 inherit clean palette accents)
    node_colors = {
        "风光绿电": C[0], "水电核电": C[2], "天然气": C[4], "传统煤炭": tok["ink_muted"],
        "电网直供": C[0], "储能调峰": C[2], "工业热电": C[1],
        "高端制造": C[0], "商业建筑": C[2], "交通物流": C[1], "居民生活": C[4],
    }

    fig, ax = plt.subplots(figsize=vc.journal_figsize("nature", "double", height_ratio=0.52, scale=1.22))
    ax.axis("off")

    x_cols = [1.8, 5.2, 8.6]
    bar_w = 0.28
    gap = 6.5  # vertical gap in data units

    # Layout boxes top-down so all 3 stages center vertically
    boxes = {}  # name -> (x_left, y_bot, y_top)
    max_h = 0.0
    stage_heights = []
    for nodes in stage_nodes:
        h = sum(node_totals[nm] for nm in nodes) + gap * (len(nodes) - 1)
        stage_heights.append(h)
        max_h = max(max_h, h)

    for si, (x_c, nodes, h_tot) in enumerate(zip(x_cols, stage_nodes, stage_heights)):
        y_cur = max_h - (max_h - h_tot) / 2.0
        for nm in nodes:
            v = node_totals[nm]
            y_bot = y_cur - v
            boxes[nm] = (x_c, y_bot, y_cur)
            ax.add_patch(mpatches.FancyBboxPatch(
                (x_c, y_bot), bar_w, v,
                boxstyle="round,pad=0.0,rounding_size=0.06",
                facecolor=node_colors[nm], edgecolor="white", lw=0.8, zorder=4,
            ))
            pct = v / grand_total * 100
            y_mid = 0.5 * (y_bot + y_cur)
            if si == 0:
                ax.text(x_c - 0.16, y_mid, f"{nm}\n{v} ({pct:.0f}%)", ha="right", va="center", fontsize=8.0, fontweight="bold", color=tok["ink_primary"], zorder=5)
            elif si == 2:
                ax.text(x_c + bar_w + 0.16, y_mid, f"{nm}\n{v} ({pct:.0f}%)", ha="left", va="center", fontsize=8.0, fontweight="bold", color=tok["ink_primary"], zorder=5)
            else:
                t = ax.text(x_c + bar_w / 2, y_mid, f"{nm}\n{pct:.0f}%", ha="center", va="center", fontsize=7.8, fontweight="bold", color=tok["ink_primary"], zorder=6)
                vc.apply_text_halo([t], ctx, linewidth=2.6)
            y_cur = y_bot - gap

        # Stage top header
        ax.text(x_c + bar_w / 2, max_h + 7.5, stages[si], ha="center", va="bottom", fontsize=9.2, fontweight="bold", color=tok["ink_primary"])

    # Track outgoing & incoming vertical cursors (top-down)
    out_cur = {nm: boxes[nm][2] for nm in boxes}
    in_cur = {nm: boxes[nm][2] for nm in boxes}

    for flow_list in (flows_01, flows_12):
        for src, dst, val in flow_list:
            x0 = boxes[src][0] + bar_w
            x1 = boxes[dst][0]
            y0_top = out_cur[src]
            y0_bot = y0_top - val
            out_cur[src] = y0_bot

            y1_top = in_cur[dst]
            y1_bot = y1_top - val
            in_cur[dst] = y1_bot

            alpha = 0.42 if val >= 15 else 0.28
            draw_ribbon(ax, x0, y0_bot, y0_top, x1, y1_bot, y1_top, color=node_colors[src], alpha=alpha)

    ax.set_xlim(-0.2, 10.9)
    ax.set_ylim(-5.0, max_h + 15.5)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "nf1_sankey_alluvial"
    print(build_figure(out))
