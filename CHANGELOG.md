# Changelog

All notable changes to `vdshyyy/academic-workbench-skills` are documented here.

## [v4.0.1] — 2027-01-02
### Statistical Reliability, Leakage Isolation & Cross-Module Verification Hardening
- **`stat-test` (`stat_suite.py` & `workbench_io.py`)**:
  - **Unit-leverage HC3 guard in `regress`**: Detects unit-leverage observations ($h_{ii} \ge 1 - 10^{-10}$, e.g. singleton categories) and non-finite HC3 SEs; transparently preserves OLS estimates (`ols_inferable=True`) while setting HC3 SE/CI/$p$ to `None` (`hc3_inferable=False`, `inferable=False`, `unit_leverage_detected=True`) to eliminate row-order-dependent IEEE-754 artifacts.
  - **Zero-cell 2×2 `crosstab` reporting clarity**: Explicitly separates raw Fisher exact OR (`原始 OR = 0` or `∞`) from Haldane (+0.5) adjusted OR (`odds_ratio_woolf`) and Woolf 95% CI (`ci_method: "woolf_haldane_0.5"`, `zero_cell: true`).
  - **Post-dropna time-gap check & accurate band wording in `ts-diag`**: Re-checks time-step regularity after dropping missing/non-finite `y` rows, and replaces `Bartlett 95% 显著带` with `白噪声大样本 95% 参考带（±1.96/√n，自相关序列仅作参考）`.
  - **Leading-zero ID preservation (`workbench_io.py`)**: Added `str_cols` support so participant/group IDs like `"001"` and `"1"` never collide on CSV/Excel read.
- **`stat-ml` & `stat-survey` Leakage & ID Fixes**:
  - **Eliminated held-out dtype leakage (`experiment.py`)**: Numeric vs categorical feature typing is now inferred strictly from development rows (`dev`), then coerced across held-out rows so dirty strings in test cells become `NaN` (imputed by dev median) without affecting dev preprocessing, OOF metrics, or thresholds.
  - **Zero-padded ID preservation (`survey.py` & `experiment.py`)**: Passes `id` / group `key` columns via `str_cols` so `"001"` vs `"1"` remain distinct during screening and group splitting.
- **`stat-research` (`review.py`) Deep Evidence Verification**:
  - Recomputes all candidate models' OOF metrics (`oof_metrics`), binary max-F1 thresholds (`thresholds`), and winning model (`selected`) directly from `oof.csv` to block OOF/winner tampering.
  - Checks nested sub-test inferability (`welch`, `welch_anova`, `paired_t`, `ols_anova`), checks both `y_col` and `survey.py`'s `y` against `plan["target"]`, verifies `stat-test` column-level SHA-256 `data_signature` against `--data`, and adds `--efa-data` to detect cross-file EFA/CFA participant ID overlap.
- **Visualization & Causal DAG Hardening (`plot_cli.py`, `academic_diagrams.py`, `mv9_pairs_corr_combo.py`)**:
  - **`forest` SHA-256 categorical parity & in-sample label**: Reuses `prepare_regression_design` when verifying `--regress-json` against `--csv` (fixing false `STAT_DATA_MISMATCH` on numeric-coded categoricals with `NaN` and whitespace-padded text factors) and labels logistic forest subtitles as `样本内 ROC-AUC`.
  - **`raincloud` KDE envelope clearance**: Tracks full plotted KDE upper/lower bounds so KDE tails never pierce significance brackets or touch the x-axis.
  - **Acyclic `causal_dag` enforcement & identification note**: Added Kahn topological sort cycle/self-loop rejection (`ValueError`) and sharpened `03_causal_dag` notes to distinguish IV total-effect identification (LATE) from mediation decomposition prerequisites.
  - **`mv9_pairs_corr_combo.py`**: Added BH-FDR multiple-testing adjustment across all 10 unique upper-triangle pairs with explanatory footnote.
- **Flagship PDE Example Consistency (`examples/cumcm2026_a_drying/`)**:
  - `run_all.py` writes actual `rtol`/`atol` into `复现清单.json`; `flow_overall_model` notes both official (`N=200`) and synthetic (`N=100`) grids; `build_paper.py` computes dynamic radius milestones and steady-state diagnostics before the Abstract so Abstract, Section 3.1, Section 5.4, and Appendix B stay 100% truthful in synthetic mode (22/22 frozen claims + `audit_paper.py PASS`).
