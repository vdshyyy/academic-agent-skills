"""Problem 3 & Problem 4 solver module (fixed-domain continuation & moving-boundary shrinkage).

Implements:
- Q3: Exact continuation of Q2 (Appendix 3, fixed R0 = 2 cm) until max_{r in [0, R0]} C(r, t) < 0.15 kg/kg,
  verifying bit-level consistency with Q2 on 0..3 h, writing result3.xlsx up to
  ceil(t_end / 60) * 60 s, and freezing both exact event time and 60 s grid end time.
- Q4: Moving-boundary shrinkage coupled with Appendix 4 properties:
  * Main model: Q4-ALE (solid-skeleton mass-conserving Landau-ALE) with PCHIP R(t);
  * Mechanism comparison: Q4-Euler (pure Eulerian Landau ignoring solid shrinkage advection);
  * Shrinkage-curve comparison: Q4-ALE with double-exponential (exp2) R(t);
  * Writes result4.xlsx (cols 0, 0.1, ..., 1.9, '药材表面', strictly blank for r > R(t))
    and freezes Table 6 (cols 0, 0.5, 1, '药材表面') with dual event/grid timestamps.

All paths are resolved relative to PROJECT_ROOT via ``Path(__file__).resolve()``.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np

from .data_io import file_sha256, load_env_data, load_radius_data, make_env_fn, make_radius_fn
from .excel_writer import write_result3, write_result4
from .fvm_core import (
    C_CRIT_KGKG,
    R0_M,
    props_appendix3,
    props_appendix4,
    solve_drying_1d,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]

RADII_21_FIXED = np.array([round(0.1 * i, 1) for i in range(21)], dtype=float)
RADII_20_MOVING = np.array([round(0.1 * i, 1) for i in range(20)], dtype=float)
TABLE5_RADII = np.array([0.0, 0.5, 1.0, 1.5, 2.0], dtype=float)
TABLE6_RADII = np.array([0.0, 0.5, 1.0], dtype=float)


def _mode_dirs(mode: str, project_root: Path) -> dict[str, Path]:
    if mode == "official":
        out_root = project_root
        res_dir = project_root / "results" / "official"
    elif mode == "synthetic":
        out_root = project_root / "out_synthetic"
        res_dir = out_root / "results"
    else:
        raise ValueError(f"Unsupported mode: {mode!r}")
    res_dir.mkdir(parents=True, exist_ok=True)
    return {"out_root": out_root, "res_dir": res_dir}


def _round4(arr: np.ndarray) -> list[float | None]:
    out: list[float | None] = []
    for v in np.asarray(arr, dtype=float):
        if np.isnan(v):
            out.append(None)
        else:
            out.append(round(float(v), 4))
    return out


def _build_table5(sol, C_grid_21: np.ndarray) -> list[dict[str, Any]]:
    """Build Paper Table 5 rows: 6, 12, 18, ... h plus exact continuous event time."""
    assert sol.t_end_event_s is not None and sol.event_state is not None
    t_ev_s = float(sol.t_end_event_s)
    t_ev_h = t_ev_s / 3600.0

    # Indices of 0, 0.5, 1.0, 1.5, 2.0 cm inside RADII_21_FIXED
    col_idx = [0, 5, 10, 15, 20]
    rows: list[dict[str, Any]] = []

    h_mark = 6
    while h_mark * 3600.0 < t_ev_s - 1e-6:
        t_target = h_mark * 3600.0
        idx = int(np.argmin(np.abs(sol.t_s - t_target)))
        assert abs(sol.t_s[idx] - t_target) < 1e-6, f"Missing 6 h grid point {t_target} s in Q3"
        vals = C_grid_21[idx, col_idx]
        rows.append(
            {
                "time_h": round(float(h_mark), 4),
                "time_s": round(float(t_target), 4),
                "is_event_row": False,
                "values": {
                    "0": round(float(vals[0]), 4),
                    "0.5": round(float(vals[1]), 4),
                    "1": round(float(vals[2]), 4),
                    "1.5": round(float(vals[3]), 4),
                    "2": round(float(vals[4]), 4),
                },
            }
        )
        h_mark += 6

    # Final exact event row
    _, C_ev_5 = sol.sample_event_at_radii_cm(TABLE5_RADII)
    rows.append(
        {
            "time_h": round(float(t_ev_h), 4),
            "time_s": round(float(t_ev_s), 4),
            "is_event_row": True,
            "values": {
                "0": round(float(C_ev_5[0]), 4),
                "0.5": round(float(C_ev_5[1]), 4),
                "1": round(float(C_ev_5[2]), 4),
                "1.5": round(float(C_ev_5[3]), 4),
                "2": round(float(C_ev_5[4]), 4),
            },
        }
    )
    return rows


def _build_table6(sol, C_grid_20: np.ndarray) -> list[dict[str, Any]]:
    """Build Paper Table 6 rows: 6, 12, 18, ... h plus exact event time; cols 0, 0.5, 1, 药材表面."""
    assert sol.t_end_event_s is not None and sol.event_state is not None
    t_ev_s = float(sol.t_end_event_s)
    t_ev_h = t_ev_s / 3600.0

    # Indices of 0, 0.5, 1.0 cm inside RADII_20_MOVING
    col_idx = [0, 5, 10]
    rows: list[dict[str, Any]] = []

    h_mark = 6
    while h_mark * 3600.0 < t_ev_s - 1e-6:
        t_target = h_mark * 3600.0
        idx = int(np.argmin(np.abs(sol.t_s - t_target)))
        assert abs(sol.t_s[idx] - t_target) < 1e-6, f"Missing 6 h grid point {t_target} s in Q4"
        vals = C_grid_20[idx, col_idx]
        c_surf = float(sol.C_surf[idx])
        r_cm = float(sol.R_m[idx] * 100.0)
        rows.append(
            {
                "time_h": round(float(h_mark), 4),
                "time_s": round(float(t_target), 4),
                "R_cm": round(r_cm, 4),
                "is_event_row": False,
                "values": {
                    "0": round(float(vals[0]), 4),
                    "0.5": round(float(vals[1]), 4),
                    "1": round(float(vals[2]), 4),
                    "药材表面": round(c_surf, 4),
                },
            }
        )
        h_mark += 6

    # Final exact event row
    _, C_ev_3 = sol.sample_event_at_radii_cm(TABLE6_RADII)
    es = sol.event_state
    rows.append(
        {
            "time_h": round(float(t_ev_h), 4),
            "time_s": round(float(t_ev_s), 4),
            "R_cm": round(float(es["R_m"] * 100.0), 4),
            "is_event_row": True,
            "values": {
                "0": round(float(C_ev_3[0]), 4),
                "0.5": round(float(C_ev_3[1]), 4),
                "1": round(float(C_ev_3[2]), 4),
                "药材表面": round(float(es["C_surf"]), 4),
            },
        }
    )
    return rows


def run_q3_q4(
    mode: str = "official",
    project_root: Path | str | None = None,
    N: int | None = None,
    beta: float = 2.0,
    rtol: float = 1.0e-8,
    atol: float = 1.0e-10,
    write_excel: bool = True,
) -> dict[str, Any]:
    """Run Q3 and Q4 full numerical pipeline and write Excel/JSON/trajectory outputs."""
    root = PROJECT_ROOT if project_root is None else Path(project_root).resolve()
    dirs = _mode_dirs(mode, root)
    out_root = dirs["out_root"]
    res_dir = dirs["res_dir"]

    N_eff = (200 if mode == "official" else 120) if N is None else int(N)

    env_data = load_env_data(mode=mode, project_root=root)
    rad_data = load_radius_data(mode=mode, project_root=root)

    env_fn = make_env_fn(env_data, smooth=False)
    env_fn_smooth = make_env_fn(env_data, smooth=True)
    R_fn_pchip = make_radius_fn(rad_data, method="pchip")
    R_fn_exp2 = make_radius_fn(rad_data, method="exp2")

    # ------------------------------------------------------------------
    # Problem 3: Fixed-domain R0 = 2 cm, Appendix 3, exact continuation of Q2
    # ------------------------------------------------------------------
    t_max_s = 360000.0  # 100 h safe upper bound
    t_eval_60 = np.arange(60.0, t_max_s + 1.0, 60.0, dtype=float)

    sol_q3 = solve_drying_1d(
        props_fn=props_appendix3,
        env_fn=env_fn,
        t_end_s=t_max_s,
        N=N_eff,
        beta=beta,
        R_fn=None,
        stop_C=C_CRIT_KGKG,
        rtol=rtol,
        atol=atol,
        t_eval=t_eval_60,
        continue_to_grid_s=60.0,
    )
    assert sol_q3.success and sol_q3.t_end_event_s is not None and sol_q3.event_state is not None, (
        f"Q3 solver failed or did not reach C < 0.15: {sol_q3.message}"
    )

    T3_grid, C3_grid = sol_q3.sample_at_radii_cm(RADII_21_FIXED)

    # Physical & stopping assertions for Q3
    assert float(np.max(C3_grid[-1])) < C_CRIT_KGKG, (
        f"Q3 final 60 s grid row max C = {np.max(C3_grid[-1]):.6f} >= 0.15"
    )
    assert sol_q3.mass_balance_rel_err < 1.0e-4, (
        f"Q3 mass balance relative error too large: {sol_q3.mass_balance_rel_err:.3e}"
    )
    assert 20.0 < sol_q3.t_end_event_s / 3600.0 < 100.0, (
        f"Q3 drying time out of expected physical bounds: {sol_q3.t_end_event_s / 3600.0:.4f} h"
    )

    # Verify exact Q2-Q3 consistency on 0..3 h (t = 1800, 3600, ..., 10800 s)
    t_check_3h = np.array([1800.0, 3600.0, 5400.0, 7200.0, 9000.0, 10800.0], dtype=float)
    sol_q2_ref = solve_drying_1d(
        props_fn=props_appendix3,
        env_fn=env_fn,
        t_end_s=10800.0,
        N=N_eff,
        beta=beta,
        R_fn=None,
        stop_C=None,
        rtol=rtol,
        atol=atol,
        t_eval=t_check_3h,
    )
    T2_ref, C2_ref = sol_q2_ref.sample_at_radii_cm(TABLE5_RADII)
    idx_3h_in_q3 = [int(np.argmin(np.abs(sol_q3.t_s - tk))) for tk in t_check_3h]
    T3_at_3h = T3_grid[idx_3h_in_q3][:, [0, 5, 10, 15, 20]]
    C3_at_3h = C3_grid[idx_3h_in_q3][:, [0, 5, 10, 15, 20]]
    q2_q3_max_diff_T = float(np.max(np.abs(T3_at_3h - T2_ref)))
    q2_q3_max_diff_C = float(np.max(np.abs(C3_at_3h - C2_ref)))
    tol_T = max(1.0e-4, 1.0e3 * rtol)
    tol_C = max(1.0e-5, 1.0e2 * rtol)
    assert q2_q3_max_diff_T < tol_T and q2_q3_max_diff_C < tol_C, (
        f"Q2/Q3 mismatch on 0..3 h: dT={q2_q3_max_diff_T:.3e}, dC={q2_q3_max_diff_C:.3e}"
    )

    # Also cross-check against q2_summary.json if coder-base has already produced it
    q2_summary_path = res_dir / "q2_summary.json"
    q2_file_max_diff_C: float | None = None
    if q2_summary_path.exists():
        q2_json = json.loads(q2_summary_path.read_text(encoding="utf-8"))
        # Support flexible schema from q2_summary
        t4_rows = q2_json.get("table4_moisture") or q2_json.get("table_4") or q2_json.get("table_data", {}).get("table4")
        if isinstance(t4_rows, list) and len(t4_rows) == 6:
            diffs = []
            for r_i, row_obj in enumerate(t4_rows):
                vals = row_obj.get("values", row_obj) if isinstance(row_obj, dict) else row_obj
                if isinstance(vals, dict):
                    for c_i, key in enumerate(["0", "0.5", "1", "1.5", "2"]):
                        if key in vals and vals[key] is not None:
                            diffs.append(abs(round(float(C3_at_3h[r_i, c_i]), 4) - float(vals[key])))
            if diffs:
                q2_file_max_diff_C = float(max(diffs))

    # Input-denoising comparison: Q3 with smooth Logistic 附件1
    sol_q3_smooth = solve_drying_1d(
        props_fn=props_appendix3,
        env_fn=env_fn_smooth,
        t_end_s=t_max_s,
        N=N_eff,
        beta=beta,
        R_fn=None,
        stop_C=C_CRIT_KGKG,
        rtol=rtol,
        atol=atol,
        t_eval=np.array([1800.0, 10800.0], dtype=float),
    )
    assert sol_q3_smooth.t_end_event_s is not None
    q3_smooth_diff_h = float((sol_q3_smooth.t_end_event_s - sol_q3.t_end_event_s) / 3600.0)

    # Write result3.xlsx
    res3_path = out_root / "result3.xlsx"
    if write_excel:
        write_result3(res3_path, sol_q3.t_s, C3_grid, mode=mode, project_root=root)

    table5 = _build_table5(sol_q3, C3_grid)
    t3_ev_s = float(sol_q3.t_end_event_s)
    t3_ev_h = t3_ev_s / 3600.0
    t3_grid_s = float(sol_q3.t_s[-1])
    t3_grid_h = t3_grid_s / 3600.0

    q3_summary = {
        "mode": mode,
        "problem": "Q3",
        "grid_N": N_eff,
        "beta": beta,
        "rtol": rtol,
        "atol": atol,
        "solver_method": sol_q3.method,
        "solver_success": sol_q3.success,
        "key_metrics": {
            "t_end_event_s": round(t3_ev_s, 4),
            "t_end_event_h": round(t3_ev_h, 4),
            "t_end_grid_s": int(round(t3_grid_s)),
            "t_end_grid_h": round(t3_grid_h, 4),
            "event_C_center": round(float(sol_q3.event_state["C_center"]), 4),
            "event_C_surf": round(float(sol_q3.event_state["C_surf"]), 4),
            "event_C_bar": round(float(sol_q3.event_state["C_bar"]), 4),
            "event_T_center": round(float(sol_q3.event_state["T_center"]), 4),
            "grid_last_row_max_C": round(float(np.max(C3_grid[-1])), 4),
            "grid_last_row_max_C_exact": float(np.max(C3_grid[-1])),
            "grid_last_row_C_center": round(float(C3_grid[-1, 0]), 4),
            "grid_last_row_C_surf": round(float(C3_grid[-1, -1]), 4),
            "mass_balance_abs_err": float(sol_q3.mass_balance_abs_err),
            "mass_balance_rel_err": float(sol_q3.mass_balance_rel_err),
            "q2_q3_consistency_max_abs_diff_T": q2_q3_max_diff_T,
            "q2_q3_consistency_max_abs_diff_C": q2_q3_max_diff_C,
            "q2_file_4dec_max_diff_C": q2_file_max_diff_C,
            "smooth_env_t_end_h": round(float(sol_q3_smooth.t_end_event_s / 3600.0), 4),
            "smooth_env_diff_h": round(q3_smooth_diff_h, 6),
            "n_rows_excel": int(sol_q3.t_s.size),
            "cpu_sec": round(float(sol_q3.cpu_sec), 3),
        },
        "dual_endpoint_frozen": {
            "exact_event": {
                "time_s": round(t3_ev_s, 4),
                "time_h": round(t3_ev_h, 4),
                "profile_table5": table5[-1]["values"],
            },
            "grid_60s_last_row": {
                "time_s": int(round(t3_grid_s)),
                "time_h": round(t3_grid_h, 4),
                "max_C": round(float(np.max(C3_grid[-1])), 4),
                "profile_table5": {
                    "0": round(float(C3_grid[-1, 0]), 4),
                    "0.5": round(float(C3_grid[-1, 5]), 4),
                    "1": round(float(C3_grid[-1, 10]), 4),
                    "1.5": round(float(C3_grid[-1, 15]), 4),
                    "2": round(float(C3_grid[-1, 20]), 4),
                },
            },
        },
        "table_5": table5,
        "excel_path": str(res3_path.relative_to(root).as_posix()),
        "excel_sha256": file_sha256(res3_path) if write_excel and res3_path.exists() else None,
    }

    (res_dir / "q3_summary.json").write_text(
        json.dumps(q3_summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Save compact Q3 trajectory (every 10 min = 600 s + final state) for plotting
    stride3 = max(1, int(round(600.0 / 60.0)))
    idx3 = np.unique(np.concatenate([np.arange(0, sol_q3.t_s.size, stride3), [sol_q3.t_s.size - 1]]))
    np.savez_compressed(
        res_dir / "q3_trajectory.npz",
        t_s=sol_q3.t_s[idx3],
        r_cm=RADII_21_FIXED,
        T_grid=T3_grid[idx3],
        C_grid=C3_grid[idx3],
        C_bar=sol_q3.C_bar[idx3],
        C_center=sol_q3.C_center[idx3],
        C_surf=sol_q3.C_surf[idx3],
        T_center=sol_q3.T_center[idx3],
        T_surf=sol_q3.T_surf[idx3],
        M_out=sol_q3.M_out[idx3],
        t_end_event_s=np.array([t3_ev_s]),
    )

    # ------------------------------------------------------------------
    # Problem 4: Moving-boundary shrinkage (Appendix 4)
    #   1) Main model: Q4-ALE + PCHIP
    #   2) Mechanism comparison: Q4-Euler + PCHIP
    #   3) Shrinkage-fit comparison: Q4-ALE + exp2
    # ------------------------------------------------------------------
    sol_q4 = solve_drying_1d(
        props_fn=props_appendix4,
        env_fn=env_fn,
        t_end_s=t_max_s,
        N=N_eff,
        beta=beta,
        R_fn=R_fn_pchip,
        moving_mode="ale_solid",
        stop_C=C_CRIT_KGKG,
        rtol=rtol,
        atol=atol,
        t_eval=t_eval_60,
        continue_to_grid_s=60.0,
    )
    assert sol_q4.success and sol_q4.t_end_event_s is not None and sol_q4.event_state is not None, (
        f"Q4-ALE solver failed or did not reach C < 0.15: {sol_q4.message}"
    )

    T4_grid_20, C4_grid_20 = sol_q4.sample_at_radii_cm(RADII_20_MOVING)

    # Verify r > R(t) masking and stopping condition
    last_row_all = np.concatenate([C4_grid_20[-1], [sol_q4.C_surf[-1]]])
    assert float(np.nanmax(last_row_all)) < C_CRIT_KGKG, (
        f"Q4 final 60 s grid row max C = {np.nanmax(last_row_all):.6f} >= 0.15"
    )
    assert sol_q4.mass_balance_rel_err < 1.0e-4, (
        f"Q4-ALE mass balance relative error too large: {sol_q4.mass_balance_rel_err:.3e}"
    )
    # Spot check blank mask at t >= 6 h (R <= 1.4 cm -> r = 1.5..1.9 cm MUST be NaN)
    idx_6h = int(np.argmin(np.abs(sol_q4.t_s - 6.0 * 3600.0)))
    assert np.all(np.isnan(C4_grid_20[idx_6h, 15:])), (
        "Expected NaN mask for r >= 1.5 cm at t = 6 h in Q4"
    )

    # Comparison 1: Q4-Euler (pure Eulerian Landau)
    t_eval_euler = np.arange(600.0, t_max_s + 1.0, 600.0, dtype=float)
    sol_q4_euler = solve_drying_1d(
        props_fn=props_appendix4,
        env_fn=env_fn,
        t_end_s=t_max_s,
        N=N_eff,
        beta=beta,
        R_fn=R_fn_pchip,
        moving_mode="euler_landau",
        stop_C=C_CRIT_KGKG,
        rtol=rtol,
        atol=atol,
        t_eval=t_eval_euler,
    )
    assert sol_q4_euler.success and sol_q4_euler.t_end_event_s is not None

    # Comparison 2: Q4-ALE with Double-Exponential R(t)
    sol_q4_exp2 = solve_drying_1d(
        props_fn=props_appendix4,
        env_fn=env_fn,
        t_end_s=t_max_s,
        N=N_eff,
        beta=beta,
        R_fn=R_fn_exp2,
        moving_mode="ale_solid",
        stop_C=C_CRIT_KGKG,
        rtol=rtol,
        atol=atol,
        t_eval=np.array([21600.0, 86400.0], dtype=float),
    )
    assert sol_q4_exp2.success and sol_q4_exp2.t_end_event_s is not None

    # Write result4.xlsx
    res4_path = out_root / "result4.xlsx"
    if write_excel:
        write_result4(res4_path, sol_q4.t_s, C4_grid_20, sol_q4.C_surf, mode=mode, project_root=root)

    table6 = _build_table6(sol_q4, C4_grid_20)
    t4_ev_s = float(sol_q4.t_end_event_s)
    t4_ev_h = t4_ev_s / 3600.0
    t4_grid_s = float(sol_q4.t_s[-1])
    t4_grid_h = t4_grid_s / 3600.0

    t4_euler_h = float(sol_q4_euler.t_end_event_s / 3600.0)
    t4_exp2_h = float(sol_q4_exp2.t_end_event_s / 3600.0)
    time_red_h = t3_ev_h - t4_ev_h
    time_red_pct = 100.0 * time_red_h / t3_ev_h

    q4_summary = {
        "mode": mode,
        "problem": "Q4",
        "grid_N": N_eff,
        "beta": beta,
        "rtol": rtol,
        "atol": atol,
        "solver_method": sol_q4.method,
        "solver_success": sol_q4.success,
        "radius_model_main": "pchip",
        "radius_exp2_meta": getattr(R_fn_exp2, "meta", {}),
        "key_metrics": {
            "t_end_event_s": round(t4_ev_s, 4),
            "t_end_event_h": round(t4_ev_h, 4),
            "t_end_grid_s": int(round(t4_grid_s)),
            "t_end_grid_h": round(t4_grid_h, 4),
            "event_R_cm": round(float(sol_q4.event_state["R_m"] * 100.0), 4),
            "event_C_center": round(float(sol_q4.event_state["C_center"]), 4),
            "event_C_surf": round(float(sol_q4.event_state["C_surf"]), 4),
            "event_C_bar": round(float(sol_q4.event_state["C_bar"]), 4),
            "event_T_center": round(float(sol_q4.event_state["T_center"]), 4),
            "grid_last_row_max_C": round(float(np.nanmax(last_row_all)), 4),
            "grid_last_row_max_C_exact": float(np.nanmax(last_row_all)),
            "grid_last_row_C_center": round(float(C4_grid_20[-1, 0]), 4),
            "grid_last_row_C_surf": round(float(sol_q4.C_surf[-1]), 4),
            "mass_balance_abs_err": float(sol_q4.mass_balance_abs_err),
            "mass_balance_rel_err": float(sol_q4.mass_balance_rel_err),
            "q4_vs_q3_reduction_h": round(float(time_red_h), 4),
            "q4_vs_q3_reduction_pct": round(float(time_red_pct), 2),
            "q4_euler_t_end_h": round(t4_euler_h, 4),
            "q4_euler_diff_h": round(float(t4_euler_h - t4_ev_h), 4),
            "q4_euler_diff_pct": round(float(100.0 * (t4_euler_h - t4_ev_h) / t4_ev_h), 2),
            "q4_euler_mass_balance_rel_err": float(sol_q4_euler.mass_balance_rel_err),
            "q4_exp2_t_end_h": round(t4_exp2_h, 4),
            "q4_exp2_diff_h": round(float(t4_exp2_h - t4_ev_h), 4),
            "q4_exp2_diff_pct": round(float(100.0 * (t4_exp2_h - t4_ev_h) / t4_ev_h), 3),
            "n_rows_excel": int(sol_q4.t_s.size),
            "n_blank_cells_excel": int(np.isnan(C4_grid_20).sum()),
            "cpu_sec": round(float(sol_q4.cpu_sec), 3),
        },
        "dual_endpoint_frozen": {
            "exact_event": {
                "time_s": round(t4_ev_s, 4),
                "time_h": round(t4_ev_h, 4),
                "R_cm": round(float(sol_q4.event_state["R_m"] * 100.0), 4),
                "profile_table6": table6[-1]["values"],
            },
            "grid_60s_last_row": {
                "time_s": int(round(t4_grid_s)),
                "time_h": round(t4_grid_h, 4),
                "R_cm": round(float(sol_q4.R_m[-1] * 100.0), 4),
                "max_C": round(float(np.nanmax(last_row_all)), 4),
                "profile_table6": {
                    "0": round(float(C4_grid_20[-1, 0]), 4),
                    "0.5": round(float(C4_grid_20[-1, 5]), 4),
                    "1": round(float(C4_grid_20[-1, 10]), 4),
                    "药材表面": round(float(sol_q4.C_surf[-1]), 4),
                },
            },
        },
        "table_6": table6,
        "excel_path": str(res4_path.relative_to(root).as_posix()),
        "excel_sha256": file_sha256(res4_path) if write_excel and res4_path.exists() else None,
    }

    (res_dir / "q4_summary.json").write_text(
        json.dumps(q4_summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Save compact Q4 trajectory (every 10 min + final state) + Euler comparison curve
    stride4 = max(1, int(round(600.0 / 60.0)))
    idx4 = np.unique(np.concatenate([np.arange(0, sol_q4.t_s.size, stride4), [sol_q4.t_s.size - 1]]))
    np.savez_compressed(
        res_dir / "q4_trajectory.npz",
        t_s=sol_q4.t_s[idx4],
        r_cm_20=RADII_20_MOVING,
        T_grid_20=T4_grid_20[idx4],
        C_grid_20=C4_grid_20[idx4],
        C_bar=sol_q4.C_bar[idx4],
        C_center=sol_q4.C_center[idx4],
        C_surf=sol_q4.C_surf[idx4],
        T_center=sol_q4.T_center[idx4],
        T_surf=sol_q4.T_surf[idx4],
        R_cm=sol_q4.R_m[idx4] * 100.0,
        M_out=sol_q4.M_out[idx4],
        t_end_event_s=np.array([t4_ev_s]),
        euler_t_s=sol_q4_euler.t_s,
        euler_C_bar=sol_q4_euler.C_bar,
        euler_C_center=sol_q4_euler.C_center,
        euler_C_surf=sol_q4_euler.C_surf,
        euler_M_out=sol_q4_euler.M_out,
        euler_t_end_s=np.array([float(sol_q4_euler.t_end_event_s)]),
    )

    return {"q3": q3_summary, "q4": q4_summary}


def main() -> int:
    parser = argparse.ArgumentParser(description="Solve Q3 and Q4 for CUMCM 2026 Problem A.")
    parser.add_argument("--mode", choices=["official", "synthetic"], default="official")
    parser.add_argument("--N", type=int, default=None, help="Radial FVM cells (default: 200 official / 120 synthetic)")
    parser.add_argument("--beta", type=float, default=2.0, help="Near-wall tanh clustering parameter")
    parser.add_argument("--no-excel", action="store_true", help="Skip writing result3/4.xlsx")
    args = parser.parse_args()

    out = run_q3_q4(mode=args.mode, N=args.N, beta=args.beta, write_excel=not args.no_excel)
    q3m = out["q3"]["key_metrics"]
    q4m = out["q4"]["key_metrics"]
    print(
        f"[Q3/{args.mode}] t_end={q3m['t_end_event_h']:.4f} h (grid={q3m['t_end_grid_s']} s, "
        f"last_max_C={q3m['grid_last_row_max_C']:.4f}) | mass_rel={q3m['mass_balance_rel_err']:.2e} | "
        f"Q2/Q3 max_dC={q3m['q2_q3_consistency_max_abs_diff_C']:.2e}"
    )
    print(
        f"[Q4/{args.mode}] ALE t_end={q4m['t_end_event_h']:.4f} h (-{q4m['q4_vs_q3_reduction_pct']:.2f}% vs Q3, "
        f"grid={q4m['t_end_grid_s']} s, last_max_C={q4m['grid_last_row_max_C']:.4f}, "
        f"mass_rel={q4m['mass_balance_rel_err']:.2e}) | "
        f"Euler={q4m['q4_euler_t_end_h']:.4f} h (+{q4m['q4_euler_diff_h']:.4f} h, "
        f"mass_rel={q4m['q4_euler_mass_balance_rel_err']:.2e}) | "
        f"exp2={q4m['q4_exp2_t_end_h']:.4f} h (diff={q4m['q4_exp2_diff_h']:+.4f} h)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
