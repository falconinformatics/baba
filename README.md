<p align="center">
  <br>
  <img src="https://raw.githubusercontent.com/falconinformatics/baba/main/branding/exported/baba-logo.png" alt="Baba" width="600">
  <br>
</p>

<p align="center"><strong>Make Data Trustworthy, Understand. Clean. Analyze.</strong></p>

---

Baba is a Python-based data understanding, quality assessment and preparation platform that combines a developer-friendly Python library with a desktop graphical interface. It takes a CSV file, an Excel workbook or a pandas DataFrame and helps you understand it, find what is wrong with it, fix it under your control and show exactly what changed.

Baba supports:

- automated exploratory data analysis (EDA);
- data profiling and statistical summaries;
- data quality assessment;
- controlled and auditable data cleaning;
- data validation with before/after comparisons;
- data visualization;
- data export and self-contained HTML reporting.

## Key capabilities

Baba brings together two complementary interfaces:

- **Python developer library**: programmatic access to dataset import, profiling, EDA, data quality checks, cleaning, validation and reporting.
- **Desktop application**: a graphical interface for exploring datasets, reviewing quality findings, approving cleaning operations and exporting results.

Both interfaces use the same underlying Baba processing engine, so the same input and the same approved operations produce identical results in either one.

## Technology and supported inputs

Baba reads CSV and other delimited text files (TSV, TXT), Excel workbooks (XLSX and XLSM) and pandas DataFrames. It is built on pandas, NumPy, openpyxl and Matplotlib; the desktop interface uses PySide6 (Qt for Python). One installation provides both the library and the desktop application.

**Local processing.** Baba processes data on your computer. The library makes no network calls, sends no telemetry and never modifies your source file. HTML reports are single files with embedded charts and no external resources. The only network-related action in the desktop interface is opening the company website, LinkedIn or email links on the About page in your browser or mail client, and only when you click them.

## Compatibility and project health

<p>
  <a href="https://github.com/falconinformatics/baba/actions/workflows/ci.yml"><img src="https://github.com/falconinformatics/baba/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status"></a>
  <a href="https://pypi.org/project/baba/"><img src="https://img.shields.io/pypi/v/baba?color=105FB6" alt="PyPI version"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-105FB6" alt="Python 3.10 | 3.11 | 3.12 | 3.13"></a>
  <a href="https://github.com/falconinformatics/baba/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0--only-012050" alt="License: GPL-3.0-only"></a>
</p>

