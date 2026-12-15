# Changelog

All notable changes to Baba are recorded here.

## 0.6.9

Release date: 15 December 2026.

An engineering audit, security hardening and compatibility release. No analysis result changes
and the public API is unchanged except for additions; there are no breaking changes for
programs that use Baba correctly (see "Behaviour changes" for the three visible differences).

### Security

- **Spreadsheet formula injection.** CSV and XLSX exports (and the cleaning log) neutralise
  text that Excel and other spreadsheet programs would run as a formula: text starting with
  `=`, `+`, `-` or `@`, or with a tab or carriage return (also after leading spaces, other
  Unicode whitespace or separators, or invisible, bidirectional-control and control characters), in cell values, column headers and row labels. CSV gets a leading apostrophe;
  XLSX keeps the value unchanged as an explicit string with the quote-prefix style. Numbers
  (including negative ones), dates and numbers written as text such as `"-5"` are never
  altered. Previously `=1+1` was written as a live formula in XLSX and as raw text in CSV.
  New option `protect_formulas=True` on `export()` and `export_cleaning_log()` (and
  `export_dataframe`) turns this off for trusted data.
- **HTML report.** Verified and covered by tests: column names, values and the title are
  escaped, and the report contains no scripts or external resources (script tags, event
  handlers and SVG payloads are shown as text).
- **ZIP bombs.** XLSX workbooks are checked before they are read: more than 4 GB unpacked, more
  than 10,000 parts or a part compressed more than 250 times is refused with `DataLoadError`.
- **No dataset values in stored errors.** Error text taken from pandas, NumPy or openpyxl is
  scrubbed (quoted text replaced, length limited) before it is recorded in the cleaning
  history, the cleaning log or the report. Export errors never quote data.
- **Desktop GUI.** Labels and message boxes that display column names, file names or messages
  derived from the data show plain text, so markup in a column name is never interpreted.
- Invisible-character cleaning and detection now cover bidirectional controls ("Trojan
  Source"), soft hyphens, control characters, Unicode tag characters and all Unicode space
  characters.
- Added `SECURITY.md` (supported versions, private reporting, disclosure expectations).

### Fixes

- `treat_outliers` and `parse_dates` now use the engine's `BABAConfig` (`iqr_multiplier`,
  `zscore_threshold`, `min_obs_outliers`, `date_text_threshold`) when a plan runs through
  `BABA.clean()`. They always used the defaults before, so a custom configuration changed what
  was reported but not what was treated. `execute_plan()` and `run_operation()` gain an optional
  `config=` argument.
- Desktop GUI: the version and company line at the bottom of the sidebar is centred.
- Charts and the HTML report no longer fail when a column name or category value looks like
  Matplotlib math markup (for example `$\frac{1}$`, which raised a `ValueError` while drawing),
  and `$x$` is now shown as written instead of being typeset as math.
- `CleaningPlan.add()` rejects `columns` of a wrong type (for example `5`) with `CleaningError`
  instead of a bare `TypeError`.
- CSV reading: an unknown `encoding=` raises `DataLoadError` (it was a bare `LookupError`);
  UTF-16 files without a byte-order mark are decoded instead of loading as garbled columns; a
  binary file with a `.csv` name is refused instead of being loaded as data (a text file with a few stray NUL bytes still loads, as in 0.6.2, now with a warning); and a file that is
  not valid UTF-8 and falls back to Windows-1252 or Latin-1 now says so in
  `source_info.warnings`.
- Invalid `BABAConfig` values (out-of-range numbers, wrong types, NaN, booleans where numbers
  are expected, inconsistent missing-value thresholds) now raise `ConfigurationError` naming
  every field at fault when the configuration is created. `BABA(config=...)` rejects anything
  that is not a `BABAConfig`.
- More errors are `BABAError`s: invalid `method`, `kind` and `which` arguments
  (`ConfigurationError`, still a `ValueError`), invalid plans and plan JSON (`CleaningError`),
  unknown operation ids (`OperationNotFoundError`, still a `KeyError`), unreadable, damaged or
  permission-denied files (`DataLoadError`) and values a format cannot store (`ExportError`).
- Cleaning operations are recorded as `success`, `failed` or the new `skipped` (the operation
  ran but found nothing to change). A no-op is no longer reported as a success. `CleaningResult`
  gains `no_change` and its summary a `no_change` count.
- Cleaning plans are validated before anything runs: unknown parameter names, values outside an
  operation's allowed choices and column names that do not exist are reported up front
  (`CleaningPlan.validate`, called by `clean()`; parameter names and choices are also checked
  when an operation is added with `plan.add`), and a plan with a mistake changes nothing.
- CSV files that start with `sep=;` (as Excel writes them) use that delimiter and no longer
  load the line as a header.
