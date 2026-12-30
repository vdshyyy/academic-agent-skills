#!/usr/bin/env python3
"""
M2 · 分组极坐标环形柱状图（Customized Grouped Circular Barplot）
致敬图.txt #12（532-customizing-circular-barplot-in-matplotlib）：
内圈留白防中心拥挤、组间自动留空隙、同心刻度环、使用 place_polar_labels 防倒置旋转外围标签。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import matplotlib.pyplot as plt
import numpy as np
import editorial_viz as ev

# === 一键换肤配置 ===
THEME = "editorial_white"   # "editorial_white" | "editorial_warm" | "editorial_dark"
CARD_BORDER = False


def build_figure(theme: str = THEME, card_border: bool = CARD_BORDER):
    ctx = ev.apply_theme(theme, lang="zh", card_border=card_border)
    tok, cat = ctx["tokens"], ctx["cat6"]

    # 4 大洲/区域 × 每组 5 个城市绿色出行得分（0–100）
    groups = [
        ("北欧与西欧", cat[0], [("哥本哈根", 92), ("阿姆斯特丹", 89), ("苏黎世", 85), ("斯德哥尔摩", 82), ("慕尼黑", 76)]),
        ("东亚都会",   cat[1], [("东京", 88), ("新加坡", 86), ("首尔", 81), ("上海", 78), ("深圳", 75)]),
        ("北美城市",   cat[2], [("温哥华", 74), ("纽约", 71), ("旧金山", 66), ("波士顿", 62), ("西雅图", 59)]),
        ("南美与大洋", cat[3], [("墨尔本", 72), ("悉尼", 68), ("圣地亚哥", 61), ("波哥大", 57), ("奥克兰", 53)]),
    ]

    gap_slots = 2
    total_slots = sum(len(items) + gap_slots for _, _, items in groups)
    slot_angle = 2 * np.pi / total_slots
    bar_w = slot_angle * 0.78
    inner_r = 54.0

    fig = plt.figure(figsize=(9.6, 7.6))
    ax = fig.add_axes([0.08, 0.08, 0.84, 0.71], projection="polar")
    ax.set_facecolor(tok["bg"])
    ax.set_theta_offset(np.pi / 2.0)
    ax.set_theta_direction(-1)

    # 同心基准参考环
    for rv in (25, 50, 75, 100):
        th = np.linspace(0, 2 * np.pi, 240)
        ax.plot(th, np.full_like(th, inner_r + rv), color=tok["grid"], lw=0.75, ls="--", zorder=1)

    cur_slot = 0
    all_angles, all_vals, all_labels = [], [], []

    for gname, gcol, items in groups:
        g_start = cur_slot * slot_angle
        for cname, score in items:
            ang = cur_slot * slot_angle
            ax.bar(ang, score, width=bar_w, bottom=inner_r, color=gcol, alpha=0.88,
                   edgecolor=tok["bg"], lw=0.8, zorder=3)
            all_angles.append(ang)
            all_vals.append(score)
            all_labels.append(f"{cname} ({score})")
            cur_slot += 1
        g_end = (cur_slot - 1) * slot_angle
        # 内圈组弧线与分组名称（收拢到中空圆环内，与柱底保持清晰留白）
        arc_th = np.linspace(g_start - bar_w * 0.4, g_end + bar_w * 0.4, 40)
        ax.plot(arc_th, np.full_like(arc_th, inner_r - 4.5), color=gcol, lw=2.2, zorder=4)
        mid_th = 0.5 * (g_start + g_end)
        ax.text(mid_th, inner_r - 23.0, gname, fontsize=7.4, fontweight="bold",
                color=gcol, ha="center", va="center", zorder=5)
        cur_slot += gap_slots

    # 防倒置外围标签
    ev.place_polar_labels(
        ax, all_angles, [inner_r + v for v in all_vals], all_labels,
        theme_ctx=ctx, fontsize=8.2, pad=5.5, fontweight="bold",
    )

    # 顶部空隙标出 50 / 100 刻度提示
    gap_ang = (total_slots - 1.0) * slot_angle
    for rv in (50, 100):
        ax.text(gap_ang, inner_r + rv, f"{rv}分", fontsize=7.4, color=tok["ink_muted"],
                ha="center", va="center", zorder=6)

    ax.set_ylim(0, inner_r + 126)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.spines["polar"].set_visible(False)
    ax.grid(False)

    ev.add_editorial_header(
        fig,
        title="20 座国际都市绿色出行指数：北欧西欧与东亚核心都会领先全球",
        subtitle="按四大区域分组并在组内降序排列（满分 100 分） | 外围标签经自动旋转防倒置处理",
        theme_ctx=ctx,
        accent_bar=True,
        title_size=14.8,
        y_top=0.968,
    )
    ev.add_editorial_footer(
        fig,
        source="数据来源：模拟国际都市低碳交通评估数据集（n=20 城市）",
        note="M2 · 分组极坐标环形柱状图（Grouped Circular Bar）",
        theme_ctx=ctx,
    )
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "m2_custom_circular_barplot"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    fig, ctx = build_figure(theme=args.theme, card_border=args.card_border)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[M2] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
