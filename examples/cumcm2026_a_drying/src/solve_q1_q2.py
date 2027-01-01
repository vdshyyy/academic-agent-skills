"""Q1 (0-1800 s) and Q2 (0-3 h) solver, Excel exporter, summary freezer, and plotter.

Usage:
    python -m src.solve_q1_q2 --mode official
    python -m src.solve_q1_q2 --mode synthetic
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .data_io import file_sha256, load_env_data, make_env_fn
from .excel_writer import write_result1, write_result2
from .fvm_core import (
    C0_KGKG,
    H_CONV,
    HM_CONV,
    R0_M,
    T0_C,
    SolveResult,
    build_radial_grid,
    props_appendix2,
    props_appendix3,
    solve_drying_1d,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]

RADII_21_CM = np.round(np.linspace(0.0, 2.0, 21), 1)
TABLE_RADII_CM = np.array([0.0, 0.5, 1.0, 1.5, 2.0], dtype=float)
TABLE12_TIMES_S = np.array([100, 300, 600, 900, 1200, 1500, 1800], dtype=int)
TABLE34_TIMES_H = np.array([0.5, 1.0, 1.5, 2.0, 2.5, 3.0], dtype=float)
TABLE34_TIMES_S = np.round(TABLE34_TIMES_H * 3600.0).astype(int)


def _load_viz_core():
    """Dynamically locate shared viz_core (repo-relative first, then user global skills)."""
    for candidate in (
        PROJECT_ROOT.parents[1] / "skills" / "viz-shared",
        Path.home() / ".agents" / "skills" / "viz-shared",
    ):
        if (candidate / "viz_core.py").is_file():
            if str(candidate) not in sys.path:
                sys.path.insert(0, str(candidate))
            import viz_core as vc  # type: ignore
            return vc
    return None


def _apply_plot_theme():
    """Apply Palette A (contrast_vivid) publication style via viz_core or clean fallback."""
    vc = _load_viz_core()
    if vc is not None:
        ctx = vc.apply_sci_theme(palette="contrast_vivid", skin="white", lang="zh", base_fontsize=9.0)
        return vc, ctx

    plt.rcParams.update({
        "figure.facecolor": "#FFFFFF",
        "axes.facecolor": "#FFFFFF",
        "savefig.facecolor": "#FFFFFF",
        "axes.edgecolor": "#30363D",
        "axes.linewidth": 0.85,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "font.family": "sans-serif",
        "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
        "font.size": 9.0,
        "axes.titlesize": 10.0,
        "axes.titleweight": "bold",
        "axes.labelsize": 9.0,
        "xtick.labelsize": 8.2,
        "ytick.labelsize": 8.2,
        "legend.frameon": False,
        "axes.unicode_minus": False,
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
    })
    ctx = {
        "colors": ["#002EA6", "#F26D13", "#01847F", "#B3392F", "#6966B6", "#E5A100", "#C84B82", "#46B5AA"],
        "semantic": {
            "primary": "#002EA6",
            "accent": "#F26D13",
            "positive": "#01847F",
            "negative": "#B3392F",
            "highlight": "#E5A100",
            "secondary": "#6966B6",
            "neutral": "#738598",
        },
        "tokens": {
            "bg": "#FFFFFF",
            "spine": "#30363D",
            "grid": "#E5E7EB",
            "ink_primary": "#161B22",
            "ink_secondary": "#57606A",
        },
    }
    return None, ctx


def _style_ax(ax, vc, ctx, grid_axis: str = "y"):
    if vc is not None:
        vc.style_sci_axes(ax, ctx, grid_axis=grid_axis)
    else:
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.set_axisbelow(True)
        if grid_axis in ("x", "y", "both"):
            ax.grid(True, axis=grid_axis, color=ctx["tokens"]["grid"], linewidth=0.6, alpha=0.85)


def _panel_tag(ax, label: str, vc, ctx, x: float = -0.14, y: float = 1.04):
    if vc is not None:
        vc.add_panel_label(ax, label, ctx, x=x, y=y, fontsize=11.5)
    else:
        ax.text(x, y, label, transform=ax.transAxes, fontsize=11.5, fontweight="bold", va="bottom", ha="left")


def _save_fig(fig, out_stem: Path, vc, ctx) -> dict:
    out_stem.parent.mkdir(parents=True, exist_ok=True)
    if vc is not None:
        rep = vc.save_pub_fig(
            fig,
            out_stem,
            formats=("png", "svg"),
            dpi=300,
            transparent=False,
            grayscale_preview=False,
            run_qa=True,
            ctx=ctx,
        )
        plt.close(fig)
        return rep

    png_path = out_stem.with_suffix(".png")
    svg_path = out_stem.with_suffix(".svg")
    fig.savefig(png_path, dpi=300, bbox_inches="tight", pad_inches=0.08, facecolor="#FFFFFF")
    fig.savefig(svg_path, bbox_inches="tight", pad_inches=0.08, facecolor="#FFFFFF")
    plt.close(fig)
    return {"files": {"png": str(png_path), "svg": str(svg_path)}, "qa": {"status": "FALLBACK", "issues": [], "warnings": []}}


def _extract_table_rows(
    t_all_s: np.ndarray,
    grid_21: np.ndarray,
    target_times_s: np.ndarray,
    col_indices: List[int],
    row_labels: List[object],
) -> dict:
    """Extract exact 4-decimal paper table rows directly from the 21-column Excel array."""
    t_int = np.round(t_all_s).astype(int)
    idx_map = {int(tv): i for i, tv in enumerate(t_int)}
    rows = []
    for lbl, ts in zip(row_labels, target_times_s):
        r_idx = idx_map[int(ts)]
        vals = [round(float(grid_21[r_idx, c_idx]), 4) for c_idx in col_indices]
        rows.append({"time": lbl, "time_s": int(ts), "values": vals})
    return {
        "radii_cm": [0.0, 0.5, 1.0, 1.5, 2.0],
        "rows": rows,
    }


def _run_basic_verification(env_fn, N_main: int, beta: float, T1_ref: np.ndarray, C1_ref: np.ndarray, T2_ref: np.ndarray, C2_ref: np.ndarray) -> dict:
    """Run grid (N/2 vs N) and tolerance (1e-6 vs 1e-8) verification for Q1 and Q2."""
    N_coarse = max(50, N_main // 2)
    t1_check = TABLE12_TIMES_S.astype(float)
    t2_check = TABLE34_TIMES_S.astype(float)

    res1_coarse = solve_drying_1d(props_appendix2, env_fn, 1800.0, N=N_coarse, beta=beta, rtol=1e-8, atol=1e-10, t_eval=t1_check)
    T1_c, C1_c = res1_coarse.sample_at_radii_cm(TABLE_RADII_CM)

    res2_coarse = solve_drying_1d(props_appendix3, env_fn, 10800.0, N=N_coarse, beta=beta, rtol=1e-8, atol=1e-10, t_eval=t2_check)
    T2_c, C2_c = res2_coarse.sample_at_radii_cm(TABLE_RADII_CM)

    res2_tol = solve_drying_1d(props_appendix3, env_fn, 10800.0, N=N_main, beta=beta, rtol=1e-6, atol=1e-8, t_eval=t2_check)
    T2_t, C2_t = res2_tol.sample_at_radii_cm(TABLE_RADII_CM)

    return {
        "N_main": int(N_main),
        "N_coarse": int(N_coarse),
        "beta": float(beta),
        "q1_grid_max_abs_dT_C": float(np.max(np.abs(T1_ref - T1_c))),
        "q1_grid_max_abs_dC_kgkg": float(np.max(np.abs(C1_ref - C1_c))),
        "q2_grid_max_abs_dT_C": float(np.max(np.abs(T2_ref - T2_c))),
        "q2_grid_max_abs_dC_kgkg": float(np.max(np.abs(C2_ref - C2_c))),
        "q2_tol_max_abs_dT_C": float(np.max(np.abs(T2_ref - T2_t))),
        "q2_tol_max_abs_dC_kgkg": float(np.max(np.abs(C2_ref - C2_t))),
    }


def generate_q1_q2_figures(
    fig_dir: Path,
    env_data: dict,
    env_fn_raw,
    env_fn_smooth,
    res1: SolveResult,
    res2: SolveResult,
    T1_21: np.ndarray,
    C1_21: np.ndarray,
    T2_21: np.ndarray,
    C2_21: np.ndarray,
    N_main: int,
    beta: float,
) -> Dict[str, dict]:
    """Generate 6 publication-grade figures (raw/process/result for Q1 and Q2)."""
    vc, ctx = _apply_plot_theme()
    colors = ctx["colors"]
    sem = ctx["semantic"]
    tok = ctx["tokens"]
    reports: Dict[str, dict] = {}

    # -----------------------------------------------------------------------
    # Fig 1: raw_q1_chamber_env (2-panel: T_env & C_env observations vs smooth)
    # -----------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.4, 3.35), constrained_layout=False)
    fig.subplots_adjust(left=0.09, right=0.98, top=0.88, bottom=0.17, wspace=0.28)

    t_obs_h = env_data["t_s"] / 3600.0
    t_dense_s = np.linspace(0.0, 18000.0, 500)
    t_dense_h = t_dense_s / 3600.0
    T_sm, C_sm = env_fn_smooth(t_dense_s)

    for ax, y_obs, y_sm, y_steady, ylabel, unit_fmt, tag, col_main in (
        (ax1, env_data["T_C"], T_sm, 50.0, "烘房热风温度 $T_{\\mathrm{env}}$ (°C)", "50.0 °C", "a", sem["primary"]),
        (ax2, env_data["C_kgkg"], C_sm, 0.0500, "烘房水分浓度 $C_{\\mathrm{env}}$ (kg/kg)", "0.0500 kg/kg", "b", sem["accent"]),
    ):
        _style_ax(ax, vc, ctx, grid_axis="y")
        ax.axvspan(0.0, 0.5, color="#E8EEF9", alpha=0.65, zorder=0, label="Q1 预热窗 (0–0.5 h)")
        ax.axvspan(2.5, 5.0, color="#EEF6F5", alpha=0.55, zorder=0, label="恒温稳态段 ($t\\geq 2.5$ h)")
        ax.axvline(4.0, color=tok["ink_secondary"], linestyle=":", linewidth=1.0, zorder=1)
        ax.axhline(y_steady, color=sem["positive"], linestyle="--", linewidth=1.1, zorder=2, label=f"稳态平台 ({unit_fmt})")
        ax.scatter(t_obs_h[::2], y_obs[::2], s=10, color=col_main, alpha=0.55, edgecolors="none", zorder=3, label="观测采样点")
        ax.plot(t_dense_h, y_sm, color=tok["ink_primary"], linewidth=1.5, zorder=4, label="Logistic 平滑曲线")
        ax.set_xlabel("时间 $t$ (h)")
        ax.set_ylabel(ylabel)
        ax.set_xlim(0.0, 5.0)
        ax.set_xticks([0, 0.5, 1.5, 2.5, 4.0, 5.0])
        _panel_tag(ax, tag, vc, ctx, x=-0.16, y=1.03)

    ax1.set_ylim(26.5, 53.0)
    ax1.text(4.08, 45.2, "4 h 后\n稳态外推", fontsize=7.6, color=tok["ink_secondary"], va="top")
    ax1.legend(loc="lower right", fontsize=7.3, frameon=True, facecolor="#FFFFFF", framealpha=0.92, edgecolor="none")

    ax2.set_ylim(0.017, 0.054)
    ax2.text(4.08, 0.0445, "4 h 后\n稳态外推", fontsize=7.6, color=tok["ink_secondary"], va="top")
    ax2.legend(loc="lower right", fontsize=7.3, frameon=True, facecolor="#FFFFFF", framealpha=0.92, edgecolor="none")

    reports["raw_q1_chamber_env"] = _save_fig(fig, fig_dir / "raw_q1_chamber_env", vc, ctx)

    # -----------------------------------------------------------------------
    # Fig 2: raw_q2_property_nonlinearity (D(C,T) dry-crust cliff + thermal props)
    # -----------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.4, 3.45), constrained_layout=False)
    fig.subplots_adjust(left=0.10, right=0.98, top=0.88, bottom=0.17, wspace=0.28)

    C_grid = np.linspace(0.05, 2.55, 300)
    _, _, _, D_app2 = props_appendix2(np.full_like(C_grid, 50.0), C_grid)
    _, _, _, D_app3_28 = props_appendix3(np.full_like(C_grid, 28.0), C_grid)
    _, _, _, D_app3_40 = props_appendix3(np.full_like(C_grid, 40.0), C_grid)
    _, _, _, D_app3_50 = props_appendix3(np.full_like(C_grid, 50.0), C_grid)

    _style_ax(ax1, vc, ctx, grid_axis="y")
    ax1.axvspan(0.05, 0.30, color="#FCECE8", alpha=0.60, zorder=0)
    ax1.semilogy(C_grid, D_app3_50, color=sem["accent"], linewidth=1.9, linestyle="-", label="附录3 ($T=50\\ ^\\circ$C)")
    ax1.semilogy(C_grid, D_app3_40, color=sem["secondary"], linewidth=1.5, linestyle="--", label="附录3 ($T=40\\ ^\\circ$C)")
    ax1.semilogy(C_grid, D_app3_28, color=sem["primary"], linewidth=1.6, linestyle="-.", label="附录3 ($T=28\\ ^\\circ$C)")
    ax1.semilogy(C_grid, D_app2, color=sem["positive"], linewidth=1.6, linestyle=":", label="附录2 (Q1 独立于 $T$)")
    ax1.text(0.34, 1.5e-12, "表皮干壳刚性区\n$D$ 骤降 $6800\\times$", fontsize=7.6, color=sem["negative"], va="bottom")
    ax1.set_xlabel("干基含水率 $C$ (kg/kg)")
    ax1.set_ylabel("有效水分扩散系数 $D$ ($\\mathrm{m^2/s}$)")
    ax1.set_xlim(0.0, 2.60)
    ax1.set_ylim(1e-13, 4e-8)
    ax1.legend(loc="lower right", fontsize=7.5)
    _panel_tag(ax1, "a", vc, ctx, x=-0.18, y=1.03)

    rho3, cp3, k3, _ = props_appendix3(np.full_like(C_grid, 50.0), C_grid)
    alpha3 = k3 / (rho3 * cp3)
    alpha2 = 0.36 / (820.0 * 2600.0)

    _style_ax(ax2, vc, ctx, grid_axis="y")
    ax2.axhline(1.0, color=tok["ink_secondary"], linestyle=":", linewidth=1.0, label="附录2 常物性基准 (1.0)")
    ax2.plot(C_grid, rho3 / 820.0, color=sem["primary"], linewidth=1.7, linestyle="-", label="密度比 $\\rho / \\rho_{\\mathrm{Q1}}$")
    ax2.plot(C_grid, cp3 / 2600.0, color=sem["accent"], linewidth=1.7, linestyle="--", label="比热比 $c_p / c_{p,\\mathrm{Q1}}$")
    ax2.plot(C_grid, k3 / 0.36, color=sem["positive"], linewidth=1.7, linestyle="-.", label="导热比 $k / k_{\\mathrm{Q1}}$")
    ax2.plot(C_grid, alpha3 / alpha2, color=sem["secondary"], linewidth=1.7, linestyle=(0, (3, 1, 1, 1)), label="热扩散率比 $\\alpha / \\alpha_{\\mathrm{Q1}}$")
    ax2.set_xlabel("干基含水率 $C$ (kg/kg)")
    ax2.set_ylabel("相对附录2常物性无量纲比值")
    ax2.set_xlim(0.0, 2.60)
    ax2.set_ylim(0.50, 1.48)
    ax2.legend(loc="lower center", bbox_to_anchor=(0.56, 0.02), fontsize=7.3, frameon=True, facecolor="#FFFFFF", framealpha=0.92, edgecolor="none")
    _panel_tag(ax2, "b", vc, ctx, x=-0.16, y=1.03)

    reports["raw_q2_property_nonlinearity"] = _save_fig(fig, fig_dir / "raw_q2_property_nonlinearity", vc, ctx)

    # -----------------------------------------------------------------------
    # Fig 3: process_q1_mesh_and_conservation (tanh clustering + mass balance)
    # -----------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.4, 3.35), constrained_layout=False)
    fig.subplots_adjust(left=0.10, right=0.98, top=0.88, bottom=0.17, wspace=0.28)

    g_clust = build_radial_grid(N=N_main, beta=beta)
    g_unif = build_radial_grid(N=N_main, beta=0.0)
    dr_clust_um = np.diff(g_clust["xi_f"]) * R0_M * 1e6
    dr_unif_um = np.diff(g_unif["xi_f"]) * R0_M * 1e6

    _style_ax(ax1, vc, ctx, grid_axis="y")
    ax1.plot(g_clust["xi_c"], dr_clust_um, color=sem["primary"], linewidth=1.9, label=f"$\\tanh$ 加密 ($\\beta={beta:.1f}, N={N_main}$)")
    ax1.plot(g_unif["xi_c"], dr_unif_um, color=tok["ink_secondary"], linewidth=1.4, linestyle="--", label=f"均匀网格 ($\\beta=0, N={N_main}$)")
    ax1.scatter([g_clust["xi_c"][-1]], [dr_clust_um[-1]], color=sem["accent"], s=28, zorder=5)
    ax1.annotate(
        f"近壁首格 {dr_clust_um[-1]:.1f} $\\mu$m\n(分辨率提升 {dr_unif_um[-1]/dr_clust_um[-1]:.2f}$\\times$)",
        xy=(g_clust["xi_c"][-1], dr_clust_um[-1]),
        xytext=(0.65, 162.0),
        fontsize=7.6,
        color=sem["accent"],
        arrowprops=dict(arrowstyle="->", color=sem["accent"], lw=1.0, connectionstyle="arc3,rad=-0.16"),
    )
    ax1.set_xlabel("归一化径向坐标 $\\xi = r / R_0$")
    ax1.set_ylabel("控制体径向厚度 $\\Delta r_i$ ($\\mu$m)")
    ax1.set_xlim(0.0, 1.03)
    ax1.set_ylim(0.0, max(dr_clust_um.max(), dr_unif_um.max()) * 1.18)
    ax1.legend(loc="lower left", fontsize=7.4, frameon=True, facecolor="#FFFFFF", framealpha=0.92, edgecolor="none")
    _panel_tag(ax1, "a", vc, ctx, x=-0.18, y=1.03)

    _style_ax(ax2, vc, ctx, grid_axis="y")
    t1_min = res1.t_s / 60.0
    dC_bar = C0_KGKG - res1.C_bar
    ax2.plot(t1_min, dC_bar, color=sem["primary"], linewidth=2.2, label="体平均失水量 $\\bar{C}(0)-\\bar{C}(t)$")
    ax2.plot(t1_min[::60], res1.M_out[::60], color=sem["accent"], linestyle="none", marker="o", markersize=3.6, markerfacecolor="#FFFFFF", markeredgewidth=1.1, label="边界累积通量积分 $M_{\\mathrm{out}}(t)$")
    exp_m = int(np.floor(np.log10(max(res1.mass_balance_rel_err, 1e-16))))
    mant_m = res1.mass_balance_rel_err / (10.0 ** exp_m)
    ax2.text(
        0.04, 0.72,
        f"全局水分质量守恒残差\n$\\varepsilon_{{\\mathrm{{mass}}}} = {mant_m:.2f}\\times 10^{{{exp_m}}}$\n(绝对误差 $< 10^{{-9}}$ kg/kg)",
        transform=ax2.transAxes,
        fontsize=7.6,
        color=tok["ink_primary"],
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#F4F6FA", edgecolor="#D0D7DE", linewidth=0.7),
    )
    ax2.set_xlabel("预热时间 $t$ (min)")
    ax2.set_ylabel("单位绝干质量累计失水 (kg/kg)")
    ax2.set_xlim(0.0, 30.5)
    ax2.set_ylim(0.0, float(dC_bar[-1]) * 1.18)
    ax2.legend(loc="lower right", fontsize=7.4)
    _panel_tag(ax2, "b", vc, ctx, x=-0.16, y=1.03)

    reports["process_q1_mesh_and_conservation"] = _save_fig(fig, fig_dir / "process_q1_mesh_and_conservation", vc, ctx)

    # -----------------------------------------------------------------------
    # Fig 4: process_q2_coupling_dynamics (D_surf vs D_center & drying rate)
    # -----------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.4, 3.40), constrained_layout=False)
    fig.subplots_adjust(left=0.10, right=0.98, top=0.88, bottom=0.17, wspace=0.28)

    t2_h = res2.t_s / 3600.0
    _, _, _, D2_center = props_appendix3(res2.T_center, res2.C_center)
    _, _, _, D2_surf = props_appendix3(res2.T_surf, res2.C_surf)
    _, _, _, D2_mid = props_appendix3(T2_21[:, 10], C2_21[:, 10])

    _style_ax(ax1, vc, ctx, grid_axis="y")
    ax1.plot(t2_h, D2_center * 1e9, color=sem["primary"], linewidth=1.8, linestyle="-", label="中心 $r=0$ cm（升温促扩散）")
    ax1.plot(t2_h, D2_mid * 1e9, color=sem["positive"], linewidth=1.6, linestyle="--", label="中层 $r=1.0$ cm")
    ax1.plot(t2_h, D2_surf * 1e9, color=sem["accent"], linewidth=1.9, linestyle="-.", label="表面 $r=2.0$ cm（干壳抑扩散）")
    ratio_3h = float(D2_center[-1] / D2_surf[-1])
    ax1.annotate(
        f"$t=3$ h 中心/表面\n$D_0 / D_s = {ratio_3h:.2f}\\times$",
        xy=(3.0, float(D2_surf[-1] * 1e9)),
        xytext=(1.75, 8.6),
        fontsize=7.5,
        color=sem["negative"],
        arrowprops=dict(arrowstyle="->", color=sem["negative"], lw=1.0, connectionstyle="arc3,rad=0.18"),
    )
    ax1.set_xlabel("烘干时间 $t$ (h)")
    ax1.set_ylabel("有效扩散系数 $D(r,t)$ ($10^{-9}\\,\\mathrm{m^2/s}$)")
    ax1.set_xlim(0.0, 3.06)
    ax1.set_ylim(4.8, 13.8)
    ax1.legend(loc="lower right", fontsize=7.2, frameon=True, facecolor="#FFFFFF", framealpha=0.92, edgecolor="none")
    _panel_tag(ax1, "a", vc, ctx, x=-0.18, y=1.03)

    # Panel b: instantaneous drying rate -dC_bar/dt (kg/kg per hour) for Q2 (0-3 h) & Q1 (0-0.5 h)
    rate_q2 = -np.gradient(res2.C_bar, res2.t_s) * 3600.0
    rate_q1 = -np.gradient(res1.C_bar, res1.t_s) * 3600.0
    t1_h = res1.t_s / 3600.0

    _style_ax(ax2, vc, ctx, grid_axis="y")
    ax2.plot(t2_h, rate_q2, color=sem["accent"], linewidth=1.9, linestyle="-", label="Q2 双向强耦合 (0–3 h)")
    ax2.plot(t1_h, rate_q1, color=sem["primary"], linewidth=1.8, linestyle="--", label="Q1 单向解耦基线 (0–0.5 h)")
    ax2.axvline(0.5, color=tok["ink_secondary"], linestyle=":", linewidth=0.95)
    ax2.text(0.54, float(rate_q2.max()) * 0.84, "预热终点\n0.5 h", fontsize=7.4, color=tok["ink_secondary"])
    ax2.set_xlabel("烘干时间 $t$ (h)")
    ax2.set_ylabel("平均干燥速率 $-\\mathrm{d}\\bar{C}/\\mathrm{d}t$ (kg/(kg$\\cdot$h))")
    ax2.set_xlim(0.0, 3.05)
    ax2.set_ylim(0.0, max(float(rate_q2.max()), float(rate_q1.max())) * 1.15)
    ax2.legend(loc="upper right", fontsize=7.5)
    _panel_tag(ax2, "b", vc, ctx, x=-0.16, y=1.03)

    reports["process_q2_coupling_dynamics"] = _save_fig(fig, fig_dir / "process_q2_coupling_dynamics", vc, ctx)

    # -----------------------------------------------------------------------
    # Fig 5: result_q1_fields_30min (2x2 Nature double-column composite)
    # -----------------------------------------------------------------------
    fig, axes = plt.subplots(2, 2, figsize=(7.6, 5.7), constrained_layout=False)
    fig.subplots_adjust(left=0.09, right=0.98, top=0.93, bottom=0.10, wspace=0.26, hspace=0.34)
    ax_a, ax_b, ax_c, ax_d = axes.ravel()

    # Palette & grayscale-safe encodings for 5 radii / 6 key times
    time_sel_s = [100, 300, 600, 1200, 1800]
    ls_5 = ["-", "--", "-.", ":", (0, (3, 1, 1, 1))]
    mk_5 = ["o", "s", "^", "D", "v"]
    col_5 = [colors[0], colors[2], colors[4], colors[1], colors[3]]

    t1_int = np.round(res1.t_s).astype(int)
    idx1_map = {int(v): i for i, v in enumerate(t1_int)}

    _style_ax(ax_a, vc, ctx, grid_axis="y")
    _style_ax(ax_b, vc, ctx, grid_axis="y")
    for ts, col, ls, mk in zip(time_sel_s, col_5, ls_5, mk_5):
        k = idx1_map[ts]
        ax_a.plot(RADII_21_CM, T1_21[k], color=col, linestyle=ls, linewidth=1.6, marker=mk, markersize=3.2, markevery=4, label=f"$t={ts}$ s")
        ax_b.plot(RADII_21_CM, C1_21[k], color=col, linestyle=ls, linewidth=1.6, marker=mk, markersize=3.2, markevery=4, label=f"$t={ts}$ s")

    ax_a.set_xlabel("到药材中心距离 $r$ (cm)")
    ax_a.set_ylabel("药材温度 $T$ (°C)")
    ax_a.set_xlim(0.0, 2.02)
    ax_a.legend(loc="upper left", fontsize=7.2, ncol=2)
    _panel_tag(ax_a, "a", vc, ctx, x=-0.16, y=1.03)

    ax_b.set_xlabel("到药材中心距离 $r$ (cm)")
    ax_b.set_ylabel("干基含水率 $C$ (kg/kg)")
    ax_b.set_xlim(0.0, 2.02)
    ax_b.set_ylim(1.35, 2.65)
    ax_b.legend(loc="lower left", fontsize=7.2, ncol=2)
    _panel_tag(ax_b, "b", vc, ctx, x=-0.16, y=1.03)

    col_indices_5 = [0, 5, 10, 15, 20]
    rad_labels_5 = ["$r=0$ cm (中心)", "$r=0.5$ cm", "$r=1.0$ cm", "$r=1.5$ cm", "$r=2.0$ cm (表面)"]
    T_env_q1, _ = env_fn_raw(res1.t_s)

    _style_ax(ax_c, vc, ctx, grid_axis="y")
    _style_ax(ax_d, vc, ctx, grid_axis="y")
    ax_c.plot(res1.t_s, T_env_q1, color=tok["ink_secondary"], linestyle=":", linewidth=1.2, label="$T_{\\mathrm{env}}(t)$")
    for ci, lbl, col, ls in zip(col_indices_5, rad_labels_5, col_5, ls_5):
        ax_c.plot(res1.t_s, T1_21[:, ci], color=col, linestyle=ls, linewidth=1.6, label=lbl)
        ax_d.plot(res1.t_s, C1_21[:, ci], color=col, linestyle=ls, linewidth=1.6, label=lbl)

    ax_c.set_xlabel("预热时间 $t$ (s)")
    ax_c.set_ylabel("药材温度 $T$ (°C)")
    ax_c.set_xlim(0.0, 1820.0)
    ax_c.set_ylim(27.5, 43.2)
    ax_c.legend(loc="upper left", fontsize=6.9, ncol=2, frameon=True, facecolor="#FFFFFF", framealpha=0.88, edgecolor="none")
    _panel_tag(ax_c, "c", vc, ctx, x=-0.16, y=1.03)

    ax_d.set_xlabel("预热时间 $t$ (s)")
    ax_d.set_ylabel("干基含水率 $C$ (kg/kg)")
    ax_d.set_xlim(0.0, 1820.0)
    ax_d.set_ylim(1.35, 2.65)
    ax_d.legend(loc="lower left", fontsize=7.0, ncol=2)
    _panel_tag(ax_d, "d", vc, ctx, x=-0.16, y=1.03)

    reports["result_q1_fields_30min"] = _save_fig(fig, fig_dir / "result_q1_fields_30min", vc, ctx)

    # -----------------------------------------------------------------------
    # Fig 6: result_q2_fields_3h_vs_q1 (2x2 Nature double-column composite)
    # -----------------------------------------------------------------------
    fig, axes = plt.subplots(2, 2, figsize=(7.6, 5.75), constrained_layout=False)
    fig.subplots_adjust(left=0.09, right=0.98, top=0.93, bottom=0.10, wspace=0.26, hspace=0.35)
    ax_a, ax_b, ax_c, ax_d = axes.ravel()

    T_env_q2, _ = env_fn_raw(res2.t_s)
    step_s = 10  # subsample for crisp plotting of 10800 points

    _style_ax(ax_a, vc, ctx, grid_axis="y")
    _style_ax(ax_b, vc, ctx, grid_axis="y")
    ax_a.plot(t2_h[::step_s], T_env_q2[::step_s], color=tok["ink_secondary"], linestyle=":", linewidth=1.2, label="$T_{\\mathrm{env}}(t)$")
    for ci, lbl, col, ls in zip(col_indices_5, rad_labels_5, col_5, ls_5):
        ax_a.plot(t2_h[::step_s], T2_21[::step_s, ci], color=col, linestyle=ls, linewidth=1.6, label=lbl)
        ax_b.plot(t2_h[::step_s], C2_21[::step_s, ci], color=col, linestyle=ls, linewidth=1.6, label=lbl)
    ax_b.plot(t2_h[::step_s], res2.C_bar[::step_s], color=tok["ink_primary"], linestyle=(0, (1, 1)), linewidth=1.5, label="截面均值 $\\bar{C}(t)$")

    ax_a.set_xlabel("烘干时间 $t$ (h)")
    ax_a.set_ylabel("药材温度 $T$ (°C)")
    ax_a.set_xlim(0.0, 3.04)
    ax_a.set_ylim(27.0, 52.5)
    ax_a.legend(loc="lower right", fontsize=7.0, ncol=2)
    _panel_tag(ax_a, "a", vc, ctx, x=-0.16, y=1.03)

    ax_b.set_xlabel("烘干时间 $t$ (h)")
    ax_b.set_ylabel("干基含水率 $C$ (kg/kg)")
    ax_b.set_xlim(0.0, 3.04)
    ax_b.set_ylim(0.0, 2.68)
    ax_b.legend(loc="lower left", fontsize=7.0, ncol=2)
    _panel_tag(ax_b, "b", vc, ctx, x=-0.16, y=1.03)

    # Panels c & d: direct Q1 vs Q2 comparison at t = 1800 s (0.5 h)
    idx2_1800 = int(np.argmin(np.abs(res2.t_s - 1800.0)))
    idx1_1800 = idx1_map[1800]

    _style_ax(ax_c, vc, ctx, grid_axis="y")
    ax_c.plot(RADII_21_CM, T1_21[idx1_1800], color=sem["primary"], linewidth=1.8, linestyle="--", marker="o", markersize=3.4, markevery=4, label="Q1 附录2 (常物性解耦)")
    ax_c.plot(RADII_21_CM, T2_21[idx2_1800], color=sem["accent"], linewidth=1.9, linestyle="-", marker="s", markersize=3.4, markevery=4, label="Q2 附录3 (变物性强耦合)")
    ax_c.fill_between(RADII_21_CM, T1_21[idx1_1800], T2_21[idx2_1800], color=sem["accent"], alpha=0.14)
    dT_center_1800 = float(T2_21[idx2_1800, 0] - T1_21[idx1_1800, 0])
    ax_c.text(
        0.05, 0.72,
        f"$t=1800$ s (0.5 h) 对比\n中心温差 $\\Delta T_0 = {dT_center_1800:+.4f}\\ ^\\circ$C",
        transform=ax_c.transAxes,
        fontsize=7.5,
        bbox=dict(boxstyle="round,pad=0.3", facecolor="#F4F6FA", edgecolor="#D0D7DE", linewidth=0.7),
    )
    ax_c.set_xlabel("到药材中心距离 $r$ (cm)")
    ax_c.set_ylabel("温度 $T(r, 0.5\\,\\mathrm{h})$ (°C)")
    ax_c.set_xlim(0.0, 2.02)
    ax_c.legend(loc="lower right", fontsize=7.3)
    _panel_tag(ax_c, "c", vc, ctx, x=-0.16, y=1.03)

    _style_ax(ax_d, vc, ctx, grid_axis="y")
    ax_d.plot(RADII_21_CM, C1_21[idx1_1800], color=sem["primary"], linewidth=1.8, linestyle="--", marker="o", markersize=3.4, markevery=4, label="Q1 附录2 ($D(C)$)")
    ax_d.plot(RADII_21_CM, C2_21[idx2_1800], color=sem["accent"], linewidth=1.9, linestyle="-", marker="s", markersize=3.4, markevery=4, label="Q2 附录3 ($D(C,T_{\\mathrm{K}})$)")
    ax_d.fill_between(RADII_21_CM, C1_21[idx1_1800], C2_21[idx2_1800], color=sem["primary"], alpha=0.14)
    dC_surf_1800 = float(C2_21[idx2_1800, -1] - C1_21[idx1_1800, -1])
    ax_d.text(
        0.05, 0.48,
        f"$t=1800$ s (0.5 h) 对比\n表面含水率差 $\\Delta C_s = {dC_surf_1800:+.4f}$ kg/kg",
        transform=ax_d.transAxes,
        fontsize=7.5,
        bbox=dict(boxstyle="round,pad=0.3", facecolor="#F4F6FA", edgecolor="#D0D7DE", linewidth=0.7),
    )
    ax_d.set_xlabel("到药材中心距离 $r$ (cm)")
    ax_d.set_ylabel("干基含水率 $C(r, 0.5\\,\\mathrm{h})$ (kg/kg)")
    ax_d.set_xlim(0.0, 2.02)
    ax_d.legend(loc="lower left", fontsize=7.3, frameon=True, facecolor="#FFFFFF", framealpha=0.92, edgecolor="none")
    _panel_tag(ax_d, "d", vc, ctx, x=-0.16, y=1.03)

    reports["result_q2_fields_3h_vs_q1"] = _save_fig(fig, fig_dir / "result_q2_fields_3h_vs_q1", vc, ctx)
    return reports


def run_q1_q2(
    mode: str = "official",
    project_root: Path | str | None = None,
    N: Optional[int] = None,
    beta: float = 2.0,
    skip_plots: bool = False,
) -> dict:
    """Execute full Q1 and Q2 pipeline: solve, export Excel, verify, freeze JSON, plot."""
    root = PROJECT_ROOT if project_root is None else Path(project_root).resolve()
    if mode not in ("official", "synthetic"):
        raise ValueError(f"Unsupported mode={mode!r}; expected 'official' or 'synthetic'.")

    N_use = (200 if mode == "official" else 120) if N is None else int(N)

    # Output directories strictly per contract
    excel_dir = root if mode == "official" else (root / "out_synthetic")
    fig_dir = (root / "figures") if mode == "official" else (root / "out_synthetic" / "figures")
    summary_dir = root / "results" / mode
    excel_dir.mkdir(parents=True, exist_ok=True)
    summary_dir.mkdir(parents=True, exist_ok=True)

    env_data = load_env_data(mode=mode, project_root=root)
    env_fn_raw = make_env_fn(env_data, smooth=False)
    env_fn_smooth = make_env_fn(env_data, smooth=True)

    # --- Solve Q1 (0..1800 s, step 1 s, NO t=0 in Excel) ---
    t_eval_q1 = np.arange(1.0, 1800.0 + 1.0, 1.0, dtype=float)
    res1 = solve_drying_1d(
        props_appendix2,
        env_fn_raw,
        t_end_s=1800.0,
        N=N_use,
        beta=beta,
        rtol=1.0e-8,
        atol=1.0e-10,
        t_eval=t_eval_q1,
    )
    T1_21, C1_21 = res1.sample_at_radii_cm(RADII_21_CM)
    assert not np.isnan(T1_21).any() and not np.isnan(C1_21).any(), "NaN in Q1 output"
    assert res1.mass_balance_rel_err < 1.0e-4, f"Q1 mass error too high: {res1.mass_balance_rel_err}"

    p_res1 = write_result1(
        excel_dir / "result1.xlsx",
        res1.t_s,
        T1_21,
        C1_21,
        mode=mode,
        project_root=root,
    )

    # --- Solve Q2 (0..10800 s, step 1 s, NO t=0 in Excel) ---
    t_eval_q2 = np.arange(1.0, 10800.0 + 1.0, 1.0, dtype=float)
    res2 = solve_drying_1d(
        props_appendix3,
        env_fn_raw,
        t_end_s=10800.0,
        N=N_use,
        beta=beta,
        rtol=1.0e-8,
        atol=1.0e-10,
        t_eval=t_eval_q2,
    )
    T2_21, C2_21 = res2.sample_at_radii_cm(RADII_21_CM)
    assert not np.isnan(T2_21).any() and not np.isnan(C2_21).any(), "NaN in Q2 output"
    assert res2.mass_balance_rel_err < 1.0e-4, f"Q2 mass error too high: {res2.mass_balance_rel_err}"

    p_res2 = write_result2(
        excel_dir / "result2.xlsx",
        res2.t_s,
        T2_21,
        C2_21,
        mode=mode,
        project_root=root,
    )

    # --- Extract exact paper tables 1-4 ---
    col_indices_5 = [0, 5, 10, 15, 20]
    table1 = _extract_table_rows(res1.t_s, T1_21, TABLE12_TIMES_S, col_indices_5, [int(x) for x in TABLE12_TIMES_S])
    table2 = _extract_table_rows(res1.t_s, C1_21, TABLE12_TIMES_S, col_indices_5, [int(x) for x in TABLE12_TIMES_S])
    table3 = _extract_table_rows(res2.t_s, T2_21, TABLE34_TIMES_S, col_indices_5, [float(x) for x in TABLE34_TIMES_H])
    table4 = _extract_table_rows(res2.t_s, C2_21, TABLE34_TIMES_S, col_indices_5, [float(x) for x in TABLE34_TIMES_H])

    # Build reference numpy arrays for verification
    T1_ref = np.array([row["values"] for row in table1["rows"]], dtype=float)
    C1_ref = np.array([row["values"] for row in table2["rows"]], dtype=float)
    T2_ref = np.array([row["values"] for row in table3["rows"]], dtype=float)
    C2_ref = np.array([row["values"] for row in table4["rows"]], dtype=float)

    # Use unrounded matrices for exact grid/tolerance error norm
    t1_idx = [int(t) - 1 for t in TABLE12_TIMES_S]
    t2_idx = [int(t) - 1 for t in TABLE34_TIMES_S]
    verif = _run_basic_verification(
        env_fn_raw,
        N_use,
        beta,
        T1_21[np.ix_(t1_idx, col_indices_5)],
        C1_21[np.ix_(t1_idx, col_indices_5)],
        T2_21[np.ix_(t2_idx, col_indices_5)],
        C2_21[np.ix_(t2_idx, col_indices_5)],
    )

    # Q1 vs Q2 overlap comparison at t = 1800 s (0.5 h)
    q1_vs_q2_1800 = {
        "T_center_diff_C": round(float(T2_21[1799, 0] - T1_21[1799, 0]), 4),
        "T_surf_diff_C": round(float(T2_21[1799, -1] - T1_21[1799, -1]), 4),
        "C_center_diff_kgkg": round(float(C2_21[1799, 0] - C1_21[1799, 0]), 4),
        "C_surf_diff_kgkg": round(float(C2_21[1799, -1] - C1_21[1799, -1]), 4),
        "C_bar_q1_1800s": round(float(res1.C_bar[-1]), 4),
        "C_bar_q2_1800s": round(float(res2.C_bar[1799]), 4),
    }

    q1_summary = {
        "question": "Q1",
        "mode": mode,
        "grid_N": N_use,
        "beta": beta,
        "t_range_s": [1, 1800],
        "input_source": env_data["source"],
        "input_sha256": env_data["sha256"],
        "table_data": {
            "table1_temperature_C": table1,
            "table2_moisture_kgkg": table2,
        },
        "key_metrics": {
            "T_center_1800s_C": round(float(T1_21[-1, 0]), 4),
            "T_surf_1800s_C": round(float(T1_21[-1, -1]), 4),
            "T_grad_1800s_C": round(float(T1_21[-1, -1] - T1_21[-1, 0]), 4),
            "C_center_1800s_kgkg": round(float(C1_21[-1, 0]), 4),
            "C_surf_1800s_kgkg": round(float(C1_21[-1, -1]), 4),
            "C_bar_1800s_kgkg": round(float(res1.C_bar[-1]), 4),
            "T_min_C": round(float(np.min(T1_21)), 4),
            "T_max_C": round(float(np.max(T1_21)), 4),
            "C_min_kgkg": round(float(np.min(C1_21)), 4),
            "C_max_kgkg": round(float(np.max(C1_21)), 4),
            "mass_err_abs": res1.mass_balance_abs_err,
            "mass_err_rel": res1.mass_balance_rel_err,
            "cpu_sec": round(res1.cpu_sec, 4),
            "method": res1.method,
            "nfev": res1.nfev,
            "njev": res1.njev,
        },
        "verification": {
            "N_coarse": verif["N_coarse"],
            "grid_max_abs_dT_C": verif["q1_grid_max_abs_dT_C"],
            "grid_max_abs_dC_kgkg": verif["q1_grid_max_abs_dC_kgkg"],
        },
        "excel_path": str(p_res1.relative_to(root).as_posix()),
        "sha256": file_sha256(p_res1),
    }

    q2_summary = {
        "question": "Q2",
        "mode": mode,
        "grid_N": N_use,
        "beta": beta,
        "t_range_s": [1, 10800],
        "t_range_h": [round(1.0 / 3600.0, 6), 3.0],
        "input_source": env_data["source"],
        "input_sha256": env_data["sha256"],
        "table_data": {
            "table3_temperature_C": table3,
            "table4_moisture_kgkg": table4,
        },
        "key_metrics": {
            "T_center_3h_C": round(float(T2_21[-1, 0]), 4),
            "T_surf_3h_C": round(float(T2_21[-1, -1]), 4),
            "T_grad_3h_C": round(float(T2_21[-1, -1] - T2_21[-1, 0]), 4),
            "C_center_3h_kgkg": round(float(C2_21[-1, 0]), 4),
            "C_surf_3h_kgkg": round(float(C2_21[-1, -1]), 4),
            "C_bar_3h_kgkg": round(float(res2.C_bar[-1]), 4),
            "T_min_C": round(float(np.min(T2_21)), 4),
            "T_max_C": round(float(np.max(T2_21)), 4),
            "C_min_kgkg": round(float(np.min(C2_21)), 4),
            "C_max_kgkg": round(float(np.max(C2_21)), 4),
            "mass_err_abs": res2.mass_balance_abs_err,
            "mass_err_rel": res2.mass_balance_rel_err,
            "cpu_sec": round(res2.cpu_sec, 4),
            "method": res2.method,
            "nfev": res2.nfev,
            "njev": res2.njev,
        },
        "q1_vs_q2_at_1800s": q1_vs_q2_1800,
        "verification": {
            "N_coarse": verif["N_coarse"],
            "grid_max_abs_dT_C": verif["q2_grid_max_abs_dT_C"],
            "grid_max_abs_dC_kgkg": verif["q2_grid_max_abs_dC_kgkg"],
            "tol_max_abs_dT_C": verif["q2_tol_max_abs_dT_C"],
            "tol_max_abs_dC_kgkg": verif["q2_tol_max_abs_dC_kgkg"],
        },
        "excel_path": str(p_res2.relative_to(root).as_posix()),
        "sha256": file_sha256(p_res2),
    }

    (summary_dir / "q1_summary.json").write_text(
        json.dumps(q1_summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (summary_dir / "q2_summary.json").write_text(
        json.dumps(q2_summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    fig_reports = {}
    if not skip_plots:
        fig_reports = generate_q1_q2_figures(
            fig_dir=fig_dir,
            env_data=env_data,
            env_fn_raw=env_fn_raw,
            env_fn_smooth=env_fn_smooth,
            res1=res1,
            res2=res2,
            T1_21=T1_21,
            C1_21=C1_21,
            T2_21=T2_21,
            C2_21=C2_21,
            N_main=N_use,
            beta=beta,
        )

    # Freeze official Q1/Q2 ledger for downstream paper_claims aggregation
    if mode == "official":
        q1_m = q1_summary["key_metrics"]
        q2_m = q2_summary["key_metrics"]
        frozen = {
            "mode": "official",
            "grid_N": N_use,
            "beta": beta,
            "tables": {
                "table1_temperature_C": table1,
                "table2_moisture_kgkg": table2,
                "table3_temperature_C": table3,
                "table4_moisture_kgkg": table4,
            },
            "q1_metrics": q1_m,
            "q2_metrics": q2_m,
            "q1_vs_q2_at_1800s": q1_vs_q2_1800,
            "verification": verif,
            "excels": {
                "result1": {"path": q1_summary["excel_path"], "sha256": q1_summary["sha256"]},
                "result2": {"path": q2_summary["excel_path"], "sha256": q2_summary["sha256"]},
            },
            "figure_qa": {k: v.get("qa", {}) for k, v in fig_reports.items()},
            "paper_claims": {
                "q1_T_center_1800s": {
                    "value": q1_m["T_center_1800s_C"],
                    "unit": "°C",
                    "label": "Q1 1800 s 药材中心温度",
                    "context_keywords": ["问题1", "1800", "中心", "温度"],
                    "source": "results/official/q1_summary.json",
                },
                "q1_T_surf_1800s": {
                    "value": q1_m["T_surf_1800s_C"],
                    "unit": "°C",
                    "label": "Q1 1800 s 药材表面温度",
                    "context_keywords": ["问题1", "1800", "表面", "温度"],
                    "source": "results/official/q1_summary.json",
                },
                "q1_C_center_1800s": {
                    "value": q1_m["C_center_1800s_kgkg"],
                    "unit": "kg/kg",
                    "label": "Q1 1800 s 药材中心含水率",
                    "context_keywords": ["问题1", "1800", "中心", "含水率"],
                    "source": "results/official/q1_summary.json",
                },
                "q1_C_surf_1800s": {
                    "value": q1_m["C_surf_1800s_kgkg"],
                    "unit": "kg/kg",
                    "label": "Q1 1800 s 药材表面含水率",
                    "context_keywords": ["问题1", "1800", "表面", "含水率"],
                    "source": "results/official/q1_summary.json",
                },
                "q2_T_center_3h": {
                    "value": q2_m["T_center_3h_C"],
                    "unit": "°C",
                    "label": "Q2 3 h 药材中心温度",
                    "context_keywords": ["问题2", "3", "中心", "温度"],
                    "source": "results/official/q2_summary.json",
                },
                "q2_T_surf_3h": {
                    "value": q2_m["T_surf_3h_C"],
                    "unit": "°C",
                    "label": "Q2 3 h 药材表面温度",
                    "context_keywords": ["问题2", "3", "表面", "温度"],
                    "source": "results/official/q2_summary.json",
                },
                "q2_C_center_3h": {
                    "value": q2_m["C_center_3h_kgkg"],
                    "unit": "kg/kg",
                    "label": "Q2 3 h 药材中心含水率",
                    "context_keywords": ["问题2", "3", "中心", "含水率"],
                    "source": "results/official/q2_summary.json",
                },
                "q2_C_surf_3h": {
                    "value": q2_m["C_surf_3h_kgkg"],
                    "unit": "kg/kg",
                    "label": "Q2 3 h 药材表面含水率",
                    "context_keywords": ["问题2", "3", "表面", "含水率"],
                    "source": "results/official/q2_summary.json",
                },
                "q1_mass_err_rel": {
                    "value": q1_m["mass_err_rel"],
                    "unit": "",
                    "label": "Q1 全局水分质量守恒相对误差",
                    "context_keywords": ["问题1", "质量守恒"],
                    "source": "results/official/q1_summary.json",
                },
                "q2_mass_err_rel": {
                    "value": q2_m["mass_err_rel"],
                    "unit": "",
                    "label": "Q2 全局水分质量守恒相对误差",
                    "context_keywords": ["问题2", "质量守恒"],
                    "source": "results/official/q2_summary.json",
                },
            },
        }
        (root / "results" / "q1_q2_frozen.json").write_text(
            json.dumps(frozen, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    return {
        "q1_summary": q1_summary,
        "q2_summary": q2_summary,
        "figure_reports": fig_reports,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Solve Q1 (0-1800 s) and Q2 (0-3 h) drying models.")
    parser.add_argument("--mode", choices=("official", "synthetic"), default="official")
    parser.add_argument("--N", type=int, default=None, help="Radial FVM cells (default: 200 official / 120 synthetic)")
    parser.add_argument("--beta", type=float, default=2.0, help="Near-wall tanh clustering parameter")
    parser.add_argument("--skip-plots", action="store_true", help="Skip figure generation")
    args = parser.parse_args()

    out = run_q1_q2(mode=args.mode, N=args.N, beta=args.beta, skip_plots=args.skip_plots)
    q1m = out["q1_summary"]["key_metrics"]
    q2m = out["q2_summary"]["key_metrics"]
    print(f"[{args.mode}] Q1 done: T(0,1800)={q1m['T_center_1800s_C']:.4f} C, T(2,1800)={q1m['T_surf_1800s_C']:.4f} C, "
          f"C(0,1800)={q1m['C_center_1800s_kgkg']:.4f}, C(2,1800)={q1m['C_surf_1800s_kgkg']:.4f}, "
          f"mass_err={q1m['mass_err_rel']:.2e}")
    print(f"[{args.mode}] Q2 done: T(0,3h)={q2m['T_center_3h_C']:.4f} C, T(2,3h)={q2m['T_surf_3h_C']:.4f} C, "
          f"C(0,3h)={q2m['C_center_3h_kgkg']:.4f}, C(2,3h)={q2m['C_surf_3h_kgkg']:.4f}, "
          f"mass_err={q2m['mass_err_rel']:.2e}")
    for name, rep in out["figure_reports"].items():
        qa = rep.get("qa", {})
        print(f"  fig {name}: QA={qa.get('status')} warnings={qa.get('warnings', [])} issues={qa.get('issues', [])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