- **Regression Coverage (63 → 66 Domain Tests)**: Added dedicated adversarial tests covering all 7 P0 fixes across `tests/test_stat.py`, `tests/test_viz.py`, and `tests/test_student.py`.

## [v4.0.0] — 2027-01-02
### Study design, questionnaire analysis and honest prediction
- Added `stat-ml` for binary and continuous outcomes, common folds, held-out evaluation, exact linear SHAP exports and verified plots.
- Added `stat-survey` for screening, reverse scoring, reliability, exploratory and confirmatory factor models and observed-variable paths.
- Added `stat-research` for study plans, evidence review, prediction checks and optional defense prompts.
- Added a reproducible synthetic student study, 11 workflow checks and three regression tests. Updated the installer and diagram to 18 active skills and two shared libraries.

### Statistical reporting and graphics

- Correlation heatmaps now adjust each unique finite pair once with BH-FDR by default. Use `--p-adjust holm` for family-wise error control or `--p-adjust none` for the previous unadjusted stars. The figure reports the method and test count. Pivot heatmaps are unchanged.
- Logistic reports label ROC-AUC and Brier as in-sample and add `metrics_scope` and `metrics_note` without changing existing values. Repeated-measures ANOVA reports `duplicate_cells` and `warnings` when averaging multiple valid observations per subject and level.
- OLS diagnostic plots share predictor encoding with `regress`, including `--categorical` for numeric codes. They reject unit leverage and report the reference levels and design columns.
- Updated the ablation, SEM and four-step timeline previews and clarified that cleaning keeps duplicate rows by default.

## [v3.4.0] — 2027-01-02
### Statistics Workflow Closure: Categorical Predictors, Logistic→Forest, Diff-1 Box-Jenkins, Adaptive Word Tables & Showcase Fixes
- **Categorical Predictors in `regress` & `logistic` (`stat_suite.py`)**: Automatically reference-encodes string/category predictors (plus explicit `--categorical` for numeric-coded factors), outputs reference levels in Markdown & JSON (`categorical_reference_levels`), and preserves raw-column SHA-256 `data_signature`.
- **Complete Box-Jenkins `ts-diag`**: Automatically runs Ljung-Box + ACF/PACF on 1st-differenced $\Delta y_t$ (`diff1_ljung_box`, `diff1_acf_pacf`) whenever the level series is non-stationary, and adds irregular time-interval / missing-period warnings for `--time`.
- **Closed `stat_suite → plot_cli` Handoff Gaps**:
  - Fixed `cmd_grouped_bar` key mismatch (`sj.get("welch")` instead of `"welch_t"`) so `grouped-bar --stats compare2.json` displays the Welch $t$ headline badge;
  - Extended `forest --regress-json` to natively consume `logistic` JSON (plotting Odds Ratios + 95% CI with dashed `OR = 1` reference line + SHA-256 check);
  - Extended `raincloud --stats` to display the Welch ANOVA badge for 3+ group `anova` JSON.
- **Visual Showcase & Word Table Polish**:
  - Moved `plot-diagram` `causal_dag` legend into a dedicated non-overlapping header strip above the SVG, eliminating the legend/node-label collision on `03_causal_dag.png`, and eliminated single-char wraps on `02_layered_pipeline.png`;
  - Fixed `s3_regression_diagnostics_4panel.py` (`p < 0.001` instead of `p = 0.000`, unobstructed Panel d legend) and refreshed `docs/previews/sci_reg_diag.png`;
  - Replaced equal-width ≥3-column pipe-table sizing in `office-word/scripts/new_doc.js` with content-weighted proportional column widths so wide 10-column regression tables keep CI columns readable.
- **Regression Coverage (46 → 49 Domain Tests)**: Added dedicated regression tests for categorical `regress`/`logistic`, `ts-diag` $\Delta y_t$ ACF/PACF & irregular time steps, `logistic→forest` + `grouped-bar compare2` + `raincloud anova` badges, and `new_doc.js` content-weighted wide table column widths.

