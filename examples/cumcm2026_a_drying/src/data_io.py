"""Unified data loaders and continuous boundary-function constructors.

Supports both ``official`` mode (read-only loading from ``附件/附件1.xlsx`` and
``附件/附件2.xlsx``) and ``synthetic`` mode (pure analytic inputs from
``synthetic_data.py``). All paths are resolved relative to ``PROJECT_ROOT``.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Callable, Tuple, Union

import numpy as np
import pandas as pd
from scipy.interpolate import PchipInterpolator
from scipy.optimize import curve_fit

from .synthetic_data import (
    STEADY_C_ENV_KGKG,
    STEADY_T_ENV_C,
    generate_synthetic_env,
    generate_synthetic_radius,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ArrayOrFloat = Union[float, np.ndarray]


def file_sha256(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _resolve_root(project_root: Path | str | None) -> Path:
    if project_root is None:
        return PROJECT_ROOT
    return Path(project_root).resolve()


def load_env_data(mode: str = "official", project_root: Path | str | None = None) -> dict:
    """Load drying-chamber environment sequence (t_s, T_C, C_kgkg).

    Parameters
    ----------
    mode : {"official", "synthetic"}
        Data source mode.
    project_root : Path or str, optional
        Project root directory. Defaults to ``Path(__file__).resolve().parents[1]``.
    """
    if mode == "synthetic":
        return generate_synthetic_env()
    if mode != "official":
        raise ValueError(f"Unsupported mode: {mode!r}. Expected 'official' or 'synthetic'.")

    root = _resolve_root(project_root)
    xlsx_path = root / "附件" / "附件1.xlsx"
    if not xlsx_path.exists():
        raise FileNotFoundError(
            f"Official environment dataset not found at relative path '附件/附件1.xlsx'. "
            f"Use --mode synthetic for open-source reproduction."
        )

    df = pd.read_excel(xlsx_path)
    expected_cols = ["时间", "温度", "水分浓度"]
    missing = [c for c in expected_cols if c not in df.columns]
    if missing:
        raise KeyError(f"Missing expected columns in 附件1.xlsx: {missing}")

    t_s = df["时间"].to_numpy(dtype=float)
    T_C = df["温度"].to_numpy(dtype=float)
    C_kgkg = df["水分浓度"].to_numpy(dtype=float)

    assert not (np.isnan(t_s).any() or np.isnan(T_C).any() or np.isnan(C_kgkg).any()), (
        "NaN detected in environment dataset"
    )
    assert np.all(np.diff(t_s) > 0), "Time column in environment dataset must be strictly increasing"

    return {
        "t_s": t_s,
        "T_C": T_C,
        "C_kgkg": C_kgkg,
        "steady_T_C": STEADY_T_ENV_C,
        "steady_C_kgkg": STEADY_C_ENV_KGKG,
        "mode": "official",
        "seed": None,
        "source": str(xlsx_path.relative_to(root).as_posix()),
        "sha256": file_sha256(xlsx_path),
    }


def _logistic_curve(t: np.ndarray, y_low: float, y_high: float, k: float, t_mid: float) -> np.ndarray:
    z = np.clip(-k * (t - t_mid), -500.0, 500.0)
    return y_low + (y_high - y_low) / (1.0 + np.exp(z))


def make_env_fn(
    data: dict,
    smooth: bool = False,
    T_steady_override: float | None = None,
    C_steady_override: float | None = None,
    T_shift_C: float = 0.0,
    C_scale: float = 1.0,
) -> Callable[[ArrayOrFloat], Tuple[ArrayOrFloat, ArrayOrFloat]]:
    """Construct continuous environment function ``env_fn(t_s) -> (T_env_C, C_env_kgkg)``.

    Parameters
    ----------
    data : dict
        Output of ``load_env_data``.
    smooth : bool, default False
        If False (main model): piecewise linear interpolation on ``[0, t_max]``
        followed by a 60 s linear transition to steady-state ``(50.0 C, 0.0500 kg/kg)``.
        If True (denoised comparison): 4-parameter Logistic S-curve fit smoothly
        approaching the steady-state plateau.
    T_steady_override, C_steady_override : float, optional
        Override steady-state asymptotes (useful for sensitivity sweeps).
    T_shift_C : float, default 0.0
        Additive shift applied to chamber temperature (sensitivity helper).
    C_scale : float, default 1.0
        Multiplicative scale applied to chamber moisture (sensitivity helper).
    """
    t_arr = np.asarray(data["t_s"], dtype=float)
    T_arr = np.asarray(data["T_C"], dtype=float)
    C_arr = np.asarray(data["C_kgkg"], dtype=float)
    t_max = float(t_arr[-1])
    t_trans = t_max + 60.0

    T_steady = float(data.get("steady_T_C", STEADY_T_ENV_C) if T_steady_override is None else T_steady_override)
    C_steady = float(data.get("steady_C_kgkg", STEADY_C_ENV_KGKG) if C_steady_override is None else C_steady_override)

    T_end = float(T_arr[-1])
    C_end = float(C_arr[-1])

    if not smooth:
        def env_fn(t_s: ArrayOrFloat) -> Tuple[ArrayOrFloat, ArrayOrFloat]:
            if np.ndim(t_s) == 0:
                t = float(t_s)
                if t <= t_max:
                    T_val = float(np.interp(t, t_arr, T_arr))
                    C_val = float(np.interp(t, t_arr, C_arr))
                elif t < t_trans:
                    w = (t - t_max) / 60.0
                    T_val = T_end + w * (T_steady - T_end)
                    C_val = C_end + w * (C_steady - C_end)
                else:
                    T_val = T_steady
                    C_val = C_steady
                return T_val + T_shift_C, C_val * C_scale

            t_vec = np.asarray(t_s, dtype=float)
            T_vec = np.empty_like(t_vec, dtype=float)
            C_vec = np.empty_like(t_vec, dtype=float)

            m1 = t_vec <= t_max
            m2 = (t_vec > t_max) & (t_vec < t_trans)
            m3 = t_vec >= t_trans

            if np.any(m1):
                T_vec[m1] = np.interp(t_vec[m1], t_arr, T_arr)
                C_vec[m1] = np.interp(t_vec[m1], t_arr, C_arr)
            if np.any(m2):
                w = (t_vec[m2] - t_max) / 60.0
                T_vec[m2] = T_end + w * (T_steady - T_end)
                C_vec[m2] = C_end + w * (C_steady - C_end)
            if np.any(m3):
                T_vec[m3] = T_steady
                C_vec[m3] = C_steady

            return T_vec + T_shift_C, C_vec * C_scale

        env_fn.meta = {  # type: ignore[attr-defined]
            "smooth": False,
            "t_max_s": t_max,
            "t_steady_start_s": t_trans,
            "T_steady_C": T_steady,
            "C_steady_kgkg": C_steady,
        }
        return env_fn

    # Smooth Logistic S-curve fit
    p0_T = [float(T_arr[0]) - 5.0, T_steady, 1.0 / 1200.0, 1800.0]
    popt_T, _ = curve_fit(
        _logistic_curve,
        t_arr,
        T_arr,
        p0=p0_T,
        bounds=([0.0, T_steady - 0.5, 1e-5, -5000.0], [35.0, T_steady + 0.5, 0.05, 10000.0]),
        maxfev=20000,
    )
    p0_C = [float(C_arr[0]) - 0.01, C_steady, 1.0 / 1500.0, 2400.0]
    popt_C, _ = curve_fit(
        _logistic_curve,
        t_arr,
        C_arr,
        p0=p0_C,
        bounds=([-0.05, C_steady - 0.001, 1e-5, -5000.0], [0.03, C_steady + 0.001, 0.05, 10000.0]),
        maxfev=20000,
    )

    T_hat = _logistic_curve(t_arr, *popt_T)
    C_hat = _logistic_curve(t_arr, *popt_C)
    T_rmse = float(np.sqrt(np.mean((T_arr - T_hat) ** 2)))
    C_rmse = float(np.sqrt(np.mean((C_arr - C_hat) ** 2)))
    T_r2 = float(1.0 - np.sum((T_arr - T_hat) ** 2) / np.sum((T_arr - np.mean(T_arr)) ** 2))
    C_r2 = float(1.0 - np.sum((C_arr - C_hat) ** 2) / np.sum((C_arr - np.mean(C_arr)) ** 2))

    T_l_end = float(_logistic_curve(np.array([t_max]), *popt_T)[0])
    C_l_end = float(_logistic_curve(np.array([t_max]), *popt_C)[0])

    def env_fn_smooth(t_s: ArrayOrFloat) -> Tuple[ArrayOrFloat, ArrayOrFloat]:
        if np.ndim(t_s) == 0:
            t = float(t_s)
            if t <= t_max:
                T_val = float(_logistic_curve(np.array([t]), *popt_T)[0])
                C_val = float(_logistic_curve(np.array([t]), *popt_C)[0])
            elif t < t_trans:
                w = (t - t_max) / 60.0
                T_val = T_l_end + w * (T_steady - T_l_end)
                C_val = C_l_end + w * (C_steady - C_l_end)
            else:
                T_val = T_steady
                C_val = C_steady
            return T_val + T_shift_C, C_val * C_scale

        t_vec = np.asarray(t_s, dtype=float)
        T_vec = np.empty_like(t_vec, dtype=float)
        C_vec = np.empty_like(t_vec, dtype=float)

        m1 = t_vec <= t_max
        m2 = (t_vec > t_max) & (t_vec < t_trans)
        m3 = t_vec >= t_trans

        if np.any(m1):
            T_vec[m1] = _logistic_curve(t_vec[m1], *popt_T)
            C_vec[m1] = _logistic_curve(t_vec[m1], *popt_C)
        if np.any(m2):
            w = (t_vec[m2] - t_max) / 60.0
            T_vec[m2] = T_l_end + w * (T_steady - T_l_end)
            C_vec[m2] = C_l_end + w * (C_steady - C_l_end)
        if np.any(m3):
            T_vec[m3] = T_steady
            C_vec[m3] = C_steady

        return T_vec + T_shift_C, C_vec * C_scale

    env_fn_smooth.meta = {  # type: ignore[attr-defined]
        "smooth": True,
        "popt_T": [float(v) for v in popt_T],
        "popt_C": [float(v) for v in popt_C],
        "T_rmse_C": T_rmse,
        "C_rmse_kgkg": C_rmse,
        "T_r2": T_r2,
        "C_r2": C_r2,
        "T_steady_C": T_steady,
        "C_steady_kgkg": C_steady,
    }
    return env_fn_smooth


def load_radius_data(mode: str = "official", project_root: Path | str | None = None) -> dict:
    """Load herb radius shrinkage sequence (t_s, R_cm)."""
    if mode == "synthetic":
        return generate_synthetic_radius()
    if mode != "official":
        raise ValueError(f"Unsupported mode: {mode!r}. Expected 'official' or 'synthetic'.")

    root = _resolve_root(project_root)
    xlsx_path = root / "附件" / "附件2.xlsx"
    if not xlsx_path.exists():
        raise FileNotFoundError(
            f"Official radius dataset not found at relative path '附件/附件2.xlsx'. "
            f"Use --mode synthetic for open-source reproduction."
        )

    df = pd.read_excel(xlsx_path)
    expected_cols = ["时间", "半径"]
    missing = [c for c in expected_cols if c not in df.columns]
    if missing:
        raise KeyError(f"Missing expected columns in 附件2.xlsx: {missing}")

    t_s = df["时间"].to_numpy(dtype=float)
    R_cm = df["半径"].to_numpy(dtype=float)

    assert not (np.isnan(t_s).any() or np.isnan(R_cm).any()), "NaN detected in radius dataset"
    assert np.all(np.diff(t_s) > 0), "Time column in radius dataset must be strictly increasing"
    assert np.all(np.diff(R_cm) <= 1e-12), "Radius sequence must be monotone non-increasing"

    return {
        "t_s": t_s,
        "R_cm": R_cm,
        "R_min_cm": float(R_cm[-1]),
        "mode": "official",
        "seed": None,
        "source": str(xlsx_path.relative_to(root).as_posix()),
        "sha256": file_sha256(xlsx_path),
    }


def make_radius_fn(
    data: dict,
    method: str = "pchip",
) -> Callable[[ArrayOrFloat], Tuple[ArrayOrFloat, ArrayOrFloat]]:
    """Construct continuous radius shrinkage function ``R_fn(t_s) -> (R_m, dR_dt_mps)``.

    All returned values are strictly in SI units: meters (m) and m/s.

    Parameters
    ----------
    data : dict
        Output of ``load_radius_data``.
    method : {"pchip", "exp2"}
        - ``"pchip"`` (main): monotone C^1 PCHIP spline clamped at ``R_min`` for ``t > t_max``.
        - ``"exp2"`` (parametric comparison): fixed-R0 double-exponential decay.
    """
    t_arr = np.asarray(data["t_s"], dtype=float)
    R_cm_arr = np.asarray(data["R_cm"], dtype=float)
    R_m_arr = R_cm_arr * 0.01
    t_min = float(t_arr[0])
    t_max = float(t_arr[-1])
    R0_m = float(R_m_arr[0])
    R_min_m = float(R_m_arr[-1])

    method_norm = method.lower().strip()
    if method_norm == "pchip":
        pchip = PchipInterpolator(t_arr, R_m_arr, extrapolate=False)
        dpchip = pchip.derivative(1)

        def r_fn_pchip(t_s: ArrayOrFloat) -> Tuple[ArrayOrFloat, ArrayOrFloat]:
            if np.ndim(t_s) == 0:
                t = float(t_s)
                if t <= t_min:
                    return R0_m, min(0.0, float(dpchip(t_min)))
                if t >= t_max:
                    return R_min_m, 0.0
                return float(pchip(t)), min(0.0, float(dpchip(t)))

            t_vec = np.asarray(t_s, dtype=float)
            t_clipped = np.clip(t_vec, t_min, t_max)
            R_vec = pchip(t_clipped)
            dR_vec = np.minimum(0.0, dpchip(t_clipped))
            R_vec = np.where(t_vec <= t_min, R0_m, np.where(t_vec >= t_max, R_min_m, R_vec))
            dR_vec = np.where(t_vec >= t_max, 0.0, dR_vec)
            return R_vec, dR_vec

        r_fn_pchip.meta = {  # type: ignore[attr-defined]
            "method": "pchip",
            "t_max_s": t_max,
            "R0_cm": float(R_cm_arr[0]),
            "R_min_cm": float(R_cm_arr[-1]),
            "rmse_cm": 0.0,
            "r2": 1.0,
        }
        return r_fn_pchip

    if method_norm in ("exp2", "2exp", "double_exp"):
        t_h = t_arr / 3600.0
        R0_cm = float(R_cm_arr[0])

        def _exp2_cm(th: np.ndarray, R_inf: float, a1: float, tau1: float, tau2: float) -> np.ndarray:
            a2 = R0_cm - R_inf - a1
            return R_inf + a1 * np.exp(-th / tau1) + a2 * np.exp(-th / tau2)

        p0 = [float(R_cm_arr[-1]), 0.17, 1.15, 4.65]
        bounds = ([0.8, 0.0, 0.05, 0.2], [R0_cm - 0.1, R0_cm - 0.8, 20.0, 80.0])
        popt, _ = curve_fit(_exp2_cm, t_h, R_cm_arr, p0=p0, bounds=bounds, maxfev=30000)
        R_inf_cm, a1_cm, tau1_h, tau2_h = [float(v) for v in popt]
        a2_cm = R0_cm - R_inf_cm - a1_cm

        # Convert to SI (m and s)
        R_inf_m = R_inf_cm * 0.01
        a1_m = a1_cm * 0.01
        a2_m = a2_cm * 0.01
        tau1_s = tau1_h * 3600.0
        tau2_s = tau2_h * 3600.0

        R_hat_cm = _exp2_cm(t_h, *popt)
        rmse_cm = float(np.sqrt(np.mean((R_cm_arr - R_hat_cm) ** 2)))
        r2 = float(1.0 - np.sum((R_cm_arr - R_hat_cm) ** 2) / np.sum((R_cm_arr - np.mean(R_cm_arr)) ** 2))

        def r_fn_exp2(t_s: ArrayOrFloat) -> Tuple[ArrayOrFloat, ArrayOrFloat]:
            if np.ndim(t_s) == 0:
                t = max(0.0, float(t_s))
                e1 = float(np.exp(-t / tau1_s))
                e2 = float(np.exp(-t / tau2_s))
                R_val = R_inf_m + a1_m * e1 + a2_m * e2
                dR_val = -(a1_m / tau1_s) * e1 - (a2_m / tau2_s) * e2
                return R_val, min(0.0, dR_val)

            t_vec = np.maximum(0.0, np.asarray(t_s, dtype=float))
            e1 = np.exp(-t_vec / tau1_s)
            e2 = np.exp(-t_vec / tau2_s)
            R_vec = R_inf_m + a1_m * e1 + a2_m * e2
            dR_vec = np.minimum(0.0, -(a1_m / tau1_s) * e1 - (a2_m / tau2_s) * e2)
            return R_vec, dR_vec

        r_fn_exp2.meta = {  # type: ignore[attr-defined]
            "method": "exp2",
            "R0_cm": R0_cm,
            "R_inf_cm": R_inf_cm,
            "a1_cm": a1_cm,
            "a2_cm": a2_cm,
            "tau1_h": tau1_h,
            "tau2_h": tau2_h,
            "rmse_cm": rmse_cm,
            "r2": r2,
        }
        return r_fn_exp2

    raise ValueError(f"Unsupported radius method: {method!r}. Expected 'pchip' or 'exp2'.")