- Hidden Excel worksheets are not loaded by default: the first visible sheet is used with a
  warning that names the hidden ones; select a hidden sheet deliberately to load it. New
  `list_sheets(path, include_hidden=...)`, `sheet_states(path)` and `SourceInfo.hidden_sheets`.
- Skipped malformed CSV lines are counted from their line numbers, and the warning lists them.
- Corrupted, truncated and password-protected workbooks, and workbooks with damaged parts,
  always raise `DataLoadError`.
- Linux: chart titles no longer ask for a semibold weight that DejaVu Sans lacks, which made
  Matplotlib log `findfont: Failed to find font weight semibold`, and the desktop GUI no longer
  asks Qt for the Segoe UI font where it is not installed. Genuine plotting errors and warnings
  are not suppressed.
- JSON output of plans and the cleaning history keeps NumPy and pandas values as numbers,
  dates and `null` (previously `default=str` turned them into strings, and `history.to_dict()`
  could not be passed to `json.dumps`).
- New `baba --version` (and `python -m baba --version`) prints the version without starting the
  GUI.
- Verified by new tests, no change needed: duplicate column names, Unicode data sets, and
  constant, single-record and all-missing charts.

### Dependencies and compatibility

- Minimum versions raised: **pandas 2.2** (was 2.1) and **Matplotlib 3.8.1** (was 3.8). NumPy
  1.26, openpyxl 3.1 and PySide6-Essentials 6.6 are unchanged.
- New CI job installs exactly the minimum versions and runs the whole test suite.
- Python 3.14 added to the CI matrix on Linux and Windows. The README and classifiers list it
  once those runs pass.
- The `Operating System :: OS Independent` classifier is replaced by Windows and Linux, the
  platforms that are tested. Windows 32-bit is not supported (PySide6 has no 32-bit Windows
  wheels); macOS is untested.

### Documentation and project

- README: project identity and repository link, a "Local processing and privacy" section,
  configuration fields, loading options, charts, cleaning operations with their parameters,
  export, overwrite and HTML report behaviour, detection rules and thresholds, command line,
  exceptions and extra known limitations. All examples are executed by the test suite.
- One-line package description added to the package metadata.
- Publishing: removed the outdated v0.6.1 recovery path from the publish workflow (releases are
  published only by pushing a version tag) and corrected the release instructions.
- Publishing: the publish workflow now runs ruff, mypy and the whole test suite on the tagged
  commit and publishes only if they pass (before, a tag on a commit that had never passed CI
  would have been published).
- README: screenshots of the real desktop application (`docs/images/`) in the GUI, charts,
  cleaning and quality sections.

### Behaviour changes to be aware of

- Operations that change nothing are now `skipped`, not `success`, in the history and the
  cleaning log.
- Exports protect formula-like text by default (`protect_formulas=False` restores the old output).
- `clean(plan)` raises `ColumnNotFoundError` or `CleaningError` before running when an approved
  operation names a missing column or has invalid parameters; previously it ran the plan and
  recorded that operation as failed. Running `execute_plan` directly still records failures.

## 0.6.2

Release date: 11 December 2026.

### One installation for the library and the desktop GUI

- `pip install baba` now installs the complete Python library **and** the desktop GUI. The
  `gui` and `all` extras were removed; `pip install "baba[gui]"` still installs Baba but pip
  warns that the extra no longer exists.
- New primary GUI command **`baba`**, with **`python -m baba`** as the alternative. `baba-gui`
  is kept as an alias; all three call the same `baba.gui.main:main`.
- `python -m baba.gui` was removed; use `python -m baba` instead.
- On Linux without a graphical display, the GUI command now exits with an explanatory message
  instead of letting Qt abort the process. The Python library is unaffected.

### Smaller installation

- The GUI depends on **`PySide6-Essentials`** instead of the full `PySide6` package. Baba uses
  only QtCore, QtGui, QtWidgets and QtSvg, which are all in Essentials; the full package also
  pulled in the Qt Addons, WebEngine and Pdf wheels, which Baba never used.
- **SciPy is no longer a dependency.** Bias-corrected skewness and excess kurtosis are now
  computed with NumPy using the same formulas and arithmetic as
  `scipy.stats.skew(bias=False)` and `scipy.stats.kurtosis(fisher=True, bias=False)`
  (identical to within 4.2e-14 relative difference across 217 test samples; regression tests
  pin SciPy reference values). Spearman correlation already used pandas. SciPy remains in the
  `dev` extra as a test reference only.

### Faster import

- `import baba` no longer imports Matplotlib; it is loaded the first time a chart or HTML report
  is created. `import baba` still never imports Qt.

