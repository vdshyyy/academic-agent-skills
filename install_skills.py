#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
install_skills.py — Zero-dependency profile-based installer for academic-workbench-skills.

Copies selected skill bundles into your Agent skills directory (e.g. ~/.agents/skills,
~/.claude/skills, ~/.codex/skills) while automatically including required silent shared
libraries (`viz-shared`, `math-shared`) and companion helper skills so partial installs
never hit broken cross-skill links.

Examples:
    python install_skills.py --target ~/.agents/skills --profile all
    python install_skills.py --target ~/.claude/skills --profile stat-viz
    python install_skills.py --target ~/.agents/skills --profile office --dry-run
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path
from typing import Dict, List

REPO_ROOT = Path(__file__).resolve().parent
SKILLS_SRC = REPO_ROOT / "skills"

PROFILES: Dict[str, List[str]] = {
    "all": [
        "viz-shared",
        "math-shared",
        "stat-clean",
        "stat-test",
        "stat-ml",
        "stat-survey",
        "stat-research",
        "plot-editorial",
        "plot-sci",
        "plot-ml",
        "plot-multivar",
        "plot-network",
        "plot-diagram",
        "plot-wolfram",
        "plot-inspector",
        "office-word",
        "math-modeler",
        "math-coder",
        "math-writer",
        "math-reviewer",
    ],
    "stat-viz": [
        "viz-shared",
        "stat-clean",
        "stat-test",
        "stat-ml",
        "stat-survey",
        "stat-research",
        "plot-editorial",
        "plot-sci",
        "plot-ml",
        "plot-multivar",
        "plot-network",
        "plot-diagram",
        "plot-inspector",
    ],
    "office": [
        "viz-shared",
        "office-word",
        "plot-inspector",
    ],
    "math": [
        "viz-shared",
        "math-shared",
        "stat-clean",
        "stat-test",
        "stat-ml",
        "stat-survey",
        "stat-research",
        "plot-editorial",
        "plot-sci",
        "plot-ml",
        "plot-multivar",
        "plot-network",
        "plot-diagram",
        "plot-wolfram",
        "plot-inspector",
        "office-word",
        "math-modeler",
        "math-coder",
        "math-writer",
        "math-reviewer",
    ],
}

IGNORE_PATTERNS = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "node_modules", ".DS_Store", "Thumbs.db")


def install_profile(target: Path, profile: str, dry_run: bool = False) -> List[str]:
    skills = PROFILES[profile]
    missing = [s for s in skills if not (SKILLS_SRC / s).is_dir()]
    if missing:
        raise FileNotFoundError(f"Missing skill directories in repo: {missing}")

    installed: List[str] = []
    if not dry_run:
        target.mkdir(parents=True, exist_ok=True)
    for name in skills:
        src_dir = SKILLS_SRC / name
        dst_dir = target / name
        if dry_run:
            installed.append(name)
            continue
        if dst_dir.exists():
            # Preserve existing node_modules or user templates inside target when updating
            for item in src_dir.rglob("*"):
                if "__pycache__" in item.parts or "node_modules" in item.parts or item.suffix in (".pyc", ".pyo"):
                    continue
                rel = item.relative_to(src_dir)
                out_p = dst_dir / rel
                if item.is_dir():
                    out_p.mkdir(parents=True, exist_ok=True)
                else:
                    out_p.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(item, out_p)
        else:
            shutil.copytree(src_dir, dst_dir, ignore=IGNORE_PATTERNS)
        installed.append(name)
    return installed


def main() -> int:
    ap = argparse.ArgumentParser(description="Install academic-workbench-skills bundles with shared dependencies.")
    ap.add_argument("--target", default=str(Path.home() / ".agents" / "skills"), help="Destination skills directory")
    ap.add_argument("--profile", choices=tuple(PROFILES.keys()), default="all", help="Install profile (default: all)")
    ap.add_argument("--dry-run", action="store_true", help="List skills to install without copying files")
    args = ap.parse_args()

    target = Path(args.target).expanduser().resolve()
    installed = install_profile(target, args.profile, dry_run=args.dry_run)
    action = "[DRY-RUN] Would install" if args.dry_run else "Installed"
    print(f"{action} {len(installed)} skill bundles (profile={args.profile}) -> {target}")
    print("Bundles:", ", ".join(installed))
    if not args.dry_run and "office-word" in installed:
        nm = target / "office-word" / "node_modules" / "docx"
        if not nm.is_dir():
            print(f"\n[Next step] Run `cd \"{target / 'office-word'}\" && npm install` to enable native Word OMML generation.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
