<p align="center">
  <img src="https://raw.githubusercontent.com/falconinformatics/baba/main/docs/assets/baba-logo.svg" alt="baba" width="360">
</p>

<p align="center"><strong>Understand. Clean. Analyze.</strong></p>

# BABA

**Automated exploratory data analysis, data profiling, data quality assessment and data cleaning for pandas — as a Python library and an optional desktop GUI.**

BABA 0.6.1 loads a CSV, XLSX or pandas DataFrame, tells you what is in it, finds quality problems, proposes cleaning operations with their reasoning and risks, applies the safe ones automatically, asks for your approval for everything else, validates the result against the original, and exports the cleaned data, a cleaning log and a self-contained HTML report.

Everything runs locally. BABA makes no network calls, sends no telemetry and uploads nothing.

## Key features

| Area | What you get |
|---|---|
| Import | CSV (encoding + delimiter detection, header detection, duplicate/blank header repair, malformed-row handling), XLSX (sheet listing and selection), DataFrames (copied, never modified) |
| Overview | rows, columns, type composition, missing cells & %, complete rows, duplicate rows, empty rows/columns, memory |
| Profiling | per-column type, missing, distinct/unique, mode, examples, constant & identifier detection; numeric stats (mean, median, mode, std, variance, min/max/range, Q1–Q3, IQR, skewness, kurtosis); bounded category frequencies; date ranges |
| Missing values | per-column counts, distribution, identical missing patterns, correlated missingness, type-aware treatment suggestions |
| Quality checks | duplicates, empty rows/columns, whitespace-only and padded text, invisible characters, inconsistent casing / representations / yes-no spellings, mixed types, numbers stored as text (incl. decimal commas), dates stored as text, invalid and ambiguous dates, constant columns, single-value flag columns, identifiers, high and moderate missingness, placeholder values (`?`, `unknown`, `-999`), infinite values, high-cardinality text |
| Correlation | Pearson and Spearman on compatible numeric columns, strong-pair listing |
| Outliers | IQR and z-score, with thresholds and row indexes — reported, never removed automatically |
| Charts | histograms, box plots, bar charts, correlation heatmaps, scatter plots, missing-value charts and matrix |
| Cleaning | 6 safe operations (applied automatically when you call `clean()`), 14 approval-required operations, editable/serialisable cleaning plans |
| Audit | every executed operation recorded with parameters, affected rows/cells, timing, warnings, verification |
| Validation | before/after metrics, row/column accounting, untouched-column integrity, original-data integrity, type-change and distribution-shift warnings |
| Output | cleaned CSV/XLSX, `cleaning_log.csv`, `eda_report.html` |

## Installation

```bash
pip install baba            # core library (no GUI dependencies)
pip install "baba[gui]"     # library + desktop GUI (PySide6)
pip install "baba[all]"     # everything supported
```

> BABA has not been published to PyPI yet. Until it is, install from a clone:
> `pip install .` / `pip install ".[gui]"`, or from a built wheel:
> `pip install "dist/baba-0.6.1-py3-none-any.whl[gui]"`.

Requires Python 3.10+. Core dependencies: pandas, NumPy, SciPy, openpyxl, Matplotlib.

## Python API

```python
from baba import BABA

baba = BABA("dataset.csv")  # or BABA("book.xlsx", sheet="Sheet1")

overview = baba.overview()  # DatasetOverview
profile = baba.profile()  # DatasetProfile (profile["age"].numeric.mean ...)
eda = baba.analyze()  # EDAResult: overview, profile, missing, correlations, outliers
missing = baba.missing_values()  # MissingValueReport
quality = baba.check_quality()  # QualityReport
plan = baba.suggest_cleaning()  # CleaningPlan (safe ops pre-approved)
result = baba.clean()  # runs the SAFE operations only
validation = baba.validate()  # ValidationReport (validation.passed)

baba.export("cleaned_dataset.csv")  # or .xlsx
baba.export_cleaning_log("cleaning_log.csv")
baba.generate_report("eda_report.html")
```

DataFrame input:

```python
import pandas as pd
from baba import BABA

df = pd.read_csv("dataset.csv")
baba = BABA(data=df)  # df itself is never modified

overview = baba.overview()
profile = baba.profile()
eda = baba.analyze()
```

Most results have `to_dict()` and tabular ones have `to_frame()`, e.g. `profile.to_frame()`, `quality.to_frame()`, `plan.to_frame()`, `validation.comparison`.

### Approving operations

```python
plan = baba.suggest_cleaning()
for op in plan:
    print(op.op_id, op.category, op.describe(), "|", op.risks)

first = plan.approval_operations[0]
plan.approve(first.op_id)  # approve a recommendation by its id
plan.add("impute_median", ["age"]).approve()  # add your own
plan.add("parse_dates", ["joined"], format="%d/%m/%Y").approve()

result = baba.clean(plan)  # runs approved operations in order; others are skipped
result.skipped  # operations that were not approved
baba.history.to_frame()  # full audit trail
baba.reset()  # back to the original data, history cleared
```

