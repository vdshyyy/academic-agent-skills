#!/usr/bin/env python3
"""
T5 · 三层透叠分项拆解 × 总账平衡 × 状态闭环四格联动画布（Decompose–Balance–State 4-Panel Dashboard）

适用场景：凡需要同时展示「① 多通道分项拆解（拆）→ ② 总供给与总需求/收支平衡（合）→ ③ 核心状态/库存/SOC 闭环演进（闭环）」，或需要在单面板内用「灰虚线参照 + 实心填充 + 16% 微透高对比描框」做三层透叠对比的场景，均以此模板为首选。

四格结构（2×3 非等比联动网格）：
  - 上行 a（a1 / a2 / a3 等宽同轴分面）：3 个分项通道共享同一底层灰虚线需求参照轮廓，一格一主色绝不撞色；
    a3 采用「三层透叠法」：底层灰虚线参照 + 中层高饱和实心（放电/正向出力） + 外层 16% 同色微透底深描框（充电/反向吸纳）+ 限值虚线。
  - 左下 b（1 栏宽，左对齐 a1）：总供给 vs 需求平衡总账——紫微透凸出带严格呼应右上 a3 蓄能/充电通道，其余时段精准贴合需求线（零缺口、零溢出）。
  - 右下 c（2 栏宽，对齐 a2+a3）：压缩后的黄金比例状态闭环轨迹（如储能 SOC / 水库库容 / 现金余额）+ 安全上下界 + 拱内零碰线指标卡。

复用工具函数（支持整套四格或单面板三层透叠调用）：
  - `draw_reference_backdrop()`：Layer 1 灰虚线参照背景板；
  - `draw_step_layer()` / `draw_smooth_layer()`：Layer 2 高饱和实心 & Layer 3 16% 微透高对比描框（严禁高不透明白底 `alpha > 0.5`）；
  - `draw_step_positive_contour()`：阶梯外轮廓仅在 `y > 0` 连续段绘制；`fill_between(..., step="mid", lw=0)` 绝不传 `where=(y > 0)`，杜绝单点孤立尖峰漏填空心与 `y = 0` 底轴彩色残线。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Dict, Tuple

SKILL_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import matplotlib.colors as mcolors
import matplotlib.gridspec as gridspec
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import editorial_viz as ev

# === 一键换肤与高对比双色配置（Palette A contrast_vivid） ===
THEME = "editorial_white"   # "editorial_white" | "editorial_warm" | "editorial_dark"
CARD_BORDER = False

COLOR_PAIRS = {
    "orange_purple": ("#F26D13", "#4B3FA8"),  # 默认冠军：爱马仕橙实心 + 深靛紫微透框（与 a1 绿 / a2 蓝零撞色）
    "purple_orange": ("#6966B6", "#F26D13"),  # 备选：鸢尾紫实心 + 爱马仕橙微透框
    "magenta_ink":   ("#C84B82", "#1E293B"),  # 备选：玫红品红实心 + 炭墨黑微透框
    "blue_orange":   ("#002EA6", "#F26D13"),  # 单图备选：克莱因蓝实心 + 爱马仕橙微透框
}


# ---------------------------------------------------------------------------
# Reusable Bug-Free Step, Smooth & 3-Layer Helpers
# ---------------------------------------------------------------------------
def _step_mid_edges(x: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    x = np.asarray(x, dtype=float)
    mids = 0.5 * (x[:-1] + x[1:])
    return np.concatenate([[x[0]], mids]), np.concatenate([mids, [x[-1]]])


def draw_reference_backdrop(
    ax: plt.Axes,
    x: np.ndarray,
    y_ref: np.ndarray,
    *,
    fill_color: str = "#E6EDF4",
    line_color: str = "#9FB2C6",
    alpha: float = 0.95,
    lw: float = 1.0,
    zorder: float = 1.0,
) -> None:
    """Layer 1: Gray-blue reference silhouette + dashed boundary."""
    ax.fill_between(x, 0, y_ref, facecolor=fill_color, edgecolor="none", alpha=alpha, lw=0, zorder=zorder)
    ax.plot(x, y_ref, color=line_color, ls="--", lw=lw, zorder=zorder + 0.1)


def draw_step_positive_contour(
    ax: plt.Axes,
    x: np.ndarray,
    y: np.ndarray,
    color: str,
    *,
    lw: float = 1.45,
    eps: float = 1e-6,
    zorder: float = 4.2,
) -> None:
    """Draw step='mid' outer contour ONLY on contiguous y > eps segments (no colored stroke on y=0)."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    left, right = _step_mid_edges(x)
    pos = y > eps
    n = len(y)
    i = 0
    while i < n:
        if not pos[i]:
            i += 1
            continue
        s = i
        while i < n and pos[i]:
            i += 1
        e = i - 1
        xs, ys = [], []
        if s > 0:
            xs.append(left[s])
            ys.append(0.0)
        for k in range(s, e + 1):
            xs.extend([left[k], right[k]])
            ys.extend([y[k], y[k]])
        if e < n - 1:
            xs.append(right[e])
            ys.append(0.0)
        ax.plot(xs, ys, color=color, lw=lw, solid_joinstyle="miter", zorder=zorder)


