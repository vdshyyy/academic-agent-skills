# Third-Party Notices & Attributions

This repository (`academic-workbench-skills`) is licensed under the **MIT License** (see [`LICENSE`](LICENSE)).
Several skills build upon or incorporate open-source components whose original copyright notices, licenses, and asset restrictions remain in full effect within their respective directories:

1. **`skills/office-word`**
   - Upstream base scripts and OOXML schema validation helpers: **MIT License**, Copyright (c) 2025-2026 Gostyan (see [`skills/office-word/LICENSE.txt`](skills/office-word/LICENSE.txt)).
   - Node.js runtime dependencies (`docx`, `temml`, `fast-xml-parser`) are installed locally by the user via `npm install` under their respective open-source licenses.

2. **`skills/office-ppt-tpl`**
   - Scripts and workflow architecture: **MIT License**, Copyright (c) 2026 GordenSun (see [`skills/office-ppt-tpl/LICENSE`](skills/office-ppt-tpl/LICENSE)).
   - **Template Asset Notice**: Binary `.pptx` templates from the upstream showcase are intentionally excluded from this repository to keep the repo lightweight and respect designer licensing. See [`skills/office-ppt-tpl/NOTICE.md`](skills/office-ppt-tpl/NOTICE.md) for non-commercial restrictions if you obtain upstream templates separately.

3. **`skills/plot-diagram`**
   - Visual architecture inspiration and HTML/SVG pipeline base: **MIT License**, Copyright (c) 2026 tt-a1i (Archify) / Copyright (c) 2025 Cocoon AI (see [`skills/plot-diagram/LICENSE`](skills/plot-diagram/LICENSE) and [`skills/plot-diagram/THIRD_PARTY_NOTICES.md`](skills/plot-diagram/THIRD_PARTY_NOTICES.md)).

4. **`skills/stat-test`**
   - Statistical testing workflow and reporting taxonomy adapted from `K-Dense-AI/scientific-agent-skills` (**MIT License**).

5. **`skills/math-shared`**
   - Official competition LaTeX templates (`cumcm` / `mcm-icm`) retain their respective upstream competition template notices inside `skills/math-shared/tools/latex/`.
