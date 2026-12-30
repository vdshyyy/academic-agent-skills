#!/usr/bin/env python3
"""
nf2_chord_diagram.py — Pure-Matplotlib Publication Chord Diagram (Zero pyCirclize dependency).
Outer circular sectors with flow-proportional arcs, non-inverted radial labels, and smooth quadratic Bezier chords.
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

PALETTE = "contrast_vivid"
SKIN = "white"


def draw_chord(ax, a0: float, a1: float, b0: float, b1: float, r_in: float, color, alpha: float = 0.48):
    """Draw a smooth Bezier chord connecting arc [a0, a1] to arc [b0, b1] on circle of radius r_in."""
    def arc_pts(t0, t1, n=18):
        ts = np.linspace(t0, t1, n)
        return [(r_in * np.cos(t), r_in * np.sin(t)) for t in ts]

    p_a = arc_pts(a0, a1, 16)
    p_b = arc_pts(b0, b1, 16)
    verts = [p_a[0]]
    codes = [MplPath.MOVETO]
    for pt in p_a[1:]:
        verts.append(pt)
        codes.append(MplPath.LINETO)
    # Quadratic Bezier toward origin from a1 -> b0
    verts.extend([(0.0, 0.0), p_b[0]])
    codes.extend([MplPath.CURVE3, MplPath.CURVE3])
    for pt in p_b[1:]:
        verts.append(pt)
        codes.append(MplPath.LINETO)
    # Quadratic Bezier back from b1 -> a0
    verts.extend([(0.0, 0.0), p_a[0]])
    codes.extend([MplPath.CURVE3, MplPath.CURVE3])
    ax.add_patch(mpatches.PathPatch(MplPath(verts, codes), facecolor=color, edgecolor="white", lw=0.35, alpha=alpha, zorder=2))


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=9.0)
    C = ctx["colors"]
    tok = ctx["tokens"]

    labels = ["京津冀", "长三角", "珠三角", "成渝圈", "长江中游", "中原群"]
    # Symmetric/directed interaction matrix (rows = origin, cols = destination)
    mat = np.array([
        [ 0, 28, 16,  9, 11, 15],
        [24,  0, 32, 18, 22, 14],
        [15, 30,  0, 14, 16,  8],
        [ 8, 16, 13,  0, 19,  7],
        [10, 21, 15, 17,  0, 12],
        [14, 13,  7,  6, 11,  0],
    ], dtype=float)
    n = len(labels)
    # Total flow per sector (out + in)
    totals = mat.sum(axis=1) + mat.sum(axis=0)
    grand = totals.sum()

    gap_rad = np.deg2rad(4.2)
    usable_rad = 2 * np.pi - n * gap_rad
    r_in, r_out = 0.86, 0.96

    fig, ax = plt.subplots(figsize=vc.journal_figsize("nature", "1.5col", height_ratio=0.95, scale=1.24))
    ax.set_aspect("equal")
    ax.axis("off")

    # Compute sector angular spans starting at top (90 deg) going clockwise
    cur_ang = np.pi / 2.0
    spans = []
    for i in range(n):
        span = usable_rad * (totals[i] / grand)
        a_start = cur_ang - span
        a_end = cur_ang
        spans.append((a_start, a_end))
        cur_ang = a_start - gap_rad

        # Draw outer ring sector
        wedge = mpatches.Wedge(
            (0, 0), r_out, np.degrees(a_start), np.degrees(a_end),
            width=r_out - r_in, facecolor=C[i % len(C)], edgecolor="white", lw=1.0, zorder=4,
        )
        ax.add_patch(wedge)

        # Clean non-inverted outer label
        mid = 0.5 * (a_start + a_end)
        lx, ly = (r_out + 0.08) * np.cos(mid), (r_out + 0.08) * np.sin(mid)
        ha = "left" if np.cos(mid) >= 0 else "right"
        va = "bottom" if np.sin(mid) > 0.35 else ("top" if np.sin(mid) < -0.35 else "center")
        ax.text(
            lx, ly, f"{labels[i]}\n({int(totals[i])})",
            ha=ha, va=va, fontsize=8.4, fontweight="bold", color=C[i % len(C)], zorder=6,
        )

    # Track angular cursor inside each sector for smooth non-overlapping chords
    cursors = [s[0] for s in spans]
    # Draw undirected/merged pairwise chords (i < j) colored by the dominant contributor
    pairs = []
    for i in range(n):
        for j in range(i + 1, n):
            w_ij = mat[i, j]
            w_ji = mat[j, i]
            if w_ij + w_ji <= 0:
                continue
            pairs.append((w_ij + w_ji, i, j, w_ij, w_ji))

    # Allocate slots sequentially around each sector
    slot_a = {}
    for _, i, j, w_ij, w_ji in sorted(pairs, key=lambda z: (z[1], z[2])):
        w_tot = w_ij + w_ji
        da_i = (spans[i][1] - spans[i][0]) * (w_tot / totals[i])
        da_j = (spans[j][1] - spans[j][0]) * (w_tot / totals[j])
        i0, i1 = cursors[i], cursors[i] + da_i
        j0, j1 = cursors[j], cursors[j] + da_j
        cursors[i] = i1
        cursors[j] = j1
        slot_a[(i, j)] = (w_tot, i0, i1, j0, j1, C[i] if w_ij >= w_ji else C[j])

    # Draw thinner chords first, strongest chords on top
    for (i, j), (w_tot, i0, i1, j0, j1, col) in sorted(slot_a.items(), key=lambda kv: kv[1][0]):
        alpha = 0.56 if w_tot >= 40 else 0.34
        draw_chord(ax, i0, i1, j0, j1, r_in - 0.012, color=col, alpha=alpha)

    ax.set_xlim(-1.38, 1.38)
    ax.set_ylim(-1.30, 1.30)

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "nf2_chord_diagram"
    print(build_figure(out))
