"""Authoritative 1D axisymmetric cylindrical conservative FVM solver core.

Implements:
- SI thermophysical property correlations for Appendices 2, 3, and 4 with strict
  Kelvin assertions (T_K = T_C + 273.15 > 250 K) and C >= 1e-6 floor protection;
- Near-wall tanh-clustered cylindrical control-volume mesh;
- Weighted harmonic mean interface diffusivities (Patankar, 1980);
- Exact series-resistance Robin outer boundary closure and 2nd-order even-symmetric
  centerline extrapolation;
- Fixed-domain (Q1-Q3) and moving-domain Landau-ALE (Q4 main) / Euler-Landau
  (Q4 comparison, with explicit zero upwind at i=0 to prevent negative-index wrap);
- Sparse block-tridiagonal BDF/Radau stiff time integration with continuous event
  location and exact integrated boundary-flux mass-conservation accounting;
- Monotone PCHIP radial resampling with automatic NaN masking for r > R(t).
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Optional, Tuple

import numpy as np
from scipy.integrate import solve_ivp
from scipy.interpolate import PchipInterpolator
from scipy.sparse import csc_matrix

# Physical constants (strict SI)
H_CONV: float = 25.0         # W / (m^2 * K)
HM_CONV: float = 8.0e-7      # m / s
R0_M: float = 0.02           # m (2 cm)
L_M: float = 0.25            # m (25 cm)
T0_C: float = 28.0           # degC
C0_KGKG: float = 2.55        # kg / kg (dry basis)
C_CRIT_KGKG: float = 0.15    # kg / kg
KELVIN_OFFSET: float = 273.15
C_FLOOR: float = 1.0e-6

PropsFn = Callable[[np.ndarray, np.ndarray], Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]]
EnvFn = Callable[[float], Tuple[float, float]]
RadiusFn = Callable[[float], Tuple[float, float]]


def props_appendix2(T_C: np.ndarray, C: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Appendix 2 properties (Q1): constant thermal properties, C-dependent D(C)."""
    T_arr = np.asarray(T_C, dtype=float)
    T_K = T_arr + KELVIN_OFFSET
    assert np.all(T_K > 250.0), f"Invalid T_K <= 250 K detected (min={np.min(T_K):.3f}); pass Celsius!"
    C_safe = np.maximum(np.asarray(C, dtype=float), C_FLOOR)

    rho = np.full_like(C_safe, 820.0, dtype=float)
    cp = np.full_like(C_safe, 2600.0, dtype=float)
    k = np.full_like(C_safe, 0.36, dtype=float)
    D = 7.0e-9 * np.exp(-0.89 / C_safe)
    return rho, cp, k, D


