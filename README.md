<p align="center">
  <br>
  <img src="https://raw.githubusercontent.com/falconinformatics/baba/main/branding/exported/baba-logo.png" alt="Baba" width="600">
  <br>
</p>

<p align="center"><strong>Make Data Trustworthy, Understand. Clean. Analyze.</strong></p>

<p align="center"><strong>Baba — Falcon Informatics</strong> &nbsp;·&nbsp; <a href="https://github.com/falconinformatics/baba">Source: github.com/falconinformatics/baba</a> &nbsp;·&nbsp; <a href="https://pypi.org/project/baba/">PyPI: baba</a></p>

---

> **Which Baba is this?** This is the data understanding, quality and preparation package developed by [Falcon Informatics](https://falconinformatics.com/), installed with `pip install baba` and maintained at [github.com/falconinformatics/baba](https://github.com/falconinformatics/baba). It is not related to other projects or packages that happen to have a similar name.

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

**Local processing.** Baba processes data on your computer. The library makes no network calls, sends no telemetry and never modifies your source file. HTML reports are single files with embedded charts and no external resources. The only network-related action in the desktop interface is opening the company website, LinkedIn or email links on the About page in your browser or mail client, and only when you click them. The next section gives the details.

## Local processing and privacy

Everything below describes what Baba actually does; each statement is checked by the project's tests or by reading the code.

| Question | Answer |
|---|---|
| Where are files processed? | On your computer, in the Python process that runs Baba (or the desktop application). |
| Are files uploaded or transmitted? | No. Baba has no networking code: it does not import any network library, makes no requests and sends nothing anywhere. |
| Is a database or cloud storage involved? | No. Datasets are held in memory while Baba runs; nothing is stored in a database, a cloud service or an application cache. Closing the program releases the data. |
| Telemetry, analytics, update checks or licence checks? | None. |
| Is the original file modified? | No. The source file is opened read-only, the original data is kept separately from the working copy, and exports refuse to overwrite the source file (also through a link). |
| Where are exported files written? | Only where you tell Baba to: the path you pass to `export()`, `export_cleaning_log()` and `generate_report()` (the defaults `cleaning_log.csv` and `eda_report.html` are in the current working directory), or the file or folder you choose in the desktop file dialogs. Each file is first written to a temporary file named `.baba-*` in the same folder and then moved into place; a failed export removes it and leaves no partial file. |
| Anything else written to disk? | Matplotlib, which Baba uses for charts, keeps its own font cache in your user cache folder. Baba itself writes nothing else. |
| What do the outputs contain? | **Exported CSV and XLSX files contain your data. HTML reports contain original values from the dataset** (value examples, most frequent values, category tables), so treat a report with the same care as the data itself, and do not publish or share it if the data is personal or confidential. Cleaning logs contain operation names, columns, counts and the parameters you set (for example a fill value or a category mapping) but not dataset cells. |
| What about logs and error messages? | Baba does not write log files and does not use Python's `logging`. Its own error messages name columns, counts and file paths only; messages raised by pandas, NumPy or openpyxl can quote a value, so Baba replaces anything in quotes and shortens those messages before it stores them in the cleaning history (a best-effort measure). |

**Python library and desktop application.** The processing engine (`baba.BABA`) is the same in both and is local only, as described above. The only actions the desktop application adds are the ones you start yourself: choosing files in the open and save dialogs, and clicking one of the website, LinkedIn or email links on the About page, which your operating system opens in your default browser or mail client.

Spreadsheet programs can run text that starts with `=`, `+`, `-` or `@` as a formula. Baba neutralises such text in CSV and XLSX exports by default; see [Export behaviour](https://github.com/falconinformatics/baba#export-behaviour). Report security problems privately as described in the [security policy](https://github.com/falconinformatics/baba/blob/main/SECURITY.md).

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
| **Operating systems** | Tested on Windows (64-bit) and Linux (64-bit). |
| **Continuous integration** | The [CI workflow](https://github.com/falconinformatics/baba/actions/workflows/ci.yml) runs linting (ruff), type checking (mypy) and the full test suite on every supported Python version on Windows and Linux. A separate job installs the oldest supported version of every dependency (see below) and runs the whole suite against it. It also builds the wheel and sdist, validates them with `twine check --strict`, installs each one into a clean environment with a plain `pip install` and starts the desktop interface with the `baba` command. |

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
| pandas | 2.2 | data handling, Pearson and Spearman correlation |
| NumPy | 1.26 | numeric computation, skewness and kurtosis |
| openpyxl | 3.1 | reading and writing Excel workbooks |
| Matplotlib | 3.8.1 | charts in the Python API, the desktop GUI and the HTML report |
| PySide6-Essentials | 6.6 | desktop interface (QtCore, QtGui, QtWidgets and QtSvg) |

Baba depends on `PySide6-Essentials`, not the full `PySide6` package, because it uses only the essential Qt modules. If the full `PySide6` package is already installed, Baba uses it.

The minimum versions are tested: the CI runs the complete test suite against exactly these versions (pandas 2.2.0, NumPy 1.26.0, openpyxl 3.1.0, Matplotlib 3.8.1, PySide6-Essentials 6.6.0) on Python 3.10, as well as against the newest releases.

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

<p align="center">
  <img src="https://raw.githubusercontent.com/falconinformatics/baba/main/docs/images/baba-main.png" alt="The Baba desktop application after loading a CSV file" width="860"><br>
  <sub>The Import page after opening a CSV file. Screenshot of Baba 0.6.9 on Windows, using the synthetic customer data from the <code>examples</code> folder.</sub>
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/falconinformatics/baba/main/docs/images/baba-data-preview.png" alt="The Data explorer page showing a paged table with shaded missing values" width="860"><br>
  <sub>Explorer: a paged, searchable table of the working data with missing values shaded.</sub>
</p>

### Command line

Baba's command-line interface starts the desktop application. It has no analysis sub-commands: use the Python API for scripted work.

| Command | What it does |
|---|---|
| `baba` | Starts the desktop GUI. |
| `baba data.csv` | Starts the GUI and opens `data.csv` (or an `.xlsx` file) on start-up. |
| `baba --version` | Prints the version, for example `baba 0.6.9`, and exits without starting the GUI. |
| `baba --smoke-test` | Starts the GUI, checks that every page initialises, prints a one-line result and exits (used by installation checks). |
| `baba --help` | Lists the options. |
| `python -m baba ...` | The same as `baba ...`. |
| `baba-gui ...` | The same as `baba ...` (the name used by earlier releases). |

Exit codes: `0` success, `2` when the GUI cannot start (Qt is missing or there is no graphical display).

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

#### Loading options

Options are keyword arguments of `BABA(...)` (they are passed to the reader). An option that does not apply to the file type raises `DataLoadError`.

| Option | Applies to | Values (default) | Meaning |
|---|---|---|---|
| `encoding` | CSV | a Python codec name (detected) | Text encoding. When omitted Baba detects a byte-order mark, UTF-16 without one, UTF-8, then Windows-1252, with Latin-1 as the last fallback, and records a fallback in `source_info.warnings`. For any other encoding (for example Shift-JIS or GBK) pass `encoding=`. An unknown name raises `DataLoadError`. A file with many control bytes that is not UTF-16 is treated as binary and refused unless you pass `encoding=`; a few stray NUL bytes only produce a warning. |
| `delimiter` | CSV | a one-character string (sniffed) | Field separator: comma, semicolon, tab or pipe are detected from the first lines. A first line such as `sep=;` (written by Excel) sets the delimiter and is not loaded as data. |
| `header` | CSV | `"auto"` (default), `"first_row"`, `"none"` | `"auto"` treats the first row as data only when every value in it is numeric; `"first_row"` always uses it as the header; `"none"` names the columns `column_1`, `column_2`, … Blank and duplicate headers are repaired (`unnamed_<position>`, `name_2`). |
| `na_values` | CSV, XLSX | list of strings (none) | Extra text to read as missing, in addition to pandas' defaults. |
| `keep_default_na` | CSV, XLSX | `True` (default) | Set to `False` to read only `na_values` as missing. |
| `nrows` | CSV, XLSX | integer (all rows) | Read only the first rows. |
| `on_bad_lines` | CSV | `"error"` (default) or `"skip"` | `"error"` refuses a malformed row with `DataLoadError`. `"skip"` drops malformed rows and reports how many, with their file line numbers, in `source_info.skipped_lines` and `source_info.warnings`. |
| `sheet` | XLSX | name or position (the first visible sheet) | The worksheet to load. |

Hidden worksheets are never loaded by default: the first *visible* sheet is used and a warning names the hidden ones. Select a hidden sheet by name or position to load it deliberately (the warning says it was hidden). If every sheet is hidden you must choose one. `list_sheets("book.xlsx")` lists all sheets, `list_sheets("book.xlsx", include_hidden=False)` only the visible ones and `baba.io.sheet_states("book.xlsx")` shows each sheet's state.

```python
from baba import BABA, DataLoadError, list_sheets

b = BABA("customers.csv", header="first_row", na_values=["?", "n/a"], nrows=20)
print(b.shape, b.source_info.delimiter, b.source_info.encoding)

print(list_sheets("sales.xlsx", include_hidden=False))
try:
    BABA("sales.xlsx", sheet="no such sheet")
except DataLoadError as error:
    print(error)  # names the sheets that do exist
```

Baba reads `.csv`, `.tsv`, `.txt`, `.xlsx` and `.xlsm` files. Workbooks are checked before they are read: an XLSX file is a ZIP archive, so one that claims to unpack to more than 4 GB, to contain more than 10,000 parts, or to hold a part compressed more than 250 times (the signature of a "ZIP bomb") is refused with `DataLoadError`. These limits are far above real workbooks and exist only to protect your computer; export very large data to CSV instead. Damaged, truncated, password-protected and old `.xls` files raise `DataLoadError`, and files or sheets without data raise `EmptyDatasetError`.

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

### Charts

`plot(kind, column=None, *, y=None, method="pearson", which="current")` returns a Matplotlib `Figure`.

| `kind` | Needs | Shows |
|---|---|---|
| `"histogram"` | `column` (numeric) | Distribution of the finite values; missing and infinite values are excluded and counted in the chart. A constant column is drawn as one bar. |
| `"boxplot"` | `column` (numeric) | Box plot with whiskers at the IQR fences; outliers are drawn as points. |
| `"bar"` | `column` | Frequency of the most common values (`config.top_categories`). |
| `"scatter"` | `column` (x) and `y` | Two numeric columns, rows where both are finite; sampled above `config.scatter_sample_size` points. |
| `"correlation"` | nothing; `method="pearson"` or `"spearman"` | Annotated heatmap of the numeric columns (at most `config.max_heatmap_columns`). |
| `"missing"` | nothing | Missing percentage per column for the columns that have gaps (at most `config.max_plot_columns`). |
| `"missing_matrix"` | nothing | Which cells are missing (rows sampled above 1,000). |

A single record, a constant column, an all-missing column or a pair of columns with no complete rows give a figure with an explanatory message or a minimal chart, never an error. A missing column raises `ColumnNotFoundError` and an unknown `kind` raises `ConfigurationError`.

```python
import pandas as pd

from baba import BABA

small = BABA(data=pd.DataFrame({"x": [1.0, 2.0, 4.0, 8.0], "y": [2.0, 3.0, 5.0, 9.0]}))
for kind in ("histogram", "boxplot", "bar"):
    small.plot(kind, "x").savefig(f"x_{kind}.png")
small.plot("scatter", "x", y="y").savefig("scatter.png")
small.plot("correlation", method="spearman").savefig("correlation.png")
small.plot("missing").savefig("missing.png")
small.plot("missing_matrix").savefig("missing_matrix.png")
```

<p align="center">
  <img src="https://raw.githubusercontent.com/falconinformatics/baba/main/docs/images/baba-visualization.png" alt="The EDA page showing a histogram of a numeric column with its statistics" width="860"><br>
  <sub>The same charts in the desktop application: EDA, Column detail, histogram of one numeric column.</sub>
</p>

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

### Configuration

`BABAConfig` is a frozen dataclass; every field has a default, and every value is checked when the object is created. Invalid values raise `ConfigurationError` (a `BABAError` and a `ValueError`) that names every field at fault, and `BABA(..., config=...)` accepts only a `BABAConfig` (or `None` for the defaults). The configuration also reaches the cleaning operations that use thresholds: when a plan runs through `BABA.clean()`, `treat_outliers` uses the engine's `iqr_multiplier`, `zscore_threshold` and `min_obs_outliers`, and `parse_dates` uses its `date_text_threshold`, so treatment matches what the outlier and quality reports show. (Before 0.6.9 those two operations always used the default values. If you call `execute_plan()` yourself, pass `config=` to get the same behaviour.)

| Field | Default | Valid values | Meaning |
|---|---|---|---|
| `numeric_text_threshold` | `0.95` | above 0, up to 1 | Share of non-missing text values that must parse as numbers before a column is flagged "numeric stored as text". |
| `date_text_threshold` | `0.9` | above 0, up to 1 | The same for dates stored as text. |
| `categorical_max_distinct` | `50` | 1 or more | A text column with more distinct values than this, and a distinct ratio of at least `high_cardinality_ratio`, is high-cardinality. |
| `high_cardinality_ratio` | `0.9` | above 0, up to 1 | Distinct-to-non-missing ratio at which a text column counts as high-cardinality. |
| `min_obs_mean` | `1` | 1 or more | Fewest observations for which a mean is reported. |
| `min_obs_std` | `2` | 2 or more | Fewest for standard deviation and variance. |
| `min_obs_skew` | `3` | 3 or more | Fewest for skewness. |
| `min_obs_kurtosis` | `4` | 4 or more | Fewest for kurtosis. |
| `min_obs_correlation` | `3` | 2 or more | Fewest finite values for a column to enter the correlation matrix. |
| `min_obs_outliers` | `10` | 1 or more | Fewest finite values for outlier bounds to be computed. |
| `iqr_multiplier` | `1.5` | above 0 | IQR outlier fences are Q1 − k·IQR and Q3 + k·IQR. |
| `zscore_threshold` | `3.0` | above 0 | Z-score outliers lie more than this many standard deviations from the mean. |
| `max_outlier_indexes` | `100` | 0 or more | Row indexes listed per column in the outlier report. |
| `high_missing_threshold` | `50.0` | above 0, up to 100 (percent) | Missingness at or above this is "high" (quality finding, profile flag, chart colour). |
| `moderate_missing_threshold` | `30.0` | above 0, up to 100, not above the high threshold | Missingness at or above this is "moderate". |
| `identifier_min_rows` | `10` | 1 or more | Fewest non-missing rows before a column can be flagged a potential identifier. |
| `missing_pattern_min_columns` | `2` | 2 or more | Fewest columns that must share a missing pattern for it to be reported. |
| `top_categories` | `20` | 1 or more | Categories listed in frequency summaries and bar charts. |
| `max_frequency_table` | `1000` | 1 or more | Most distinct values for which a text column is checked for inconsistent spellings. |
| `max_plot_columns` | `30` | 1 or more | Most columns drawn in report charts and the missing-value chart. |
| `max_heatmap_columns` | `40` | 1 or more | Most columns in the correlation heatmap. |
| `scatter_sample_size` | `5000` | 1 or more | Scatter plots sample this many points when there are more. |
| `histogram_max_bins` | `50` | 1 or more | Most bins in a histogram. |
| `random_seed` | `0` | 0 or more | Seed for every sample Baba draws, so results are repeatable. |
| `strong_correlation` | `0.7` | above 0, up to 1 | A correlation of at least this size (in absolute value) is listed as strong. |
| `extra` | `{}` | a dict | Free space for your own notes; Baba does not read it. |

```python
import pandas as pd

from baba import BABA, BABAConfig, ConfigurationError

config = BABAConfig(high_missing_threshold=40, top_categories=10, random_seed=7)
tuned = BABA(data=pd.DataFrame({"a": [1.0, None, 3.0, 4.0]}), config=config)

try:
    BABAConfig(iqr_multiplier=-1, top_categories=0)
except ConfigurationError as error:
    print(error)  # lists both problems
```

Two cleaning operations, `treat_outliers` and `parse_dates`, use the default thresholds (IQR multiplier 1.5, z-score 3.0, date threshold 0.9) rather than the configuration, because operations receive no configuration object.

## Cleaning safety and approval model

- **The original is protected.** Baba keeps the data as loaded separately from the working copy and records a SHA-256 fingerprint of it. Validation reports if the original has changed.
- **Safe operations only by default.** `clean()` without a plan runs only the six safe operations (invisible characters, whitespace trimming, blank text to missing, empty columns, empty rows, exact duplicates).
- **Explicit approval for everything else.** Approval-required operations in a plan are skipped unless approved, and running one directly without approval raises `ApprovalRequiredError`.
- **Atomic operations.** Each operation works on a copy. If it fails, the data stays exactly as it was before that operation, the failure is recorded, and the remaining operations continue (or stop, with `stop_on_error=True`).
- **A complete audit trail.** Every executed operation is recorded with its parameters, affected rows and cells, timing and a post-condition check. The history only ever describes changes that were actually applied.
- **Your files are safe.** Exports never overwrite the source file (also through a link), and are written to a temporary file first, so a failed write never leaves a truncated output.
- **The whole plan is checked first.** `clean(plan)` validates every approved operation before running any: unknown parameter names, values outside an operation's allowed choices, missing required parameters and column names that are not in the data raise `CleaningError` or `ColumnNotFoundError`, and nothing is changed. Operations that are not approved are not checked until you approve them.
- **Three outcomes, never a false success.** Each executed operation is recorded as `success` (it changed the data), `skipped` (it ran cleanly but found nothing to change, or had nothing it could apply to) or `failed` (it raised an error and the data is as it was). `CleaningResult.succeeded`, `.no_change` and `.failed` list them, `summary()` counts them (`succeeded`, `no_change`, `failed`, `skipped_unapproved`), and the validation report only warns about failed operations.

### Cleaning operations and their parameters

Add an operation with `plan.add(operation, columns, **parameters)`. "Safe" operations are pre-approved; the others need `plan.approve(op_id)` (or `approved=True`). Parameters are keyword arguments; the values in parentheses are the defaults.

| Operation | Approval | Columns | Parameters | What it does |
|---|---|---|---|---|
| `trim_whitespace` | safe | optional (text columns) | none | Removes leading and trailing whitespace. |
| `whitespace_to_missing` | safe | optional | none | Turns empty and whitespace-only text into missing values. |
| `normalize_unicode_spaces` | safe | optional | none | Removes zero-width characters, bidirectional and other format controls, soft hyphens, control characters (except tab and line breaks) and Unicode "tag" characters, and replaces no-break and other special spaces with plain spaces. |
| `drop_empty_rows` | safe | optional | none | Removes rows in which every value is missing. |
| `drop_empty_columns` | safe | optional | none | Removes columns in which every value is missing. |
| `drop_duplicates` | safe | none (whole rows) | none | Removes exact duplicate rows, keeping the first. |
| `drop_duplicates_by_keys` | approval | required | `keep` (`"first"`; `"first"` or `"last"`) | Removes rows that repeat the values of the key columns. |
| `drop_columns` | approval | required | none | Removes the columns (never all of them). |
| `drop_missing_rows` | approval | required | none | Removes rows with a missing value in the columns. |
| `impute_mean` | approval | required (numeric) | none | Fills missing values with the mean. |
| `impute_median` | approval | required (numeric) | none | Fills missing values with the median. |
| `impute_mode` | approval | required | none | Fills missing values with the most frequent value. |
| `fill_value` | approval | required | `value` (required) | Fills missing values with a value you choose. |
| `fill_missing_category` | approval | required (text) | `label` (`"Missing"`) | Fills missing text with a label. |
| `replace_with_missing` | approval | required | `values` (required list) | Turns placeholder values such as `"?"`, `-999` or `inf` into missing values. |
| `map_categories` | approval | required | `mapping` (required dict) | Replaces category values, for example `{"NY": "New York"}`. |
| `standardize_case` | approval | required (text) | `case` (`"lower"`; `"lower"`, `"upper"`, `"title"`, `"capitalize"`) | Converts text case. |
| `convert_type` | approval | required | `target` (required; `"numeric"`, `"integer"`, `"string"`, `"boolean"`, `"category"`), `errors` (`"raise"`; `"raise"` or `"coerce"`), `thousands_separator` (none), `decimal_separator` (`"."`) | Converts column types. With `errors="raise"` any value that cannot be converted fails the operation; `"coerce"` turns it into a missing value and warns. |
| `parse_dates` | approval | required | `format` (detected; for example `"%d/%m/%Y"`), `errors` (`"raise"`; `"raise"` or `"coerce"`) | Converts text to dates. An ambiguous day/month format is never guessed: pass `format`. |
| `treat_outliers` | approval | required (numeric) | `method` (`"iqr"`; `"iqr"` or `"zscore"`), `action` (`"clip"`; `"clip"`, `"set_missing"` or `"remove_rows"`) | Clips, blanks or removes values outside the bounds. |

```python
from baba import BABA, CleaningPlan

b = BABA("customers.csv")
plan = CleaningPlan()
plan.add("trim_whitespace", ["name"])  # safe: approved automatically
plan.add("standardize_case", ["city"], case="title").approve()
plan.add("parse_dates", ["joined"], format="%d/%m/%Y").approve()
plan.add("impute_median", ["age"], approved=True)
plan.add("drop_columns", ["name"])  # approval needed, not given: skipped

result = b.clean(plan)
print(result.summary())  # succeeded, no_change, failed, skipped_unapproved, ...
print([(r.operation, r.status) for r in result.records])
print(b.history.to_frame()[["operation", "status", "affected_cells"]])
```

<p align="center">
  <img src="https://raw.githubusercontent.com/falconinformatics/baba/main/docs/images/baba-cleaning.png" alt="The Data cleaning page with safe operations and operations that need approval" width="860"><br>
  <sub>Cleaning in the desktop application: safe operations are pre-selected, everything else waits for your approval.</sub>
</p>

## Export and reporting

| Output | Method | Notes |
|---|---|---|
| Cleaned data | `export("file.csv")` or `export("file.xlsx")` | UTF-8 CSV or XLSX; time zones are converted to UTC for Excel. |
| Cleaning log | `export_cleaning_log("log.csv")` | One row per operation: parameters, status, counts, verification. |
| HTML report | `generate_report("report.html")` | One file with embedded charts, no external resources; escapes all data. |
| Charts | `plot(kind, column)` | Returns a matplotlib `Figure`. |

### Export behaviour

`export(path, *, file_format=None, overwrite=True, protect_formulas=True)` writes the current data; the format comes from the extension (`.csv` or `.xlsx`) or `file_format`. `export_cleaning_log(path, *, overwrite=True, protect_formulas=True)` writes the history as CSV.

- **CSV** is UTF-8 with a header row and no index column. **XLSX** is a single sheet named `cleaned_data`; time zones are converted to UTC, and data larger than Excel's 1,048,576 rows or 16,384 columns raises `ExportError` (export to CSV).
- **Formula protection** (`protect_formulas=True`, the default). Spreadsheet programs run text that starts with `=`, `+`, `-` or `@` (or with a tab or carriage return, also after leading spaces or invisible characters) as a formula, which attackers can use to run commands or leak data from data files. Baba neutralises such *text* in values and column headers: in CSV it is written with a leading apostrophe (`'=1+1`); in XLSX the value is stored unchanged as a string with Excel's "quote prefix" style, so it can never be a formula. Numbers, including negative ones, dates and numbers written as text such as `"-5"`, are never changed. `ExportResult.warnings` reports how many cells were protected, without quoting them. Pass `protect_formulas=False` only for data you trust and want to keep byte-for-byte (a CSV written that way can run formulas when opened in Excel; in XLSX a text value starting with `=` is then stored as a formula).
- **Characters XLSX cannot store** (such as NUL and other control characters) raise `ExportError` without quoting the data; the "Remove invisible characters" cleaning operation removes them.

```python
import pandas as pd

from baba import BABA

b = BABA(data=pd.DataFrame({"note": ["=1+1", "@SUM(A1)", "plain"], "balance": [-5.5, -1, 2]}))
result = b.export("protected.csv")
print(result.warnings)  # 2 text cell(s) ... were protected
print(open("protected.csv", encoding="utf-8").read())  # '=1+1 and '@SUM(A1); -5.5 is unchanged
b.export("protected.xlsx")
b.export("trusted.csv", protect_formulas=False)  # writes the text exactly as it is
```

### Overwrite behaviour

- Exports **replace an existing output file** by default (`overwrite=True`); pass `overwrite=False` to raise `ExportError` instead of replacing it.
- Baba **never overwrites the dataset you loaded**, even under another spelling of its path or through a hard or symbolic link: `export` and `generate_report` raise `ExportError`.
- Writes are atomic: the output is built in a temporary file in the destination folder and moved into place only when complete, so an error or a power failure never leaves a truncated file, and the temporary file is removed.
- The destination folder must already exist; Baba does not create folders and writes only to the path you give.

### HTML reports

`generate_report(path="eda_report.html", *, title=None, include_charts=True, overwrite=True)` writes one self-contained HTML file and returns its path. It has thirteen numbered sections (overview, data types, profiling, statistics, missing values, duplicates, quality, visualizations, outliers, recommendations, cleaning performed, before/after, validation), embeds its charts as images and loads nothing from the internet. Column names, cell values, the title and every other piece of text taken from your data are HTML-escaped, so a dataset containing `<script>` tags, event handlers or SVG markup is shown as text and cannot run in the browser; the report contains no scripts at all. The report does contain original values from the dataset (see [Local processing and privacy](https://github.com/falconinformatics/baba#local-processing-and-privacy)).

## Detection rules and thresholds

The data quality checks run by `check_quality()` (and shown on the Quality page) use these rules. Thresholds written as `config.…` are [`BABAConfig`](https://github.com/falconinformatics/baba#configuration) fields.

| Finding | Rule | Severity |
|---|---|---|
| Duplicate rows | A row identical to an earlier row. | High from 10% of rows, otherwise medium |
| Empty rows / columns | Every value missing. | Low |
| Whitespace-only text | Text that is blank after trimming. | Medium |
| Leading/trailing whitespace | Text that changes when trimmed. | Low |
| Invisible characters | Zero-width and bidirectional characters, soft hyphens, control characters other than tab and line breaks, Unicode tag characters, and special spaces such as the no-break space. | Low |
| Inconsistent casing / representation | Text values that become the same after case, spacing and punctuation are ignored (only columns with at most `config.max_frequency_table` distinct values). There is no fuzzy matching. | Medium |
| Mixed types | A column holding numbers and text (or other mixes). | Medium |
| Numeric stored as text | At least `config.numeric_text_threshold` of the text values parse as numbers (decimal commas and thousands separators included). Leading zeros are reported as likely codes and never proposed for conversion. | Low or medium |
| Dates stored as text | At least `config.date_text_threshold` of the values match one explicit format of a fixed list (ISO dates and times, `dd/mm/yyyy`, `mm/dd/yyyy`, `dd-mm-yyyy`, `dd.mm.yyyy`, `yyyy/mm/dd`, and month-name formats such as `12 Mar 2024`). | Low |
| Ambiguous dates | Every value fits both `dd/mm` and `mm/dd` readings; Baba never chooses. | Medium |
| Invalid dates | Values that look like dates but do not parse. | Medium |
| Constant columns | The same value in every row. | Low |
| Potential identifiers | At least `config.identifier_min_rows` values, whole numbers or short text, unique per row (or an identifier-like name with 95% distinct values). Never proposed for imputation. | Info |
| High missingness | Missing share at or above `config.high_missing_threshold` (50%). | High |
| Moderate missingness | At or above `config.moderate_missing_threshold` (30%) but below the high threshold. | Medium |
| Placeholder values | Text such as `?`, `-`, `n/a`, `null`, `unknown`, `none`, `missing`, `#N/A`. | Medium |
| Sentinel codes | Numbers such as -999, 9999 or 999999 far outside the rest of the column (more than 3 IQR beyond the quartiles; at least 10 values). | Medium |
| Infinite values | `inf` or `-inf` in numeric data. | Medium |
| High-cardinality text | More than `config.categorical_max_distinct` distinct values and a distinct ratio of at least `config.high_cardinality_ratio`. | Info |
| Outliers (reported only) | IQR: outside Q1 − `config.iqr_multiplier`·IQR to Q3 + `config.iqr_multiplier`·IQR. Z-score: more than `config.zscore_threshold` standard deviations from the mean. Needs at least `config.min_obs_outliers` finite values, 3 distinct values and a non-zero spread. | — |

Findings that can be fixed without changing meaning (trimming, invisible characters, empty rows and columns, exact duplicates, blank text) are *safe*; everything else is proposed and needs your approval.

<p align="center">
  <img src="https://raw.githubusercontent.com/falconinformatics/baba/main/docs/images/baba-quality.png" alt="The Data quality page listing findings by severity with recommended corrections" width="860"><br>
  <sub>Quality: findings ranked by severity, with the recommended correction and whether it needs approval.</sub>
</p>

## Error handling and exceptions

Every error Baba raises on purpose is a `BABAError`. Messages name columns, counts and file paths, never cell values.

| Exception | Raised when |
|---|---|
| `BABAError` | Base class; also raised for invalid arguments such as passing both a path and `data=`. |
| `ConfigurationError` | A `BABAConfig` value or type is invalid, or an option such as `method`, `kind` or `which` is not one of the allowed values. Also a `ValueError`. |
| `DataLoadError` | A file is missing, unreadable, malformed (with `on_bad_lines="error"`), damaged, password-protected, refused by the XLSX safety limits, or a sheet or option is invalid. |
| `UnsupportedFormatError` | The file type is not supported (a `DataLoadError`). |
| `EmptyDatasetError` | The file, sheet or DataFrame has no rows or no columns (a `DataLoadError`). |
| `ColumnNotFoundError` | A requested column does not exist. Also a `KeyError`. |
| `CleaningError` | A cleaning operation or plan is invalid: unknown operation or parameter, a value outside the allowed choices, a missing required parameter, invalid plan JSON. |
| `OperationNotFoundError` | A plan has no operation with that id (a `CleaningError` and a `KeyError`). |
| `ApprovalRequiredError` | An operation that needs approval was run without it (a `CleaningError`). |
| `ExportError` | The output path is invalid, would overwrite the source dataset, already exists with `overwrite=False`, cannot be written, or the data cannot be stored in the format. |
| `GUIDependencyError` | The desktop GUI cannot start: Qt is missing or there is no display (also an `ImportError`). |

An operation that fails *while running* inside `clean()` does not raise: it is recorded with status `failed` and its error text in the history, the data stays as it was, and the remaining operations continue (or stop with `stop_on_error=True`).

```python
from baba import BABA, BABAError, ColumnNotFoundError, DataLoadError

try:
    BABA("does_not_exist.csv")
except DataLoadError as error:
    print("could not load:", error)

b = BABA("customers.csv")
try:
    b.plot("histogram", "no_such_column")
except ColumnNotFoundError as error:
    print(error.columns)
except BABAError as error:  # catches any error Baba raises on purpose
    print(error)
```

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

## Documentation and support

- [Documentation index](https://github.com/falconinformatics/baba/blob/main/docs/README.md)
- [Examples](https://github.com/falconinformatics/baba/tree/main/examples)
- [Changelog](https://github.com/falconinformatics/baba/blob/main/CHANGELOG.md)
- [Development guide](https://github.com/falconinformatics/baba/blob/main/docs/DEVELOPMENT.md)
- [Security policy](https://github.com/falconinformatics/baba/blob/main/SECURITY.md) (how to report a vulnerability)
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
