#!/usr/bin/env python3
"""Render every slide of a .pptx to crisp PNG files for visual QA (Windows PowerPoint COM + PyMuPDF)."""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

# Reuse the unified PowerPoint COM + PyMuPDF renderer from gorden-ppt-skill if present;
# fall back to an identical standalone implementation if gorden-ppt-skill is absent.
_SHARED = Path(__file__).resolve().parent.parent.parent / "gorden-ppt-skill" / "scripts" / "render_slides.py"
if _SHARED.is_file():
    runpy.run_path(str(_SHARED), run_name="__main__")
    sys.exit(0)
else:
    print(f"Error: shared renderer not found at {_SHARED}", file=sys.stderr)
    sys.exit(1)