def draw_step_layer(
    ax: plt.Axes,
    x: np.ndarray,
    y: np.ndarray,
    color: str,
    *,
    mode: str = "solid",
    fill_alpha: float | None = None,
    edge_color: str | None = None,
    lw: float = 1.45,
    zorder: float = 3.0,
) -> mpatches.Patch:
    """Zero-hollow-spike step layer: never pass where=(y>0) to fill_between(..., step='mid')."""
    if mode == "solid":
        fa = 0.88 if fill_alpha is None else fill_alpha
        ec = edge_color or mcolors.to_hex(np.clip(np.array(mcolors.to_rgb(color)) * 0.72, 0, 1))
        ax.fill_between(x, 0, y, step="mid", facecolor=mcolors.to_rgba(color, fa), edgecolor="none", lw=0, zorder=zorder)
        draw_step_positive_contour(ax, x, y, ec, lw=0.85, zorder=zorder + 0.15)
        return mpatches.Patch(facecolor=mcolors.to_rgba(color, fa), edgecolor="none")
    else:
        fa = 0.16 if fill_alpha is None else fill_alpha
        ec = edge_color or color
        ax.fill_between(x, 0, y, step="mid", facecolor=mcolors.to_rgba(color, fa), edgecolor="none", lw=0, zorder=zorder)
        draw_step_positive_contour(ax, x, y, ec, lw=lw, zorder=zorder + 0.2)
        return mpatches.Patch(facecolor=mcolors.to_rgba(color, min(fa + 0.02, 0.20)), edgecolor=ec, linewidth=lw)