Charts are matplotlib `Figure` objects: `baba.plot("histogram", "age")`, `baba.plot("boxplot", "age")`, `baba.plot("bar", "city")`, `baba.plot("scatter", "age", y="income")`, `baba.plot("correlation", method="spearman")`, `baba.plot("missing")`.

Thresholds (missing-value levels, outlier multipliers, chart limits, minimum observations) are set with `BABA(..., config=BABAConfig(...))`.

## Desktop GUI

```bash
pip install "baba[gui]"
baba-gui                    # or: python -m baba.gui
baba-gui data.csv           # open a file on start-up
```

Pages: **Import** (browse or drag-and-drop, encoding/delimiter options, Excel sheet picker) → **Overview** (summary cards, type and missing charts) → **Data explorer** (paged table, search, column show/hide) → **EDA** (statistics, per-column detail and charts, missing values, correlation heatmaps, scatter plots, outliers) → **Data quality** → **Cleaning** (safe operations and approval-required operations in separate tables; choose methods, edit parameters, approve, run) → **Validation** (before/after, checks, type changes, warnings, history) → **Export** (CSV, XLSX, HTML report, cleaning log, or everything to a folder).

Long-running work runs in a background thread; the GUI calls the same `BABA` engine as the API and contains no analysis or cleaning logic of its own.

## Architecture

```
src/baba/
  engine.py         BABA – the single shared engine (API and GUI both use it)
  dataset.py        protected original + working copy, fingerprinting, search/paging helpers
  config.py         BABAConfig thresholds and limits
  _brand.py         name, tagline and access to the packaged logo/icon (assets/)
  exceptions.py     BABAError hierarchy
  io/               reader.py (CSV/XLSX/DataFrame), exporter.py (atomic CSV/XLSX/text writes)
  eda/              inference, overview, profiling, statistics, missing, correlation, outliers, visualization
  quality/          checks.py – structured QualityIssue findings
  cleaning/         base (registry), text, missing_values, duplicates, data_types, plan, recommendations, engine
  history/          OperationRecord / CleaningHistory audit trail
  validation/       before/after comparison and integrity checks
  reporting/        self-contained HTML report
  gui/              optional PySide6 front-end (pages, widgets, workers, resources)
```

`import baba` never imports PySide6.

## Cleaning behaviour

* **Safe (automatic on `clean()`):** remove invisible characters, trim whitespace, blank text → missing, drop fully empty columns, drop fully empty rows, drop exact duplicate rows (first kept).
* **Approval required:** mean/median/mode imputation, custom fill value, explicit "Missing" category, drop rows with missing values, case standardisation, category mapping, placeholder → missing, type conversion (numeric/integer/string/boolean/category), date parsing with an explicit format, duplicate removal by key columns, outlier treatment (clip / set missing / remove rows), column removal.
* The original dataset is never modified; every operation runs on a working copy and is atomic — a failing operation leaves the data as it was and is logged as `failed`.
* Conversions that could lose values (`convert_type`, `parse_dates`) refuse by default when values do not convert; pass `errors="coerce"` to accept them becoming missing (they are counted and reported).
* Ambiguous dates (e.g. `01/02/2023`) are never interpreted automatically; you must give the format.
* Outliers are only reported unless you approve a treatment.

## Supported formats

Input: `.csv`, `.tsv`, `.txt` (delimited), `.xlsx`, `.xlsm`, pandas DataFrames. Output: `.csv`, `.xlsx`, HTML report, CSV cleaning log. Legacy `.xls` is not supported (save as `.xlsx`).

## Known limitations

* Data is loaded fully into memory; very large files (several GB) need a machine with enough RAM. There is no chunked/streaming analysis yet.
* Type inference is conservative: numbers or dates stored as text are flagged, not converted, until you approve a conversion. Decimal commas (`1,50`) are recognised; a value like `1,500` on its own is treated as one thousand five hundred.
* Date detection uses a fixed list of common explicit formats; unusual formats need `parse_dates(format=...)`.
* XLSX export is limited to Excel's 1,048,576 rows × 16,384 columns; time zones are removed (converted to UTC) for Excel.
* Representation-inconsistency detection groups values that differ only in case, spacing or punctuation; it does not do fuzzy matching.
* Charts in the HTML report are limited to the first 30 columns of each type (configurable).

## Development

See [docs/DEVELOPMENT.md](https://github.com/falconinformatics/baba/blob/main/docs/DEVELOPMENT.md) and [CHANGELOG.md](https://github.com/falconinformatics/baba/blob/main/CHANGELOG.md). Examples live in [examples/](https://github.com/falconinformatics/baba/tree/main/examples).

## License

MIT — see [LICENSE](https://github.com/falconinformatics/baba/blob/main/LICENSE).