## 0.6.1 — first public release

Release date: 11 December 2026.

0.6.1 is the first version of Baba published on PyPI. Everything below, including the
sections describing earlier development work, is part of this release. Earlier version
numbers (0.5.0b1, 0.5.0) were internal development builds that were never published.

### Reliability and performance (public-release audit)

- **Cleaning history always matches the data.** An unexpected error inside a cleaning
  operation (any exception, not only the expected ones) is now recorded as a failed
  operation and the plan continues; previously it aborted `clean()` after earlier operations
  had already been added to the history, so the history described changes that were not
  applied. Records are now added to the history only after the whole plan has run, and an
  error raised by a post-condition check is reported as a warning instead of aborting.
- **Exports never overwrite the source through a link.** The source-file guard now also
  recognises the same file reached through a hard or symbolic link.
- **Exported files get normal permissions** on Linux and macOS (previously owner-only,
  because of the temporary file used for atomic writes).
- **Faster text cleaning.** Trimming, blank-to-missing, invisible-character removal, case
  standardisation, category mapping and placeholder replacement apply their change once per
  distinct value instead of once per cell, which makes cleaning of large text columns much
  faster.
- The README documents measured performance and the in-memory processing model.
- New tests: regression tests for each fix above, every Python example in the README is
  executed, and the README is checked for absolute links and pre-release wording.

### Licence, About page and title bar

- **Licence changed from MIT to the GNU General Public License v3.0** (`GPL-3.0-only`): the
  complete GPL-3.0 text is in `LICENSE`, declared in `pyproject.toml`, installed with the
  wheel and sdist, and stated in the README and the GUI.
- Full official tagline **"Make Data Trustworthy, Understand. Clean. Analyze."**
  (`baba._brand.FULL_TAGLINE`) on the About page and in the README.
- New **About** page (last item in the sidebar) with Product, Company, Authors and
  Licences cards. All values come from the new `baba._about` module: version (from
  `baba._version`), release dates, Falcon Informatics website,
  LinkedIn and email links, the six authors and the licence. The About page states the
  initial release and last update as 11 December 2026.
- The official Falcon Informatics logo is packaged as `baba/assets/falcon-informatics-logo.png`;
  the About page shows a text placeholder if it is missing.
- Windows: a custom 44 px title bar (light grey gloss, app icon, `Baba <version> - Make Data
  Trustworthy.`, minimise/maximise/close) replaces the thin native caption. Native resize
  borders, dragging, Aero Snap, double-click maximise and the system menu are kept. Other
  platforms keep their native title bar.
- The "Workflow" caption was removed from the sidebar; the sidebar footer reads
  "v<version> · Falcon Informatics" and the brand plate sits at the bottom of the sidebar.
- Charts: histograms, frequency bars and scatter points use sky-to-navy brand shades by value.

### Release-readiness changes (brand, palette, audit fixes)

#### Brand
- New official tagline **"Make Data Trustworthy."**, with "Understand. Clean. Analyze." as
  a secondary line, in the README, the GUI sidebar and window title, the HTML report header and
  footer, and the package description.
- The official logo and icon are used unchanged in their original dark navy-purple artwork
  (`#0F013C`). The supplied artwork is kept in `branding/source/`; `branding/exported/` holds the
  vector traces (checked against the artwork: 98.8% pixel overlap for the logo, 99.6% for the
  icon) and transparent PNG exports. The previous recoloured white logo and the blue
  rounded-square app icon were removed.
- New palette: deep navy `#012050`, classic blue `#105FB6`, pale sky blue `#B1D6F0`, cool light
  grey `#DFE2E8` and burnt orange `#D14726`, replacing the cyan/`#0082FB` theme.
- New `baba.theme` module: the single source of every colour. The Qt stylesheet is now a
  template filled from these tokens, and the charts and the HTML report read the same tokens.
  Every text/background pair meets WCAG AA contrast (tested).

#### GUI
- Navy sidebar with the logo on a white plate, tagline, a "Workflow" caption, short page names,
  and keyboard-focusable navigation. Pages have a header with title and description.
- Import: a compact "Open a file" button instead of a large drop box; a file can still be dropped anywhere on the page; Ctrl+O, tooltips
  for the CSV options, and a coloured status line (success, warning for import notes, error).
- Overview: missing, duplicate and empty-row/column cards are edged in orange when non-zero;
  the missing-value chart is built in the background worker instead of copying the dataset on
  the GUI thread.
- Explorer: shaded missing cells with a "Missing value" tooltip; column headers show the dtype.
- EDA: the column detail is a readable summary (statistics, frequent values, findings) instead
  of raw JSON. Derived tables no longer shade empty statistic cells as if they were missing data.