def draw_smooth_layer(
    ax: plt.Axes,
    x: np.ndarray,
    y: np.ndarray,
    color: str,
    *,
    mode: str = "solid",
    fill_alpha: float | None = None,
    lw: float = 1.7,
    eps: float = 1e-6,
    zorder: float = 3.0,
) -> mpatches.Patch:
    """Smooth Layer 2 (solid) or Layer 3 (16% translucent framed) helper for single-panel 3-layer overlays."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if mode == "solid":
        fa = 0.88 if fill_alpha is None else fill_alpha
        ax.fill_between(x, 0, y, facecolor=mcolors.to_rgba(color, fa), edgecolor="none", lw=0, zorder=zorder)
        return mpatches.Patch(facecolor=mcolors.to_rgba(color, fa), edgecolor="none")
    else:
        fa = 0.16 if fill_alpha is None else fill_alpha
        ax.fill_between(x, 0, y, facecolor=mcolors.to_rgba(color, fa), edgecolor="none", lw=0, zorder=zorder)
        pos = y > eps
        n = len(y)
        i = 0
        while i < n:
            if not pos[i]:
                i += 1
                continue
            s = i
            while i < n and pos[i]:
                i += 1
            e = i - 1
            s0, e0 = max(0, s - 1), min(n - 1, e + 1)
            ax.plot(x[s0 : e0 + 1], y[s0 : e0 + 1], color=color, lw=lw, zorder=zorder + 0.2)
        return mpatches.Patch(facecolor=mcolors.to_rgba(color, min(fa + 0.02, 0.20)), edgecolor=color, linewidth=lw)


# ---------------------------------------------------------------------------
# Physically Exact Offline Demo Data Generator (Exact Balance + Exact SOC Closure)
# ---------------------------------------------------------------------------
def make_demo_data() -> Dict[str, np.ndarray | float]:
    """Generate a physically consistent, visually clean 144-slot (10-min) dispatch & closed-loop SOC dataset.

    Physics:
      - Midday PV surplus charges storage directly -> Grid purchase stays cleanly ZERO during 6:00–14:30!
      - Early morning (0:00–5:50) & late night (21:00–24:00) valley pricing charges storage to 5000 kW cap.
      - Morning (6:00–9:30) & evening (18:30–20:50) peak pricing discharges storage to shave 100% of net peak.
      - Exact power balance: pv + grid + qd == load + qc at every slot; exact cyclic SOC: E[0] == E[144] == 6000 kWh.
    """
    n = 144
    dt = 1.0 / 6.0
    hours = np.arange(n) * dt
    hours_state = np.arange(n + 1) * dt

    # Smooth realistic microgrid load profile (kW)
    load = np.full(n, 3480.0)
    load[(hours >= 5.5) & (hours < 8.0)] = 4450.0 + 80.0 * np.sin((hours[(hours >= 5.5) & (hours < 8.0)] - 5.5) * 1.1)
    load[(hours >= 8.0) & (hours < 18.0)] = 5720.0 + 160.0 * np.sin((hours[(hours >= 8.0) & (hours < 18.0)] - 8.0) * 0.65)
    load[(hours >= 18.0) & (hours < 21.3)] = 4260.0
    load += 55.0 * np.sin(hours * 0.45)

    # Channel 1: Smooth bell-shaped PV generation (exceeds load nicely from ~9:30 to ~14:40)
    pv = np.where(
        (hours >= 5.5) & (hours <= 18.5),
        8150.0 * np.maximum(0.0, np.sin(np.pi * (hours - 5.5) / 13.0)) ** 1.60,
        0.0,
    )

    eta = 0.90
    e0 = 6000.0
    e_min, e_max = 1200.0, 10800.0
    qc = np.zeros(n)
    qd = np.zeros(n)

    # 1. Pre-dawn valley charge (hits 5000 kW cap cleanly + 1 isolated spike at 1:40 to show zero-hollow rendering)
    qc[(hours >= 0.0) & (hours < 1.0)] = 5000.0
    qc[10] = 2400.0   # isolated single-slot pulse (stress test for Pitfall A)
    qc[34] = 4600.0   # short top-up just before 6:00 peak

    # 2. Morning peak discharge: covers 100% of (load - pv) -> grid == 0 cleanly!
    for k in range(36, 62):  # 6:00 to ~10:10
        net = load[k] - pv[k]
        if net > 0:
            qd[k] = net

    # 3. Midday PV surplus charge ONLY (no grid buying in the middle -> grid == 0 from 6:00 to 14:40!)
    for k in range(56, 92):  # ~9:20 to ~15:10
        surplus = pv[k] - load[k]
        if surplus > 0:
            qc[k] = min(5000.0, surplus)
            qd[k] = 0.0

    # 4. Evening peak discharge (18:30–20:50): 100% off-grid peak shaving -> grid == 0!
    for k in range(111, 125):
        qd[k] = load[k]
    # Tiny single-slot discharge pulse at 18:10 (verifies solid single-slot fill)
    qd[109] = 900.0

    # Simulate SOC cleanly up to 21:50 (slot 131), respecting [e_min, e_max]
    soc = np.zeros(n + 1)
    soc[0] = e0
    for k in range(131):
        if qc[k] > 0:
            max_qc = (e_max - soc[k]) / (eta * dt)
            qc[k] = min(qc[k], max(0.0, max_qc))
            qd[k] = 0.0
        elif qd[k] > 0:
            max_qd = (soc[k] - e_min) * eta / dt
            qd[k] = min(qd[k], max(0.0, max_qd))
        soc[k + 1] = soc[k] + eta * qc[k] * dt - (qd[k] / eta) * dt

    # 5. Late-night valley recharge (22:00–23:50) with full 5000 kW bursts for exact cyclic closure E[144] == E[0]
    need_kwh = max(0.0, e0 - soc[131])
    rem = need_kwh / (eta * dt)
    for s in [132, 133, 134, 136, 137, 139, 140, 141, 142]:
        take = min(5000.0, rem)
        qc[s] = take
        rem -= take
    for k in range(131, n):
        soc[k + 1] = soc[k] + eta * qc[k] * dt - (qd[k] / eta) * dt

    # Channel 2: Exact residual grid purchase -> strictly ZERO across 6:00–14:40 and 18:30–20:50!
    grid = np.maximum(0.0, load + qc - pv - qd)
    total_supply = pv + grid + qd

    return {
        "hours": hours,
        "hours_state": hours_state,
        "load": load,
        "pv": pv,
        "grid": grid,
        "qd": qd,
        "qc": qc,
        "total_supply": total_supply,
        "soc": soc,
        "cap_kw": 5000.0,
        "e_min": e_min,
        "e_max": e_max,
        "total_charge_kwh": float(qc.sum() * dt),
        "total_discharge_kwh": float(qd.sum() * dt),
    }


# ---------------------------------------------------------------------------
# Core Parameterized 4-Panel Builder
# ---------------------------------------------------------------------------
def plot_decompose_balance_state(
    data: Dict[str, np.ndarray | float],
    *,
    theme: str = THEME,
    card_border: bool = CARD_BORDER,
    pair: str = "orange_purple",
    info_lines: Tuple[str, str, str] | None = None,
):
    """Build the 4-panel Decompose (a1/a2/a3) × Balance (b) × Closed-Loop State (c) figure."""
    ctx = ev.apply_theme(theme, palette="contrast_vivid", lang="zh", card_border=card_border)
    tok, sem = ctx["tokens"], ctx["semantic"]
    is_dark = theme == "editorial_dark"

    c_pv = sem["positive"]
    c_grid = sem["primary"]
    c_dis, c_chg = COLOR_PAIRS.get(pair, COLOR_PAIRS["orange_purple"])
    c_cap = sem["negative"]
    c_sil_fill = "#2B3240" if is_dark else "#E6EDF4"
    c_sil_edge = "#64748B" if is_dark else "#9FB2C6"
    c_bal_fill = "#2B3240" if is_dark else "#DCE6F2"
    c_bal_edge = "#94A3B8" if is_dark else "#475569"

    hours = np.asarray(data["hours"])
    hours_state = np.asarray(data["hours_state"])
    load = np.asarray(data["load"])
    pv = np.asarray(data["pv"])
    grid = np.asarray(data["grid"])
    qd = np.asarray(data["qd"])
    qc = np.asarray(data["qc"])
    total_supply = np.asarray(data["total_supply"])
    soc = np.asarray(data["soc"])
    cap_kw = float(data.get("cap_kw", 5000.0))
    e_min = float(data.get("e_min", 1200.0))
    e_max = float(data.get("e_max", 10800.0))

    fig = plt.figure(figsize=(10.8, 6.3))
    outer = gridspec.GridSpec(2, 1, height_ratios=[1.12, 1.0], hspace=0.35)
    top_gs = gridspec.GridSpecFromSubplotSpec(1, 3, subplot_spec=outer[0], wspace=0.10)
    bot_gs = gridspec.GridSpecFromSubplotSpec(1, 3, subplot_spec=outer[1], width_ratios=[1.05, 0.14, 1.81], wspace=0.04)

    # ===== Row 1: a1 (Smooth Source), a2 (Pulsed Grid), a3 (Mutex 3-Layer Storage) =====
    ax1 = fig.add_subplot(top_gs[0])
    draw_reference_backdrop(ax1, hours, load, fill_color=c_sil_fill, line_color=c_sil_edge)
    ax1.fill_between(hours, 0, pv, facecolor=mcolors.to_rgba(c_pv, 0.88), edgecolor="none", lw=0, zorder=3)
    ax1.plot(hours, pv, color="#005B57", lw=1.1, zorder=4)
    ax1.set_title("光伏实发出力", fontsize=9.6, fontweight="bold", color=c_pv, pad=5)
    ax1.text(0.5, 0.93, "午间余光超负载", transform=ax1.transAxes, ha="center", va="top", fontsize=7.6, color=tok["ink_secondary"])
    ax1.annotate(
        "小区负载轮廓", xy=(3.0, load[18]), xytext=(1.2, 7600),
        fontsize=7.3, color=tok["ink_muted"],
        arrowprops=dict(arrowstyle="->", color=c_sil_edge, lw=0.85, connectionstyle="arc3,rad=-0.15"),
    )
    ax1.set_ylabel("功率 (kW)", fontsize=8.8, color=tok["ink_secondary"])
    ax1.text(-0.24, 1.08, "a", transform=ax1.transAxes, fontsize=11.5, fontweight="bold", color=tok["ink_primary"])

    ax2 = fig.add_subplot(top_gs[1], sharey=ax1)
    draw_reference_backdrop(ax2, hours, load, fill_color=c_sil_fill, line_color=c_sil_edge)
    draw_step_layer(ax2, hours, grid, c_grid, mode="solid", fill_alpha=0.85, edge_color="#001D6E", zorder=3.0)
    ax2.set_title("外网计划购电", fontsize=9.6, fontweight="bold", color=c_grid, pad=5)
    ax2.text(0.5, 0.93, "谷段蓄能 · 峰段退零", transform=ax2.transAxes, ha="center", va="top", fontsize=7.6, color=tok["ink_secondary"])

    ax3 = fig.add_subplot(top_gs[2], sharey=ax1)
    draw_reference_backdrop(ax3, hours, load, fill_color=c_sil_fill, line_color=c_sil_edge)
    p_dis = draw_step_layer(ax3, hours, qd, c_dis, mode="solid", fill_alpha=0.88, zorder=3.0)
    p_chg = draw_step_layer(ax3, hours, qc, c_chg, mode="outline", fill_alpha=0.16, lw=1.45, zorder=5.0)
    ax3.axhline(cap_kw, color=c_cap, lw=1.0, ls=":", alpha=0.90, zorder=7.0)
    ax3.text(12.0, cap_kw + 240, f"功率上限 {cap_kw:.0f} kW", fontsize=7.2, color=c_cap,
             fontweight="bold", ha="center", va="bottom", zorder=8.0)
    ax3.set_title("储能互斥充/放调度", fontsize=9.6, fontweight="bold", color=c_dis, pad=5)
    ax3.legend(
        handles=[p_chg, p_dis],
        labels=["充电 (满载触顶)", "放电 (早晚削峰)"],
        loc="upper center", ncol=2, frameon=False, fontsize=7.2,
        handlelength=1.15, columnspacing=0.65, bbox_to_anchor=(0.5, 0.99),
    )

    for idx, ax in enumerate((ax1, ax2, ax3)):
        ax.set_xlim(0, 24)
        ax.set_xticks([0, 6, 12, 18, 24])
        ax.set_ylim(0, 10800)
        ax.set_yticks([0, 3000, 6000, 9000])
        ax.tick_params(axis="both", labelsize=8.0, colors=tok["ink_muted"])
        if idx > 0:
            ax.tick_params(labelleft=False)
        ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="y", bottom_spine=True, left_spine=True)

    # ===== Row 2 Left: b — Total Supply vs Demand Balance =====
    ax_bal = fig.add_subplot(bot_gs[0])
    ax_bal.fill_between(hours, 0, load, facecolor=c_bal_fill, edgecolor="none", alpha=0.95, lw=0, zorder=1)
    ax_bal.plot(hours, load, color=c_bal_edge, lw=1.35, ls="--", zorder=4)
    ax_bal.fill_between(hours, load, total_supply, step="mid", facecolor=mcolors.to_rgba(c_chg, 0.22), edgecolor="none", lw=0, zorder=2)
    ax_bal.step(hours, total_supply, where="mid", color=c_chg, lw=1.35, zorder=5)

    peak_idx = int(np.argmax(total_supply[60:90])) + 60
    ax_bal.annotate(
        "富余→储能充电", xy=(float(hours[peak_idx]) + 0.3, float(total_supply[peak_idx])), xytext=(18.2, 9200),
        fontsize=7.1, fontweight="bold", color=c_chg, ha="center", va="center",
        arrowprops=dict(arrowstyle="->", color=c_chg, lw=0.85, connectionstyle="arc3,rad=0.14"),
    )
    ax_bal.annotate(
        "零缺电 · 精准贴合", xy=(8.2, float(load[49])), xytext=(7.2, 1650),
        fontsize=7.0, color=tok["ink_secondary"], ha="center",
        arrowprops=dict(arrowstyle="->", color=tok["ink_muted"], lw=0.8),
    )

    ax_bal.set_title("总供给 vs 负载需求", fontsize=9.6, fontweight="bold", color=tok["ink_primary"], pad=5)
    handles_b = [
        mpatches.Patch(facecolor=c_bal_fill, edgecolor=c_bal_edge, ls="--", lw=1.0, label="小区负载需求"),
        mpatches.Patch(facecolor=mcolors.to_rgba(c_chg, 0.22), edgecolor=c_chg, lw=1.25, label="总供给(含蓄能)"),
    ]
    ax_bal.legend(
        handles=handles_b, loc="upper left", ncol=1, frameon=True,
        facecolor=tok["bg"], edgecolor=tok["grid"], fontsize=6.8,
        handlelength=1.15, bbox_to_anchor=(0.01, 0.99),
    )
    ax_bal.set_xlim(0, 24)
    ax_bal.set_xticks([0, 6, 12, 18, 24])
    ax_bal.set_ylim(0, 11200)
    ax_bal.set_yticks([0, 3000, 6000, 9000])
    ax_bal.set_xlabel("时间 (h)", fontsize=8.6, color=tok["ink_secondary"])
    ax_bal.set_ylabel("功率 (kW)", fontsize=8.8, color=tok["ink_secondary"])
    ax_bal.tick_params(axis="both", labelsize=8.0, colors=tok["ink_muted"])
    ev.style_minimal_axes(ax_bal, theme_ctx=ctx, grid_axis="y", bottom_spine=True, left_spine=True)
    ax_bal.text(-0.24, 1.08, "b", transform=ax_bal.transAxes, fontsize=11.5, fontweight="bold", color=tok["ink_primary"])

    # ===== Row 2 Right: c — Compressed Golden-Ratio Closed-Loop State =====
    ax_soc = fig.add_subplot(bot_gs[2])
    ax_soc.fill_between(hours_state, e_min, e_max, facecolor="#242A36" if is_dark else "#F8FAFC", edgecolor="none", alpha=0.9, zorder=0)
    ax_soc.fill_between(hours_state, e_min, soc, facecolor=mcolors.to_rgba(c_grid, 0.08), edgecolor="none", zorder=1)
    ax_soc.axhline(e_max, color=c_cap, lw=0.95, ls="--", alpha=0.82, label=f"安全上下界 [{e_min:.0f}, {e_max:.0f}] kWh")
    ax_soc.axhline(e_min, color=c_cap, lw=0.95, ls="--", alpha=0.82)
    ax_soc.plot(hours_state, soc, color=c_grid, lw=2.2, zorder=4, label="储能储电量 $E_k$ (两充两放闭环)")
    ax_soc.scatter([0, 24], [soc[0], soc[-1]], color=c_dis, edgecolors=tok["bg"], linewidths=0.9, s=52, zorder=5)

    if info_lines is None:
        info_lines = (
            "总供给 = 光伏 + 外网 + 放电 ≡ 负载 + 充电",
            f"首尾闭环 $E_0 = E_{{24}} = {soc[0]:,.0f}$ kWh | 零越界",
            f"日累计充 {data['total_charge_kwh']:,.1f} / 放 {data['total_discharge_kwh']:,.1f} kWh",
        )
    ax_soc.text(
        0.652, 0.285,
        "\n".join(info_lines),
        transform=ax_soc.transAxes, ha="center", va="center", fontsize=6.7, color=tok["ink_primary"], zorder=6,
        bbox=dict(boxstyle="round,pad=0.32", facecolor=tok["bg"], edgecolor=tok["grid"], alpha=0.96),
    )
    ax_soc.set_title("储能储电量闭环轨迹", fontsize=9.6, fontweight="bold", color=c_grid, pad=5)
    ax_soc.set_xlabel("时间 (h)", fontsize=8.6, color=tok["ink_secondary"])
    ax_soc.set_ylabel("储电量 (kWh)", fontsize=8.8, color=tok["ink_secondary"])
    ax_soc.set_xlim(0, 24)
    ax_soc.set_xticks(range(0, 25, 4))
    ax_soc.set_ylim(0, 12800)
    ax_soc.set_yticks([1200, 3600, 6000, 8400, 10800])
    ax_soc.tick_params(axis="both", labelsize=8.0, colors=tok["ink_muted"])
    ev.style_minimal_axes(ax_soc, theme_ctx=ctx, grid_axis="y", bottom_spine=True, left_spine=True)
    ax_soc.text(-0.125, 1.08, "c", transform=ax_soc.transAxes, fontsize=11.5, fontweight="bold", color=tok["ink_primary"])
    ax_soc.legend(loc="upper center", bbox_to_anchor=(0.5, 1.00), ncol=2, fontsize=7.4, frameon=False)

    fig.subplots_adjust(left=0.082, right=0.980, top=0.920, bottom=0.095)
    return fig, ctx


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--theme", default=THEME)
    p.add_argument("--pair", default="orange_purple", choices=list(COLOR_PAIRS))
    p.add_argument("--out", default=str(SKILL_ROOT / "demo_outputs" / "t5_decompose_balance_state"))
    p.add_argument("--card-border", action="store_true", default=CARD_BORDER)
    p.add_argument("--transparent", action="store_true")
    p.add_argument("--formats", nargs="+", default=["png", "pdf"])
    args = p.parse_args()

    data = make_demo_data()
    fig, ctx = plot_decompose_balance_state(data, theme=args.theme, card_border=args.card_border, pair=args.pair)
    res = ev.save_editorial_fig(
        fig, args.out, formats=args.formats, transparent=args.transparent, theme_ctx=ctx,
    )
    plt.close(fig)
    print(f"[T5] saved={res['files']} | qa_ok={res['qa_ok']} | issues={res['qa_issues']}")


if __name__ == "__main__":
    main()