def props_appendix3(T_C: np.ndarray, C: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Appendix 3 properties (Q2-Q3): C-dependent thermal properties, (C, T_K)-dependent D."""
    T_arr = np.asarray(T_C, dtype=float)
    T_K = T_arr + KELVIN_OFFSET
    assert np.all(T_K > 250.0), f"Invalid T_K <= 250 K detected (min={np.min(T_K):.3f}); pass Celsius!"
    C_safe = np.maximum(np.asarray(C, dtype=float), C_FLOOR)

    frac = C_safe / (C_safe + 1.0)
    rho = 650.0 + 128.0 * C_safe
    cp = 1450.0 + 2736.0 * frac
    k = 0.21 + 0.38 * frac
    D = 2.4e-3 * np.exp(-0.45 / C_safe) * np.exp(-3850.0 / T_K)
    return rho, cp, k, D


def props_appendix4(T_C: np.ndarray, C: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Appendix 4 properties (Q4): C-dependent thermal properties, (C, T_K)-dependent D."""
    T_arr = np.asarray(T_C, dtype=float)
    T_K = T_arr + KELVIN_OFFSET
    assert np.all(T_K > 250.0), f"Invalid T_K <= 250 K detected (min={np.min(T_K):.3f}); pass Celsius!"
    C_safe = np.maximum(np.asarray(C, dtype=float), C_FLOOR)

    frac = C_safe / (C_safe + 1.0)
    rho = 760.0 + 90.0 * C_safe
    cp = 1850.0 + 2150.0 * frac
    k = 0.12 + 0.20 * frac
    D = 4.2e-4 * np.exp(-0.30 / C_safe) * np.exp(-3850.0 / T_K)
    return rho, cp, k, D


def make_perturbed_props_fn(
    appendix: int,
    D0_scale: float = 1.0,
    Ea_scale: float = 1.0,
    k_scale: float = 1.0,
) -> PropsFn:
    """Create a scaled property function for parametric sensitivity analysis (V5)."""
    if appendix == 3:
        D0, a_c, b_T = 2.4e-3 * D0_scale, 0.45, 3850.0 * Ea_scale

        def _p3(T_C: np.ndarray, C: np.ndarray):
            T_K = np.asarray(T_C, dtype=float) + KELVIN_OFFSET
            assert np.all(T_K > 250.0), "Pass Celsius to property correlation"
            C_safe = np.maximum(np.asarray(C, dtype=float), C_FLOOR)
            frac = C_safe / (C_safe + 1.0)
            rho = 650.0 + 128.0 * C_safe
            cp = 1450.0 + 2736.0 * frac
            k = (0.21 + 0.38 * frac) * k_scale
            D = D0 * np.exp(-a_c / C_safe) * np.exp(-b_T / T_K)
            return rho, cp, k, D

        return _p3

    if appendix == 4:
        D0, a_c, b_T = 4.2e-4 * D0_scale, 0.30, 3850.0 * Ea_scale

        def _p4(T_C: np.ndarray, C: np.ndarray):
            T_K = np.asarray(T_C, dtype=float) + KELVIN_OFFSET
            assert np.all(T_K > 250.0), "Pass Celsius to property correlation"
            C_safe = np.maximum(np.asarray(C, dtype=float), C_FLOOR)
            frac = C_safe / (C_safe + 1.0)
            rho = 760.0 + 90.0 * C_safe
            cp = 1850.0 + 2150.0 * frac
            k = (0.12 + 0.20 * frac) * k_scale
            D = D0 * np.exp(-a_c / C_safe) * np.exp(-b_T / T_K)
            return rho, cp, k, D

        return _p4

    raise ValueError(f"Unsupported appendix={appendix}; expected 3 or 4.")


def build_radial_grid(N: int = 200, beta: float = 2.0) -> dict:
    """Build normalized cylindrical FVM control-volume mesh on xi in [0, 1]."""
    if N < 4:
        raise ValueError(f"Grid size N must be >= 4, got {N}")
    if beta < 0.0:
        raise ValueError(f"Stretching parameter beta must be >= 0, got {beta}")

    s = np.linspace(0.0, 1.0, N + 1, dtype=float)
    if beta > 1e-12:
        xi_f = np.tanh(beta * s) / np.tanh(beta)
    else:
        xi_f = s.copy()
    xi_f[0] = 0.0
    xi_f[-1] = 1.0

    xi_c = 0.5 * (xi_f[:-1] + xi_f[1:])
    V = 0.5 * (xi_f[1:] ** 2 - xi_f[:-1] ** 2)
    dxi_c = xi_c[1:] - xi_c[:-1]
    w_L = (xi_f[1:-1] - xi_c[:-1]) / dxi_c
    w_R = 1.0 - w_L
    dxi_w = float(1.0 - xi_c[-1])
    c_extrap = float((xi_c[0] ** 2) / (xi_c[1] ** 2 - xi_c[0] ** 2))

    return {
        "N": int(N),
        "beta": float(beta),
        "xi_f": xi_f,
        "xi_c": xi_c,
        "V": V,
        "dxi_c": dxi_c,
        "w_L": w_L,
        "w_R": w_R,
        "dxi_w": dxi_w,
        "c_extrap": c_extrap,
    }


def build_jac_sparsity(N: int) -> csc_matrix:
    """Construct sparse block-tridiagonal Jacobian pattern for state [T_0..T_{N-1}, C_0..C_{N-1}]."""
    size = 2 * N
    rows = []
    cols = []

    for i in range(N):
        j_start = max(0, i - 1)
        j_end = min(N - 1, i + 1)
        for j in range(j_start, j_end + 1):
            # T_i row couples with T_j and C_j
            rows.extend([i, i])
            cols.extend([j, N + j])
            # C_i row couples with T_j and C_j
            rows.extend([N + i, N + i])
            cols.extend([j, N + j])

    data = np.ones(len(rows), dtype=np.int8)
    return csc_matrix((data, (rows, cols)), shape=(size, size))


def _eval_boundaries(
    T: np.ndarray,
    C: np.ndarray,
    k_wall: float,
    D_wall: float,
    R: float,
    T_env: float,
    C_env: float,
    dxi_w: float,
    c_extrap: float,
    h: float,
    hm: float,
) -> Tuple[float, float, float, float]:
    """Compute exact closed-form surface values and 2nd-order centerline extrapolations."""
    g_k = k_wall / (R * dxi_w)
    T_surf = (g_k * T[-1] + h * T_env) / (g_k + h)

    g_D = D_wall / (R * dxi_w)
    C_surf = (g_D * C[-1] + hm * C_env) / (g_D + hm)

    T_center = float(T[0] + c_extrap * (T[0] - T[1]))
    C_center = float(C[0] + c_extrap * (C[0] - C[1]))
    return T_center, C_center, float(T_surf), float(C_surf)


def sample_profile_at_radii_cm(
    T_cells: np.ndarray,
    C_cells: np.ndarray,
    T_center: float,
    C_center: float,
    T_surf: float,
    C_surf: float,
    xi_c: np.ndarray,
    r_cm_grid: np.ndarray,
    R_cm: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """Resample a single time slice onto physical radial coordinates (cm) via PCHIP.

    Points strictly outside the current herb radius (r > R_cm + 1e-12) receive np.nan.
    """
    r_arr = np.asarray(r_cm_grid, dtype=float)
    xi_full = np.concatenate(([0.0], xi_c, [1.0]))
    T_full = np.concatenate(([T_center], T_cells, [T_surf]))
    C_full = np.concatenate(([C_center], C_cells, [C_surf]))

    p_T = PchipInterpolator(xi_full, T_full)
    p_C = PchipInterpolator(xi_full, C_full)

    T_out = np.full(r_arr.shape, np.nan, dtype=float)
    C_out = np.full(r_arr.shape, np.nan, dtype=float)

    inside = r_arr <= (R_cm + 1.0e-12)
    if np.any(inside):
        xi_q = np.clip(r_arr[inside] / R_cm, 0.0, 1.0)
        T_out[inside] = p_T(xi_q)
        C_out[inside] = p_C(xi_q)
    return T_out, C_out


@dataclass
class SolveResult:
    """Structured output returned by ``solve_drying_1d``."""

    t_s: np.ndarray
    T_cells: np.ndarray
    C_cells: np.ndarray
    T_surf: np.ndarray
    C_surf: np.ndarray
    T_center: np.ndarray
    C_center: np.ndarray
    xi_c: np.ndarray
    xi_f: np.ndarray
    V: np.ndarray
    R_m: np.ndarray
    C_bar: np.ndarray
    M_out: np.ndarray
    t_end_event_s: Optional[float]
    event_state: Optional[dict]
    mass_balance_abs_err: float
    mass_balance_rel_err: float
    cpu_sec: float
    N: int
    beta: float
    moving_mode: str
    method: str
    nfev: int
    njev: int
    success: bool
    message: str

    def sample_at_radii_cm(
        self,
        r_cm_grid: np.ndarray | list[float],
        R_cm_array: Optional[np.ndarray] = None,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Interpolate T and C onto specified radial positions (cm) for all time steps.

        Parameters
        ----------
        r_cm_grid : array-like of float
            Target radial distances from centerline in cm.
        R_cm_array : np.ndarray, optional
            Outer radius (cm) at each time step; defaults to ``self.R_m * 100.0``.

        Returns
        -------
        T_grid, C_grid : np.ndarray of shape (len(t_s), len(r_cm_grid))
            Values at target radii; positions with ``r > R(t) + 1e-12`` are ``np.nan``.
        """
        r_arr = np.asarray(r_cm_grid, dtype=float)
        R_cm = (self.R_m * 100.0) if R_cm_array is None else np.asarray(R_cm_array, dtype=float)
        if R_cm.shape[0] != self.t_s.shape[0]:
            raise ValueError("R_cm_array length must match len(self.t_s)")

        xi_full = np.concatenate(([0.0], self.xi_c, [1.0]))
        T_full = np.column_stack([self.T_center, self.T_cells, self.T_surf])
        C_full = np.column_stack([self.C_center, self.C_cells, self.C_surf])

        # Fast vectorized path when domain radius is constant (Q1-Q3)
        if np.allclose(R_cm, R_cm[0], rtol=0.0, atol=1e-14):
            R_const = float(R_cm[0])
            p_T = PchipInterpolator(xi_full, T_full, axis=1)
            p_C = PchipInterpolator(xi_full, C_full, axis=1)

            T_grid = np.full((self.t_s.size, r_arr.size), np.nan, dtype=float)
            C_grid = np.full((self.t_s.size, r_arr.size), np.nan, dtype=float)

            inside = r_arr <= (R_const + 1.0e-12)
            if np.any(inside):
                xi_q = np.clip(r_arr[inside] / R_const, 0.0, 1.0)
                T_grid[:, inside] = p_T(xi_q)
                C_grid[:, inside] = p_C(xi_q)
            return T_grid, C_grid

        # Moving-boundary path (Q4): piecewise polynomial evaluated per time step
        n_t = self.t_s.size
        n_r = r_arr.size
        T_grid = np.full((n_t, n_r), np.nan, dtype=float)
        C_grid = np.full((n_t, n_r), np.nan, dtype=float)

        for k in range(n_t):
            Rk = float(R_cm[k])
            inside = r_arr <= (Rk + 1.0e-12)
            if np.any(inside):
                xi_q = np.clip(r_arr[inside] / Rk, 0.0, 1.0)
                T_grid[k, inside] = PchipInterpolator(xi_full, T_full[k])(xi_q)
                C_grid[k, inside] = PchipInterpolator(xi_full, C_full[k])(xi_q)
        return T_grid, C_grid

    def sample_event_at_radii_cm(
        self,
        r_cm_grid: np.ndarray | list[float],
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Interpolate T and C at the exact stopping event time ``t_end_event_s``."""
        if self.event_state is None:
            raise ValueError("No stopping event was recorded in this SolveResult.")
        es = self.event_state
        return sample_profile_at_radii_cm(
            T_cells=es["T_cells"],
            C_cells=es["C_cells"],
            T_center=es["T_center"],
            C_center=es["C_center"],
            T_surf=es["T_surf"],
            C_surf=es["C_surf"],
            xi_c=self.xi_c,
            r_cm_grid=np.asarray(r_cm_grid, dtype=float),
            R_cm=float(es["R_m"]) * 100.0,
        )


def solve_drying_1d(
    props_fn: PropsFn,
    env_fn: EnvFn,
    t_end_s: float,
    N: int = 200,
    beta: float = 2.0,
    R_fn: Optional[RadiusFn] = None,
    moving_mode: str = "ale_solid",
    stop_C: Optional[float] = None,
    rtol: float = 1.0e-8,
    atol: float = 1.0e-10,
    t_eval: Optional[np.ndarray] = None,
    h: float = H_CONV,
    hm: float = HM_CONV,
    R0: float = R0_M,
    T0: float = T0_C,
    C0: float = C0_KGKG,
    method: str = "BDF",
    max_step: float = np.inf,
    continue_to_grid_s: Optional[float] = None,
) -> SolveResult:
    """Solve 1D axisymmetric cylindrical heat-and-mass transfer drying PDE via FVM+BDF.

    Parameters
    ----------
    props_fn : callable
        ``(T_C, C) -> (rho, cp, k, D)`` in strict SI units.
    env_fn : callable
        ``t_s -> (T_env_C, C_env_kgkg)``.
    t_end_s : float
        Maximum integration end time in seconds.
    N : int, default 200
        Number of radial finite-volume control volumes.
    beta : float, default 2.0
        Near-wall tanh clustering factor (0 gives uniform mesh).
    R_fn : callable, optional
        Moving radius function ``t_s -> (R_m, dR_dt_mps)``. None for fixed R = R0.
    moving_mode : {"ale_solid", "euler_landau"}, default "ale_solid"
        Moving-boundary formulation when ``R_fn`` is provided.
        - ``"ale_solid"``: solid-skeleton Lagrangian-Eulerian mass-conserving model.
        - ``"euler_landau"``: pure Eulerian Landau comparison model (upwind convection
          explicitly zeroed at center cell i=0 to prevent negative-index wrap).
    stop_C : float, optional
        Stop when ``max_{r in [0, R(t)]} C(r, t) < stop_C`` via continuous event finding.
    rtol, atol : float
        ODE solver tolerances.
    t_eval : np.ndarray, optional
        Requested output time points (seconds).
    h, hm : float
        Convective heat (W/(m^2*K)) and mass (m/s) transfer coefficients.
    R0, T0, C0 : float
        Initial radius (m), uniform temperature (C), and dry-basis moisture (kg/kg).
    method : {"BDF", "Radau"}, default "BDF"
        Stiff implicit ODE integrator in ``scipy.integrate.solve_ivp``.
    max_step : float, default inf
        Maximum allowed integrator step size (seconds).
    continue_to_grid_s : float, optional
        When ``stop_C`` triggers at ``t_event``, if ``continue_to_grid_s`` (e.g., 60.0)
        is given, integrate a short continuation segment up to
        ``ceil(t_event / grid) * grid`` so grid outputs (result3/4.xlsx) include the
        first full grid row strictly below ``stop_C`` while ``event_state`` preserves
        the exact continuous event time.
    """
    if moving_mode not in ("ale_solid", "euler_landau"):
        raise ValueError(f"Unsupported moving_mode={moving_mode!r}; use 'ale_solid' or 'euler_landau'.")

    grid = build_radial_grid(N=N, beta=beta)
    xi_f = grid["xi_f"]
    xi_c = grid["xi_c"]
    V = grid["V"]
    dxi_c = grid["dxi_c"]
    w_L = grid["w_L"]
    w_R = grid["w_R"]
    dxi_w = grid["dxi_w"]
    c_extrap = grid["c_extrap"]
    xi_f_int = xi_f[1:-1]

    jac_sp = build_jac_sparsity(N)

    def _get_R(t: float) -> Tuple[float, float]:
        if R_fn is None:
            return R0, 0.0
        return R_fn(t)

    def rhs(t: float, y: np.ndarray) -> np.ndarray:
        T = y[:N]
        C = y[N:]
        T_env, C_env = env_fn(t)
        R, dR_dt = _get_R(t)

        rho, cp, k, D = props_fn(T, C)

        # Weighted harmonic mean at internal faces i + 1/2 (i = 0 .. N-2)
        k_face = 1.0 / (w_L / k[:-1] + w_R / k[1:])
        D_face = 1.0 / (w_L / D[:-1] + w_R / D[1:])

        Fk_int = xi_f_int * k_face * (T[1:] - T[:-1]) / dxi_c
        FD_int = xi_f_int * D_face * (C[1:] - C[:-1]) / dxi_c

        # Series-resistance Robin closure at outer surface xi = 1
        Fk_wall = R * (T_env - T[-1]) / (1.0 / h + R * dxi_w / k[-1])
        FD_wall = R * (C_env - C[-1]) / (1.0 / hm + R * dxi_w / D[-1])

        dT = np.empty(N, dtype=float)
        dC = np.empty(N, dtype=float)

        inv_R2V = 1.0 / (R * R * V)

        # Axisymmetric center cell i = 0 has F_{-1/2} = 0 identically
        dT[0] = Fk_int[0] * inv_R2V[0] / (rho[0] * cp[0])
        dC[0] = FD_int[0] * inv_R2V[0]

        # Interior cells 1 .. N-2
        dT[1:-1] = (Fk_int[1:] - Fk_int[:-1]) * inv_R2V[1:-1] / (rho[1:-1] * cp[1:-1])
        dC[1:-1] = (FD_int[1:] - FD_int[:-1]) * inv_R2V[1:-1]

        # Outer boundary cell N-1
        dT[-1] = (Fk_wall - Fk_int[-1]) * inv_R2V[-1] / (rho[-1] * cp[-1])
        dC[-1] = (FD_wall - FD_int[-1]) * inv_R2V[-1]

        # Optional pure Eulerian Landau comparison term: + (xi * dR/dt / R) * d(u)/d(xi)
        # Since dR/dt <= 0, advection speed a = -xi * dR/dt / R >= 0 -> backward upwind.
        # M1 safeguard: explicitly zero at i = 0 (symmetry du/dxi|_0 = 0), NO negative index wrap!
        if R_fn is not None and moving_mode == "euler_landau" and dR_dt != 0.0:
            coeff = (xi_c * dR_dt) / R  # <= 0 when shrinking
            adv_T = np.zeros(N, dtype=float)
            adv_C = np.zeros(N, dtype=float)
            if dR_dt <= 0.0:
                adv_T[0] = 0.0
                adv_C[0] = 0.0
                adv_T[1:] = coeff[1:] * (T[1:] - T[:-1]) / dxi_c
                adv_C[1:] = coeff[1:] * (C[1:] - C[:-1]) / dxi_c
            else:
                # General fallback if expanding radius were ever supplied
                adv_T[:-1] = coeff[:-1] * (T[1:] - T[:-1]) / dxi_c
                adv_C[:-1] = coeff[:-1] * (C[1:] - C[:-1]) / dxi_c
                adv_T[-1] = 0.0
                adv_C[-1] = 0.0
            dT += adv_T
            dC += adv_C

        out = np.empty(2 * N, dtype=float)
        out[:N] = dT
        out[N:] = dC
        return out

    def _boundary_flux_rate(t: float, y: np.ndarray) -> float:
        """Instantaneous outward moisture flux rate (2/R)*hm*(C_s - C_env)."""
        T_w = np.array([y[N - 1]], dtype=float)
        C_w = np.array([y[2 * N - 1]], dtype=float)
        T_env, C_env = env_fn(t)
        R, _ = _get_R(t)
        _, _, _, D_w = props_fn(T_w, C_w)
        FD_wall = R * (C_env - float(C_w[0])) / (1.0 / hm + R * dxi_w / float(D_w[0]))
        return float(-2.0 * FD_wall / (R * R))

    def _integrate_dense_flux(dense_sol, t_start: float, t_stop: float) -> Tuple[np.ndarray, np.ndarray]:
        """Integrate boundary flux over solver internal knots via 3-point Gauss-Legendre."""
        ts_raw = np.asarray(dense_sol.ts, dtype=float)
        knots = ts_raw[(ts_raw > t_start) & (ts_raw < t_stop)]
        knots = np.concatenate(([t_start], knots, [t_stop]))
        gl_x = np.array([-np.sqrt(3.0 / 5.0), 0.0, np.sqrt(3.0 / 5.0)], dtype=float)
        gl_w = np.array([5.0 / 9.0, 8.0 / 9.0, 5.0 / 9.0], dtype=float)

        cum = np.zeros(knots.size, dtype=float)
        for m in range(knots.size - 1):
            a, b = float(knots[m]), float(knots[m + 1])
            mid = 0.5 * (a + b)
            half = 0.5 * (b - a)
            acc = 0.0
            for gx, gw in zip(gl_x, gl_w):
                tq = mid + half * gx
                yq = dense_sol(tq)
                acc += gw * _boundary_flux_rate(tq, yq)
            cum[m + 1] = cum[m] + half * acc
        return knots, cum

    events = None
    if stop_C is not None:
        stop_threshold = float(stop_C)

        def stop_event(t: float, y: np.ndarray) -> float:
            T = y[:N]
            C = y[N:]
            T_env, C_env = env_fn(t)
            R, _ = _get_R(t)
            _, _, k, D = props_fn(T, C)
            _, C_center, _, C_surf = _eval_boundaries(
                T, C, float(k[-1]), float(D[-1]), R, T_env, C_env, dxi_w, c_extrap, h, hm
            )
            c_max = max(C_center, float(np.max(C)), C_surf)
            return c_max - stop_threshold

        stop_event.terminal = True  # type: ignore[attr-defined]
        stop_event.direction = -1.0  # type: ignore[attr-defined]
        events = [stop_event]

    y0 = np.empty(2 * N, dtype=float)
    y0[:N] = T0
    y0[N:] = C0

    t0_wall = time.perf_counter()
    sol = solve_ivp(
        rhs,
        (0.0, float(t_end_s)),
        y0,
        method=method,
        t_eval=t_eval,
        events=events,
        dense_output=True,
        jac_sparsity=jac_sp,
        rtol=rtol,
        atol=atol,
        max_step=max_step,
    )

    if not sol.success:
        # Automatic fallback to Radau if BDF fails
        fallback_method = "Radau" if method == "BDF" else "BDF"
        sol = solve_ivp(
            rhs,
            (0.0, float(t_end_s)),
            y0,
            method=fallback_method,
            t_eval=t_eval,
            events=events,
            dense_output=True,
            jac_sparsity=jac_sp,
            rtol=rtol,
            atol=atol,
            max_step=max_step,
        )
        method = fallback_method

    t_out = sol.t.copy()
    Y_out = sol.y.copy()
    nfev = int(sol.nfev)
    njev = int(getattr(sol, "njev", 0))

    t_main_end = float(sol.t_events[0][0]) if (stop_C is not None and sol.t_events and len(sol.t_events[0]) > 0) else float(t_out[-1])
    flux_knots, flux_cum = _integrate_dense_flux(sol.sol, 0.0, t_main_end)

    t_end_event_s: Optional[float] = None
    event_state: Optional[dict] = None

    if stop_C is not None and sol.t_events is not None and len(sol.t_events[0]) > 0:
        t_ev = float(sol.t_events[0][0])
        y_ev = sol.y_events[0][0].copy()
        t_end_event_s = t_ev

        T_ev = y_ev[:N]
        C_ev = y_ev[N:]
        T_env_ev, C_env_ev = env_fn(t_ev)
        R_ev, _ = _get_R(t_ev)
        _, _, k_ev, D_ev = props_fn(T_ev, C_ev)
        T_c_ev, C_c_ev, T_s_ev, C_s_ev = _eval_boundaries(
            T_ev, C_ev, float(k_ev[-1]), float(D_ev[-1]), R_ev, T_env_ev, C_env_ev, dxi_w, c_extrap, h, hm
        )
        event_state = {
            "t_s": t_ev,
            "t_h": t_ev / 3600.0,
            "T_cells": T_ev.copy(),
            "C_cells": C_ev.copy(),
            "T_center": T_c_ev,
            "C_center": C_c_ev,
            "T_surf": T_s_ev,
            "C_surf": C_s_ev,
            "R_m": R_ev,
            "C_bar": float(2.0 * np.sum(V * C_ev)),
            "M_out": float(flux_cum[-1]),
        }

        # Optional short continuation up to ceil(t_event / grid) * grid for Excel output
        if continue_to_grid_s is not None and continue_to_grid_s > 0.0:
            grid_step = float(continue_to_grid_s)
            t_ceil = float(np.ceil(t_ev / grid_step) * grid_step)
            if t_ceil > t_ev + 1e-9 and (t_out.size == 0 or t_out[-1] < t_ceil - 1e-9):
                t_eval_cont = np.array([t_ceil], dtype=float)
                sol_cont = solve_ivp(
                    rhs,
                    (t_ev, t_ceil),
                    y_ev,
                    method=method,
                    t_eval=t_eval_cont,
                    dense_output=True,
                    jac_sparsity=jac_sp,
                    rtol=rtol,
                    atol=atol,
                    max_step=max_step,
                )
                if sol_cont.success and sol_cont.t.size > 0:
                    t_out = np.concatenate([t_out, sol_cont.t])
                    Y_out = np.hstack([Y_out, sol_cont.y])
                    nfev += int(sol_cont.nfev)
                    njev += int(getattr(sol_cont, "njev", 0))
                    k_cont, c_cont = _integrate_dense_flux(sol_cont.sol, t_ev, t_ceil)
                    flux_knots = np.concatenate([flux_knots, k_cont[1:]])
                    flux_cum = np.concatenate([flux_cum, flux_cum[-1] + c_cont[1:]])

    cpu_sec = time.perf_counter() - t0_wall

    n_t = t_out.size
    T_cells = Y_out[:N, :].T.copy()
    C_cells = Y_out[N:, :].T.copy()
    M_out = np.interp(t_out, flux_knots, flux_cum)

    # Reconstruct boundary values, R(t), and volume-average C_bar(t) at all output times
    T_surf = np.empty(n_t, dtype=float)
    C_surf = np.empty(n_t, dtype=float)
    T_center = np.empty(n_t, dtype=float)
    C_center = np.empty(n_t, dtype=float)
    R_m_arr = np.empty(n_t, dtype=float)

    for idx_t in range(n_t):
        tk = float(t_out[idx_t])
        Tk = T_cells[idx_t]
        Ck = C_cells[idx_t]
        T_env_k, C_env_k = env_fn(tk)
        Rk, _ = _get_R(tk)
        _, _, k_k, D_k = props_fn(Tk, Ck)
        Tc, Cc, Ts, Cs = _eval_boundaries(
            Tk, Ck, float(k_k[-1]), float(D_k[-1]), Rk, T_env_k, C_env_k, dxi_w, c_extrap, h, hm
        )
        T_center[idx_t] = Tc
        C_center[idx_t] = Cc
        T_surf[idx_t] = Ts
        C_surf[idx_t] = Cs
        R_m_arr[idx_t] = Rk

    C_bar = 2.0 * (C_cells @ V)

    # Mass conservation error evaluated at the final state (from initial C0)
    delta_C_bar = float(C0 - C_bar[-1])
    mass_abs_err = float(abs(delta_C_bar - M_out[-1]))
    mass_rel_err = float(mass_abs_err / max(abs(delta_C_bar), 1e-12))

    # Physical bounds sanity assertions (non-negativity of moisture)
    assert np.all(C_cells > 0.0), f"Non-positive cell moisture detected: min={np.min(C_cells):.3e}"
    assert np.all(C_surf > 0.0), f"Non-positive surface moisture detected: min={np.min(C_surf):.3e}"

    return SolveResult(
        t_s=t_out,
        T_cells=T_cells,
        C_cells=C_cells,
        T_surf=T_surf,
        C_surf=C_surf,
        T_center=T_center,
        C_center=C_center,
        xi_c=xi_c,
        xi_f=xi_f,
        V=V,
        R_m=R_m_arr,
        C_bar=C_bar,
        M_out=M_out,
        t_end_event_s=t_end_event_s,
        event_state=event_state,
        mass_balance_abs_err=mass_abs_err,
        mass_balance_rel_err=mass_rel_err,
        cpu_sec=cpu_sec,
        N=int(N),
        beta=float(beta),
        moving_mode=moving_mode,
        method=method,
        nfev=nfev,
        njev=njev,
        success=bool(sol.success),
        message=str(sol.message),
    )
