# Python API reference

Everything in BABA goes through one class, `baba.BABA`. This page lists its loading options, analysis methods, charts, configuration, export methods and exceptions. Cleaning plans, validation and new columns have their own pages: [Cleaning and validation](cleaning-and-validation.md) and [Feature engineering](feature-engineering.md). Docstrings are available too: `help(baba.BABA)`.

## Contents

- [Loading data](#loading-data)
- [Loading options](#loading-options)
- [Analysis methods](#analysis-methods)
- [Browsing the data](#browsing-the-data)
- [Quality score, keys and rules](#quality-score-keys-and-rules)
- [Results](#results)
- [Charts](#charts)
- [Configuration](#configuration)
- [Export and reports](#export-and-reports)
- [Exceptions](#exceptions)

## Loading data

```python
import pandas as pd

from baba import BABA, list_sheets

baba = BABA("customers.csv")  # encoding and delimiter are detected
baba = BABA("customers.csv", delimiter=",", encoding="utf-8")

list_sheets("sales.xlsx")  # ['2023', '2024']
baba = BABA("sales.xlsx", sheet="2024")  # the first visible sheet if omitted

df = pd.read_csv("customers.csv")
baba = BABA(data=df)  # df itself is never modified

print(baba.source_info.warnings)  # what was adjusted while loading
```

BABA reads `.csv`, `.tsv`, `.txt`, `.xlsx` and `.xlsm` files and pandas DataFrames. A DataFrame is copied; the caller's object is never changed. The whole dataset is held in memory (there is no chunked or streaming processing), and BABA keeps both the original and the working copy, so allow several times the data's in-memory size in RAM. Damaged, truncated, password-protected and old `.xls` files raise `DataLoadError`; files or sheets without data raise `EmptyDatasetError`. Workbooks are checked against ZIP-bomb limits before they are read (see [Security and privacy](security-and-privacy.md#file-reading)).

## Loading options

Options are keyword arguments of `BABA(...)`. An option that does not apply to the file type raises `DataLoadError`.

| Option | Applies to | Values (default) | Meaning |
|---|---|---|---|
| `encoding` | CSV | a Python codec name (detected) | Text encoding. When omitted, BABA detects a byte-order mark, UTF-16 without one, UTF-8, then Windows-1252, with Latin-1 as the last fallback, and records a fallback in `source_info.warnings`. For any other encoding (for example Shift-JIS or GBK) pass `encoding=`. An unknown name raises `DataLoadError`. A file with many control bytes that is not UTF-16 is treated as binary and refused unless you pass `encoding=`; a few stray NUL bytes only produce a warning. |
| `delimiter` | CSV | a one-character string (sniffed) | Field separator. Comma, semicolon, tab and pipe are detected from the first lines. A first line such as `sep=;` (written by Excel) sets the delimiter and is not loaded as data. |
| `header` | CSV | `"auto"` (default), `"first_row"`, `"none"` | `"auto"` treats the first row as data only when every value in it is numeric; `"first_row"` always uses it as the header; `"none"` names the columns `column_1`, `column_2`, … Blank and duplicate headers are repaired (`unnamed_<position>`, `name_2`). |
| `na_values` | CSV, XLSX | list of strings (none) | Extra text to read as missing, in addition to pandas' defaults. |
| `keep_default_na` | CSV, XLSX | `True` | Set to `False` to read only `na_values` as missing. |
| `nrows` | CSV, XLSX | integer (all rows) | Read only the first rows. |
| `on_bad_lines` | CSV | `"error"` (default) or `"skip"` | `"error"` refuses a malformed row with `DataLoadError`. `"skip"` drops malformed rows and reports how many, with their file line numbers, in `source_info.skipped_lines` and `source_info.warnings`. A quotation mark that is never closed cannot be skipped; the error says so. |
| `sheet` | XLSX | name or position (the first visible sheet) | The worksheet to load. |

**Values stay as written.** Text that only looks like a number keeps its text type when reading it as a number would change it: leading zeros (`00123`), a leading `+`, whole numbers too long to be stored exactly, and numbers too large to be stored at all (`1e400`). This applies to CSV files and to text cells in Excel. `source_info.warnings` names columns in which decimal numbers have more digits than can be stored, in which text such as `12E5` was read as a number, and Excel columns whose leading zeros exist only in the cell format. Text such as `NA` or `null` is read as missing by default; pass `keep_default_na=False` when it is a real value.

Hidden worksheets are never loaded by default: the first visible sheet is used and a warning names the hidden ones. Select a hidden sheet by name or position to load it deliberately. If every sheet is hidden you must choose one. `list_sheets(path, include_hidden=False)` lists only the visible sheets, and `baba.io.sheet_states(path)` shows each sheet's state.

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

## Properties

| Property | Holds |
|---|---|
| `original`, `cleaned` | Copies of the data as loaded and of the working data. |
| `source_info`, `shape`, `metadata` | Where the data came from and how it was read, its rows and columns, and both as a dictionary. |
| `history`, `feature_history`, `last_cleaning_result` | The recorded cleaning operations, the feature steps, and the result of the last `clean()`. |
| `version`, `rules_version` | Counters that increase when the working data or the rules change. |

## Analysis methods

Most methods take `which="current"` (the working data, after any cleaning) or `which="original"` (the data as loaded). Results are cached until the data changes.

| Method | Returns |
|---|---|
| `overview()` | Rows, columns, type composition, completeness, duplicate rows and memory use. |
| `profile()` | One profile per column: semantic type (numeric, categorical, boolean, date/time, mixed), missing, distinct and unique counts, modes, examples, and for numeric columns mean, median, standard deviation, variance, coefficient of variation, range, mode, quartiles, percentiles, IQR, zero and negative counts, skewness and kurtosis (each with a minimum sample size). |
| `missing_values()` | Per-column counts and percentages, rows with gaps, identical missing patterns, correlated missingness and type-aware treatment suggestions (identifiers are never proposed for imputation). |
| `correlations(method="pearson")` | Pearson, Spearman or Kendall (tau-b) matrix of the numeric columns and the strong pairs; `pairs_frame()` lists every pair. Kendall compares every pair of rows, so above `config.kendall_max_rows` rows it uses a random sample and says so in the notes. `analyze()` computes Pearson and Spearman only. |
| `outliers(method="iqr")` | IQR or z-score bounds and affected row indexes. Outliers are reported, never removed automatically. |
| `analyze()` | All of the above in one result. |
| `check_quality()` | Quality findings with severity, affected counts and a recommended correction (rules: [Detection rules](cleaning-and-validation.md#detection-rules-and-thresholds)). |
| `column_types()` | The semantic type of each column. |
| `value_counts(column, limit=1000)` | The most frequent values with their share. |
| `trend(date_column, value_column, period="month", aggregation="mean")` | A value per day, week, month, quarter or year. |
| `projection(columns=None, components=3)` | Principal components of the standardised numeric columns, with the explained variance and the loadings. |

Results provide `to_dict()`, and tabular results also provide `to_frame()`.

```python
from baba import BABA

baba = BABA("customers.csv")

overview = baba.overview()
profile = baba.profile()
print(profile["age"].numeric.median)
print(profile.to_frame().head())

eda = baba.analyze()
missing = baba.missing_values()
corr = baba.correlations("spearman")
outliers = baba.outliers("iqr")  # reported only; nothing is removed
```

## Browsing the data

`query_rows()` returns the rows that match a search, filters and a sort order; the data itself is not changed. A `RowFilter` has a column, an operator and a value. The operators are `equals`, `does not equal`, `is exactly`, `is not exactly`, `contains`, `does not contain`, `starts with`, `ends with`, `greater than`, `at least`, `less than`, `at most`, `is missing` and `is not missing` (all of them in `baba.dataset.FILTER_OPERATORS`). Text comparisons ignore upper and lower case, except the two `exactly` operators. Numbers are compared as text the way Baba shows them (`3`, not `3.0`), numbers stored as text are compared by their value, and a date without a time stands for the whole day: `at most` `2024-01-31` includes 14:30 on that day.

```python
from baba import BABA
from baba.dataset import RowFilter

b = BABA("customers.csv")
adults = b.query_rows(filters=[RowFilter("age", "at least", "18")], sort_by="age")
print(adults.head())
print(b.query_rows(search="ann", columns=["name"]))
print(b.value_counts("city"))
```

## Quality score, keys and rules

| Method | Returns |
|---|---|
| `quality_score(which="current")` | A score from 0 to 100 per dimension and overall; see [Quality score](cleaning-and-validation.md#quality-score). |
| `issue_rows(issue)` | The records behind a quality finding, or `None` when the finding concerns a whole column. |
| `candidate_keys()` | Columns, and pairs of columns, whose values identify a record. |
| `set_rules(rules)`, `rules`, `suggest_rules()`, `validate_rules(which="current")` | Your own validation rules; see [Validation rules](cleaning-and-validation.md#validation-rules). |

## Results

`results()` compares the data as loaded with the current data: a status (`PASS`, `WARNING` or `FAIL`), scores, findings that were resolved, remain or are new, type changes and observations in words. `undo()` takes back the last cleaning run or feature step, `undo_label` names it, and `undo_kind` is `"cleaning"`, `"feature"` or `None`.

```python
from baba import BABA

b = BABA("customers.csv")
b.clean()
outcome = b.results()
print(outcome.status)
print("\n".join(outcome.observations))
print(outcome.issues_frame().head())
print(b.quality_score().to_frame())

print(b.undo_label)
b.undo()  # the data and the history are as before clean()
```

## Charts

`plot(kind, column=None, *, y=None, method="pearson", which="current")` returns a Matplotlib `Figure`. Matplotlib is imported only when the first chart is drawn.

| `kind` | Needs | Shows |
|---|---|---|
| `"histogram"` | `column` (numeric) | Distribution of the finite values; missing and infinite values are excluded and counted in the chart. A constant column is drawn as one bar. |
| `"boxplot"` | `column` (numeric) | Box plot with whiskers at the IQR fences; outliers drawn as points. |
| `"bar"` | `column` | Frequency of the most common values (`config.top_categories`). |
| `"scatter"` | `column` (x) and `y` | Two numeric columns, rows where both are finite; sampled above `config.scatter_sample_size` points. |
| `"correlation"` | nothing; `method="pearson"`, `"spearman"` or `"kendall"` | Annotated heatmap of the numeric columns (at most `config.max_heatmap_columns`). |
| `"missing"` | nothing | Missing percentage per column for the columns that have gaps (at most `config.max_plot_columns`). |
| `"missing_matrix"` | nothing | Which cells are missing (rows sampled above 1,000). |
| `"density"` | `column` (numeric) | Smoothed distribution (Gaussian kernel density). |
| `"violin"` | `column` (numeric) | Density mirrored around the quartiles. |
| `"ecdf"` | `column` (numeric) | Share of the records at or below each value. |
| `"qq"` | `column` (numeric) | Quantiles against those of a normal distribution. |
| `"treemap"` | `column` | Share of each category as an area. |

A single record, a constant column, an all-missing column or a pair of columns with no complete rows give a figure with an explanatory message or a minimal chart, never an error. A missing column raises `ColumnNotFoundError`; an unknown `kind` raises `ConfigurationError`.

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

The module `baba.charts` holds further charts. They take a DataFrame, a Series or a result object and also return a `Figure`:

| Group | Functions |
|---|---|
| Distributions | `density`, `violin`, `grouped_box`, `ecdf`, `qq_plot`, `density_by_group` |
| Relationships | `bubble`, `pair_plot`, `parallel_coordinates` |
| Composition | `stacked_bars`, `group_means`, `group_radar`, `treemap`, `type_composition`, `data_shares`, `completeness_by_column` |
| Time | `period_area`, `trend_line`, `calendar_bars`, `calendar_radar` |
| Quality | `score_breakdown`, `score_radar`, `issues_by_severity`, `issues_by_dimension`, `column_heatmap`, `completeness_validity` |
| Before and after | `score_change`, `missing_change`, `distribution_change`, `counts_change`, `issue_change`, `feature_change` |
| Three dimensions | `scatter_3d`, `projection_3d`, `density_3d` |

```python
import numpy as np
import pandas as pd

from baba import charts

rng = np.random.default_rng(0)
sales = pd.DataFrame(
    {
        "price": rng.normal(20, 4, 300),
        "units": rng.poisson(9, 300),
        "margin": rng.uniform(0, 1, 300),
        "shop": rng.choice(["North", "South"], 300),
    }
)
charts.violin(sales, "price", "shop").savefig("violin.png")
charts.scatter_3d(sales, "price", "units", "margin", "shop").savefig("scatter_3d.png")
```

## Configuration

Thresholds are set with `BABA(..., config=BABAConfig(...))`. `BABAConfig` is a frozen dataclass; every field has a default and every value is checked when the object is created. Invalid values raise `ConfigurationError` (also a `ValueError`) naming every field at fault. The configuration also reaches the cleaning operations that use thresholds: when a plan runs through `BABA.clean()`, `treat_outliers` uses `iqr_multiplier`, `zscore_threshold` and `min_obs_outliers`, and `parse_dates` uses `date_text_threshold`. If you call `execute_plan()` yourself, pass `config=` for the same behaviour.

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
| `high_missing_threshold` | `50.0` | above 0, up to 100 (percent) | Missingness at or above this is "high". |
| `moderate_missing_threshold` | `30.0` | above 0, up to 100, not above the high threshold | Missingness at or above this is "moderate". |
| `identifier_min_rows` | `10` | 1 or more | Fewest non-missing rows before a column can be flagged a potential identifier. |
| `missing_pattern_min_columns` | `2` | 2 or more | Fewest columns that must share a missing pattern for it to be reported. |
| `top_categories` | `20` | 1 or more | Categories listed in frequency summaries and bar charts. |
| `max_frequency_table` | `1000` | 1 or more | Most distinct values for which a text column is checked for inconsistent spellings. |
| `max_plot_columns` | `30` | 1 or more | Most columns drawn in report charts and the missing-value chart. |
| `max_heatmap_columns` | `40` | 1 or more | Most columns in the correlation heatmap. |
| `scatter_sample_size` | `5000` | 1 or more | Scatter plots sample this many points when there are more. |
| `histogram_max_bins` | `50` | 1 or more | Most bins in a histogram. |
| `random_seed` | `0` | 0 or more | Seed for every sample BABA draws, so results are repeatable. |
| `strong_correlation` | `0.7` | above 0, up to 1 | A correlation of at least this size (in absolute value) is listed as strong. |
| `near_constant_ratio` | `0.95` | above 0, up to 1 | One value holding at least this share of the present values makes a column near-constant. |
| `imbalance_ratio` | `0.8` | above 0, up to 1 | The same share for "one category dominates". |
| `rare_category_ratio` | `0.01` | above 0, up to 1 | A category with a smaller share is rare. |
| `strong_skewness` | `2.0` | above 0 | Absolute skewness from which a distribution is reported as strongly skewed. |
| `sparse_row_threshold` | `50.0` | above 0, up to 100 (percent) | Missing share from which a row is reported as sparse. |
| `min_obs_quality` | `20` | 1 or more | Fewest present values for the statistical quality findings. |
| `kendall_max_rows` | `2000` | 10 or more | Rows used for Kendall's tau; larger data is sampled. |
| `extra` | `{}` | a dict | Free space for your own notes; BABA does not read it. |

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

## Export and reports

| Method | Writes |
|---|---|
| `export(path, *, file_format=None, overwrite=True, protect_formulas=True)` | The current data as UTF-8 CSV (header row, no index column) or XLSX (one sheet named `cleaned_data`). The format comes from the extension (`.csv` or `.xlsx`) or `file_format`. |
| `export_cleaning_log(path="cleaning_log.csv", *, overwrite=True, protect_formulas=True)` | One CSV row per executed operation: parameters, status, counts and verification. |
| `generate_report(path="eda_report.html", *, title=None, include_charts=True, overwrite=True, sections=None, notes="")` | One self-contained HTML file and returns its path. `render_report()` returns the same HTML as text. |
| `export_validation_report(path="validation_report.csv", *, overwrite=True, protect_formulas=True)` | The integrity checks and your rules with their results, as CSV, XLSX, JSON or HTML (from the extension). |
| `export_feature_log(path="feature_log.csv", *, overwrite=True, protect_formulas=True)` | One CSV row per feature step. |
| `export_feature_pipeline(path="feature_pipeline.json", *, overwrite=True)` | The feature steps with their learned parameters, to repeat them on other data. |
| `export_project(folder, outputs=None, *, name=None, overwrite=False, include_charts=True)` | Several of the above in one folder. `project_files()` names the files first. Nothing is written when one of them exists, unless `overwrite=True`. |

- **XLSX limits.** Time zones are converted to UTC. Data larger than Excel's 1,048,576 rows or 16,384 columns raises `ExportError` (export to CSV instead). Characters XLSX cannot store, such as NUL and other control characters, raise `ExportError` without quoting the data; the "Remove invisible characters" cleaning operation removes them.
- **Long numbers in XLSX.** Excel keeps 15 digits. Integer columns with values from 10^15 on are written as text, so that no digit is lost, and `ExportResult.warnings` names them.
- **Project names.** `name` in `export_project()` and `project_files()` becomes the start of every file name. A name with a path or with characters a file name cannot have raises `ConfigurationError`.
- **NUL characters in CSV.** CSV exports remove NUL characters, which the format cannot store portably, and report how many cells were affected; see [Security and privacy](security-and-privacy.md#export-protections).
- **Overwriting.** Exports replace an existing output file by default; pass `overwrite=False` to raise `ExportError` instead. The dataset you loaded is never overwritten, also under another spelling of its path or through a link. The destination folder must already exist.
- **Formula protection and atomic writes** are described in [Security and privacy](security-and-privacy.md#export-protections). `ExportResult.warnings` reports how many cells were protected, without quoting them.
- **The HTML report** has seventeen numbered sections. Pass `sections=[...]` to include only some: `dataset`, `import`, `overview`, `profiling`, `statistics`, `missing`, `correlation`, `outliers`, `visualizations`, `quality`, `recommendations`, `cleaning`, `features`, `validation`, `comparison`, `observations`, `remaining`. It embeds its charts as images, loads nothing from the internet, contains no scripts and prints cleanly. It does contain original values from the dataset.

```python
import pandas as pd

from baba import BABA

b = BABA(data=pd.DataFrame({"note": ["=1+1", "@SUM(A1)", "plain"], "balance": [-5.5, -1, 2]}))
result = b.export("protected.csv")
print(result.warnings)  # 2 text cell(s) ... were protected
print(open("protected.csv", encoding="utf-8").read())  # '=1+1 and '@SUM(A1); -5.5 is unchanged
b.export("protected.xlsx")
b.export("trusted.csv", protect_formulas=False)  # writes the text exactly as it is
b.generate_report("protected_report.html", title="Formula example")
b.generate_report("short.html", sections=["overview", "quality"], notes="First look")
```

## Exceptions

Every error BABA raises on purpose is a `BABAError`. Messages name columns, counts and file paths, not cell values.

| Exception | Raised when |
|---|---|
| `BABAError` | Base class; also raised for invalid arguments such as passing both a path and `data=`. |
| `ConfigurationError` | A `BABAConfig` value or type is invalid, or an option such as `method`, `kind` or `which` is not one of the allowed values. Also a `ValueError`. |
| `DataLoadError` | A file is missing, unreadable, malformed (with `on_bad_lines="error"`), damaged, password-protected, refused by the XLSX safety limits, or a sheet or option is invalid. |
| `UnsupportedFormatError` | The file type is not supported (a `DataLoadError`). |
| `EmptyDatasetError` | The file, sheet or DataFrame has no rows or no columns (a `DataLoadError`). |
| `ColumnNotFoundError` | A requested column does not exist. Also a `KeyError`. |
| `CleaningError` | A cleaning operation or plan is invalid: unknown operation or parameter, a value outside the allowed choices, a missing required parameter, invalid plan JSON (including an `approved` value that is not true, false or null). |
| `OperationNotFoundError` | A plan has no operation with that id (a `CleaningError` and a `KeyError`). |
| `ApprovalRequiredError` | An operation that needs approval was run without it (a `CleaningError`). |
| `ExportError` | The output path is invalid, would overwrite the source dataset, already exists with `overwrite=False`, cannot be written, or the data cannot be stored in the format. |
| `GUIDependencyError` | The desktop application cannot start: Qt is missing or there is no display (also an `ImportError`). |

An operation that fails while running inside `clean()` does not raise: it is recorded with status `failed`, the data stays as it was, and the remaining operations continue (or stop, with `stop_on_error=True`).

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
except BABAError as error:  # any error BABA raises on purpose
    print(error)
```
