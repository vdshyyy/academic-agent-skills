"""Comprehensive V1-V5 numerical verification & parametric sensitivity analysis.

Implements the complete verification matrix specified in Section 5.2 of the modeling plan:
- V1: Radial grid independence (N = 50, 80, 120, 200, 320 + uniform beta=0 comparison) on
      Q1, Q3, and Q4-ALE, explicitly recording near-wall dry-crust jump |C_{N-1} - C_s|
      for N=200 vs N=320 (per M1 review handover).
- V2: Time-integrator tolerance convergence (rtol/atol sweeps) + BDF vs Radau cross-check.
- V3: Physical conservation, positivity, temperature bounds, radial & temporal monotonicity.
- V4: 2D axisymmetric finite-length cylinder (L = 25 cm, R0 = 2 cm) FVM verification
      quantifying midplane (z = 0) reduction error and end-face acceleration.
- V5: Single-factor parametric sensitivity sweeps (+/-10% and +/-20%) on h, h_m, T_env_inf,
      C_env_inf, D_0, and E_a/R_g for both Q3 and Q4-ALE, outputting normalized elasticities
      S_p and tornado-ready CSV tables.

All paths are resolved relative to PROJECT_ROOT via ``Path(__file__).resolve()``.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.integrate import solve_ivp
from scipy.sparse import csc_matrix

from .data_io import load_env_data, load_radius_data, make_env_fn, make_radius_fn
from .fvm_core import (
    C0_KGKG,
    C_CRIT_KGKG,
    H_CONV,
    HM_CONV,
    L_M,
    R0_M,
    T0_C,
    build_radial_grid,
    make_perturbed_props_fn,
    props_appendix2,
    props_appendix3,
    props_appendix4,
    solve_drying_1d,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _mode_res_dir(mode: str, project_root: Path) -> Path:
    if mode == "official":
        res_dir = project_root / "results" / "official"
    elif mode == "synthetic":
        res_dir = project_root / "out_synthetic" / "results"
    else:
        raise ValueError(f"Unsupported mode: {mode!r}")
    res_dir.mkdir(parents=True, exist_ok=True)
    return res_dir


# ---------------------------------------------------------------------------
# V1: Grid Independence & Near-Wall Dry-Crust Jump |C_{N-1} - C_s|
# ---------------------------------------------------------------------------
def run_v1_grid_independence(
    env_fn,
    R_fn_pchip,
    mode: str = "official",
) -> dict[str, Any]:
    if mode == "official":
        n_list = [50, 80, 120, 200, 320]
        ref_N = 320
        main_N = 200
        rtol_v1, atol_v1 = 1e-8, 1e-10
    else:
        n_list = [40, 70, 100]
        ref_N = 100
        main_N = 70
        rtol_v1, atol_v1 = 1e-5, 1e-7

    cases = [(n, 2.0, f"tanh_N{n}") for n in n_list]
    cases.append((main_N, 0.0, f"uniform_N{main_N}"))

    rows: list[dict[str, Any]] = []
    t_eval_q1 = np.array([1800.0], dtype=float)
    t_eval_long = np.array([10800.0, 43200.0, 108000.0], dtype=float)

    for N_val, beta_val, tag in cases:
        s1 = solve_drying_1d(
            props_appendix2, env_fn, t_end_s=1800.0, N=N_val, beta=beta_val,
            t_eval=t_eval_q1, rtol=rtol_v1, atol=atol_v1,
        )
        s3 = solve_drying_1d(
            props_appendix3, env_fn, t_end_s=360000.0, N=N_val, beta=beta_val,
            stop_C=C_CRIT_KGKG, t_eval=t_eval_long, rtol=rtol_v1, atol=atol_v1,
        )
        s4 = solve_drying_1d(
            props_appendix4, env_fn, t_end_s=360000.0, N=N_val, beta=beta_val,
            R_fn=R_fn_pchip, moving_mode="ale_solid", stop_C=C_CRIT_KGKG,
            t_eval=t_eval_long, rtol=rtol_v1, atol=atol_v1,
        )
        assert s3.t_end_event_s is not None and s3.event_state is not None
        assert s4.t_end_event_s is not None and s4.event_state is not None

        # Near-wall dry-crust jump |C_{N-1} - C_s| at t = 3 h (10800 s) and at t_end
        q3_jump_3h = float(abs(s3.C_cells[0, -1] - s3.C_surf[0]))
        q3_jump_end = float(abs(s3.event_state["C_cells"][-1] - s3.event_state["C_surf"]))
        q4_jump_3h = float(abs(s4.C_cells[0, -1] - s4.C_surf[0]))
        q4_jump_end = float(abs(s4.event_state["C_cells"][-1] - s4.event_state["C_surf"]))

        # First near-wall cell thickness in micrometers (at R0 = 20000 um)
        g = build_radial_grid(N=N_val, beta=beta_val)
        dr_wall_um = float((1.0 - g["xi_f"][-2]) * R0_M * 1.0e6)

        rows.append(
            {
                "case": tag,
                "N": N_val,
                "beta": beta_val,
                "dr_wall_um": round(dr_wall_um, 2),
                "q1_T_center_1800s": float(s1.T_center[-1]),
                "q1_C_surf_1800s": float(s1.C_surf[-1]),
                "q3_t_end_h": float(s3.t_end_event_s / 3600.0),
                "q3_mass_rel_err": float(s3.mass_balance_rel_err),
                "q3_wall_jump_3h": q3_jump_3h,
                "q3_wall_jump_end": q3_jump_end,
                "q4_t_end_h": float(s4.t_end_event_s / 3600.0),
                "q4_mass_rel_err": float(s4.mass_balance_rel_err),
                "q4_wall_jump_3h": q4_jump_3h,
                "q4_wall_jump_end": q4_jump_end,
                "cpu_q3_sec": round(float(s3.cpu_sec), 3),
                "cpu_q4_sec": round(float(s4.cpu_sec), 3),
            }
        )

    ref_row = next(r for r in rows if r["case"] == f"tanh_N{ref_N}")
    for r in rows:
        r["q3_err_vs_ref_s"] = round(abs(r["q3_t_end_h"] - ref_row["q3_t_end_h"]) * 3600.0, 3)
        r["q3_rel_err_pct"] = round(
            100.0 * abs(r["q3_t_end_h"] - ref_row["q3_t_end_h"]) / ref_row["q3_t_end_h"], 6
        )
        r["q4_err_vs_ref_s"] = round(abs(r["q4_t_end_h"] - ref_row["q4_t_end_h"]) * 3600.0, 3)
        r["q4_rel_err_pct"] = round(
            100.0 * abs(r["q4_t_end_h"] - ref_row["q4_t_end_h"]) / ref_row["q4_t_end_h"], 6
        )
        r["q1_dT_vs_ref_C"] = round(abs(r["q1_T_center_1800s"] - ref_row["q1_T_center_1800s"]), 6)
        r["q1_dC_vs_ref"] = round(abs(r["q1_C_surf_1800s"] - ref_row["q1_C_surf_1800s"]), 6)

    main_row = next(r for r in rows if r["case"] == f"tanh_N{main_N}")
    return {
        "ref_N": ref_N,
        "main_N": main_N,
        "rows": rows,
        "main_vs_ref_summary": {
            "q3_diff_s": main_row["q3_err_vs_ref_s"],
            "q3_rel_err_pct": main_row["q3_rel_err_pct"],
            "q4_diff_s": main_row["q4_err_vs_ref_s"],
            "q4_rel_err_pct": main_row["q4_rel_err_pct"],
            "q3_wall_jump_main_3h": round(main_row["q3_wall_jump_3h"], 6),
            "q3_wall_jump_ref_3h": round(ref_row["q3_wall_jump_3h"], 6),
            "q3_wall_jump_main_end": round(main_row["q3_wall_jump_end"], 6),
            "q3_wall_jump_ref_end": round(ref_row["q3_wall_jump_end"], 6),
            "q4_wall_jump_main_3h": round(main_row["q4_wall_jump_3h"], 6),
            "q4_wall_jump_ref_3h": round(ref_row["q4_wall_jump_3h"], 6),
            "q4_wall_jump_main_end": round(main_row["q4_wall_jump_end"], 6),
            "q4_wall_jump_ref_end": round(ref_row["q4_wall_jump_end"], 6),
        },
    }


# ---------------------------------------------------------------------------
# V2: Time-Tolerance & Solver Cross-Check (BDF vs Radau)
# ---------------------------------------------------------------------------
def run_v2_tolerance_convergence(
    env_fn,
    R_fn_pchip,
    mode: str = "official",
) -> dict[str, Any]:
    N_eff = 200 if mode == "official" else 60
    if mode == "official":
        configs = [
            ("BDF", 1e-5, 1e-7, "BDF_1e-5"),
            ("BDF", 1e-7, 1e-9, "BDF_1e-7"),
            ("BDF", 1e-8, 1e-10, "BDF_1e-8_main"),
            ("BDF", 1e-9, 1e-11, "BDF_1e-9"),
            ("Radau", 1e-6, 1e-8, "Radau_1e-6"),
        ]
    else:
        configs = [
            ("BDF", 1e-4, 1e-6, "BDF_1e-4"),
            ("BDF", 1e-6, 1e-8, "BDF_1e-8_main"),
            ("Radau", 1e-5, 1e-7, "Radau_1e-5"),
        ]

    rows: list[dict[str, Any]] = []
    for method, rtol, atol, tag in configs:
        s3 = solve_drying_1d(
            props_appendix3, env_fn, t_end_s=360000.0, N=N_eff, beta=2.0,
            stop_C=C_CRIT_KGKG, rtol=rtol, atol=atol, method=method,
            t_eval=np.array([10800.0], dtype=float),
        )
        s4 = solve_drying_1d(
            props_appendix4, env_fn, t_end_s=360000.0, N=N_eff, beta=2.0,
            R_fn=R_fn_pchip, moving_mode="ale_solid", stop_C=C_CRIT_KGKG,
            rtol=rtol, atol=atol, method=method,
            t_eval=np.array([10800.0], dtype=float),
        )
        assert s3.t_end_event_s is not None and s4.t_end_event_s is not None
        rows.append(
            {
                "case": tag,
                "method": method,
                "rtol": rtol,
                "atol": atol,
                "q3_t_end_h": float(s3.t_end_event_s / 3600.0),
                "q3_mass_rel_err": float(s3.mass_balance_rel_err),
                "q3_nfev": int(s3.nfev),
                "q3_cpu_sec": round(float(s3.cpu_sec), 3),
                "q4_t_end_h": float(s4.t_end_event_s / 3600.0),
                "q4_mass_rel_err": float(s4.mass_balance_rel_err),
                "q4_nfev": int(s4.nfev),
                "q4_cpu_sec": round(float(s4.cpu_sec), 3),
            }
        )

    main_row = next(r for r in rows if r["case"] == "BDF_1e-8_main")
    for r in rows:
        r["q3_diff_vs_main_h"] = round(abs(r["q3_t_end_h"] - main_row["q3_t_end_h"]), 6)
        r["q4_diff_vs_main_h"] = round(abs(r["q4_t_end_h"] - main_row["q4_t_end_h"]), 6)

    radau_row = next(r for r in rows if r["method"] == "Radau")
    return {
        "grid_N": N_eff,
        "rows": rows,
        "bdf_vs_radau_q3_diff_h": radau_row["q3_diff_vs_main_h"],
        "bdf_vs_radau_q4_diff_h": radau_row["q4_diff_vs_main_h"],
    }


# ---------------------------------------------------------------------------
# V3: Physical Conservation, Positivity, Bounds & Monotonicity Checks
# ---------------------------------------------------------------------------
def run_v3_physical_checks(
    env_fn,
    R_fn_pchip,
    mode: str = "official",
) -> dict[str, Any]:
    N_eff = 200 if mode == "official" else 60
    rtol_v3 = 1e-8 if mode == "official" else 1e-5
    atol_v3 = 1e-10 if mode == "official" else 1e-7
    checks: dict[str, Any] = {}

    specs = [
        ("Q1", props_appendix2, 1800.0, None, "ale_solid", None, np.arange(60.0, 1801.0, 60.0)),
        ("Q2", props_appendix3, 10800.0, None, "ale_solid", None, np.arange(300.0, 10801.0, 300.0)),
        ("Q3", props_appendix3, 360000.0, None, "ale_solid", C_CRIT_KGKG, np.arange(1800.0, 360001.0, 1800.0)),
        ("Q4_ALE", props_appendix4, 360000.0, R_fn_pchip, "ale_solid", C_CRIT_KGKG, np.arange(1800.0, 360001.0, 1800.0)),
        ("Q4_Euler", props_appendix4, 360000.0, R_fn_pchip, "euler_landau", C_CRIT_KGKG, np.arange(1800.0, 360001.0, 1800.0)),
    ]

    for name, pfn, t_end, rfn, mmode, stop_c, teval in specs:
        sol = solve_drying_1d(
            pfn, env_fn, t_end_s=t_end, N=N_eff, beta=2.0,
            R_fn=rfn, moving_mode=mmode, stop_C=stop_c, t_eval=teval,
            rtol=rtol_v3, atol=atol_v3,
        )
        # Check positivity, temperature bounds, radial monotonicity (C[i] >= C[i+1] - tol),
        # and temporal monotonicity of C_bar(t)
        C_min = float(min(np.min(sol.C_cells), np.min(sol.C_surf)))
        C_max = float(max(np.max(sol.C_cells), np.max(sol.C_center)))
        T_min = float(min(np.min(sol.T_cells), np.min(sol.T_surf)))
        T_max = float(max(np.max(sol.T_cells), np.max(sol.T_surf)))

        radial_diffs = np.diff(sol.C_cells, axis=1)  # should be <= 0
        max_radial_violation = float(max(0.0, np.max(radial_diffs)))
        cbar_diffs = np.diff(sol.C_bar)  # should be <= 0
        max_temporal_violation = float(max(0.0, np.max(cbar_diffs)))

        checks[name] = {
            "mass_balance_rel_err": float(sol.mass_balance_rel_err),
            "mass_balance_pass": bool(sol.mass_balance_rel_err < 1.0e-4),
            "C_min": round(C_min, 6),
            "C_max": round(C_max, 6),
            "positivity_pass": bool(C_min > 0.0 and C_max <= C0_KGKG + 1e-9),
            "T_min_C": round(T_min, 4),
            "T_max_C": round(T_max, 4),
            "temp_bounds_pass": bool(T_min >= T0_C - 0.1 and T_max <= 50.5),
            "max_radial_mono_violation": max_radial_violation,
            "radial_mono_pass": bool(max_radial_violation < 1.0e-7),
            "max_temporal_cbar_violation": max_temporal_violation,
            "temporal_mono_pass": bool(max_temporal_violation < 1.0e-8),
        }

    return checks


# ---------------------------------------------------------------------------
# V4: 2D Axisymmetric Finite-Length Cylinder FVM Verification (L=25 cm, R0=2 cm)
# ---------------------------------------------------------------------------
def _solve_cylinder_2d(
    props_fn,
    env_fn,
    t_end_s: float,
    Nr: int = 36,
    Nz: int = 20,
    beta_r: float = 1.8,
    beta_z: float = 1.5,
    stop_midplane_C: float | None = None,
    rtol: float = 1e-6,
    atol: float = 1e-8,
) -> dict[str, Any]:
    """2D axisymmetric cylindrical FVM on (r, z) in [0, R0] x [0, L/2].

    Exploits axial symmetry at midplane z = 0 (zero flux) and imposes identical
    convective Robin BCs (h, h_m) at both lateral wall r = R0 and end cap z = L/2.
    """
    half_L = 0.5 * L_M

    # Radial mesh (non-uniform tanh clustered near r = R0)
    gr = build_radial_grid(N=Nr, beta=beta_r)
    rf = gr["xi_f"] * R0_M
    rc = gr["xi_c"] * R0_M
    Vr = 0.5 * (rf[1:] ** 2 - rf[:-1] ** 2)  # shape (Nr,)
    drc = rc[1:] - rc[:-1]
    wr_L = gr["w_L"]
    wr_R = gr["w_R"]
    dr_w = float(R0_M - rc[-1])
    rf_int = rf[1:-1]

    # Axial mesh (non-uniform tanh clustered near end cap z = L/2)
    sz = np.linspace(0.0, 1.0, Nz + 1, dtype=float)
    zf = (np.tanh(beta_z * sz) / np.tanh(beta_z) if beta_z > 1e-12 else sz) * half_L
    zf[0], zf[-1] = 0.0, half_L
    zc = 0.5 * (zf[:-1] + zf[1:])
    dz = zf[1:] - zf[:-1]
    dzc = zc[1:] - zc[:-1]
    wz_L = (zf[1:-1] - zc[:-1]) / dzc
    wz_R = 1.0 - wz_L
    dz_w = float(half_L - zc[-1])

    # Cell volume weight = Vr[:, None] * dz[None, :]
    vol = Vr[:, None] * dz[None, :]
    total_vol = float(np.sum(vol))
    n_cells = Nr * Nz

    # Build 5-point stencil Jacobian sparsity for [T (Nr*Nz), C (Nr*Nz)]
    rows_sp = []
    cols_sp = []
    for ir in range(Nr):
        for iz in range(Nz):
            idx = ir * Nz + iz
            nbrs = [idx]
            if ir > 0:
                nbrs.append((ir - 1) * Nz + iz)
            if ir < Nr - 1:
                nbrs.append((ir + 1) * Nz + iz)
            if iz > 0:
                nbrs.append(ir * Nz + (iz - 1))
            if iz < Nz - 1:
                nbrs.append(ir * Nz + (iz + 1))
            for j in nbrs:
                rows_sp.extend([idx, idx, n_cells + idx, n_cells + idx])
                cols_sp.extend([j, n_cells + j, j, n_cells + j])
    jac_sp = csc_matrix((np.ones(len(rows_sp), dtype=np.int8), (rows_sp, cols_sp)), shape=(2 * n_cells, 2 * n_cells))

    def rhs(t: float, y: np.ndarray) -> np.ndarray:
        T = y[:n_cells].reshape((Nr, Nz))
        C = y[n_cells:].reshape((Nr, Nz))
        T_env, C_env = env_fn(t)
        rho, cp, k, D = props_fn(T, C)

        # --- Radial fluxes (per unit z): shape (Nr-1, Nz) + wall (Nz,) ---
        k_rf = 1.0 / (wr_L[:, None] / k[:-1, :] + wr_R[:, None] / k[1:, :])
        D_rf = 1.0 / (wr_L[:, None] / D[:-1, :] + wr_R[:, None] / D[1:, :])
        Fk_r_int = rf_int[:, None] * k_rf * (T[1:, :] - T[:-1, :]) / drc[:, None]
        FD_r_int = rf_int[:, None] * D_rf * (C[1:, :] - C[:-1, :]) / drc[:, None]

        Fk_r_wall = R0_M * (T_env - T[-1, :]) / (1.0 / H_CONV + dr_w / k[-1, :])
        FD_r_wall = R0_M * (C_env - C[-1, :]) / (1.0 / HM_CONV + dr_w / D[-1, :])

        div_k_r = np.empty((Nr, Nz), dtype=float)
        div_D_r = np.empty((Nr, Nz), dtype=float)
        div_k_r[0, :] = Fk_r_int[0, :] / Vr[0]
        div_D_r[0, :] = FD_r_int[0, :] / Vr[0]
        div_k_r[1:-1, :] = (Fk_r_int[1:, :] - Fk_r_int[:-1, :]) / Vr[1:-1, None]
        div_D_r[1:-1, :] = (FD_r_int[1:, :] - FD_r_int[:-1, :]) / Vr[1:-1, None]
        div_k_r[-1, :] = (Fk_r_wall - Fk_r_int[-1, :]) / Vr[-1]
        div_D_r[-1, :] = (FD_r_wall - FD_r_int[-1, :]) / Vr[-1]

        # --- Axial fluxes: shape (Nr, Nz-1) + end-cap (Nr,) ---
        k_zf = 1.0 / (wz_L[None, :] / k[:, :-1] + wz_R[None, :] / k[:, 1:])
        D_zf = 1.0 / (wz_L[None, :] / D[:, :-1] + wz_R[None, :] / D[:, 1:])
        Fk_z_int = k_zf * (T[:, 1:] - T[:, :-1]) / dzc[None, :]
        FD_z_int = D_zf * (C[:, 1:] - C[:, :-1]) / dzc[None, :]

        Fk_z_end = (T_env - T[:, -1]) / (1.0 / H_CONV + dz_w / k[:, -1])
        FD_z_end = (C_env - C[:, -1]) / (1.0 / HM_CONV + dz_w / D[:, -1])

        div_k_z = np.empty((Nr, Nz), dtype=float)
        div_D_z = np.empty((Nr, Nz), dtype=float)
        # Symmetry at midplane z = 0: F_{z,-1/2} = 0
        div_k_z[:, 0] = Fk_z_int[:, 0] / dz[0]
        div_D_z[:, 0] = FD_z_int[:, 0] / dz[0]
        div_k_z[:, 1:-1] = (Fk_z_int[:, 1:] - Fk_z_int[:, :-1]) / dz[None, 1:-1]
        div_D_z[:, 1:-1] = (FD_z_int[:, 1:] - FD_z_int[:, :-1]) / dz[None, 1:-1]
        div_k_z[:, -1] = (Fk_z_end - Fk_z_int[:, -1]) / dz[-1]
        div_D_z[:, -1] = (FD_z_end - FD_z_int[:, -1]) / dz[-1]

        dT = (div_k_r + div_k_z) / (rho * cp)
        dC = div_D_r + div_D_z

        out = np.empty(2 * n_cells, dtype=float)
        out[:n_cells] = dT.ravel()
        out[n_cells:] = dC.ravel()
        return out

    events = None
    if stop_midplane_C is not None:
        c_extrap = gr["c_extrap"]
        thr = float(stop_midplane_C)

        def ev_fn(t: float, y: np.ndarray) -> float:
            C_mid = y[n_cells:].reshape((Nr, Nz))[:, 0]
            C_center = float(C_mid[0] + c_extrap * (C_mid[0] - C_mid[1]))
            return max(C_center, float(np.max(C_mid))) - thr

        ev_fn.terminal = True  # type: ignore[attr-defined]
        ev_fn.direction = -1.0  # type: ignore[attr-defined]
        events = [ev_fn]

    y0 = np.empty(2 * n_cells, dtype=float)
    y0[:n_cells] = T0_C
    y0[n_cells:] = C0_KGKG

    t0 = time.perf_counter()
    sol = solve_ivp(
        rhs, (0.0, t_end_s), y0, method="BDF", events=events,
        jac_sparsity=jac_sp, rtol=rtol, atol=atol,
    )
    cpu = time.perf_counter() - t0
    assert sol.success, f"2D verification solver failed: {sol.message}"

    y_fin = sol.y_events[0][0] if (events and sol.t_events and len(sol.t_events[0]) > 0) else sol.y[:, -1]
    t_fin = float(sol.t_events[0][0]) if (events and sol.t_events and len(sol.t_events[0]) > 0) else float(sol.t[-1])

    T_fin = y_fin[:n_cells].reshape((Nr, Nz))
    C_fin = y_fin[n_cells:].reshape((Nr, Nz))

    c_extrap = gr["c_extrap"]
    T_mid_center = float(T_fin[0, 0] + c_extrap * (T_fin[0, 0] - T_fin[1, 0]))
    C_mid_center = float(C_fin[0, 0] + c_extrap * (C_fin[0, 0] - C_fin[1, 0]))
    C_mid_bar = float(np.sum(Vr * C_fin[:, 0]) / np.sum(Vr))
    C_whole_bar = float(np.sum(vol * C_fin) / total_vol)
    C_end_center = float(C_fin[0, -1] + c_extrap * (C_fin[0, -1] - C_fin[1, -1]))

    return {
        "Nr": Nr,
        "Nz": Nz,
        "t_fin_s": t_fin,
        "t_fin_h": t_fin / 3600.0,
        "T_mid_center": T_mid_center,
        "C_mid_center": C_mid_center,
        "C_mid_bar": C_mid_bar,
        "C_whole_bar": C_whole_bar,
        "C_end_center": C_end_center,
        "cpu_sec": round(cpu, 3),
    }


def run_v4_2d_verification(env_fn, mode: str = "official") -> dict[str, Any]:
    Nr = 24 if mode == "official" else 14
    Nz = 14 if mode == "official" else 8

    # Q1 (1800 s): compare 2D midplane vs 1D at matched radial resolution Nr
    res_q1_2d = _solve_cylinder_2d(props_appendix2, env_fn, t_end_s=1800.0, Nr=Nr, Nz=Nz)
    sol_q1_1d = solve_drying_1d(
        props_appendix2, env_fn, t_end_s=1800.0, N=Nr, beta=1.8,
        t_eval=np.array([1800.0]), rtol=1e-7, atol=1e-9,
    )
    q1_mid_dT = abs(res_q1_2d["T_mid_center"] - float(sol_q1_1d.T_center[-1]))
    q1_mid_dC = abs(res_q1_2d["C_mid_center"] - float(sol_q1_1d.C_center[-1]))
    q1_mid_rel_T_pct = 100.0 * q1_mid_dT / float(sol_q1_1d.T_center[-1])
    q1_whole_bar_diff = abs(res_q1_2d["C_whole_bar"] - float(sol_q1_1d.C_bar[-1]))

    # Q3 (to C < 0.15 at midplane): compare 2D midplane drying time vs 1D at matched Nr
    res_q3_2d = _solve_cylinder_2d(
        props_appendix3, env_fn, t_end_s=360000.0, Nr=Nr, Nz=Nz, stop_midplane_C=C_CRIT_KGKG
    )
    sol_q3_1d = solve_drying_1d(
        props_appendix3, env_fn, t_end_s=360000.0, N=Nr, beta=1.8,
        stop_C=C_CRIT_KGKG, t_eval=np.array([10800.0]), rtol=1e-7, atol=1e-9,
    )
    assert sol_q3_1d.t_end_event_s is not None and sol_q3_1d.event_state is not None
    q3_1d_h = float(sol_q3_1d.t_end_event_s / 3600.0)
    q3_2d_h = float(res_q3_2d["t_fin_h"])
    q3_mid_diff_h = abs(q3_2d_h - q3_1d_h)
    q3_mid_rel_pct = 100.0 * q3_mid_diff_h / q3_1d_h
    q3_whole_vs_mid_bar_diff = float(res_q3_2d["C_mid_bar"] - res_q3_2d["C_whole_bar"])

    return {
        "Nr": Nr,
        "Nz": Nz,
        "L_over_R0": round(L_M / R0_M, 2),
        "q1_1800s": {
            "1d_T_center_C": round(float(sol_q1_1d.T_center[-1]), 4),
            "2d_midplane_T_center_C": round(res_q1_2d["T_mid_center"], 4),
            "midplane_abs_dT_C": round(q1_mid_dT, 6),
            "midplane_rel_dT_pct": round(q1_mid_rel_T_pct, 6),
            "1d_C_bar": round(float(sol_q1_1d.C_bar[-1]), 4),
            "2d_midplane_C_bar": round(res_q1_2d["C_mid_bar"], 4),
            "2d_whole_cylinder_C_bar": round(res_q1_2d["C_whole_bar"], 4),
            "end_effect_dC_bar": round(q1_whole_bar_diff, 5),
            "cpu_sec": res_q1_2d["cpu_sec"],
        },
        "q3_drying_end": {
            "1d_t_end_h": round(q3_1d_h, 4),
            "2d_midplane_t_end_h": round(q3_2d_h, 4),
            "midplane_diff_h": round(q3_mid_diff_h, 6),
            "midplane_rel_err_pct": round(q3_mid_rel_pct, 5),
            "1d_event_C_bar": round(float(sol_q3_1d.event_state["C_bar"]), 4),
            "2d_midplane_C_bar": round(res_q3_2d["C_mid_bar"], 4),
            "2d_whole_cylinder_C_bar": round(res_q3_2d["C_whole_bar"], 4),
            "2d_endcap_center_C": round(res_q3_2d["C_end_center"], 4),
            "end_effect_C_bar_reduction": round(q3_whole_vs_mid_bar_diff, 5),
            "cpu_sec": res_q3_2d["cpu_sec"],
        },
    }


# ---------------------------------------------------------------------------
# V5: Single-Factor Parametric Sensitivity Analysis (+/-10% and +/-20%)
# ---------------------------------------------------------------------------
def _eval_t_end_h(
    appendix: int,
    env_data: dict,
    R_fn,
    N_eff: int,
    h_val: float = H_CONV,
    hm_val: float = HM_CONV,
    T_steady: float = 50.0,
    T_shift: float = 0.0,
    C_steady: float = 0.05,
    C_scale: float = 1.0,
    D0_scale: float = 1.0,
    Ea_scale: float = 1.0,
    k_scale: float = 1.0,
    rtol: float = 1e-7,
    atol: float = 1e-9,
) -> float:
    pfn = make_perturbed_props_fn(appendix, D0_scale=D0_scale, Ea_scale=Ea_scale, k_scale=k_scale)
    efn = make_env_fn(
        env_data, smooth=False,
        T_steady_override=T_steady, C_steady_override=C_steady,
        T_shift_C=T_shift, C_scale=C_scale,
    )
    # Upper bound 2000 h accommodates extreme +20% Ea_scale slowdown
    t_cap_s = 2000.0 * 3600.0
    sol = solve_drying_1d(
        props_fn=pfn,
        env_fn=efn,
        t_end_s=t_cap_s,
        N=N_eff,
        beta=2.0,
        R_fn=R_fn,
        moving_mode="ale_solid",
        stop_C=C_CRIT_KGKG,
        h=h_val,
        hm=hm_val,
        rtol=rtol,
        atol=atol,
        t_eval=np.array([10800.0], dtype=float),
    )
    assert sol.success and sol.t_end_event_s is not None, (
        f"Sensitivity run failed (appendix={appendix}, Ea_scale={Ea_scale}, T_steady={T_steady})"
    )
    return float(sol.t_end_event_s / 3600.0)


def _v5_worker(task: tuple) -> dict[str, Any]:
    """Top-level picklable worker for parallel V5 sensitivity evaluation."""
    q_label, appendix, mode, root_str, N_eff, rtol_v5, atol_v5, p_key, p_name, d, kw_low, kw_high, base_h = task
    root = Path(root_str)
    env_data = load_env_data(mode=mode, project_root=root)
    R_fn = make_radius_fn(load_radius_data(mode=mode, project_root=root), method="pchip") if appendix == 4 else None
    t_low = _eval_t_end_h(appendix, env_data, R_fn, N_eff, rtol=rtol_v5, atol=atol_v5, **kw_low)
    t_high = _eval_t_end_h(appendix, env_data, R_fn, N_eff, rtol=rtol_v5, atol=atol_v5, **kw_high)
    elasticity = ((t_high - t_low) / base_h) / (2.0 * d)
    swing_h = abs(t_high - t_low)
    swing_pct = 100.0 * swing_h / base_h
    return {
        "q_label": q_label,
        "param_key": p_key,
        "param_label": p_name,
        "delta_pct": int(round(d * 100)),
        "baseline_h": round(base_h, 4),
        "low_t_end_h": round(t_low, 4),
        "high_t_end_h": round(t_high, 4),
        "low_delta_h": round(t_low - base_h, 4),
        "high_delta_h": round(t_high - base_h, 4),
        "swing_h": round(swing_h, 4),
        "swing_pct": round(swing_pct, 2),
        "elasticity_Sp": round(elasticity, 4),
    }


def run_v5_sensitivity(
    env_data: dict,
    R_fn_pchip,
    res_dir: Path,
    mode: str = "official",
    project_root: Path | None = None,
) -> dict[str, Any]:
    root = PROJECT_ROOT if project_root is None else project_root
    N_eff = 120 if mode == "official" else 50
    rtol_v5 = 1e-7 if mode == "official" else 1e-4
    atol_v5 = 1e-9 if mode == "official" else 1e-6
    deltas = [0.10, 0.20] if mode == "official" else [0.10]

    param_specs = [
        ("Ea_over_Rg", "扩散活化能 E_a/R_g"),
        ("T_env_inf", "烘房稳态温度 T_env"),
        ("D0", "指前扩散系数 D_0"),
        ("C_env_inf", "烘房环境湿度 C_env"),
        ("h_m", "对流传质系数 h_m"),
        ("h", "对流换热系数 h"),
        ("k", "导热系数 k"),
    ]

    def _build_kwargs(key: str, d: float) -> dict[str, Any]:
        if key == "Ea_over_Rg":
            return {"Ea_scale": 1.0 + d}
        if key == "T_env_inf":
            return {"T_steady": 50.0 * (1.0 + d)}
        if key == "D0":
            return {"D0_scale": 1.0 + d}
        if key == "C_env_inf":
            return {"C_steady": 0.05 * (1.0 + d), "C_scale": 1.0 + d}
        if key == "h_m":
            return {"hm_val": HM_CONV * (1.0 + d)}
        if key == "h":
            return {"h_val": H_CONV * (1.0 + d)}
        if key == "k":
            return {"k_scale": 1.0 + d}
        raise KeyError(key)

    baselines: dict[str, float] = {
        "q3": _eval_t_end_h(3, env_data, None, N_eff, rtol=rtol_v5, atol=atol_v5),
        "q4": _eval_t_end_h(4, env_data, R_fn_pchip, N_eff, rtol=rtol_v5, atol=atol_v5),
    }

    tasks = []
    for q_label, appendix in [("q3", 3), ("q4", 4)]:
        for p_key, p_name in param_specs:
            for d in deltas:
                tasks.append((
                    q_label, appendix, mode, str(root), N_eff, rtol_v5, atol_v5,
                    p_key, p_name, d, _build_kwargs(p_key, -d), _build_kwargs(p_key, +d), baselines[q_label],
                ))

    n_workers = min(max(1, (os.cpu_count() or 2) - 1), 6, len(tasks))
    if n_workers > 1:
        with ProcessPoolExecutor(max_workers=n_workers) as pool:
            raw_rows = list(pool.map(_v5_worker, tasks))
    else:
        raw_rows = [_v5_worker(t) for t in tasks]

    results_by_q: dict[str, Any] = {}
    for q_label in ("q3", "q4"):
        q_rows = [{k: v for k, v in r.items() if k != "q_label"} for r in raw_rows if r["q_label"] == q_label]
        tornado_10_rows = [r for r in q_rows if r["delta_pct"] == 10]
        pd.DataFrame(q_rows).to_csv(res_dir / f"sensitivity_{q_label}.csv", index=False, encoding="utf-8-sig")
        df_t10 = pd.DataFrame(tornado_10_rows).sort_values("swing_h", ascending=False)
        df_t10.to_csv(res_dir / f"sensitivity_{q_label}_pm10.csv", index=False, encoding="utf-8-sig")
        results_by_q[q_label] = {
            "grid_N": N_eff,
            "baseline_t_end_h": round(baselines[q_label], 4),
            "deltas_pct": [int(round(d * 100)) for d in deltas],
            "rows": q_rows,
            "top_lever_pm10": df_t10.iloc[0]["param_key"],
            "top_elasticity_pm10": float(df_t10.iloc[0]["elasticity_Sp"]),
        }

    return results_by_q


def run_verify_and_sensitivity(
    mode: str = "official",
    project_root: Path | str | None = None,
) -> dict[str, Any]:
    """Run complete V1-V5 verification and sensitivity suite."""
    root = PROJECT_ROOT if project_root is None else Path(project_root).resolve()
    res_dir = _mode_res_dir(mode, root)

    t0 = time.perf_counter()
    env_data = load_env_data(mode=mode, project_root=root)
    rad_data = load_radius_data(mode=mode, project_root=root)
    env_fn = make_env_fn(env_data, smooth=False)
    R_fn_pchip = make_radius_fn(rad_data, method="pchip")

    t_step = time.perf_counter()
    v1 = run_v1_grid_independence(env_fn, R_fn_pchip, mode=mode)
    pd.DataFrame(v1["rows"]).to_csv(res_dir / "grid_convergence.csv", index=False, encoding="utf-8-sig")
    print(f"  [V1/{mode}] done in {time.perf_counter() - t_step:.1f}s", flush=True)

    t_step = time.perf_counter()
    v2 = run_v2_tolerance_convergence(env_fn, R_fn_pchip, mode=mode)
    print(f"  [V2/{mode}] done in {time.perf_counter() - t_step:.1f}s", flush=True)

    t_step = time.perf_counter()
    v3 = run_v3_physical_checks(env_fn, R_fn_pchip, mode=mode)
    print(f"  [V3/{mode}] done in {time.perf_counter() - t_step:.1f}s", flush=True)

    t_step = time.perf_counter()
    v4 = run_v4_2d_verification(env_fn, mode=mode)
    print(f"  [V4/{mode}] done in {time.perf_counter() - t_step:.1f}s", flush=True)

    t_step = time.perf_counter()
    v5 = run_v5_sensitivity(env_data, R_fn_pchip, res_dir=res_dir, mode=mode, project_root=root)
    print(f"  [V5/{mode}] done in {time.perf_counter() - t_step:.1f}s", flush=True)

    total_sec = round(time.perf_counter() - t0, 3)

    summary = {
        "mode": mode,
        "total_cpu_sec": total_sec,
        "V1_grid_independence": v1,
        "V2_tolerance_and_solver": v2,
        "V3_physical_conservation": v3,
        "V4_2d_cylinder_verification": v4,
        "V5_parametric_sensitivity": v5,
    }
    (res_dir / "verification_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Run V1-V5 verification and sensitivity analysis.")
    parser.add_argument("--mode", choices=["official", "synthetic"], default="official")
    args = parser.parse_args()

    s = run_verify_and_sensitivity(mode=args.mode)
    v1s = s["V1_grid_independence"]["main_vs_ref_summary"]
    v2 = s["V2_tolerance_and_solver"]
    v4 = s["V4_2d_cylinder_verification"]
    print(
        f"[V1-V5/{args.mode}] done in {s['total_cpu_sec']} s | "
        f"V1 main vs ref: Q3={v1s['q3_diff_s']} s ({v1s['q3_rel_err_pct']}%), "
        f"Q4={v1s['q4_diff_s']} s ({v1s['q4_rel_err_pct']}%) | "
        f"V2 BDF vs Radau: Q3={v2['bdf_vs_radau_q3_diff_h']} h, Q4={v2['bdf_vs_radau_q4_diff_h']} h | "
        f"V4 2D midplane rel err: Q1_T={v4['q1_1800s']['midplane_rel_dT_pct']}%, "
        f"Q3_t={v4['q3_drying_end']['midplane_rel_err_pct']}%"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
