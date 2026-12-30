#!/usr/bin/env python3
"""
nf4_community_network.py — Co-Occurrence / Association Community Network (NetworkX + Matplotlib).
Community-colored nodes with soft cluster hulls, degree-scaled sizes, curved weighted edges, and haloed labels.
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT.parent / "viz-shared"))

import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
from scipy.spatial import ConvexHull
import viz_core as vc

PALETTE = "contrast_vivid"
SKIN = "white"


def build_figure(out_stem: Path) -> dict:
    ctx = vc.apply_sci_theme(palette=PALETTE, skin=SKIN, lang="zh", base_fontsize=8.8)
    C = ctx["colors"]
    tok = ctx["tokens"]
    rng = np.random.default_rng(2026)

    communities = {
        0: ("绿色转型模块", ["光伏风电", "储能系统", "智能微网", "碳交易", "能效优化", "绿氢制备"]),
        1: ("数字智能模块", ["大模型", "边缘计算", "工业互联", "数字孪生", "预测维护", "算力调度"]),
        2: ("政策金融模块", ["绿色信贷", "碳税机制", "ESG评级", "财政补贴", "绿色债券"]),
    }

    G = nx.Graph()
    node_comm = {}
    for cid, (_cname, members) in communities.items():
        for nm in members:
            G.add_node(nm, community=cid)
            node_comm[nm] = cid
        # Dense intra-community links
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                if rng.random() < 0.72:
                    G.add_edge(members[i], members[j], weight=float(rng.uniform(0.45, 0.95)))

    # Sparse cross-community bridge links
    bridges = [
        ("智能微网", "数字孪生", 0.82), ("能效优化", "预测维护", 0.76),
        ("光伏风电", "算力调度", 0.64), ("碳交易", "碳税机制", 0.88),
        ("光伏风电", "绿色信贷", 0.72), ("数字孪生", "ESG评级", 0.58),
        ("储能系统", "绿色债券", 0.62), ("工业互联", "绿色信贷", 0.50),
    ]
    for u, v, w in bridges:
        G.add_edge(u, v, weight=w)

    # Community-seeded spring layout + minimum-separation relaxation for crisp non-overlapping clusters
    init_pos = {}
    centers = {0: (-1.25, 0.60), 1: (1.25, 0.60), 2: (0.0, -1.25)}
    for nm, cid in node_comm.items():
        cx, cy = centers[cid]
        init_pos[nm] = np.array([cx + rng.normal(0, 0.36), cy + rng.normal(0, 0.36)])
    pos = nx.spring_layout(G, pos=init_pos, k=0.72, iterations=70, seed=42, weight="weight")
    names = list(G.nodes())
    for _ in range(30):
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                u, v = names[i], names[j]
                diff = pos[u] - pos[v]
                dist = float(np.hypot(diff[0], diff[1]))
                min_dist = 0.44 if node_comm[u] == node_comm[v] else 0.52
                if dist < min_dist:
                    unit = diff / max(dist, 1e-6)
                    push = 0.5 * (min_dist - dist) * unit
                    pos[u] = pos[u] + push
                    pos[v] = pos[v] - push

    fig, ax = plt.subplots(figsize=vc.journal_figsize("nature", "double", height_ratio=0.64, scale=1.18))
    ax.axis("off")

    # Soft translucent community hulls
    comm_centroids = {}
    for cid, (cname, members) in communities.items():
        pts = np.array([pos[m] for m in members])
        comm_centroids[cid] = pts.mean(axis=0)
        if len(pts) >= 3:
            hull = ConvexHull(pts)
            hpts = pts[hull.vertices]
            centroid = hpts.mean(axis=0)
            # Expand polygon outward slightly for comfortable padding
            padded = centroid + (hpts - centroid) * 1.24
            poly = mpatches.Polygon(padded, closed=True, facecolor=C[cid], edgecolor=C[cid], alpha=0.08, lw=1.0, ls="--", zorder=1)
            ax.add_patch(poly)

    # Draw curved edges (intra-community tinted by community color; bridges in neutral ink)
    for u, v, d in G.edges(data=True):
        x1, y1 = pos[u]
        x2, y2 = pos[v]
        w = d["weight"]
        same_c = node_comm[u] == node_comm[v]
        ecol = C[node_comm[u]] if same_c else tok["ink_muted"]
        alpha = 0.35 + 0.35 * w if same_c else 0.45
        lw = 0.6 + 2.2 * w
        patch = mpatches.FancyArrowPatch(
            (x1, y1), (x2, y2),
            connectionstyle="arc3,rad=0.10",
            arrowstyle="-", color=ecol, lw=lw, alpha=alpha, zorder=2,
        )
        ax.add_patch(patch)

    # Draw degree-scaled nodes + collision-aware labeling (auto hub-only when N > 25)
    w_deg = dict(G.degree(weight="weight"))
    max_d = max(w_deg.values())
    if len(names) > 25:
        label_set = set()
        for cid, (_cname, members) in communities.items():
            top_hubs = sorted(members, key=lambda m: w_deg.get(m, 0.0), reverse=True)[:4]
            label_set.update(top_hubs)
    else:
        label_set = set(names)
    all_pts = np.array([pos[m] for m in names])
    span_x = max(all_pts[:, 0].max() - all_pts[:, 0].min(), 1e-3)
    span_y = max(all_pts[:, 1].max() - all_pts[:, 1].min(), 1e-3)
    placed_labels: list[np.ndarray] = []
    texts = []
    for nm in names:
        cid = node_comm[nm]
        x, y = pos[nm]
        sz = 140 + 420 * (w_deg[nm] / max_d)
        ax.scatter([x], [y], s=sz, color=C[cid], edgecolors="white", lw=1.3, zorder=4)
        if nm not in label_set:
            continue

        # Evaluate candidate anchors (below, above, right, left) maximizing clearance to other nodes & labels
        dy = 0.048 * span_y
        dx = 0.040 * span_x
        cands = [
            (x, y - dy, "center", "top", 0.02),
            (x, y + dy, "center", "bottom", 0.02),
            (x + dx, y, "left", "center", 0.00),
            (x - dx, y, "right", "center", 0.00),
        ]
        other_nodes = np.array([pos[m] for m in names if m != nm])
        cx, cy = comm_centroids[cid]
        best = cands[0]
        best_score = -1e9
        for lx, ly, ha, va, bias in cands:
            d_nodes = np.min(np.hypot((other_nodes[:, 0] - lx) / span_x, (other_nodes[:, 1] - ly) / span_y))
            d_lbls = min(
                (np.hypot((p[0] - lx) / span_x, (p[1] - ly) / span_y) for p in placed_labels),
                default=0.30,
            )
            outward = np.hypot((lx - cx) / span_x, (ly - cy) / span_y) * 0.08
            score = min(d_nodes, d_lbls * 0.92) + outward + bias
            if score > best_score:
                best_score = score
                best = (lx, ly, ha, va, bias)

        lx, ly, ha, va, _ = best
        placed_labels.append(np.array([lx, ly]))
        t = ax.text(
            lx, ly, nm, ha=ha, va=va, fontsize=7.9,
            fontweight="bold" if w_deg[nm] > max_d * 0.72 else "normal",
            color=tok["ink_primary"], zorder=6,
        )
        texts.append(t)
    vc.apply_text_halo(texts, ctx, linewidth=2.5)

    # Auto-pad limits cleanly (extra upper-left headroom for legend clearance)
    all_xy = np.array(list(pos.values()))
    pad_x = (all_xy[:, 0].max() - all_xy[:, 0].min()) * 0.17
    pad_y = (all_xy[:, 1].max() - all_xy[:, 1].min()) * 0.18
    ax.set_xlim(all_xy[:, 0].min() - pad_x * 1.35, all_xy[:, 0].max() + pad_x)
    ax.set_ylim(all_xy[:, 1].min() - pad_y, all_xy[:, 1].max() + pad_y * 1.75)

    # Community & node-size legend
    leg_comm = [mpatches.Patch(facecolor=C[cid], label=f"{cname} ({len(m)}节点)") for cid, (cname, m) in communities.items()]
    ax.legend(handles=leg_comm, loc="upper left", frameon=False, fontsize=8.0, title="网络社区模块", title_fontsize=8.4)
    ax.text(0.99, 0.02, "节点大小映射加权度中心性 · 边宽映射共现强度", transform=ax.transAxes, ha="right", va="bottom", fontsize=7.6, color=tok["ink_secondary"])

    report = vc.save_pub_fig(fig, out_stem, formats=("png", "pdf"), dpi=300, ctx=ctx)
    plt.close(fig)
    return report


if __name__ == "__main__":
    out = SKILL_ROOT / "demo_outputs" / "nf4_community_network"
    print(build_figure(out))
