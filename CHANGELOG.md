# Changelog

## 0.6.1

First release. The repository previously contained only a placeholder README; everything below is new. (Development builds before this release were numbered 0.5.0b1 and were never published.)

### Added
- `BABA` engine: one object driving import → overview → profiling → EDA → quality → recommendations → cleaning → validation → export/report, shared by the Python API and the GUI.
- Import of CSV/TSV/TXT (encoding detection with cp1252/latin-1 fallback, delimiter sniffing, headerless-file detection, duplicate and blank header repair, malformed rows refused by default or counted when skipped), XLSX/XLSM (sheet listing/selection, damaged-workbook errors) and DataFrames (copied).
- Dataset overview, conservative semantic type inference, column profiling with sample-size-aware statistics, missing-value analysis with patterns, Pearson/Spearman correlation, IQR/z-score outlier detection, matplotlib charts.
- 23 kinds of data quality findings (from 14 checks) producing structured issues with severity, affected counts and recommended operations.
- Cleaning engine with 6 safe and 14 approval-required operations, cleaning plans (approve/reject, JSON round-trip), recommendations with rationale and risks, per-operation post-condition verification and atomic failure handling.
- Cleaning history / audit trail and `cleaning_log.csv` export (no cell contents logged).
- Post-cleaning validation: before/after metrics, row/column accounting, untouched-column integrity, original-data fingerprint, type-change and imputation-shift warnings.
- Self-contained `eda_report.html` with 13 sections and embedded charts.
- Atomic CSV/XLSX export that refuses to overwrite the source file.
- Optional PySide6 desktop GUI (`baba-gui`, `python -m baba.gui`) with 8 pages and background workers.
- Packaging extras `gui` and `all`; examples; unit, integration, GUI and end-to-end tests.

### Audit fixes (subject-matter review before release)
- Numbers written with a decimal comma (`1,50`, `1.234,50`, common in semicolon-separated European CSVs) are now recognised and converted correctly; `convert_type` gains `decimal_separator`. A lone `1,500` is still read as one thousand five hundred.
- Columns holding one value plus blanks (e.g. a coupon code that is either present or empty) are now reported as possible flags and are never proposed for removal; only truly constant columns are. Blank cells from fully empty rows no longer affect this.
- "Numbers stored as text" now calls out values with leading zeros, which are usually codes.
- Validation reports the missing percentage to two decimals; the cleaning page gives the plan tables more room; font-glyph warnings from charts with non-Latin labels are silenced.
- Added `LICENSE` (MIT) and license metadata.

### Design
- New desktop theme: classic cyan / ocean blue with pastel tints. Branded gradient sidebar with pill navigation, page subtitles, tinted summary cards with soft shadows, framed charts, rounded inputs and tables, underline tabs, slim scrollbars, gradient primary buttons and progress bar; Segoe UI throughout.
- Charts use a muted, cyan-led palette (cyan, amber, indigo, jade, violet, rose), validated for colour-vision deficiency in a fixed order and assigned by role: each chart type has its own hue, each column type keeps one colour everywhere, missing values are coloured low/moderate/high with a legend, and correlations run teal-blue → grey → rose. Theming is applied per figure, so library users' global Matplotlib settings are untouched.
- The HTML report uses the same colours.

### Branding
- Official BABA logo and icon (traced to crisp vector SVG) with the tagline "Understand. Clean. Analyze.": in the GUI sidebar, as the window/taskbar icon, in the HTML report header (inlined, so the report stays a single offline file) and at the top of the README. Brand assets live in `baba.assets` so the report can use them without the GUI extra.

### Release readiness
- Removed unused code: the `categorical_max_ratio` setting (it had no effect), and unused constants, helpers and GUI attributes.
- Package metadata: tagline in the description, more keywords and classifiers, Homepage/Issues/Changelog links; README links are absolute so they work on PyPI.
- Source distribution now includes the tests, examples, docs and changelog (`MANIFEST.in`).
- GitHub Actions CI: lint, type checks, tests on Python 3.10–3.13 on Linux and Windows, and a packaging check (`twine check --strict`, core install without PySide6).

### Notes
- Seaborn from the original stack plan is not used: all charts are drawn with Matplotlib's object-oriented API so they can be built off the GUI thread without `pyplot` global state; this removes a dependency without losing any chart type.
