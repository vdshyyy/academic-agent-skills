"""Pure analytic synthetic datasets for zero-dependency open-source reproduction.

Strictly implements the analytic specifications in Section 6.1 of the modeling plan
with fixed RNG seed 2026, requiring no external official Excel attachments.
"""

from __future__ import annotations

import numpy as np

DEFAULT_SEED = 2026
STEADY_T_ENV_C = 50.0
STEADY_C_ENV_KGKG = 0.0500


def generate_synthetic_env(seed: int = DEFAULT_SEED) -> dict:
    """Generate synthetic drying-chamber temperature and moisture sequences.

    Time grid: t in [0, 14400] s, dt = 60 s (241 points).
    t = 0 has zero noise; t > 0 adds bounded uniform noise via default_rng(seed).
    """
    rng = np.random.default_rng(seed)
    t_s = np.arange(0.0, 14400.0 + 1.0, 60.0, dtype=float)

    e_t = np.exp(-t_s / 1650.0)
    T_clean = 28.0 + 22.0 * (1.0 - e_t) / (1.0 + 0.35 * e_t)

    e_c = np.exp(-t_s / 2100.0)
    C_clean = 0.020 + 0.030 * (1.0 - e_c) / (1.0 + 0.50 * e_c)

    eps_T = np.zeros_like(t_s)
    eps_C = np.zeros_like(t_s)
    eps_T[1:] = rng.uniform(-0.20, 0.20, size=t_s.size - 1)
    eps_C[1:] = rng.uniform(-2.0e-4, 2.0e-4, size=t_s.size - 1)

    T_C = np.round(T_clean + eps_T, 4)
    C_kgkg = np.round(C_clean + eps_C, 5)

    return {
        "t_s": t_s,
        "T_C": T_C,
        "C_kgkg": C_kgkg,
        "steady_T_C": STEADY_T_ENV_C,
        "steady_C_kgkg": STEADY_C_ENV_KGKG,
        "mode": "synthetic",
        "seed": int(seed),
        "source": "synthetic_analytic",
        "sha256": None,
    }


def generate_synthetic_radius(seed: int = DEFAULT_SEED) -> dict:
    """Generate synthetic herb radius shrinkage sequence.

    Time grid: t in [0, 259200] s (0..72 h), dt = 1800 s (145 points).
    Strictly monotone non-increasing from 2.000 cm to 1.200 cm.
    """
    _ = seed  # Deterministic analytic curve; seed retained for API symmetry.
    t_s = np.arange(0.0, 259200.0 + 1.0, 1800.0, dtype=float)
    R_cm = np.round(
        1.200 + 0.180 * np.exp(-t_s / 4200.0) + 0.620 * np.exp(-t_s / 17000.0),
        3,
    )
    # Enforce exact monotonicity against any rounding edge case
    R_cm = np.minimum.accumulate(R_cm)

    return {
        "t_s": t_s,
        "R_cm": R_cm,
        "R_min_cm": float(R_cm[-1]),
        "mode": "synthetic",
        "seed": int(seed),
        "source": "synthetic_analytic",
        "sha256": None,
    }
