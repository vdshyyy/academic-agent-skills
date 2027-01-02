#!/usr/bin/env python3
"""Unified end-to-end entry point for 2026 CUMCM Problem A (Herb Drying).

Usage:
    python run_all.py --mode official
    python run_all.py --mode synthetic
    python run_all.py --mode synthetic --skip-paper

Modes:
- official  : Read-only access to ``附件/``, full N=200 resolution, writes
              ``result1~4.xlsx``, ``results/official/``, ``figures/``,
              ``results/frozen_numbers.json``, and ``results/复现清单.json``.
- synthetic : Zero copyrighted-attachment dependency (analytic seed=2026 inputs),
              isolated output under ``out_synthetic/`` (never pollutes official
              artifacts), completes full Q1-Q4 + verification + plotting
              (+ optional Word build & audit hook when ``src/build_paper.py``
              exists) in under 60 seconds.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import importlib.metadata
import json
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.data_io import file_sha256
from src.plot_figures import run_plot_figures
from src.solve_q1_q2 import run_q1_q2
from src.solve_q3_q4 import run_q3_q4
from src.synthetic_data import DEFAULT_SEED
from src.verify_and_sensitivity import run_verify_and_sensitivity


def _collect_pkg_versions(pkgs: list[str]) -> dict[str, str | None]:
    vers: dict[str, str | None] = {}
    for p in pkgs:
        try:
            vers[p] = importlib.metadata.version(p)
        except importlib.metadata.PackageNotFoundError:
            vers[p] = None
    return vers


def _build_frozen_numbers(
    mode: str,
    res_dir: Path,
    q1_sum: dict,
    q2_sum: dict,
    q3_sum: dict,
    q4_sum: dict,
    verif: dict | None,
) -> dict[str, Any]:
    """Assemble authoritative frozen_numbers.json with top-level paper_claims."""
    q1m = q1_sum["key_metrics"]
    q2m = q2_sum["key_metrics"]
    q3m = q3_sum["key_metrics"]
    q4m = q4_sum["key_metrics"]
    src_prefix = "results/official" if mode == "official" else "out_synthetic/results"

    paper_claims: dict[str, Any] = {
        "q1_T_center_1800s": {
            "value": q1m["T_center_1800s_C"],
            "unit": "°C",
            "label": "问题 1 1800 s 药材中心温度",
            "context_keywords": ["问题1", "1800", "中心", "温度"],
            "source": f"{src_prefix}/q1_summary.json",
        },
        "q1_T_surf_1800s": {
            "value": q1m["T_surf_1800s_C"],
            "unit": "°C",
            "label": "问题 1 1800 s 药材表面温度",
            "context_keywords": ["问题1", "1800", "表面", "温度"],
            "source": f"{src_prefix}/q1_summary.json",
        },
        "q1_C_center_1800s": {
            "value": q1m["C_center_1800s_kgkg"],
            "unit": "kg/kg",
            "label": "问题 1 1800 s 药材中心含水率",
            "context_keywords": ["问题1", "1800", "中心", "含水率"],
            "source": f"{src_prefix}/q1_summary.json",
        },
        "q1_C_surf_1800s": {
            "value": q1m["C_surf_1800s_kgkg"],
            "unit": "kg/kg",
            "label": "问题 1 1800 s 药材表面含水率",
            "context_keywords": ["问题1", "1800", "表面", "含水率"],
            "source": f"{src_prefix}/q1_summary.json",
        },
        "q2_T_center_3h": {
            "value": q2m["T_center_3h_C"],
            "unit": "°C",
            "label": "问题 2 3 h 药材中心温度",
            "context_keywords": ["问题2", "3", "中心", "温度"],
            "source": f"{src_prefix}/q2_summary.json",
        },
        "q2_T_surf_3h": {
            "value": q2m["T_surf_3h_C"],
            "unit": "°C",
            "label": "问题 2 3 h 药材表面温度",
            "context_keywords": ["问题2", "3", "表面", "温度"],
            "source": f"{src_prefix}/q2_summary.json",
        },
        "q2_C_center_3h": {
            "value": q2m["C_center_3h_kgkg"],
            "unit": "kg/kg",
            "label": "问题 2 3 h 药材中心含水率",
            "context_keywords": ["问题2", "3", "中心", "含水率"],
            "source": f"{src_prefix}/q2_summary.json",
        },
        "q2_C_surf_3h": {
            "value": q2m["C_surf_3h_kgkg"],
            "unit": "kg/kg",
            "label": "问题 2 3 h 药材表面含水率",
            "context_keywords": ["问题2", "3", "表面", "含水率"],
            "source": f"{src_prefix}/q2_summary.json",
        },
        "q3_t_end_h": {
            "value": q3m["t_end_event_h"],
            "unit": "h",
            "label": "问题 3 定边界烘干总时长",
            "context_keywords": ["问题3", "烘干", "时长", "小时"],
            "source": f"{src_prefix}/q3_summary.json",
        },
        "q3_event_C_surf": {
            "value": q3m["event_C_surf"],
            "unit": "kg/kg",
            "label": "问题 3 烘干结束时表面含水率",
            "context_keywords": ["问题3", "表面", "含水率"],
            "source": f"{src_prefix}/q3_summary.json",
        },
        "q3_event_C_bar": {
            "value": q3m["event_C_bar"],
            "unit": "kg/kg",
            "label": "问题 3 烘干结束时截面平均含水率",
            "context_keywords": ["问题3", "平均", "含水率"],
            "source": f"{src_prefix}/q3_summary.json",
        },
        "q4_t_end_h": {
            "value": q4m["t_end_event_h"],
            "unit": "h",
            "label": "问题 4 动边界（ALE 主模型）烘干总时长",
            "context_keywords": ["问题4", "烘干", "时长", "小时"],
            "source": f"{src_prefix}/q4_summary.json",
        },
        "q4_time_reduction_h": {
            "value": q4m["q4_vs_q3_reduction_h"],
            "unit": "h",
            "label": "问题 4 较问题 3 缩短烘干时长",
            "context_keywords": ["缩短", "减少", "收缩"],
            "source": f"{src_prefix}/q4_summary.json",
        },
        "q4_time_reduction_pct": {
            "value": q4m["q4_vs_q3_reduction_pct"],
            "unit": "%",
            "label": "问题 4 较问题 3 烘干时长降幅",
            "context_keywords": ["缩短", "降幅", "减少"],
            "source": f"{src_prefix}/q4_summary.json",
        },
        "q4_euler_t_end_h": {
            "value": q4m["q4_euler_t_end_h"],
            "unit": "h",
            "label": "问题 4 纯欧拉对照模型烘干时长",
            "context_keywords": ["欧拉", "Euler", "对照"],
            "source": f"{src_prefix}/q4_summary.json",
        },
        "q4_euler_diff_h": {
            "value": q4m["q4_euler_diff_h"],
            "unit": "h",
            "label": "纯欧拉对照相对 ALE 主模型滞后时长",
            "context_keywords": ["欧拉", "Euler", "滞后", "偏长"],
            "source": f"{src_prefix}/q4_summary.json",
        },
        "q4_exp2_t_end_h": {
            "value": q4m["q4_exp2_t_end_h"],
            "unit": "h",
            "label": "问题 4 双指数收缩拟合对照烘干时长",
            "context_keywords": ["双指数", "对照"],
            "source": f"{src_prefix}/q4_summary.json",
        },
        "q4_event_C_surf": {
            "value": q4m["event_C_surf"],
            "unit": "kg/kg",
            "label": "问题 4 烘干结束时表面含水率",
            "context_keywords": ["问题4", "表面", "含水率"],
            "source": f"{src_prefix}/q4_summary.json",
        },
        "q4_event_C_bar": {
            "value": q4m["event_C_bar"],
            "unit": "kg/kg",
            "label": "问题 4 烘干结束时截面平均含水率",
            "context_keywords": ["问题4", "平均", "含水率"],
            "source": f"{src_prefix}/q4_summary.json",
        },
    }

    if verif is not None:
        v1s = verif["V1_grid_independence"]["main_vs_ref_summary"]
        v4 = verif["V4_2d_cylinder_verification"]
        paper_claims["v1_q3_grid_rel_err_pct"] = {
            "value": v1s["q3_rel_err_pct"],
            "unit": "%",
            "label": "V1 网格独立性 Q3 相对偏差",
            "context_keywords": ["网格", "收敛", "误差"],
            "source": f"{src_prefix}/verification_summary.json",
        }
        paper_claims["v1_q4_grid_rel_err_pct"] = {
            "value": v1s["q4_rel_err_pct"],
            "unit": "%",
            "label": "V1 网格独立性 Q4 相对偏差",
            "context_keywords": ["网格", "收敛", "误差"],
            "source": f"{src_prefix}/verification_summary.json",
        }
        paper_claims["v4_2d_q3_midplane_rel_err_pct"] = {
            "value": v4["q3_drying_end"]["midplane_rel_err_pct"],
            "unit": "%",
            "label": "V4 2D 圆柱中截面与 1D 模型 Q3 时长相对误差",
            "context_keywords": ["二维", "2D", "中截面", "降维"],
            "source": f"{src_prefix}/verification_summary.json",
        }

    return {
        "schema_version": 2,
        "mode": mode,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "paper_claims": paper_claims,
        "q1": q1_sum,
        "q2": q2_sum,
        "q3": q3_sum,
        "q4": q4_sum,
        "verification": verif,
    }


def _build_repro_manifest(
    mode: str,
    root: Path,
    out_root: Path,
    frozen_path: Path,
    grid_N: int,
    beta: float,
    rtol: float = 1e-8,
    atol: float = 1e-10,
) -> dict[str, Any]:
    """Generate reproduction manifest with seeds, runtime metadata, and SHA-256 digests."""
    input_files = []
    if mode == "official":
        for rel in ("附件/附件1.xlsx", "附件/附件2.xlsx"):
            p = root / rel
            if p.is_file():
                input_files.append({
                    "path": rel,
                    "sha256": file_sha256(p),
                    "bytes": p.stat().st_size,
                })
    else:
        input_files.append({
            "path": "src/synthetic_data.py (analytic generator)",
            "sha256": file_sha256(root / "src" / "synthetic_data.py"),
            "bytes": (root / "src" / "synthetic_data.py").stat().st_size,
        })

    output_files = []
    for fname in ("result1.xlsx", "result2.xlsx", "result3.xlsx", "result4.xlsx"):
        p = out_root / fname
        if p.is_file():
            output_files.append({
                "path": str(p.relative_to(root).as_posix()),
                "sha256": file_sha256(p),
                "bytes": p.stat().st_size,
            })
    if frozen_path.is_file():
        output_files.append({
            "path": str(frozen_path.relative_to(root).as_posix()),
            "sha256": file_sha256(frozen_path),
            "bytes": frozen_path.stat().st_size,
        })

    return {
        "schema_version": 1,
        "mode": mode,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "random_seed": DEFAULT_SEED,
        "input_files": input_files,
        "output_files": output_files,
        "runtime": {
            "name": "python",
            "version": sys.version.split()[0],
            "platform": platform.platform(),
            "dependencies": _collect_pkg_versions(
                ["numpy", "scipy", "pandas", "openpyxl", "matplotlib", "statsmodels", "pingouin", "pillow"]
            ),
        },
        "key_parameters": {
            "grid_N": grid_N,
            "beta_tanh": beta,
            "rtol": rtol,
            "atol": atol,
            "h_W_m2K": 25.0,
            "hm_m_s": 8e-7,
            "C_crit_kgkg": 0.15,
            "moving_mode_main": "ale_solid",
            "radius_interp_main": "pchip",
        },
        "reproduce_command": f"python run_all.py --mode {mode}",
    }


def _run_figure_audit(fig_dir: Path) -> bool:
    """Run local or skill figure_audit.py if present; otherwise perform lightweight built-in check."""
    audit_candidates = [
        PROJECT_ROOT.parents[1] / "skills" / "math-coder" / "scripts" / "figure_audit.py",
        Path.home() / ".agents" / "skills" / "math-coder" / "scripts" / "figure_audit.py",
    ]
    for script in audit_candidates:
        if script.is_file():
            res = subprocess.run(
                [sys.executable, str(script), str(fig_dir), "--questions", "q1", "q2", "q3", "q4", "--strict"],
                capture_output=True, text=True, timeout=30,
            )
            if res.returncode == 0:
                print(f"[audit] figure_audit.py PASS on {fig_dir.relative_to(PROJECT_ROOT).as_posix()}", flush=True)
                return True
            print(f"[audit] figure_audit.py FAILED:\n{res.stdout}\n{res.stderr}", flush=True)
            return False

    # Portable built-in fallback check
    pngs = sorted(fig_dir.glob("*.png"))
    svgs = sorted(fig_dir.glob("*.svg"))
    ok = len(pngs) >= 9 and len(pngs) == len(svgs)
    print(f"[audit] portable figure check: {len(pngs)} PNG, {len(svgs)} SVG -> {'PASS' if ok else 'WARN'}", flush=True)
    return ok


def _run_paper_hook(mode: str, root: Path, frozen_path: Path) -> None:
    """Optional hook: if src/build_paper.py exists, build Word paper and run audit_paper.py."""
    build_script = root / "src" / "build_paper.py"
    if not build_script.is_file():
        print(f"[paper-hook] src/build_paper.py not present yet; skipping paper build for --mode {mode}.", flush=True)
        return

    t0 = time.perf_counter()
    res = subprocess.run(
        [sys.executable, str(build_script), "--mode", mode],
        cwd=str(root), capture_output=True, text=True, timeout=120,
    )
    if res.returncode != 0:
        print(f"[paper-hook] build_paper.py FAILED (exit={res.returncode}):\n{res.stdout}\n{res.stderr}", flush=True)
        raise SystemExit(res.returncode)
    print(f"[paper-hook] build_paper.py --mode {mode} OK in {time.perf_counter() - t0:.1f}s", flush=True)

    # Locate generated docx for audit_paper.py if available
    docx_candidates = (
        [root / "out_synthetic" / "paper_synthetic.docx", root / "out_synthetic" / "完整论文.docx"]
        if mode == "synthetic"
        else [root / "完整论文.docx", root / "paper_official.docx"]
    )
    docx_path = next((p for p in docx_candidates if p.is_file()), None)
    audit_candidates = [
        root.parents[1] / "skills" / "math-reviewer" / "scripts" / "audit_paper.py",
        Path.home() / ".agents" / "skills" / "math-reviewer" / "scripts" / "audit_paper.py",
    ]
    audit_script = next((p for p in audit_candidates if p.is_file()), None)
    if docx_path is not None and audit_script is not None:
        ares = subprocess.run(
            [sys.executable, str(audit_script), str(docx_path), "--contest", "cumcm", "--numbers", str(frozen_path)],
            cwd=str(root), capture_output=True, text=True, timeout=60,
        )
        print(f"[paper-hook] audit_paper.py exit={ares.returncode} on {docx_path.name}", flush=True)
        if ares.returncode != 0:
            print(ares.stdout[-1500:] if ares.stdout else ares.stderr[-1500:], flush=True)
            raise SystemExit(ares.returncode)


def _run_q12_worker(mode: str, grid_N: int, skip_plots: bool) -> dict[str, Any]:
    return run_q1_q2(mode=mode, N=grid_N, beta=2.0, skip_plots=skip_plots)


def _run_q34_worker(mode: str, grid_N: int, rtol: float, atol: float) -> dict[str, Any]:
    return run_q3_q4(
        mode=mode, project_root=PROJECT_ROOT, N=grid_N, beta=2.0,
        rtol=rtol, atol=atol, write_excel=True,
    )


def _run_verify_worker(mode: str) -> dict[str, Any]:
    return run_verify_and_sensitivity(mode=mode, project_root=PROJECT_ROOT)


def main() -> int:
    parser = argparse.ArgumentParser(description="End-to-end runner for 2026 CUMCM Problem A.")
    parser.add_argument("--mode", choices=["official", "synthetic"], default="synthetic")
    parser.add_argument("--skip-verify", action="store_true", help="Skip V1-V5 verification & sensitivity")
    parser.add_argument("--skip-plots", action="store_true", help="Skip figure generation")
    parser.add_argument("--skip-paper", action="store_true", help="Skip optional src/build_paper.py hook")
    args = parser.parse_args()

    mode = args.mode
    t_total = time.perf_counter()
    if mode == "official":
        out_root = PROJECT_ROOT
        res_dir = PROJECT_ROOT / "results" / "official"
        fig_dir = PROJECT_ROOT / "figures"
        frozen_path = PROJECT_ROOT / "results" / "frozen_numbers.json"
        manifest_path = PROJECT_ROOT / "results" / "复现清单.json"
        grid_N = 200
    else:
        out_root = PROJECT_ROOT / "out_synthetic"
        res_dir = out_root / "results"
        fig_dir = out_root / "figures"
        frozen_path = res_dir / "frozen_numbers.json"
        manifest_path = res_dir / "复现清单.json"
        grid_N = 100

    res_dir.mkdir(parents=True, exist_ok=True)
    fig_dir.mkdir(parents=True, exist_ok=True)

    print(f"=== CUMCM 2026 Problem A Pipeline [mode={mode}, N={grid_N}] ===", flush=True)

    rtol_q34 = 1e-8 if mode == "official" else 1e-6
    atol_q34 = 1e-10 if mode == "official" else 1e-8
    verif = None
    verif_cache = res_dir / "verification_summary.json"

    if mode == "synthetic" and not args.skip_verify:
        # Run disjoint Q1/Q2, Q3/Q4, and V1-V5 concurrently to keep full synthetic < 45 s
        t0 = time.perf_counter()
        with ProcessPoolExecutor(max_workers=3) as pool:
            f_q12 = pool.submit(_run_q12_worker, mode, grid_N, args.skip_plots)
            f_q34 = pool.submit(_run_q34_worker, mode, grid_N, rtol_q34, atol_q34)
            f_ver = pool.submit(_run_verify_worker, mode)
            q12 = f_q12.result()
            q34 = f_q34.result()
            verif = f_ver.result()
        print(f"[1-3/5] Q1-Q4 + V1-V5 completed in parallel in {time.perf_counter() - t0:.1f}s", flush=True)
    else:
        # Stage 1: Q1 & Q2 (including Q1/Q2 figures unless --skip-plots)
        t0 = time.perf_counter()
        q12 = run_q1_q2(mode=mode, N=grid_N, beta=2.0, skip_plots=args.skip_plots)
        print(f"[1/5] Q1 & Q2 completed in {time.perf_counter() - t0:.1f}s", flush=True)

        # Stage 2: Q3 & Q4 (ALE main + Euler + exp2 comparisons)
        t0 = time.perf_counter()
        q34 = run_q3_q4(
            mode=mode, project_root=PROJECT_ROOT, N=grid_N, beta=2.0,
            rtol=rtol_q34, atol=atol_q34, write_excel=True,
        )
        print(f"[2/5] Q3 & Q4 completed in {time.perf_counter() - t0:.1f}s", flush=True)

        # Stage 3: V1-V5 Verification & Sensitivity
        if not args.skip_verify:
            t0 = time.perf_counter()
            verif = run_verify_and_sensitivity(mode=mode, project_root=PROJECT_ROOT)
            print(f"[3/5] V1-V5 verification & sensitivity completed in {time.perf_counter() - t0:.1f}s", flush=True)
        elif verif_cache.is_file():
            verif = json.loads(verif_cache.read_text(encoding="utf-8"))
            print("[3/5] V1-V5 loaded from existing verification_summary.json (--skip-verify)", flush=True)
        else:
            print("[3/5] V1-V5 skipped (--skip-verify)", flush=True)

    # Stage 4: Q3/Q4/V1-V5 Figures + Audit
    if not args.skip_plots and verif is not None:
        t0 = time.perf_counter()
        run_plot_figures(mode=mode, project_root=PROJECT_ROOT)
        print(f"[4/5] Q3/Q4/V1-V5 figures completed in {time.perf_counter() - t0:.1f}s", flush=True)
        if not _run_figure_audit(fig_dir):
            raise SystemExit(1)
    else:
        print("[4/5] Plotting skipped", flush=True)

    # Stage 5: Freeze unified numbers + reproduction manifest
    frozen = _build_frozen_numbers(
        mode=mode,
        res_dir=res_dir,
        q1_sum=q12["q1_summary"],
        q2_sum=q12["q2_summary"],
        q3_sum=q34["q3"],
        q4_sum=q34["q4"],
        verif=verif,
    )
    frozen_path.write_text(json.dumps(frozen, ensure_ascii=False, indent=2), encoding="utf-8")

    manifest = _build_repro_manifest(
        mode=mode, root=PROJECT_ROOT, out_root=out_root,
        frozen_path=frozen_path, grid_N=grid_N, beta=2.0,
        rtol=rtol_q34, atol=atol_q34,
    )
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[5/5] Frozen ledger -> {frozen_path.relative_to(PROJECT_ROOT).as_posix()}", flush=True)
    print(f"      Manifest      -> {manifest_path.relative_to(PROJECT_ROOT).as_posix()}", flush=True)

    # Optional paper build & audit hook
    if not args.skip_paper:
        _run_paper_hook(mode=mode, root=PROJECT_ROOT, frozen_path=frozen_path)

    elapsed = time.perf_counter() - t_total
    print(f"=== Pipeline [{mode}] FINISHED in {elapsed:.1f}s ===", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
