#!/usr/bin/env python3
"""
Batch smoke-test runner for all 54 Python plotting templates across:
  plot-editorial (22), plot-sci (8), plot-ml (10), plot-multivar (9), plot-network (5).

Usage:
  python tests/smoke_plot_templates.py --all        # Run all 54 templates
  python tests/smoke_plot_templates.py --sample     # Run 1 representative template per module (fast)
  python tests/smoke_plot_templates.py --module plot-sci
"""
from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = REPO_ROOT / "skills"
PLOT_MODULES = ("plot-editorial", "plot-sci", "plot-ml", "plot-multivar", "plot-network")


def discover_templates(modules: tuple[str, ...], sample_only: bool = False) -> list[tuple[str, Path]]:
    found: list[tuple[str, Path]] = []
    for mod in modules:
        tdir = SKILLS_DIR / mod / "templates"
        if not tdir.is_dir():
            continue
        files = sorted(p for p in tdir.rglob("*.py") if not p.name.startswith("_"))
        if sample_only and files:
            files = [files[0]]
        for p in files:
            found.append((mod, p))
    return found


def _run_template(mod: str, path: Path, tmp_dir: Path) -> tuple[bool, str]:
    out_stem = tmp_dir / f"{mod}_{path.stem}"
    if mod == "plot-editorial":
        # Run in-process when build_figure exists, or via CLI for --out scripts
        src = path.read_text(encoding="utf-8")
        if "def build_figure" in src:
            spec = importlib.util.spec_from_file_location(f"_tpl_{path.stem}", path)
            assert spec and spec.loader
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            ret = m.build_figure()
            fig, ctx = ret if isinstance(ret, tuple) else (ret, None)
            ev_dir = str(SKILLS_DIR / "plot-editorial" / "scripts")
            if ev_dir not in sys.path:
                sys.path.insert(0, ev_dir)
            import editorial_viz as ev
            res = ev.save_editorial_fig(fig, out_stem, formats=("png",), dpi=120, theme_ctx=ctx, run_qa=True)
            plt.close(fig)
            png = out_stem.with_suffix(".png")
            if not png.is_file() or png.stat().st_size == 0:
                return False, "PNG missing or empty"
            if not res.get("qa_ok", False):
                return False, f"QA FAIL: {res.get('qa_issues')}"
            return True, f"qa_ok=True (warns={len(res.get('qa_issues', []))})"
        res = subprocess.run(
            [sys.executable, str(path), "--out", str(out_stem), "--formats", "png"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if res.returncode != 0:
            return False, f"exit={res.returncode}: {(res.stderr or res.stdout)[-240:]}"
        png = out_stem.with_suffix(".png")
        if not png.is_file() or png.stat().st_size == 0:
            return False, "PNG missing or empty"
        if "qa_ok=False" in res.stdout:
            return False, f"QA FAIL: {res.stdout.strip()}"
        return True, "CLI ok"

    # plot-sci / plot-ml / plot-multivar / plot-network expose build_figure(out_stem) -> report dict
    spec = importlib.util.spec_from_file_location(f"_tpl_{mod}_{path.stem}", path)
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    report = m.build_figure(out_stem)
    plt.close("all")
    png = out_stem.with_suffix(".png")
    if not png.is_file() or png.stat().st_size == 0:
        return False, "PNG missing or empty"
    qa = (report or {}).get("qa", {})
    status = qa.get("status", "PASS")
    if status == "FAIL":
        return False, f"QA FAIL: {qa.get('issues')}"
    return True, f"qa={status} (warns={len(qa.get('warnings', []))})"


def main() -> None:
    ap = argparse.ArgumentParser(description="Batch smoke test for all 54 Python plotting templates.")
    ap.add_argument("--all", action="store_true", help="Run all 54 plotting templates (default)")
    ap.add_argument("--sample", action="store_true", help="Run 1 representative template per module")
    ap.add_argument("--module", choices=PLOT_MODULES, default=None, help="Run only one plotting module")
    args = ap.parse_args()

    modules = (args.module,) if args.module else PLOT_MODULES
    templates = discover_templates(modules, sample_only=args.sample)
    if not templates:
        raise SystemExit("No plotting templates found.")

    t0 = time.perf_counter()
    failures: list[tuple[str, str]] = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for idx, (mod, path) in enumerate(templates, 1):
            rel = str(path.relative_to(REPO_ROOT)).replace("\\", "/")
            try:
                ok, detail = _run_template(mod, path, tmp_dir)
            except Exception as exc:
                ok, detail = False, f"{type(exc).__name__}: {exc}"
                plt.close("all")
            tag = "PASS" if ok else "FAIL"
            print(f"[{tag}] ({idx:02d}/{len(templates):02d}) {rel} -> {detail}")
            if not ok:
                failures.append((rel, detail))

    elapsed = time.perf_counter() - t0
    passed = len(templates) - len(failures)
    print(f"\n=== PLOT TEMPLATE SMOKE SUMMARY: {passed}/{len(templates)} PASSED in {elapsed:.1f}s ===")
    if failures:
        print("FAILURES:")
        for rel, detail in failures:
            print(f"  - {rel}: {detail}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
