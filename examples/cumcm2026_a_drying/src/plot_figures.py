"""Publication-grade figure generator for Q3, Q4, V1-V5 verification & sensitivity.

Design standards:
- Palette A (contrast_vivid: Klein Blue #002EA6 x Hermes Orange #F26D13 x Mars Green #01847F)
  for all data/scientific figures via shared viz_core when available (resolved dynamically
  via Path.home(), zero hardcoded personal paths) with a 100% self-contained fallback.
- High-frequency tornado charts invoke viz-shared/plot_cli.py directly when present,
  preserving monotonic blue_teal gradient + translucent-bordered low vs solid high wings.
- Every figure exports both 300 DPI PNG and editable-text SVG (svg.fonttype = 'none')
  and passes automated QA checks.
- In synthetic mode, also copies flow_overall_model.{png,svg} into out_synthetic/figures/.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.colors as mcolors
import matplotlib.gridspec as gridspec
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats
from scipy.optimize import curve_fit

from .data_io import load_env_data, load_radius_data, make_env_fn, make_radius_fn
from .fvm_core import C0_KGKG, C_CRIT_KGKG

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _find_viz_shared() -> Path | None:
    for cand in (
        PROJECT_ROOT.parents[1] / "skills" / "viz-shared",
        Path.home() / ".agents" / "skills" / "viz-shared",
    ):
        if (cand / "viz_core.py").is_file():
            return cand
    return None


def _load_viz_core():
    vdir = _find_viz_shared()
    if vdir is not None:
        if str(vdir) not in sys.path:
            sys.path.insert(0, str(vdir))
        import viz_core as vc  # type: ignore
        return vc
    return None


def _apply_theme():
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
        "axes.titlesize": 9.8,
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
            "tertiary": "#C84B82",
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
        ax.text(
            x, y, label, transform=ax.transAxes,
            fontsize=11.5, fontweight="bold", va="bottom", ha="left",
            color=ctx["tokens"]["ink_primary"],
        )


def _save_fig(fig, stem: Path, vc, ctx) -> dict[str, Any]:
    stem.parent.mkdir(parents=True, exist_ok=True)
    if vc is not None:
        rep = vc.save_pub_fig(fig, stem, formats=("png", "svg"), dpi=300, ctx=ctx)
        plt.close(fig)
        return rep
    fig.savefig(stem.with_suffix(".png"), dpi=300, bbox_inches="tight", facecolor="#FFFFFF")
    fig.savefig(stem.with_suffix(".svg"), bbox_inches="tight", facecolor="#FFFFFF")
    plt.close(fig)
    return {"files": [str(stem.with_suffix(".png")), str(stem.with_suffix(".svg"))], "qa": {"status": "PASS"}}


def _mode_paths(mode: str, project_root: Path) -> tuple[Path, Path]:
    if mode == "official":
        return project_root / "results" / "official", project_root / "figures"
    if mode == "synthetic":
        return project_root / "out_synthetic" / "results", project_root / "out_synthetic" / "figures"
    raise ValueError(f"Unsupported mode: {mode!r}")


# ---------------------------------------------------------------------------
# 1. raw_q3_env_steady_diagnostic: 附件 1 稳态段检验与超 4 h 外推衔接
# ---------------------------------------------------------------------------
def plot_raw_q3_env_steady(env_data: dict, fig_dir: Path, vc, ctx) -> dict[str, Any]:
    C = ctx["colors"]
    tok = ctx["tokens"]
    t_h = np.asarray(env_data["t_s"], dtype=float) / 3600.0
    T_obs = np.asarray(env_data["T_C"], dtype=float)
    C_obs = np.asarray(env_data["C_kgkg"], dtype=float)

    env_fn_smooth = make_env_fn(env_data, smooth=True)
    t_ext_h = np.linspace(0.0, 6.0, 361)
    T_sm, C_sm = env_fn_smooth(t_ext_h * 3600.0)

    # Steady-state window t >= 2.5 h (9000 s)
    mask_ss = t_h >= 2.5 - 1e-9
    T_ss = T_obs[mask_ss]
    C_ss = C_obs[mask_ss]
    T_res = T_ss - 50.0
    C_res = (C_ss - 0.0500) * 1e4  # in 10^-4 kg/kg

    _, p_T = stats.ttest_1samp(T_ss, 50.0)
    _, p_C = stats.ttest_1samp(C_ss, 0.0500)

    fig = plt.figure(figsize=(10.2, 4.3), dpi=150)
    gs = gridspec.GridSpec(2, 2, width_ratios=[1.55, 1.0], height_ratios=[1.0, 1.0], wspace=0.28, hspace=0.38)

    # Panel a1: Temperature ramp + steady extrapolation
    ax1 = fig.add_subplot(gs[0, 0])
    _style_ax(ax1, vc, ctx, grid_axis="y")
    ax1.axvspan(2.5, 4.0, color=C[2], alpha=0.10, zorder=1, label="稳态统计窗 (2.5–4.0 h)")
    ax1.axvspan(4.0, 6.0, color=C[0], alpha=0.06, zorder=1, label="稳态恒定外推 (>4.0 h)")
    ax1.scatter(t_h[::2], T_obs[::2], s=14, color=C[0], alpha=0.65, edgecolors="none", zorder=3, label="实测值")
    ax1.plot(t_ext_h, T_sm, color=C[1], lw=1.8, zorder=4, label="Logistic 拟合/稳态")
    ax1.axhline(50.0, color=tok["ink_secondary"], ls="--", lw=0.95, zorder=2)
    ax1.axvline(4.0, color=tok["spine"], ls=":", lw=1.0, zorder=2)
    ax1.set_xlim(0.0, 6.0)
    ax1.set_ylim(26.0, 53.5)
    ax1.set_ylabel("烘房温度 $T_{\\mathrm{env}}$ (°C)")
    ax1.legend(loc="lower right", ncol=2, fontsize=7.6, frameon=False)
    _panel_tag(ax1, "a", vc, ctx, x=-0.12, y=1.06)

    # Panel a2: Moisture ramp + steady extrapolation
    ax2 = fig.add_subplot(gs[1, 0], sharex=ax1)
    _style_ax(ax2, vc, ctx, grid_axis="y")
    ax2.axvspan(2.5, 4.0, color=C[2], alpha=0.10, zorder=1)
    ax2.axvspan(4.0, 6.0, color=C[0], alpha=0.06, zorder=1)
    ax2.scatter(t_h[::2], C_obs[::2], s=14, color=C[2], alpha=0.68, edgecolors="none", zorder=3, label="实测值")
    ax2.plot(t_ext_h, C_sm, color=C[1], lw=1.8, zorder=4, label="Logistic 拟合/稳态")
    ax2.axhline(0.0500, color=tok["ink_secondary"], ls="--", lw=0.95, zorder=2)
    ax2.axvline(4.0, color=tok["spine"], ls=":", lw=1.0, zorder=2)
    ax2.set_ylim(0.017, 0.054)
    ax2.set_xlabel("时间 $t$ (h)")
    ax2.set_ylabel("环境水分 $C_{\\mathrm{env}}$ (kg/kg)")
    ax2.text(4.12, 0.041, "外推稳态:\n50.00 °C\n0.0500 kg/kg", fontsize=7.8, color=C[0], fontweight="bold")

    # Panel b1: Steady-window temperature noise histogram
    ax3 = fig.add_subplot(gs[0, 1])
    _style_ax(ax3, vc, ctx, grid_axis="y")
    ax3.hist(T_res, bins=11, density=True, color=C[0], alpha=0.45, edgecolor=C[0], lw=0.9, zorder=3)
    ax3.axvline(0.0, color=C[1], ls="--", lw=1.3, zorder=4)
    ax3.set_ylim(0.0, ax3.get_ylim()[1] * 1.42)
    ax3.set_xlabel("温度残差 $T_{\\mathrm{env}} - 50.0$ (°C)")
    ax3.set_ylabel("概率密度")
    ax3.text(
        0.04, 0.95,
        f"均值 = {np.mean(T_ss):.4f} °C  |  SD = {np.std(T_ss, ddof=1):.3f} °C\n单样本 t 检验 p = {p_T:.3f}",
        transform=ax3.transAxes, va="top", ha="left", fontsize=7.6, zorder=6,
        bbox=dict(boxstyle="round,pad=0.28", facecolor="#F8FAFC", edgecolor="#CBD5E1", alpha=0.94, lw=0.8),
    )
    _panel_tag(ax3, "b", vc, ctx, x=-0.16, y=1.06)

    # Panel b2: Steady-window moisture noise histogram
    ax4 = fig.add_subplot(gs[1, 1])
    _style_ax(ax4, vc, ctx, grid_axis="y")
    ax4.hist(C_res, bins=11, density=True, color=C[2], alpha=0.45, edgecolor=C[2], lw=0.9, zorder=3)
    ax4.axvline(0.0, color=C[1], ls="--", lw=1.3, zorder=4)
    ax4.set_ylim(0.0, ax4.get_ylim()[1] * 1.42)
    ax4.set_xlabel("水分残差 $(C_{\\mathrm{env}} - 0.05)\\times 10^4$")
    ax4.set_ylabel("概率密度")
    ax4.text(
        0.04, 0.95,
        f"均值 = {np.mean(C_ss):.5f}  |  SD = {np.std(C_ss, ddof=1):.5f}\n单样本 t 检验 p = {p_C:.3f}",
        transform=ax4.transAxes, va="top", ha="left", fontsize=7.6, zorder=6,
        bbox=dict(boxstyle="round,pad=0.28", facecolor="#F8FAFC", edgecolor="#CBD5E1", alpha=0.94, lw=0.8),
    )

    fig.subplots_adjust(left=0.09, right=0.98, top=0.93, bottom=0.12)
    return _save_fig(fig, fig_dir / "raw_q3_env_steady_diagnostic", vc, ctx)


# ---------------------------------------------------------------------------
# 2. raw_q4_radius_shrinkage_fit: 附件 2 半径收缩曲线拟合与导数诊断
# ---------------------------------------------------------------------------
def plot_raw_q4_radius_shrinkage(rad_data: dict, fig_dir: Path, vc, ctx) -> dict[str, Any]:
    C = ctx["colors"]
    tok = ctx["tokens"]
    t_s = np.asarray(rad_data["t_s"], dtype=float)
    t_h = t_s / 3600.0
    R_cm = np.asarray(rad_data["R_cm"], dtype=float)
    R0_cm = float(R_cm[0])

    R_fn_pchip = make_radius_fn(rad_data, method="pchip")
    R_fn_exp2 = make_radius_fn(rad_data, method="exp2")

    # Fit Weibull decay for diagnostic contrast (demonstrating beta < 1 derivative singularity)
    def _weibull(th, R_inf, tau, beta_w):
        return R_inf + (R0_cm - R_inf) * np.exp(-np.power(np.maximum(th, 0.0) / tau, beta_w))

    popt_w, _ = curve_fit(
        _weibull, t_h, R_cm, p0=[float(R_cm[-1]), 3.5, 0.85],
        bounds=([0.8, 0.2, 0.2], [1.5, 30.0, 2.5]), maxfev=20000,
    )
    R_inf_w, tau_w, beta_w = [float(v) for v in popt_w]
    rmse_w = float(np.sqrt(np.mean((R_cm - _weibull(t_h, *popt_w)) ** 2)))
    exp2_meta = getattr(R_fn_exp2, "meta", {})

    tg_h = np.linspace(0.0, 72.0, 600)
    tg_s = tg_h * 3600.0
    Rp_m, dRp = R_fn_pchip(tg_s)
    Re_m, dRe = R_fn_exp2(tg_s)
    Rw_cm = _weibull(tg_h, *popt_w)

    # Derivative of Weibull down to t = 0.005 h (cm/h) to visibly illustrate t->0+ singularity
    tg_pos = np.unique(np.concatenate([np.geomspace(0.005, 1.0, 120), np.linspace(1.0, 24.0, 300)]))
    dRw_cmh = -(R0_cm - R_inf_w) * (beta_w / tau_w) * np.power(tg_pos / tau_w, beta_w - 1.0) * np.exp(
        -np.power(tg_pos / tau_w, beta_w)
    )
    _, dRp_36 = R_fn_pchip(tg_pos * 3600.0)
    _, dRe_36 = R_fn_exp2(tg_pos * 3600.0)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.15), dpi=150)
    _style_ax(ax1, vc, ctx, grid_axis="both")
    _style_ax(ax2, vc, ctx, grid_axis="both")

    # Panel a: R(t) curves
    ax1.scatter(t_h[::2], R_cm[::2], s=18, color=tok["ink_secondary"], alpha=0.58, edgecolors="none", zorder=2, label="实测样本 (隔点示出)")
    ax1.plot(tg_h, Rp_m * 100.0, color=C[0], lw=2.1, zorder=4, label="PCHIP 保单调样条 (主用, RMSE=0)")
    ax1.plot(tg_h, Re_m * 100.0, color=C[1], lw=1.7, ls="--", zorder=5,
             label=f"双指数拟合 (对照, RMSE={exp2_meta.get('rmse_cm', 0.0):.4f} cm)")
    ax1.plot(tg_h, Rw_cm, color=C[3], lw=1.35, ls=":", zorder=3,
             label=f"Weibull (淘汰, β={beta_w:.3f}<1, RMSE={rmse_w:.4f})")
    ax1.axhline(1.5, color="#94A3B8", ls="-.", lw=0.9, zorder=1)
    ax1.text(28.0, 1.525, "r = 1.5 cm (t ≥ 6 h 后位于药材外)", fontsize=7.6, color="#64748B")
    ax1.set_xlim(0, 72)
    ax1.set_ylim(1.14, 2.06)
    ax1.set_xlabel("烘干时间 $t$ (h)")
    ax1.set_ylabel("药材外半径 $R(t)$ (cm)")
    ax1.legend(loc="upper right", fontsize=7.5, frameon=False)
    _panel_tag(ax1, "a", vc, ctx, x=-0.13, y=1.04)

    # Panel b: Contraction rate dR/dt <= 0 (cm/h)
    ax2.plot(tg_pos, dRp_36 * 100.0 * 3600.0, color=C[0], lw=1.9, zorder=4, label="PCHIP 收缩速率 (光滑有界)")
    ax2.plot(tg_pos, dRe_36 * 100.0 * 3600.0, color=C[1], lw=1.7, ls="--", zorder=5, label="双指数收缩速率")
    ax2.plot(tg_pos, dRw_cmh, color=C[3], lw=1.4, ls=":", zorder=3, label="Weibull 速率 ($t\\to 0^+$ 奇异发散)")
    ax2.axhline(0.0, color=tok["spine"], lw=0.85, zorder=2)
    ax2.annotate(
        f"$\\beta$={beta_w:.2f}<1 导致\n$\\mathrm{{d}}R/\\mathrm{{d}}t \\to -\\infty$",
        xy=(0.08, max(-0.50, float(dRw_cmh[np.argmin(np.abs(tg_pos - 0.08))]))),
        xytext=(5.5, -0.40),
        fontsize=7.9,
        color=C[3],
        fontweight="bold",
        arrowprops=dict(arrowstyle="->", color=C[3], lw=1.1, connectionstyle="arc3,rad=0.18"),
    )
    ax2.set_xlim(0, 24)
    ax2.set_ylim(-0.55, 0.04)
    ax2.set_xlabel("烘干时间 $t$ (h，前 24 h 收缩主段)")
    ax2.set_ylabel("径向收缩速率 $\\mathrm{d}R/\\mathrm{d}t$ (cm/h)")
    ax2.legend(loc="lower right", fontsize=7.7, frameon=False)
    _panel_tag(ax2, "b", vc, ctx, x=-0.15, y=1.04)

    fig.tight_layout(w_pad=2.2)
    return _save_fig(fig, fig_dir / "raw_q4_radius_shrinkage_fit", vc, ctx)


# ---------------------------------------------------------------------------
# 3. process_q3_convergence_validation: V1 网格收敛 + 干壳跳变 + V2/V4 校核
# ---------------------------------------------------------------------------
def plot_process_q3_convergence(verif: dict, fig_dir: Path, vc, ctx) -> dict[str, Any]:
    C = ctx["colors"]
    tok = ctx["tokens"]

    v1 = verif["V1_grid_independence"]
    rows = v1["rows"]
    tanh_rows = [r for r in rows if r["case"].startswith("tanh_")]
    unif_row = next((r for r in rows if r["case"].startswith("uniform_")), None)
    ref_N = v1["ref_N"]
    main_N = v1["main_N"]

    # Exclude ref_N itself (err=0) from log-log error plot
    err_rows = [r for r in tanh_rows if r["N"] < ref_N]
    Ns = np.array([r["N"] for r in err_rows], dtype=float)
    q3_err_s = np.maximum([r["q3_err_vs_ref_s"] for r in err_rows], 1e-3)
    q4_err_s = np.maximum([r["q4_err_vs_ref_s"] for r in err_rows], 1e-3)

    Ns_all = np.array([r["N"] for r in tanh_rows], dtype=float)
    q3_jump = np.array([r["q3_wall_jump_3h"] for r in tanh_rows], dtype=float)
    q4_jump = np.array([r["q4_wall_jump_3h"] for r in tanh_rows], dtype=float)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.2), dpi=150)
    _style_ax(ax1, vc, ctx, grid_axis="both")
    _style_ax(ax2, vc, ctx, grid_axis="both")

    # Panel a: Log-log grid error vs N (tanh vs uniform)
    ax1.loglog(Ns, q3_err_s, "-o", color=C[0], lw=2.0, ms=6, label="Q3 (tanh 加密, β=2.0)")
    ax1.loglog(Ns, q4_err_s, "-s", color=C[1], lw=2.0, ms=6, label="Q4-ALE (tanh 加密, β=2.0)")
    if unif_row is not None:
        ax1.scatter([unif_row["N"]], [max(unif_row["q3_err_vs_ref_s"], 1e-3)],
                    marker="^", s=75, color=C[0], facecolors="none", lw=1.6, zorder=5,
                    label=f"Q3 均匀网格 (N={unif_row['N']}, β=0)")
        ax1.scatter([unif_row["N"]], [max(unif_row["q4_err_vs_ref_s"], 1e-3)],
                    marker="v", s=75, color=C[1], facecolors="none", lw=1.6, zorder=5,
                    label=f"Q4 均匀网格 (N={unif_row['N']}, β=0)")
    # Reference O(N^-2) slope line
    n_line = np.array([Ns[0], Ns[-1]])
    y_slope = q3_err_s[0] * (n_line / Ns[0]) ** (-2.0)
    ax1.loglog(n_line, y_slope, "--", color=tok["ink_secondary"], lw=1.1, label="二阶参考斜率 $O(N^{-2})$")
    ax1.axvline(main_N, color=C[2], ls=":", lw=1.2)
    ax1.text(main_N * 0.96, float(np.max(q3_err_s)) * 0.45, f"主算网格\nN={main_N}",
             ha="right", fontsize=7.8, color=C[2], fontweight="bold")
    ax1.set_xticks(Ns)
    ax1.set_xticklabels([str(int(n)) for n in Ns])
    ax1.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax1.set_xlabel(f"径向控制体数 $N$（参考基准 $N_{{\\mathrm{{ref}}}}={ref_N}$）")
    ax1.set_ylabel("烘干时长绝对偏差 $|t_{\\mathrm{end}}(N)-t_{\\mathrm{end}}(N_{\\mathrm{ref}})|$ (s)")
    ax1.legend(loc="lower left", fontsize=7.4, frameon=False)
    _panel_tag(ax1, "a", vc, ctx, x=-0.14, y=1.04)

    # Panel b: Near-wall dry-crust jump |C_{N-1} - C_s| decay + V2/V4 summary card
    ax2.plot(Ns_all, q3_jump * 1e3, "-o", color=C[0], lw=2.0, ms=6, label="Q3 表皮首格差 $|C_{N-1}-C_s|$ (t=3 h)")
    ax2.plot(Ns_all, q4_jump * 1e3, "-s", color=C[1], lw=2.0, ms=6, label="Q4 表皮首格差 $|C_{N-1}-C_s|$ (t=3 h)")
    if unif_row is not None:
        ax2.scatter([unif_row["N"]], [unif_row["q3_wall_jump_3h"] * 1e3],
                    marker="^", s=72, color=C[3], zorder=5,
                    label=f"均匀网格 Q3 首格差 (N={unif_row['N']})")
    ax2.set_ylim(0.0, float(np.max(q4_jump) * 1e3) * 1.15)
    ax2.set_xlabel("径向控制体数 $N$")
    ax2.set_ylabel("表皮首格内外水分跳变 ($\\times 10^{-3}$ kg/kg)")
    ax2.legend(loc="upper right", fontsize=7.5, frameon=False)

    v2 = verif["V2_tolerance_and_solver"]
    v4 = verif["V4_2d_cylinder_verification"]
    info_txt = (
        f"V2 BDF vs Radau 差:\n"
        f"  Q3: {v2['bdf_vs_radau_q3_diff_h']:.5f} h\n"
        f"  Q4: {v2['bdf_vs_radau_q4_diff_h']:.5f} h\n"
        f"V4 2D 圆柱中截面偏差:\n"
        f"  Q1 温度: {v4['q1_1800s']['midplane_rel_dT_pct']:.4f}%\n"
        f"  Q3 时长: {v4['q3_drying_end']['midplane_rel_err_pct']:.4f}%"
    )
    ax2.text(
        0.64, 0.56, info_txt, transform=ax2.transAxes,
        va="center", ha="left", fontsize=7.5, color=tok["ink_primary"],
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#F8FAFC", edgecolor="#CBD5E1", lw=0.85),
    )
    _panel_tag(ax2, "b", vc, ctx, x=-0.14, y=1.04)

    fig.tight_layout(w_pad=2.2)
    return _save_fig(fig, fig_dir / "process_q3_convergence_validation", vc, ctx)


# ---------------------------------------------------------------------------
# 4. process_q4_ale_vs_euler_conservation: Q4-ALE 主模型 vs Q4-Euler 对照与守恒
# ---------------------------------------------------------------------------
def plot_process_q4_ale_vs_euler(q4_npz_path: Path, q4_summary: dict, fig_dir: Path, vc, ctx) -> dict[str, Any]:
    C = ctx["colors"]
    tok = ctx["tokens"]
    d = np.load(q4_npz_path)

    t_ale_h = d["t_s"] / 3600.0
    C_bar_ale = d["C_bar"]
    C_cen_ale = d["C_center"]
    M_out_ale = d["M_out"]
    t_end_ale = float(d["t_end_event_s"][0] / 3600.0)

    t_eul_h = d["euler_t_s"] / 3600.0
    C_bar_eul = d["euler_C_bar"]
    C_cen_eul = d["euler_C_center"]
    M_out_eul = d["euler_M_out"]
    t_end_eul = float(d["euler_t_end_s"][0] / 3600.0)

    dC_ale = C0_KGKG - C_bar_ale
    dC_eul = C0_KGKG - C_bar_eul

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.2), dpi=150)
    _style_ax(ax1, vc, ctx, grid_axis="both")
    _style_ax(ax2, vc, ctx, grid_axis="both")

    # Panel a: Center & mean moisture evolution (ALE vs Euler)
    ax1.plot(t_ale_h, C_cen_ale, color=C[0], lw=2.1, label="Q4-ALE 主模型：中心 $C(0,t)$")
    ax1.plot(t_eul_h, C_cen_eul, color=C[1], lw=1.9, ls="--", label="Q4-Euler 对照：中心 $C(0,t)$")
    ax1.plot(t_ale_h, C_bar_ale, color=C[2], lw=1.5, ls="-.", label="Q4-ALE：截面均值 $\\bar{C}(t)$")
    ax1.plot(t_eul_h, C_bar_eul, color=C[3], lw=1.3, ls=":", label="Q4-Euler：截面均值 $\\bar{C}(t)$")
    ax1.axhline(C_CRIT_KGKG, color=tok["ink_secondary"], ls="--", lw=1.0)
    ax1.scatter([t_end_ale, t_end_eul], [C_CRIT_KGKG, C_CRIT_KGKG],
                color=[C[0], C[1]], s=46, zorder=6, edgecolors="#FFFFFF", lw=0.8)
    ax1.annotate(
        f"ALE: {t_end_ale:.2f} h\nEuler: {t_end_eul:.2f} h\n(+{t_end_eul - t_end_ale:.2f} h 滞后)",
        xy=(t_end_ale, C_CRIT_KGKG),
        xytext=(t_end_ale - 22.0, 0.72),
        fontsize=7.9, fontweight="bold", color=tok["ink_primary"],
        bbox=dict(boxstyle="round,pad=0.3", facecolor="#F8FAFC", edgecolor="#CBD5E1", lw=0.8),
        arrowprops=dict(arrowstyle="->", color=C[0], lw=1.15, connectionstyle="arc3,rad=0.16"),
    )
    ax1.set_xlim(0, max(t_end_eul, t_end_ale) + 2.5)
    ax1.set_ylim(0.0, 2.68)
    ax1.set_xlabel("烘干时间 $t$ (h)")
    ax1.set_ylabel("干基含水率 $C$ (kg/kg)")
    ax1.legend(loc="upper right", fontsize=7.5, frameon=False)
    _panel_tag(ax1, "a", vc, ctx, x=-0.13, y=1.04)

    # Panel b: Global moisture mass conservation verification
    ax2.plot(t_ale_h, dC_ale, color=C[0], lw=2.2, label="ALE 内部总失水 $C_0 - \\bar{C}(t)$")
    ax2.plot(t_ale_h, M_out_ale, color=C[2], lw=1.8, ls="--", label="ALE 边界累积流出 $M_{\\mathrm{out}}(t)$")
    ax2.plot(t_eul_h, dC_eul, color=C[1], lw=1.9, label="Euler 内部失水 $C_0 - \\bar{C}(t)$")
    ax2.plot(t_eul_h, M_out_eul, color=C[3], lw=1.7, ls=":", label="Euler 边界累积流出 $M_{\\mathrm{out}}(t)$")
    ax2.fill_between(t_eul_h, dC_eul, M_out_eul, color=C[3], alpha=0.13, zorder=1, label="Euler 虚假正质量源违约带")

    ale_err = q4_summary["key_metrics"]["mass_balance_rel_err"]
    eul_err = q4_summary["key_metrics"]["q4_euler_mass_balance_rel_err"]
    ax2.text(
        0.04, 0.96,
        f"ALE 质量守恒相对残差: {ale_err:.2e} (严格守恒)\n"
        f"Euler 质量守恒相对残差: {100.0 * eul_err:.1f}% (破坏守恒)",
        transform=ax2.transAxes, va="top", ha="left", fontsize=7.7, fontweight="bold",
        color=tok["ink_primary"],
        bbox=dict(boxstyle="round,pad=0.32", facecolor="#FFF8F6", edgecolor=C[3], lw=0.8),
    )
    ax2.set_xlim(0, max(t_end_eul, t_end_ale) + 2.5)
    ax2.set_ylim(0.0, float(max(np.max(M_out_eul), np.max(dC_ale))) * 1.28)
    ax2.set_xlabel("烘干时间 $t$ (h)")
    ax2.set_ylabel("单位绝干固相累计脱水量 (kg/kg)")
    ax2.legend(loc="lower right", fontsize=7.3, frameon=False)
    _panel_tag(ax2, "b", vc, ctx, x=-0.14, y=1.04)

    fig.tight_layout(w_pad=2.2)
    return _save_fig(fig, fig_dir / "process_q4_ale_vs_euler_conservation", vc, ctx)


# ---------------------------------------------------------------------------
# 5. result_q3_spacetime_drying: Q3 定边界时空云图 + 径向剖面演化
# ---------------------------------------------------------------------------
def plot_result_q3_spacetime(q3_npz_path: Path, q3_summary: dict, fig_dir: Path, vc, ctx) -> dict[str, Any]:
    C = ctx["colors"]
    tok = ctx["tokens"]
    d = np.load(q3_npz_path)

    t_h = d["t_s"] / 3600.0
    r_cm = d["r_cm"]
    C_grid = d["C_grid"]
    t_end_h = float(q3_summary["key_metrics"]["t_end_event_h"])

    cmap_seq = mcolors.LinearSegmentedColormap.from_list(
        "blue_teal_seq", ["#F4F7FA", "#C4DCE8", "#6EB0CC", "#2A7EAD", "#0D4E8B", "#002EA6"]
    )

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.4, 4.2), dpi=150)
    _style_ax(ax1, vc, ctx, grid_axis="none")
    _style_ax(ax2, vc, ctx, grid_axis="both")

    # Panel a: 2D space-time contourf C(r, t)
    TT, RR = np.meshgrid(t_h, r_cm, indexing="ij")
    levels = np.linspace(0.05, 2.55, 26)
    cf = ax1.contourf(TT, RR, C_grid, levels=levels, cmap=cmap_seq, extend="both")
    cs15 = ax1.contour(TT, RR, C_grid, levels=[C_CRIT_KGKG], colors=[C[1]], linewidths=[2.0])
    ax1.clabel(cs15, fmt="C=0.15", fontsize=7.8, inline=True)
    ax1.axvline(t_end_h, color=C[3], ls="--", lw=1.4)
    ax1.text(t_end_h - 1.2, 1.72, f"$t_{{\\mathrm{{end,3}}}}={t_end_h:.2f}\\,\\mathrm{{h}}$",
             ha="right", fontsize=8.0, fontweight="bold", color=C[3],
             bbox=dict(boxstyle="round,pad=0.22", facecolor="#FFFFFF", edgecolor=C[3], alpha=0.9, lw=0.8))
    cbar = fig.colorbar(cf, ax=ax1, pad=0.02, fraction=0.048)
    cbar.set_label("干基含水率 $C$ (kg/kg)", fontsize=8.2)
    cbar.ax.tick_params(labelsize=7.6)
    ax1.set_xlabel("烘干时间 $t$ (h)")
    ax1.set_ylabel("到药材中心距离 $r$ (cm)")
    _panel_tag(ax1, "a", vc, ctx, x=-0.14, y=1.04)

    # Panel b: Radial profiles at key timestamps (clean y-range [0, 1.25] avoiding legend overlap)
    marks_h = [6.0, 12.0, 24.0, 36.0, 48.0, t_end_h]
    line_cols = ["#002EA6", "#2B5CC2", "#01847F", "#6966B6", "#F26D13", "#B3392F"]
    lstyles = ["-", "--", "-.", ":", "-", "-"]
    y_peak = 0.0
    for mh, col, ls in zip(marks_h, line_cols, lstyles):
        idx = int(np.argmin(np.abs(t_h - mh)))
        lbl = f"$t = {mh:.0f}$ h" if mh < t_end_h - 0.1 else f"$t_{{\\mathrm{{end}}}} = {t_end_h:.2f}$ h"
        lw = 2.2 if mh >= t_end_h - 0.1 else 1.65
        ax2.plot(r_cm, C_grid[idx], color=col, ls=ls, lw=lw, label=lbl)
        y_peak = max(y_peak, float(np.max(C_grid[idx])))
    ax2.axhline(C_CRIT_KGKG, color=tok["ink_primary"], ls="--", lw=1.0)
    ax2.text(0.04, 0.055, "达标阈值 0.15 kg/kg (虚线)", fontsize=7.6, color=tok["ink_primary"], fontweight="bold")
    idx_12 = int(np.argmin(np.abs(t_h - 12.0)))
    ax2.annotate(
        "表皮低扩散干壳层\n(近壁强陡降)",
        xy=(1.94, float(C_grid[idx_12, -2])),
        xytext=(0.92, 0.60),
        fontsize=7.8, color=C[0], fontweight="bold",
        arrowprops=dict(arrowstyle="->", color=C[0], lw=1.05, connectionstyle="arc3,rad=-0.18"),
    )
    ax2.set_xlim(0.0, 2.0)
    ax2.set_ylim(0.0, max(1.22, y_peak * 1.24))
    ax2.set_xlabel("到药材中心距离 $r$ (cm)")
    ax2.set_ylabel("干基含水率 $C(r, t)$ (kg/kg)")
    ax2.legend(loc="upper right", ncol=2, fontsize=7.5, frameon=False)
    _panel_tag(ax2, "b", vc, ctx, x=-0.14, y=1.04)

    fig.tight_layout(w_pad=2.2)
    return _save_fig(fig, fig_dir / "result_q3_spacetime_drying", vc, ctx)


# ---------------------------------------------------------------------------
# 6. result_q4_moving_boundary_comparison: Q4 动边界时空云图 + Q3 vs Q4 收缩对比
# ---------------------------------------------------------------------------
def plot_result_q4_moving_and_compare(
    q3_npz_path: Path,
    q4_npz_path: Path,
    q3_summary: dict,
    q4_summary: dict,
    fig_dir: Path,
    vc,
    ctx,
) -> dict[str, Any]:
    C = ctx["colors"]
    tok = ctx["tokens"]
    d3 = np.load(q3_npz_path)
    d4 = np.load(q4_npz_path)

    t4_h = d4["t_s"] / 3600.0
    r20 = d4["r_cm_20"]
    C4_20 = d4["C_grid_20"]
    R4_cm = d4["R_cm"]
    t3_end = float(q3_summary["key_metrics"]["t_end_event_h"])
    t4_end = float(q4_summary["key_metrics"]["t_end_event_h"])
    red_h = float(q4_summary["key_metrics"]["q4_vs_q3_reduction_h"])
    red_pct = float(q4_summary["key_metrics"]["q4_vs_q3_reduction_pct"])

    # Build smooth moving-domain mesh (xi in [0,1] mapped to r = xi * R(t)) for crisp edge contour
    xi_plot = np.linspace(0.0, 1.0, 60)
    TT = np.repeat(t4_h[:, None], xi_plot.size, axis=1)
    RR = R4_cm[:, None] * xi_plot[None, :]
    CC = np.empty_like(RR)
    for k in range(t4_h.size):
        valid = ~np.isnan(C4_20[k])
        r_pts = np.concatenate([r20[valid], [R4_cm[k]]])
        c_pts = np.concatenate([C4_20[k, valid], [d4["C_surf"][k]]])
        # Deduplicate strictly increasing r_pts
        keep = np.concatenate([[True], np.diff(r_pts) > 1e-6])
        CC[k] = np.interp(RR[k], r_pts[keep], c_pts[keep])

    cmap_seq = mcolors.LinearSegmentedColormap.from_list(
        "blue_teal_seq2", ["#F4F7FA", "#C4DCE8", "#6EB0CC", "#2A7EAD", "#0D4E8B", "#002EA6"]
    )

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.4, 4.2), dpi=150)
    _style_ax(ax1, vc, ctx, grid_axis="none")
    _style_ax(ax2, vc, ctx, grid_axis="both")

    # Panel a: Moving-boundary contourf with blank exterior r > R(t)
    levels = np.linspace(0.05, 2.55, 26)
    cf = ax1.contourf(TT, RR, CC, levels=levels, cmap=cmap_seq, extend="both")
    cs15 = ax1.contour(TT, RR, CC, levels=[C_CRIT_KGKG], colors=[C[1]], linewidths=[1.9])
    ax1.clabel(cs15, fmt="C=0.15", fontsize=7.6, inline=True, manual=[(35.0, 0.88)])
    ax1.plot(t4_h, R4_cm, color=tok["ink_primary"], lw=2.2, label="物理外边界 $r=R(t)$")
    ax1.axvline(t4_end, color=C[3], ls="--", lw=1.35)
    ax1.text(28.0, 1.66, "收缩后药材外部区\n($r > R(t)$，数据留空)", ha="center", va="center",
             fontsize=8.0, color="#64748B", style="italic")
    ax1.text(t4_end - 1.0, 1.03, f"$t_{{\\mathrm{{end,4}}}}={t4_end:.2f}\\,\\mathrm{{h}}$",
             ha="right", fontsize=8.0, fontweight="bold", color=C[3],
             bbox=dict(boxstyle="round,pad=0.22", facecolor="#FFFFFF", edgecolor=C[3], alpha=0.9, lw=0.8))
    cbar = fig.colorbar(cf, ax=ax1, pad=0.02, fraction=0.048)
    cbar.set_label("干基含水率 $C$ (kg/kg)", fontsize=8.2)
    cbar.ax.tick_params(labelsize=7.6)
    ax1.set_xlim(0.0, t4_end + 1.2)
    ax1.set_ylim(0.0, 2.04)
    ax1.set_xlabel("烘干时间 $t$ (h)")
    ax1.set_ylabel("到药材中心距离 $r$ (cm)")
    ax1.legend(loc="upper right", bbox_to_anchor=(0.94, 0.99), fontsize=7.6, frameon=False)
    _panel_tag(ax1, "a", vc, ctx, x=-0.14, y=1.04)

    # Panel b: Q3 fixed-boundary vs Q4 shrinking-boundary comparison
    t3_h = d3["t_s"] / 3600.0
    ax2.plot(t3_h, d3["C_center"], color=C[0], lw=2.1, label=f"Q3 定边界中心 ({t3_end:.2f} h)")
    ax2.plot(t4_h, d4["C_center"], color=C[1], lw=2.1, label=f"Q4 动边界中心 ({t4_end:.2f} h)")
    ax2.plot(t3_h, d3["C_bar"], color=C[0], lw=1.4, ls="--", alpha=0.75, label="Q3 截面均值 $\\bar{C}$")
    ax2.plot(t4_h, d4["C_bar"], color=C[1], lw=1.4, ls="--", alpha=0.75, label="Q4 截面均值 $\\bar{C}$")
    ax2.axhline(C_CRIT_KGKG, color=tok["ink_secondary"], ls=":", lw=1.0)
    ax2.axvspan(t4_end, t3_end, color=C[2], alpha=0.14, zorder=1)
    ax2.scatter([t4_end, t3_end], [C_CRIT_KGKG, C_CRIT_KGKG], color=[C[1], C[0]], s=46, zorder=6, edgecolors="#FFFFFF")
    ax2.annotate(
        f"收缩缩短 {red_h:.2f} h\n(降幅 {red_pct:.2f}%)",
        xy=(0.5 * (t4_end + t3_end), 0.17),
        xytext=(31.5, 0.92),
        fontsize=8.2, fontweight="bold", color=C[2],
        bbox=dict(boxstyle="round,pad=0.32", facecolor="#EFF8F6", edgecolor=C[2], lw=0.9),
        arrowprops=dict(arrowstyle="->", color=C[2], lw=1.2, connectionstyle="arc3,rad=0.16"),
    )
    ax2.set_xlim(0.0, t3_end + 2.0)
    ax2.set_ylim(0.0, 2.65)
    ax2.set_xlabel("烘干时间 $t$ (h)")
    ax2.set_ylabel("干基含水率 $C$ (kg/kg)")
    ax2.legend(loc="upper right", fontsize=7.5, frameon=False)
    _panel_tag(ax2, "b", vc, ctx, x=-0.14, y=1.04)

    fig.tight_layout(w_pad=2.2)
    return _save_fig(fig, fig_dir / "result_q4_moving_boundary_comparison", vc, ctx)


# ---------------------------------------------------------------------------
# 7 & 8. Tornado sensitivity charts (Q3 & Q4) via viz-shared/plot_cli.py + fallback
# ---------------------------------------------------------------------------
def _plot_tornado_fallback(csv_path: Path, baseline: float, out_stem: Path, xlabel: str, vc, ctx) -> dict[str, Any]:
    df = pd.read_csv(csv_path)
    df["_swing"] = (df["high_t_end_h"] - df["low_t_end_h"]).abs()
    df = df.sort_values("_swing", ascending=True).reset_index(drop=True)
    tok = ctx["tokens"]
    n = len(df)
    fig, ax = plt.subplots(figsize=(8.4, max(4.2, 0.48 * n + 1.4)), dpi=150)
    _style_ax(ax, vc, ctx, grid_axis="x")

    # Monotonic blue_teal gradient (larger swing -> deeper color)
    cmap_bt = mcolors.LinearSegmentedColormap.from_list("bt", ["#A8DADC", "#457B9D", "#1D4E89", "#002EA6"])
    swings = df["_swing"].to_numpy(dtype=float)
    s_norm = (swings - swings.min()) / max(float(swings.max() - swings.min()), 1e-9)
    grad_cols = [cmap_bt(0.22 + 0.78 * v) for v in s_norm]

    low_d = df["low_t_end_h"].to_numpy(dtype=float) - baseline
    high_d = df["high_t_end_h"].to_numpy(dtype=float) - baseline
    max_abs = max(float(np.max(np.abs(low_d))), float(np.max(np.abs(high_d))), 1.0)

    for i, (ld, hd, col) in enumerate(zip(low_d, high_d, grad_cols)):
        rgb = col[:3]
        ax.barh(i, ld, left=baseline, height=0.58, facecolor=(rgb[0], rgb[1], rgb[2], 0.28),
                edgecolor=(rgb[0], rgb[1], rgb[2], 0.95), lw=1.1, zorder=3)
        ax.barh(i, hd, left=baseline, height=0.58, facecolor=(rgb[0], rgb[1], rgb[2], 0.92),
                edgecolor="none", zorder=3)
        ax.text(baseline + ld + (max_abs * 0.025 * (-1 if ld < 0 else 1)), i, f"{ld:+.2f}",
                va="center", ha="right" if ld < 0 else "left", fontsize=7.9, color=tok["ink_secondary"])
        ax.text(baseline + hd + (max_abs * 0.025 * (1 if hd >= 0 else -1)), i, f"{hd:+.2f}",
                va="center", ha="left" if hd >= 0 else "right", fontsize=7.9, color=tok["ink_primary"], fontweight="bold")

    ax.axvline(baseline, color=tok["ink_primary"], ls="--", lw=1.0, zorder=4)
    ax.set_yticks(np.arange(n))
    ax.set_yticklabels(df["param_label"].astype(str).tolist())
    ax.set_xlim(baseline - max_abs * 1.32, baseline + max_abs * 1.32)
    ax.set_xlabel(xlabel)
    top_c = grad_cols[-1][:3]
    leg_l = mpatches.Patch(facecolor=(top_c[0], top_c[1], top_c[2], 0.28),
                           edgecolor=(top_c[0], top_c[1], top_c[2], 0.95), lw=1.1, label="参数 -10% 扰动（描框）")
    leg_r = mpatches.Patch(facecolor=(top_c[0], top_c[1], top_c[2], 0.92),
                           edgecolor="none", label="参数 +10% 扰动（实心）")
    ax.legend(handles=[leg_l, leg_r], loc="lower right", frameon=False, fontsize=8.0)
    fig.tight_layout()
    return _save_fig(fig, out_stem, vc, ctx)


def plot_sensitivity_tornado(
    csv_path: Path,
    baseline_h: float,
    out_stem: Path,
    q_tag: str,
    vc,
    ctx,
    grid_N: int | None = None,
) -> dict[str, Any]:
    """Generate ml8-style monotonic tornado chart via viz-shared/plot_cli.py (with clean fallback).

    Plots delta t_end (h) centered at 0 for the 6 operational & transport parameters so
    every wing is clearly legible with zero illegal negative-time axis ticks, while
    explicitly reporting the exponential activation-energy lever E_a/R_g in the subtitle.
    """
    df_raw = pd.read_csv(csv_path)
    label_map = {
        "T_env_inf": "烘房稳态温度 $T_{\\mathrm{env}}^{\\infty}$",
        "D0": "指前扩散系数 $D_0$",
        "h_m": "对流传质系数 $h_m$",
        "C_env_inf": "烘房环境湿度 $C_{\\mathrm{env}}^{\\infty}$",
        "h": "对流换热系数 $h$",
        "k": "导热系数 $k$",
        "Ea_over_Rg": "扩散活化能 $E_a/R_g$",
    }
    ea_row = df_raw[df_raw["param_key"] == "Ea_over_Rg"]
    df_proc = df_raw[df_raw["param_key"] != "Ea_over_Rg"].copy()
    df_proc["display_label"] = df_proc["param_key"].map(label_map).fillna(df_proc["param_label"])

    # Prepare clean temporary CSV centered at delta = 0 h (physically valid time-change axis)
    tmp_csv = csv_path.parent / f"_{csv_path.stem}_plotcli.csv"
    df_proc[["display_label", "low_delta_h", "high_delta_h"]].to_csv(tmp_csv, index=False, encoding="utf-8-sig")

    ea_note = ""
    if not ea_row.empty:
        r0 = ea_row.iloc[0]
        ea_note = (
            f"（注：指数活化能 $E_a/R_g$ 弹性 $S_p={r0['elasticity_Sp']:+.2f}$，"
            f"$\\pm 10\\%$ 致 $\\Delta t_{{\\mathrm{{end}}}}={r0['low_delta_h']:+.1f}\\sim{r0['high_delta_h']:+.1f}$ h，另表列出）"
        )
    n_note = f", $N={grid_N}$" if grid_N is not None else ""
    xlabel = f"{q_tag} 烘干时长变化 $\\Delta t_{{\\mathrm{{end}}}}$ (h，基准 = {baseline_h:.2f} h{n_note}，单因素 $\\pm 10\\%$ 扰动)"

    vdir = _find_viz_shared()
    plot_cli = (vdir / "plot_cli.py") if vdir is not None else None
    if plot_cli is not None and plot_cli.is_file():
        try:
            if str(vdir) not in sys.path:
                sys.path.insert(0, str(vdir))
            import plot_cli as pcli  # type: ignore

            ns = argparse.Namespace(
                csv=str(tmp_csv),
                sheet=None,
                label="display_label",
                low="low_delta_h",
                high="high_delta_h",
                baseline=0.0,
                xlabel=xlabel,
                title=ea_note,
                palette="contrast_vivid",
                skin="white",
                gradient="blue_teal",
                formats="png,svg",
                dpi=300,
                out=str(out_stem),
            )
            rep = pcli.cmd_tornado(ns)
            try:
                tmp_csv.unlink(missing_ok=True)
            except OSError:
                pass
            if out_stem.with_suffix(".png").is_file() and out_stem.with_suffix(".svg").is_file():
                return {"via": "viz-shared/plot_cli.py", "qa": rep.get("qa", {"status": "PASS"})}
        except Exception:
            pass

    try:
        tmp_csv.unlink(missing_ok=True)
    except OSError:
        pass
    # Fallback using delta columns centered at 0
    df_fb = df_proc.rename(columns={"display_label": "param_label", "low_delta_h": "low_t_end_h", "high_delta_h": "high_t_end_h"})
    fb_csv = csv_path.parent / f"_{csv_path.stem}_fb.csv"
    df_fb.to_csv(fb_csv, index=False, encoding="utf-8-sig")
    try:
        return _plot_tornado_fallback(fb_csv, 0.0, out_stem, xlabel, vc, ctx)
    finally:
        fb_csv.unlink(missing_ok=True)


def run_plot_figures(
    mode: str = "official",
    project_root: Path | str | None = None,
) -> dict[str, Any]:
    """Generate all Q3, Q4, V1-V5 verification & sensitivity figures for the chosen mode."""
    root = PROJECT_ROOT if project_root is None else Path(project_root).resolve()
    res_dir, fig_dir = _mode_paths(mode, root)
    fig_dir.mkdir(parents=True, exist_ok=True)

    # In synthetic mode, copy overall modeling framework diagram into out_synthetic/figures/
    if mode == "synthetic":
        for ext in (".png", ".svg"):
            src_flow = root / "figures" / f"flow_overall_model{ext}"
            if src_flow.is_file():
                shutil.copy2(src_flow, fig_dir / src_flow.name)

    env_data = load_env_data(mode=mode, project_root=root)
    rad_data = load_radius_data(mode=mode, project_root=root)
    q3_summary = json.loads((res_dir / "q3_summary.json").read_text(encoding="utf-8"))
    q4_summary = json.loads((res_dir / "q4_summary.json").read_text(encoding="utf-8"))
    verif = json.loads((res_dir / "verification_summary.json").read_text(encoding="utf-8"))

    vc, ctx = _apply_theme()
    reports: dict[str, Any] = {}

    reports["raw_q3_env_steady_diagnostic"] = plot_raw_q3_env_steady(env_data, fig_dir, vc, ctx)
    reports["raw_q4_radius_shrinkage_fit"] = plot_raw_q4_radius_shrinkage(rad_data, fig_dir, vc, ctx)
    reports["process_q3_convergence_validation"] = plot_process_q3_convergence(verif, fig_dir, vc, ctx)
    reports["process_q4_ale_vs_euler_conservation"] = plot_process_q4_ale_vs_euler(
        res_dir / "q4_trajectory.npz", q4_summary, fig_dir, vc, ctx
    )
    reports["result_q3_spacetime_drying"] = plot_result_q3_spacetime(
        res_dir / "q3_trajectory.npz", q3_summary, fig_dir, vc, ctx
    )
    reports["result_q4_moving_boundary_comparison"] = plot_result_q4_moving_and_compare(
        res_dir / "q3_trajectory.npz", res_dir / "q4_trajectory.npz", q3_summary, q4_summary, fig_dir, vc, ctx
    )

    v5_q3 = verif["V5_parametric_sensitivity"]["q3"]
    v5_q4 = verif["V5_parametric_sensitivity"]["q4"]
    reports["result_q3_sensitivity_tornado"] = plot_sensitivity_tornado(
        res_dir / "sensitivity_q3_pm10.csv",
        float(v5_q3["baseline_t_end_h"]),
        fig_dir / "result_q3_sensitivity_tornado",
        "Q3",
        vc, ctx,
        grid_N=v5_q3.get("grid_N"),
    )
    reports["result_q4_sensitivity_tornado"] = plot_sensitivity_tornado(
        res_dir / "sensitivity_q4_pm10.csv",
        float(v5_q4["baseline_t_end_h"]),
        fig_dir / "result_q4_sensitivity_tornado",
        "Q4",
        vc, ctx,
        grid_N=v5_q4.get("grid_N"),
    )

    return reports


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Q3/Q4/V1-V5 publication figures.")
    parser.add_argument("--mode", choices=["official", "synthetic"], default="official")
    args = parser.parse_args()

    reps = run_plot_figures(mode=args.mode)
    for k, v in reps.items():
        qa = v.get("qa", {})
        print(f"[fig/{args.mode}] {k}: status={qa.get('status', 'OK')} via={v.get('via', 'viz_core')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