| | |
|---|---|
| **Python** | 3.10, 3.11, 3.12 and 3.13 |
| **Operating systems** | Tested on Windows and Linux. Qt wheels are also published for macOS, but Baba is not tested on macOS. |
| **Continuous integration** | The [CI workflow](https://github.com/falconinformatics/baba/actions/workflows/ci.yml) runs linting (ruff), type checking (mypy) and the full test suite on every supported Python version on Windows and Linux. It also builds the wheel and sdist, validates them with `twine check --strict`, installs each one into a clean environment with a plain `pip install` and starts the desktop interface with the `baba` command. |

## Installation

```bash
pip install baba
```

This one command installs the complete Python library and the desktop application, with all their dependencies. There is no separate GUI installation step.

### Launch the desktop GUI

```bash
baba
```

The alternative is:

```bash
python -m baba
```

### Use the Python library

```python
import baba
from baba import BABA
```

`import baba` does not load Qt, and Matplotlib is loaded only when you create a chart or a report, so scripts and notebooks start quickly.

### Dependencies

| Package | Minimum version | Used for |
|---|---|---|
| pandas | 2.1 | data handling, Pearson and Spearman correlation |
| NumPy | 1.26 | numeric computation, skewness and kurtosis |
| openpyxl | 3.1 | reading and writing Excel workbooks |
| Matplotlib | 3.8 | charts in the Python API, the desktop GUI and the HTML report |
| PySide6-Essentials | 6.6 | desktop interface (QtCore, QtGui, QtWidgets and QtSvg) |

Baba depends on `PySide6-Essentials`, not the full `PySide6` package, because it uses only the essential Qt modules. If the full `PySide6` package is already installed, Baba uses it.

## Quick start

```python
import pandas as pd

from baba import BABA

df = pd.DataFrame(
    {
        "customer": [" Ann", "Bob", "Bob", "Cara ", None],
        "city": ["London", "london", "london", "Paris", "?"],
        "age": [34, 41, 41, None, 230],
    }
)

baba = BABA(data=df)  # df itself is never modified

print(baba.overview().summary_frame())
print(baba.check_quality().to_frame()[["severity", "title", "columns"]])

result = baba.clean()  # runs the safe operations only
print(result.summary())

print(baba.validate().passed)
baba.export("cleaned.csv")
baba.generate_report("report.html")
```

## Desktop GUI

The desktop application is part of the standard installation. Start it with:

```bash
baba
```

or with `python -m baba`. `baba data.csv` opens a file on start-up. The `baba-gui` command from earlier releases still works and starts the same application.

On Linux the GUI needs a graphical desktop session. Without a display (for example on a server or over SSH without X forwarding) the `baba` command exits with an explanatory message; the Python library works normally there.

### Workflow

1. **Import**: open a file (or drag one onto the page), choose the CSV encoding and delimiter, pick an Excel worksheet.
2. **Overview**: summary cards and charts for type composition and missing values.
3. **Explorer**: a paged table with search, column visibility, types and shaded missing values.
4. **EDA**: statistics, per-column detail and charts, missing values, correlation, scatter plots and outliers.
5. **Quality**: findings with severity, affected counts, recommended corrections and whether approval is needed.
6. **Cleaning**: safe and approval-required operations shown separately; choose methods, edit parameters, approve, run or reset.
7. **Validation**: before/after metrics, checks, type changes, warnings and the cleaning history.
8. **Export**: CSV, XLSX, HTML report, cleaning log, or everything to one folder.
9. **About**: version, release dates, company, authors and licence.

Long tasks run in a background thread, so the window stays responsive. On Windows the application uses its own title bar while keeping native resizing, snapping and window controls.

## Features

| Area | What you get |
|---|---|
| **Import** | CSV, TSV and TXT with encoding detection (BOM, UTF-8, Windows-1252, Latin-1 fallback), delimiter sniffing, header detection and repair of duplicate or blank headers. Malformed rows are refused by default, or skipped and counted on request. XLSX and XLSM with worksheet listing and selection. DataFrames are copied, never modified. |
| **Automated EDA** | One call (`analyze()`) runs the overview, profiling, missing-value analysis, Pearson and Spearman correlation and IQR and z-score outlier detection. Histograms, box plots, bar charts, correlation heatmaps, scatter plots and missing-value charts. |
| **Profiling** | A semantic type per column (numeric, categorical, boolean, date/time, mixed), missing, distinct and unique counts, modes and examples. Numeric columns add mean, median, standard deviation, variance, quartiles, IQR, skewness and kurtosis, each with a minimum sample size. |
| **Data quality** | Duplicates, empty rows and columns, whitespace-only and padded text, invisible characters, inconsistent casing and spellings, mixed types, numbers and dates stored as text (including decimal commas), ambiguous dates, constant columns, potential identifiers, high missingness, placeholder values (`?`, `unknown`, `-999`), infinite values and high-cardinality text. Each finding has a severity, affected counts and a recommended correction. |
| **Missing values** | Per-column counts and percentages, rows with missing values, identical missing patterns, correlated missingness and type-aware treatment suggestions. Identifiers are never proposed for imputation. |
| **Outliers** | IQR and z-score bounds with affected row indexes. Outliers are reported, never removed automatically. |
| **Cleaning** | 6 safe operations and 14 approval-required operations (imputation, fill values, category mapping, case standardisation, placeholder replacement, type conversion, date parsing, key-based de-duplication, outlier treatment, column removal and more). |
| **Validation** | Before/after metrics, row and column accounting against the cleaning history, untouched-column integrity, an original-data fingerprint, and warnings for type changes and distribution shifts. |
| **Reporting and export** | Cleaned data as CSV or XLSX, the cleaning log as CSV and a single-file HTML report that works offline and prints cleanly. Files are written atomically. |
| **Desktop GUI** | Eight workflow pages (Import, Overview, Explorer, EDA, Quality, Cleaning, Validation, Export) and an About page, calling the same engine as the Python API. |

## Python API

### Load data

```python
import pandas as pd

from baba import BABA, list_sheets

baba = BABA("customers.csv")  # encoding and delimiter are detected
baba = BABA("customers.csv", delimiter=",", encoding="utf-8")

list_sheets("sales.xlsx")  # ['2023', '2024']
baba = BABA("sales.xlsx", sheet="2024")  # the first sheet if omitted

df = pd.read_csv("customers.csv")
baba = BABA(data=df)  # df itself is never modified

baba.source_info.warnings  # what was adjusted while loading
```

### Explore and profile

```python
baba = BABA("customers.csv")

overview = baba.overview()  # rows, columns, types, completeness, duplicates, memory
profile = baba.profile()  # per-column profiles
profile["age"].numeric.median
profile.to_frame()  # one row per column

eda = baba.analyze()  # overview, profile, missing values, correlations, outliers
missing = baba.missing_values()
corr = baba.correlations("spearman")
outliers = baba.outliers("iqr")  # reported only; nothing is removed

fig = baba.plot("histogram", "age")  # a matplotlib Figure
fig.savefig("age.png")
```

### Check quality and clean

```python
quality = baba.check_quality()
quality.to_frame()  # one row per finding, with severity and recommendation

plan = baba.suggest_cleaning()  # safe operations come pre-approved
for op in plan:
    print(op.op_id, op.category, op.describe(), "|", op.risks)

result = baba.clean()  # runs the safe operations only
```

Approval-required operations run only after you approve them:

```python
plan = baba.suggest_cleaning()
if plan.approval_operations:
    plan.approve(plan.approval_operations[0].op_id)  # approve a recommendation
plan.add("impute_median", ["age"]).approve()  # add your own operation
plan.add("parse_dates", ["joined"], format="%d/%m/%Y").approve()

result = baba.clean(plan)  # approved operations run in order
result.summary()
baba.history.to_frame()  # the full audit trail
baba.reset()  # back to the data as loaded
```

### Validate, export and report

```python
validation = baba.validate()
validation.passed
validation.comparison  # before/after metrics

baba.export("cleaned_dataset.csv")  # or .xlsx
baba.export_cleaning_log("cleaning_log.csv")
baba.generate_report("eda_report.html")
```

Results provide `to_dict()`, and tabular results also provide `to_frame()`. Thresholds such as missing-value levels, outlier multipliers, minimum observations and chart limits are set with `BABA(..., config=BABAConfig(...))`.

## Cleaning safety and approval model

- **The original is protected.** Baba keeps the data as loaded separately from the working copy and records a SHA-256 fingerprint of it. Validation reports if the original has changed.
- **Safe operations only by default.** `clean()` without a plan runs only the six safe operations (invisible characters, whitespace trimming, blank text to missing, empty columns, empty rows, exact duplicates).
- **Explicit approval for everything else.** Approval-required operations in a plan are skipped unless approved, and running one directly without approval raises `ApprovalRequiredError`.
- **Atomic operations.** Each operation works on a copy. If it fails, the data stays exactly as it was before that operation, the failure is recorded, and the remaining operations continue (or stop, with `stop_on_error=True`).
- **A complete audit trail.** Every executed operation is recorded with its parameters, affected rows and cells, timing and a post-condition check. The history only ever describes changes that were actually applied.
- **Your files are safe.** Exports never overwrite the source file (also through a link), and are written to a temporary file first, so a failed write never leaves a truncated output.

## Export and reporting

| Output | Method | Notes |
|---|---|---|
| Cleaned data | `export("file.csv")` or `export("file.xlsx")` | UTF-8 CSV or XLSX; time zones are converted to UTC for Excel. |
| Cleaning log | `export_cleaning_log("log.csv")` | One row per operation: parameters, status, counts, verification. |
| HTML report | `generate_report("report.html")` | One file with embedded charts, no external resources; escapes all data. |
| Charts | `plot(kind, column)` | Returns a matplotlib `Figure`. |

## Performance

Baba loads and processes the whole dataset **in memory**; there is no chunked or streaming processing.

Indicative timings for a synthetic dataset of 10,100 rows and 20 columns (numeric, integer, categorical, date-as-text and identifier columns, 5% missing values, 1% duplicate rows), measured on a laptop with an Intel Core i3-1005G1 (2 cores, 4 threads) and 8 GB RAM, Windows 10, Python 3.12 and pandas 3.0:

| Operation | Time |
|---|---|
| Load CSV | 0.23 s |
| Full EDA (overview, profile, missing values, correlations, outliers) | 1.16 s |
| Quality checks | 0.16 s |
| Safe cleaning | 0.63 s |
| Validation | 0.79 s |
| HTML report | 8.42 s |
| Export CSV | 0.25 s |
| Export XLSX | 14.56 s |

The peak memory of the whole Python process during this run was 278 MiB, of which about 160 MiB is Python and the libraries themselves.

- Run time grows with the number of rows and columns. Report generation time depends mainly on the number of charted columns.
- XLSX export is much slower than CSV because openpyxl writes it cell by cell; prefer CSV for large datasets.
- Plan for several times the in-memory size of the data in RAM: Baba keeps the original and the working copy, and some analyses create temporary copies.

## Architecture

```
          Python API                        Desktop GUI
     from baba import BABA              baba / python -m baba
               \                                /
                \                              /
                 +--------  baba.BABA  -------+     one shared engine
                 |                            |
   io  ->  eda  ->  quality  ->  cleaning  ->  validation  ->  reporting / export
```

Both interfaces are included in the same standard installation. The GUI contains presentation code only. Every analysis, cleaning and export call goes through `baba.BABA`, so the same input and the same approved operations produce identical results in both interfaces (this is covered by a test).

```
src/baba/
  engine.py      the shared engine (the BABA class)
  io/            readers (CSV/XLSX/DataFrame) and atomic writers
  eda/           type inference, overview, profiling, statistics, missing values,
                 correlation, outliers, charts
  quality/       data quality checks
  cleaning/      operation registry, operations, plans, recommendations, executor
  history/       audit trail
  validation/    before/after comparison and integrity checks
  reporting/     self-contained HTML report
  theme.py       the colour palette shared by the GUI, the charts and the report
  assets/        official logos and icon
  gui/           PySide6 desktop front-end
```

## Known limitations

- Datasets are processed fully in memory; files of several gigabytes need a machine with enough RAM.
- Type inference is conservative: numbers and dates stored as text are flagged, not converted, until you approve a conversion. Numeric text with leading zeros (ZIP codes, account numbers) is never proposed for conversion.
- Date detection uses a fixed list of common explicit formats. Ambiguous day/month dates are never interpreted automatically.
- Inconsistent spellings are grouped by case, spacing and punctuation only; there is no fuzzy matching.
- XLSX export is limited to Excel's 1,048,576 rows and 16,384 columns, and is slow for large datasets.
- Legacy `.xls` workbooks are not supported; save them as `.xlsx`.
- The custom title bar is used on Windows only; other platforms keep their native title bar.

## Documentation and support

- [Documentation index](https://github.com/falconinformatics/baba/blob/main/docs/README.md)
- [Examples](https://github.com/falconinformatics/baba/tree/main/examples)
- [Changelog](https://github.com/falconinformatics/baba/blob/main/CHANGELOG.md)
- [Development guide](https://github.com/falconinformatics/baba/blob/main/docs/DEVELOPMENT.md)
- [Issue tracker](https://github.com/falconinformatics/baba/issues)
- [Source code](https://github.com/falconinformatics/baba)

## Authors and contributors

Baba is written by Zabiullah Khan, Syeda Zoya, Juveria Talha, Insiya Maryam, RajuKumar Allam and Sasi Kumar A.

Contributions are welcome: see the [development guide](https://github.com/falconinformatics/baba/blob/main/docs/DEVELOPMENT.md) for setup, the quality checks and the contribution rules.

## Licence

Baba is free software released under the [GNU General Public License v3.0 (GPL-3.0-only)](https://github.com/falconinformatics/baba/blob/main/LICENSE). See the [LICENSE](https://github.com/falconinformatics/baba/blob/main/LICENSE) file for the complete licence terms. The licence text is also installed with the package.

## About Falcon Informatics

Baba is developed and maintained by [Falcon Informatics](https://falconinformatics.com/).

- Website: [falconinformatics.com](https://falconinformatics.com/)
- LinkedIn: [linkedin.com/company/falconinformatics](https://www.linkedin.com/company/falconinformatics)
- Email: [info@falconinformatics.com](mailto:info@falconinformatics.com), [cs@falconinformatics.com](mailto:cs@falconinformatics.com)
