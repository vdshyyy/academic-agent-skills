"""Shared predictor encoding for regression inference and diagnostic plots."""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


def prepare_regression_design(
    df_raw: pd.DataFrame,
    y_col: str,
    x_cols: List[str],
    cat_explicit: Optional[List[str]] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame, List[str], Dict[str, str], List[str]]:
    """Build numeric design matrix supporting explicit (--categorical) or auto-detected string/category predictors.

    Returns (df_clean_raw, X_df_no_const, design_cols, cat_ref_levels, const_x_cols).
    """
    cat_set = {c.strip() for c in (cat_explicit or []) if c.strip()}
    unknown_cat = [c for c in cat_set if c not in x_cols]
    if unknown_cat:
        raise SystemExit(f"--categorical 包含不在 --x 中的列名: {unknown_cat}")

    df_work = df_raw[[y_col] + x_cols].copy()
    df_work[y_col] = pd.to_numeric(df_work[y_col], errors="coerce").replace([np.inf, -np.inf], np.nan)

    detected_cats: List[str] = []
    for c in x_cols:
        s = df_work[c]
        is_explicit = c in cat_set
        if not is_explicit:
            non_null = s.dropna()
            if len(non_null) > 0 and (pd.api.types.is_object_dtype(s) or isinstance(s.dtype, pd.CategoricalDtype) or pd.api.types.is_string_dtype(s) or pd.api.types.is_bool_dtype(s)):
                num_try = pd.to_numeric(non_null, errors="coerce")
                # Only auto-treat as categorical when majority of non-null values are genuine non-numeric labels
                if float(num_try.notna().mean()) < 0.5:
                    is_explicit = True
        if is_explicit:
            detected_cats.append(c)
            df_work[c] = s.where(s.notna(), np.nan).map(lambda v: str(v).strip() if pd.notna(v) else np.nan)
            df_work.loc[df_work[c] == "", c] = np.nan
        else:
            df_work[c] = pd.to_numeric(s, errors="coerce").replace([np.inf, -np.inf], np.nan)

    df_clean = df_work.dropna().reset_index(drop=True)
    nobs = len(df_clean)

    design_parts: List[pd.DataFrame] = []
    design_cols: List[str] = []
    cat_refs: Dict[str, str] = {}
    const_x: List[str] = []

    for c in x_cols:
        if nobs == 0 or int(df_clean[c].nunique(dropna=True)) <= 1:
            const_x.append(c)
            continue
        if c in detected_cats:
            levels = sorted(df_clean[c].astype(str).unique().tolist())
            ref_lv = levels[0]
            cat_refs[c] = ref_lv
            for lv in levels[1:]:
                col_nm = f"{c}[{lv}]"
                design_parts.append(pd.Series((df_clean[c].astype(str) == lv).astype(float), name=col_nm))
                design_cols.append(col_nm)
        else:
            design_parts.append(df_clean[c].astype(float).rename(c))
            design_cols.append(c)

    X_df = pd.concat(design_parts, axis=1) if design_parts else pd.DataFrame(index=df_clean.index)
    return df_clean, X_df, design_cols, cat_refs, const_x
