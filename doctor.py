#!/usr/bin/env python3
"""
doctor.py — Zero-dependency environment health check for academic-workbench-skills.

Checks Python core/optional packages, Node.js & skills/office-word/node_modules,
document renderers (Windows Office COM / LibreOffice), headless browsers (Chrome/Edge),
and optional WolframScript. Prints a concise status table and exact fix commands.

Usage:
  python doctor.py
  python doctor.py --json
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parent


def _has_module(mod: str) -> bool:
    return importlib.util.find_spec(mod) is not None


def _cmd_version(cmd: List[str], timeout: int = 8) -> Tuple[bool, str]:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        out = (res.stdout or res.stderr or "").strip().splitlines()
        return res.returncode == 0, (out[0].strip() if out else "")
    except Exception:
        return False, ""


def _check_windows_office_com() -> Tuple[bool, str]:
    if platform.system() != "Windows":
        return False, "non-Windows host"
    if not shutil.which("cscript"):
        return False, "cscript not found"
    # Lightweight registry probe via reg (avoids launching Word UI)
    found = []
    for name, progid in (("Word", "Word.Application"), ("PowerPoint", "PowerPoint.Application")):
        ok, _ = _cmd_version(["reg", "query", f"HKCR\\{progid}"], timeout=5)
        if ok:
            found.append(name)
    if found:
        return True, f"COM registered ({', '.join(found)})"
    return False, "Office COM ProgID not registered"


def _find_browser() -> Tuple[bool, str]:
    candidates = [
        shutil.which("chrome"),
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("msedge"),
    ]
    if platform.system() == "Windows":
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        local = os.environ.get("LOCALAPPDATA", "")
        candidates.extend([
            str(Path(pf) / "Google/Chrome/Application/chrome.exe"),
            str(Path(pf86) / "Google/Chrome/Application/chrome.exe"),
            str(Path(local) / "Google/Chrome/Application/chrome.exe"),
            str(Path(pf86) / "Microsoft/Edge/Application/msedge.exe"),
            str(Path(pf) / "Microsoft/Edge/Application/msedge.exe"),
        ])
    elif platform.system() == "Darwin":
        candidates.extend([
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        ])
    for c in candidates:
        if c and Path(c).is_file():
            return True, Path(c).name
    return False, "Chrome/Edge not found"


def run_checks() -> Dict[str, Any]:
    results: List[Dict[str, Any]] = []
    fixes: List[str] = []

    def add(category: str, item: str, status: str, detail: str, fix: str | None = None) -> None:
        results.append({"category": category, "item": item, "status": status, "detail": detail})
        if fix and fix not in fixes:
            fixes.append(fix)

    # 1. Python runtime
    py_ok = sys.version_info >= (3, 10)
    add(
        "Runtime",
        "Python >= 3.10",
        "OK" if py_ok else "WARN",
        f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro} ({platform.system()})",
        None if py_ok else "Install Python 3.11+ (recommended)",
    )

    # 2. Core Python packages
    core_pkgs = [
        ("numpy", "numpy"),
        ("pandas", "pandas"),
        ("scipy", "scipy"),
        ("statsmodels", "statsmodels"),
        ("pingouin", "pingouin"),
        ("matplotlib", "matplotlib"),
        ("seaborn", "seaborn"),
        ("sklearn", "scikit-learn"),
        ("networkx", "networkx"),
        ("PIL", "pillow"),
        ("fitz", "pymupdf"),
        ("docx", "python-docx"),
        ("pptx", "python-pptx"),
        ("lxml", "lxml"),
        ("defusedxml", "defusedxml"),
        ("openpyxl", "openpyxl"),
    ]
    missing_core = [pip_name for mod, pip_name in core_pkgs if not _has_module(mod)]
    add(
        "Python Core",
        f"Core scientific/viz/office stack ({len(core_pkgs) - len(missing_core)}/{len(core_pkgs)})",
        "OK" if not missing_core else "FAIL",
        "all installed" if not missing_core else f"missing: {', '.join(missing_core)}",
        None if not missing_core else f"pip install {' '.join(missing_core)}",
    )

    # 3. Optional optimization / symbolic packages
    opt_pkgs = [("cvxpy", "cvxpy"), ("highspy", "highspy"), ("sympy", "sympy")]
    missing_opt = [pip_name for mod, pip_name in opt_pkgs if not _has_module(mod)]
    add(
        "Python Optional",
        f"Optimization & symbolic ({len(opt_pkgs) - len(missing_opt)}/{len(opt_pkgs)})",
        "OK" if not missing_opt else "OPT",
        "all installed" if not missing_opt else f"optional missing: {', '.join(missing_opt)}",
        None if not missing_opt else f"pip install {' '.join(missing_opt)}  # optional for math-coder LP/MILP",
    )

    # 4. Node.js & office-word npm dependencies
    node_path = shutil.which("node")
    node_ok, node_ver = _cmd_version(["node", "-v"]) if node_path else (False, "not found")
    add(
        "Node.js",
        "node runtime (for office-word)",
        "OK" if node_ok else "WARN",
        node_ver if node_ok else "node not found on PATH",
        None if node_ok else "Install Node.js 18+ (https://nodejs.org/) for office-word docx generation",
    )

    ow_dir = REPO_ROOT / "skills" / "office-word"
    ow_nm = ow_dir / "node_modules"
    ow_pkgs = ["docx", "temml", "fast-xml-parser"]
    missing_npm = [p for p in ow_pkgs if not (ow_nm / p).exists()]
    add(
        "Node.js",
        "skills/office-word/node_modules",
        "OK" if not missing_npm else "WARN",
        "docx/temml/fast-xml-parser ready" if not missing_npm else f"missing: {', '.join(missing_npm)}",
        None if not missing_npm else "cd skills/office-word && npm install",
    )

    # 5. Document visual renderers (Windows Office COM OR LibreOffice)
    com_ok, com_detail = _check_windows_office_com()
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    lo_ok = bool(soffice)
    if com_ok:
        add("Renderer", "Word/PPT PDF renderer", "OK", f"Windows Native {com_detail}")
    elif lo_ok:
        add("Renderer", "Word/PPT PDF renderer", "OK", f"LibreOffice fallback ({Path(soffice).name})")
    else:
        add(
            "Renderer",
            "Word/PPT PDF renderer",
            "WARN",
            "neither Microsoft Office COM nor LibreOffice (soffice) found",
            "Install Microsoft Office (Windows) or LibreOffice (`soffice`) for DOCX/PPTX visual QA rendering",
        )

    # 6. Headless browser for plot-diagram
    br_ok, br_detail = _find_browser()
    add(
        "Renderer",
        "Chrome / Edge headless (for plot-diagram)",
        "OK" if br_ok else "WARN",
        br_detail,
        None if br_ok else "Install Google Chrome or Microsoft Edge for plot-diagram 300 DPI PNG export",
    )

    # 7. Optional WolframScript & AnySearch API key
    wl = shutil.which("wolframscript")
    add(
        "Optional",
        "wolframscript (for plot-wolfram)",
        "OK" if wl else "OPT",
        "available" if wl else "not installed (only needed for plot-wolfram)",
    )
    has_anysearch = bool(os.environ.get("ANYSEARCH_API_KEY", "").strip())
    add(
        "Optional",
        "ANYSEARCH_API_KEY (for paper_search)",
        "OK" if has_anysearch else "OPT",
        "configured" if has_anysearch else "not set (OpenAlex works keyless; set ANYSEARCH_API_KEY for dual-engine search)",
    )

    has_fail = any(r["status"] == "FAIL" for r in results)
    has_warn = any(r["status"] == "WARN" for r in results)
    overall = "FAIL" if has_fail else ("WARN" if has_warn else "PASS")
    return {"overall": overall, "checks": results, "fixes": fixes}


def main() -> None:
    ap = argparse.ArgumentParser(description="Check environment readiness for academic-workbench-skills.")
    ap.add_argument("--json", action="store_true", help="Output JSON report")
    args = ap.parse_args()

    report = run_checks()
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"=== academic-workbench-skills Doctor [{report['overall']}] ===")
        print(f"{'STATUS':<8} {'CATEGORY':<16} {'ITEM':<42} DETAIL")
        print("-" * 96)
        for r in report["checks"]:
            print(f"[{r['status']:<4}]   {r['category']:<16} {r['item']:<42} {r['detail']}")
        if report["fixes"]:
            print("\nSuggested fixes:")
            for f in report["fixes"]:
                print(f"  - {f}")
    sys.exit(1 if report["overall"] == "FAIL" else 0)


if __name__ == "__main__":
    main()