- Quality: the table shows severity, issue, columns, affected count, recommended correction and
  whether approval is needed; the detail pane shows the description and proposed operation.
- Cleaning, Validation and Export: success/warning/error status lines; the approval-required
  section is marked with an orange edge; the reset button is styled as a destructive action; an
  empty-state message when no safe operations are pending.
- Numbers are right-aligned in tables; combo boxes, spin boxes and check boxes have proper
  arrow and tick icons (they had none when styled).
- Fixed: tables placed directly in a tab used the grey page background instead of white.

#### HTML report
- White header with the original logo, tagline and subline, navy navigation bar and top rule,
  brand colours throughout, print stylesheet (navigation hidden, tables not clipped).
- Fixed: sticky table headers were offset 36px inside their scroll box and covered the first
  data row of every table.

#### Backend fixes
- Values close to the float64 limit (e.g. 1e308) no longer emit overflow warnings or produce
  `nan`/`inf` results: statistics that overflow are left empty with a note, outlier detection
  reports "not applicable" with the reason, correlation excludes the column with the reason, and
  histograms/box plots show a message instead of raising `ValueError`.
- "Numbers stored as text" no longer proposes a numeric conversion when values have leading
  zeros (ZIP codes, account numbers); the finding is reported as review-only.
- `impute_mean`/`impute_median` on an integer column without missing values no longer converts
  it to float.
- `validate()` reuses the engine's cached column types instead of inferring them again (about
  40% faster on 200k rows).

#### Tests and tooling
- New tests: brand palette, tagline, packaged assets and proportions, theme-only colours,
  stylesheet template, contrast, chart palette, report branding and offline use, every backend
  fix above, and GUI resources, tones and page presentation.
- The GUI smoke test now runs `python -m baba.gui --smoke-test` in a subprocess; running it
  in-process stopped the Qt thread pool for later GUI tests.

### Initial feature set

The repository previously contained only a placeholder README; everything below is new. (Development builds before this release were numbered 0.5.0b1 and were never published.)

#### Added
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

#### Audit fixes (subject-matter review before release)
- Numbers written with a decimal comma (`1,50`, `1.234,50`, common in semicolon-separated European CSVs) are now recognised and converted correctly; `convert_type` gains `decimal_separator`. A lone `1,500` is still read as one thousand five hundred.
- Columns holding one value plus blanks (e.g. a coupon code that is either present or empty) are now reported as possible flags and are never proposed for removal; only truly constant columns are. Blank cells from fully empty rows no longer affect this.
- "Numbers stored as text" now calls out values with leading zeros, which are usually codes.
- Validation reports the missing percentage to two decimals; the cleaning page gives the plan tables more room; font-glyph warnings from charts with non-Latin labels are silenced.
- Added `LICENSE` and licence metadata. *(Historical: this development build was MIT
  licensed. Baba 0.6.1, the first public release, is licensed under GPL-3.0-only; see
  "Licence, About page and title bar" above.)*

#### Design
- New desktop theme: classic cyan / ocean blue with pastel tints. Branded gradient sidebar with pill navigation, page subtitles, tinted summary cards with soft shadows, framed charts, rounded inputs and tables, underline tabs, slim scrollbars, gradient primary buttons and progress bar; Segoe UI throughout.
- Charts use a muted, cyan-led palette (cyan, amber, indigo, jade, violet, rose), validated for colour-vision deficiency in a fixed order and assigned by role: each chart type has its own hue, each column type keeps one colour everywhere, missing values are coloured low/moderate/high with a legend, and correlations run teal-blue → grey → rose. Theming is applied per figure, so library users' global Matplotlib settings are untouched.
- The HTML report uses the same colours.

#### Branding
- Official Baba logo and icon (traced to crisp vector SVG) with the tagline "Understand. Clean. Analyze.": in the GUI sidebar, as the window/taskbar icon, in the HTML report header (inlined, so the report stays a single offline file) and at the top of the README. Brand assets live in `baba.assets` so the report can use them without the GUI extra.

#### Release readiness
- Removed unused code: the `categorical_max_ratio` setting (it had no effect), and unused constants, helpers and GUI attributes.
- Package metadata: tagline in the description, more keywords and classifiers, Homepage/Issues/Changelog links; README links are absolute so they work on PyPI.
- Source distribution now includes the tests, examples, docs and changelog (`MANIFEST.in`).
- GitHub Actions CI: lint, type checks, tests on Python 3.10–3.13 on Linux and Windows, and a packaging check (`twine check --strict`, core install without PySide6).

#### Notes
- Seaborn from the original stack plan is not used: all charts are drawn with Matplotlib's object-oriented API so they can be built off the GUI thread without `pyplot` global state; this removes a dependency without losing any chart type.