## [v3.3.2] — 2027-01-02
### Statistics-Focused Positioning, Zero-Dep Time-Series Diagnostics (`ts-diag`) & Explicit Design Boundaries
- **10th `stat_suite.py` Subcommand (`ts-diag`)**: Added zero-new-dependency univariate time-series diagnostics powered by `statsmodels`: paired **ADF + KPSS** 4-quadrant stationarity testing (with automatic 1st-difference $I(1)$ re-verification and recommended differencing order $d$), **Ljung-Box** white-noise test across lags, Bartlett 95% **ACF/PACF** significant lags, time-column monotonic & duplicate-timestamp checks, constant/short-series degenerate guards, and 64-char SHA-256 `data_signature`.
- **Statistics-First Audience Focus**: Converged `README.md`, `docs/previews/architecture_15plus2.png`, and GitHub repo metadata squarely onto **Statistics / Applied Statistics & Data Science students and researchers** (highlighting the 4 golden scenarios: core stats coursework, statistical/mathematical modeling competitions, ML prediction projects, and thesis core chapters/figures).
- **Explicit Architectural Non-Goals (`docs/DESIGN_TRADEOFFS.md` #7–#8)**: Documented why bespoke models (LMM/GLMM, Bayesian MCMC, high-dimensional/econometric panel DID·IV) are intentionally kept out of rigid black-box CLIs, and why `new_doc.js` focuses on rock-solid core chapters rather than reverse-engineering arbitrary university `.docx` thesis covers/merged-header masters.
- **Tests (45 → 46 Domain Tests)**: Added `test_v332_stat_suite_ts_diag_oracle_and_degenerates` verifying white noise, $I(1)$ random walk diff-1 recovery, AR(1) Ljung-Box/PACF detection, and constant/short degenerate guards.

## [v3.3.1] — 2027-01-02
### Target-Audience Clarity & Final Ergonomics Polish
- **Sharpened Target Audience Positioning**: Explicitly anchored `README.md` and GitHub repository metadata on our sweet-spot audience — **Chinese university STEM / economics / statistics students & daily researchers** delivering coursework empirical papers, CUMCM mathematical modeling, and thesis sections (with clear guidance for partial `--profile stat-viz` installs).
- **`office-word/scripts/new_doc.js` Ergonomics**:
  - Added `--no-toc` flag so short 3–5 page coursework reports don't get an unwanted standalone Table of Contents page.
  - Raised portrait/tall figure `maxHeight` from `400 px` (~10.6 cm) to `640 px` (~16.9 cm) when `height > width * 0.9` (landscape `440 px`), aligning `new_doc.js` with `plot-diagram`'s A4 print-legibility rules.
- **Doc & Visual Polish (45 Domain Tests)**: Synced removal of `"显著提升"` in `math-reviewer/SKILL.md` and `math-writer/references/去AI味与美赛规范.md`, cleaned `plot-editorial` description, eliminated single-character line wraps in `docs/previews/architecture_15plus2.png`, and added a regression test for `--no-toc` + portrait diagram height preservation (`44 → 45` tests).

## [v3.3.0] — 2027-01-02
### Focused 15+2 Academic Workbench (Stat · Viz · Word · Math) & Precision Bug Fixes
- **Focused Product Scope (`17+2 → 15+2`)**: Removed `office-ppt-tpl` and `office-ppt-free` (plus `python-pptx` dependency) to focus the open-source suite 100% on its strongest MIT-clean, zero-gap academic core: **Statistical Analysis + Publication Visualization + Native OMML Chinese Word Thesis + Mathematical Modeling**. Updated `install_skills.py`, `doctor.py`, `requirements.txt`, `THIRD_PARTY_NOTICES.md`, 5-stage `examples/quick_demo`, and regenerated `docs/previews/architecture_15plus2.png`.
- **Transparent Scope & Trade-offs**: Expanded [`docs/DESIGN_TRADEOFFS.md`](docs/DESIGN_TRADEOFFS.md) and `README.md` to explicitly document in-repo preview gallery trade-offs (zero dead image links + `--depth=1` fast clone) and Chinese-academic / Windows-native Word COM primary focus (with LibreOffice fallback and `math-shared` LaTeX track for English papers).
- **4 Targeted Edge-Case Fixes**:
  1. `skills/stat-clean/scripts/leakage_audit.py`: Fixed `"tr"` substring false positives (e.g., `control`/`extra`/`strict` splits misclassified as training sets) via word-boundary regexes.
  2. `skills/plot-diagram/scripts/academic_diagrams.py`: Added Linux headless Chromium `--no-sandbox` & `--disable-dev-shm-usage` automatic flags for Docker/CI container compatibility.
  3. `skills/office-word/scripts/new_doc.js`: Stopped rewriting `*` to `^*` inside explicit `$...$` math (preventing `$f^*(x)$` → `f^^*(x)` and preserving `$a * b$`), and tightened `[n]` citation superscript matching so array indices (`a[1]`), zero-based brackets (`[0, 1]`), and interval prose (`区间[1,2]`) stay plain text.
  4. `skills/math-reviewer/scripts/audit_paper.py` & `skills/math-coder/SKILL.md`: Removed legitimate statistical phrase `"显著提升"` from `AIGC_PHRASES_ZH` and completed `Do NOT use for` boundary on `math-coder` (15/15 active skills 100% mutually exclusive).
- **Regression Coverage (44 Domain Tests)**: Replaced the 4 removed PPT tests with 4 targeted regression tests covering all `v3.3.0` bug fixes and 15/15 skill mutual-exclusion enforcement.

## [v3.2.1] — 2027-01-02
### Design Rationale, Universal SHA-256 Contracts & Modularized Test Suite
- **Architecture Trade-offs Documentation**: Added [`docs/DESIGN_TRADEOFFS.md`](docs/DESIGN_TRADEOFFS.md) (linked from `README.md`) transparently documenting our 5 intentional Agent Skills design choices (single-file zero-install CLIs, multi-engine academic quality stack with `--profile` decoupling, MIT-clean `office-ppt-tpl`, `viz_core`/`editorial_viz` layering, and single-step vs long-horizon workflow separation).
- **Universal SHA-256 `data_signature` Contracts & Zero Silent Swallows**: Extended `data_signature` to all 8 data-consuming `stat_suite.py` subcommands (`compare2`, `paired`, `anova`, `rm-anova`, `corr`, `crosstab`, `regress`, `logistic`); wired SHA-256 mismatch blocking into `plot_cli.py forest --regress-json --csv` and `grouped-bar --stats`; replaced `_rm_anova_core`'s silent `except Exception: pass` with explicit `posthoc_warning`.
- **Dead Code & Orphan Cleanup**: Removed unused `parseInlineContent` and mojibake separator comments in `new_doc.js`, removed 2 unreferenced orphan scripts (`profile_data.py`, `inspect_template_format.py`), and synced `viz-shared/visual_taste.md` (`8 → 12` CLI charts).
- **Modularized Test Suite + Peripheral Coverage (40 → 44 Tests)**: Split the 1,715-line single-file test module into domain-organized modules (`tests/test_stat.py`, `tests/test_viz.py`, `tests/test_office.py`, `tests/test_math.py`) and added direct unit tests for `assumption_checks.py`, `office-ppt-free/scripts/pptx_build.py`, `math-shared/tools/latex/scripts/latex_paper.py`, and universal SHA-256 `forest`/`grouped-bar` mismatch blocking.

## [v3.2.0] — 2027-01-02
### Architecture, Advanced Stats & Blind-Spot Testing
- **Zero Nested `SKILL.md` in Shared Libraries**: Renamed `skills/math-shared/tools/{latex,paper_search}/SKILL.md` to `GUIDE.md`, repaired 2 relative doc links, and added explicit architecture rationale notes (`equations.py` reserved for Pandoc LaTeX→Word conversion; single-file zero-install CLI scripts; on-demand `math-shared/assets/`).
- **9-Subcommand Statistical Suite (`stat_suite.py`)**: Added `logistic` (binary Logistic regression with OR + 95% CI, Wald/LR $p$, McFadden $R^2$, ROC-AUC, Brier score & separation/degeneracy guards) and `rm-anova` (within-subject repeated-measures ANOVA with Mauchly sphericity, Greenhouse-Geisser correction, partial $\eta_p^2$, Friedman backup & Bonferroni post-hoc).
- **Long `SKILL.md` Slimming**: Offloaded detailed catalogs/recipes from `plot-editorial/SKILL.md` (21.6 KB → ~4.5 KB) and `plot-wolfram/SKILL.md` (254 lines → ~55 lines) into `references/`; added optional `ANYSEARCH_API_KEY` check in `doctor.py`.
- **Dogfooded Architecture Diagram & Optimized Previews**: Generated `docs/previews/architecture_17plus2.png` using our own `plot-diagram` (`layered_pipeline`) engine and embedded it in `README.md`; optimized `docs/previews/` PNG assets for fast repo cloning.
- **Test Blind-Spot Closure (34 → 40 Tests) + Flagship PDE CI**: Added unit tests for `logistic`, `rm-anova`, `office-word` non-destructive edit chain (`unpack`/`comment`/`pack`/`validate`), `office-ppt-tpl/build_pptx.py`, `math-coder/{figure_audit,repro_manifest}.py`, and `math-shared/paper_format.py`; integrated `examples/cumcm2026_a_drying --mode synthetic` into GitHub Actions CI.

## [v3.1.3] — 2027-01-02
- Fixed `new_doc.js` pipe-table cell splitting inside `$...$` math (e.g. `|y_i - \hat{y}_i|`), fenced code blocks, blockquotes, ordered lists, `*italic*`, `.gif`/`.bmp` dimensions, and currency `$100` to `$200` protection.
- Fixed `audit_paper.py` cross-module `.docx` contracts (OMML scientific notation `1.5×10−5` + `<w:tr>` table-row joining for table-only metrics).
- Hardened `stat-clean` leading-zero ID preservation, strict thousands comma validation (`12,5` never 10x), accounting negatives `($350.00)`, pandas 2.x/3.x `parse_datetime_safe` mixed-timezone handling, `Inf` winsorization, and `leakage_audit.py` reverse time-travel detection.
- Hardened `plot_cli.py` (`roc-pr` float/Inf guard, `reg-diag` collinearity/degeneracy, `ranked-bar`/`tornado`/`heatmap` Inf/empty guards) and `stat_suite.py` duplicate-column rejection (`compare2`/`anova`/`crosstab`); 34 tests.

## [v3.1.2] — 2027-01-02
- Closed Matplotlib mathtext missing-glyph QA blind spot (`viz_core.py` & `editorial_viz.py`) and eliminated Chinese tofu boxes on `plot_cli.py reg-diag` panel c.
- Fixed `new_doc.js` bullet/table bold & code leaks, bold+inline-math `<w:b/>` preservation, unnumbered display formula `()`, short-doc chapter page breaks, and default template encoding.
- Added `Inf` guards across `make_report.py`, `paired`/`corr`, negative currency parsing (`-$350.00`), date exclusion in `--impute-categorical mode`, high-offset near-perfect OLS degradation, `audit_paper.py` math-symbol false-positive fix (`M1/P1/W1`), mixed numbering, and scientific notation; 31 tests.

## [v3.1.1] — 2027-01-02
- Hardened 21 adversarial edge cases across `stat-clean`, `stat-test`, `viz-shared`, `plot-ml` (`ml8`/`ml10` 0 warnings), `math-reviewer`, and `office-word` (`\binom`/`\min`/`\prod` OMML + offline Dublin Core/W3C XSD resolver); 28 tests.

## [v3.1.0] — 2027-01-02
- Added `paired`, `corr`, `crosstab` to `stat_suite.py`; added `heatmap`, `forest`, `dumbbell`, `grouped-bar` to `plot_cli.py` (12 real-data subcommands); added `requirements.txt` & profile-based `install_skills.py`; unified `editorial_viz.py` onto `viz_core.py` and slimmed all 17 `SKILL.md` descriptions by 49.6%; 25 tests.

## [v3.0.0 – v3.0.2] — 2027-01-01
- Renamed repository to `academic-workbench-skills` with explicit Human-in-the-Loop Scope & Non-Goals; shipped reproducible PDE moving-boundary showcase (`examples/cumcm2026_a_drying --mode synthetic`), 6-stage Office E2E demo (`examples/quick_demo`), dual-OS CI, simultaneous studentized-range ANOVA CIs, full-precision Welch CIs, and SHA-256 `data_signature` cross-module verification.
