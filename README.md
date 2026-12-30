<p align="center">
  <br>
  <img src="https://raw.githubusercontent.com/falconinformatics/baba/main/branding/exported/baba-logo.png" alt="BABA logo" width="600">
  <br>
</p>

<p align="center"><strong>Make Data Trustworthy. Make Data Reliable.</strong></p>

<p align="center">Exploratory Data Analysis, Data Quality Assessment, Controlled Data Cleaning, Validation &amp; Reporting</p>

<p align="center">
  <a href="https://github.com/falconinformatics/baba/actions/workflows/ci.yml"><img src="https://github.com/falconinformatics/baba/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status"></a>
  <a href="https://pypi.org/project/baba/"><img src="https://img.shields.io/pypi/v/baba?color=105FB6" alt="PyPI version"></a>
  <a href="https://pypi.org/project/baba/"><img src="https://img.shields.io/badge/python-3.10%20to%203.14-105FB6" alt="Python 3.10 to 3.14"></a>
  <a href="https://github.com/falconinformatics/baba/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0--only-012050" alt="License: GPL-3.0-only"></a>
</p>

<p align="center">
  <a href="https://github.com/falconinformatics/baba/blob/main/docs/README.md">Documentation</a> &nbsp;·&nbsp;
  <a href="https://github.com/falconinformatics/baba">Source code</a> &nbsp;·&nbsp;
  <a href="https://github.com/falconinformatics/baba/blob/main/CHANGELOG.md">Changelog</a> &nbsp;·&nbsp;
  <a href="https://github.com/falconinformatics/baba/issues">Issues</a>
</p>

---

## Overview

BABA is a Python library and desktop application for understanding, checking and preparing tabular data. It reads a CSV file, an Excel workbook or a pandas DataFrame, profiles it, reports what is wrong with it, applies only the corrections you allow, and shows exactly what changed.

Data preparation often happens in ad-hoc scripts and spreadsheets, where it is hard to tell which values were changed, why, and whether anything was lost. BABA makes each step explicit: the original data is kept unchanged, every correction is recorded, and a validation step checks that the result is fully explained by the recorded operations.

## Key features

| Area | What BABA provides |
|---|---|
| **Exploratory data analysis** | Overview, per-column profiles and statistics, missing-value analysis, Pearson, Spearman and Kendall correlation, IQR and z-score outliers, trends over time, and charts from histograms and box plots to pair plots and rotatable 3-D charts. |
| **Data quality assessment** | Duplicates, empty rows and columns, padded and invisible text, inconsistent spellings, mixed types, numbers and dates stored as text, ambiguous dates, placeholders such as `?` or `-999`, infinite values and more, each with a severity and a recommended correction, and a quality score that shows how it is calculated. |
| **Controlled data cleaning** | 6 safe operations and 23 operations that run only after your approval (imputation, type conversion, date parsing, category mapping, unit conversion, outlier treatment, de-duplication by key and others), with previews and undo. |
| **Validation** | Before/after metrics, and checks that the original is unchanged and that every removed row, removed column and changed column is accounted for by the cleaning history. Your own rules (ranges, allowed values, patterns, conditions between columns) are checked against the records. |
| **Feature engineering** | Scaling, transformations, binning, encoding, date, text and calculated columns. Steps only add columns, can be undone and can be repeated on other data. |
| **Reporting** | Cleaned data as CSV or XLSX, logs of every step, and a single-file HTML report that works offline, with the sections you choose. |
| **Python API and desktop GUI** | One installation provides both. They share one processing engine, so the same input and the same approved operations give the same results. |

## Installation

```bash
pip install baba
```

This installs the Python library, the desktop application and their dependencies. BABA supports Python 3.10, 3.11, 3.12, 3.13 and 3.14 on 64-bit Windows and Linux.

| Dependency | Minimum version | Used for |
|---|---|---|
| pandas | 2.2 | data handling |
| NumPy | 1.26 | numeric computation |
| openpyxl | 3.1 | reading and writing Excel workbooks |
| Matplotlib | 3.8.1 | charts and the HTML report |
| PySide6-Essentials | 6.6 | the desktop application |

`import baba` does not load Qt, and Matplotlib is loaded only when a chart or report is drawn, so scripts and notebooks start quickly.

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

## Desktop application

Start the application with:

```bash
baba
```

or with `python -m baba`. `baba data.csv` opens a file on start-up, and `baba --version` prints the version.

The sidebar follows a typical session: **Import** a file, get an **Overview**, browse it in the **Explorer**, **Analyze** distributions, correlations and outliers, review the findings of the **Quality Inspection**, run **Cleaning** (safe operations pre-selected, everything else waiting for approval), check your rules under **Quality Assurance & Validation**, derive new columns with **Feature Engineering**, compare the **Results** with the original, put together a **Report** and **Export** the data, the logs or the complete project. The **Documentation** page explains every task step by step and works offline.

<p align="center">
  <img src="https://raw.githubusercontent.com/falconinformatics/baba/main/docs/images/baba-overview.png" alt="The Overview page with dataset metrics and charts" width="860">
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/falconinformatics/baba/main/docs/images/baba-data-preview.png" alt="The Explorer page with the column list and a paged table" width="860">
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/falconinformatics/baba/main/docs/images/baba-visualization.png" alt="The Analyze page showing column statistics and a histogram" width="860">
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/falconinformatics/baba/main/docs/images/baba-cleaning.png" alt="The Cleaning page with safe operations and operations that need approval" width="860">
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/falconinformatics/baba/main/docs/images/baba-validation.png" alt="The Quality Assurance and Validation page with validation rules and their results" width="860">
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/falconinformatics/baba/main/docs/images/baba-documentation.png" alt="The Documentation page with its topics, search and step-by-step instructions" width="860">
</p>

The [desktop application guide](https://github.com/falconinformatics/baba/blob/main/docs/gui-guide.md) describes every page and option.

## Python API examples

**Load data** from a CSV file, an Excel worksheet or a DataFrame. The encoding and delimiter of CSV files are detected.

```python
from baba import BABA, list_sheets

baba = BABA("customers.csv")
print(baba.shape, baba.source_info.encoding, baba.source_info.delimiter)

print(list_sheets("sales.xlsx"))  # ['2023', '2024']
sales = BABA("sales.xlsx", sheet="2024")
```

**Analyze** the data and draw charts (each chart is a Matplotlib `Figure`).

```python
eda = baba.analyze()  # overview, profiles, missing values, correlations, outliers
print(baba.profile().to_frame().head())
print(baba.outliers("iqr").to_frame())  # reported only; nothing is removed

baba.plot("histogram", "age").savefig("age.png")
baba.plot("correlation", method="spearman").savefig("correlation.png")
```

**Clean** with a plan: safe operations are approved automatically, everything else only when you approve it.

```python
plan = baba.suggest_cleaning()
plan.add("standardize_case", ["city"], case="title").approve()
plan.add("parse_dates", ["joined"], format="%d/%m/%Y").approve()
plan.add("impute_median", ["age"]).approve()

result = baba.clean(plan)
print(result.summary())
print(baba.history.to_frame()[["operation", "status", "affected_cells"]])
```

**Validate and export** the result.

```python
validation = baba.validate()
print(validation.passed)
print(validation.comparison)  # before/after metrics

baba.export("cleaned_dataset.csv")  # or .xlsx
baba.export_cleaning_log("cleaning_log.csv")
baba.generate_report("eda_report.html")
```

**Adjust thresholds** with a configuration object.

```python
from baba import BABAConfig

strict = BABA("customers.csv", config=BABAConfig(high_missing_threshold=40, iqr_multiplier=3.0))
print(len(strict.check_quality().to_frame()))
```

**Check your own rules and add features.** Every step can be undone.

```python
from baba.validation.rules import ValidationRule

baba.set_rules([ValidationRule("range", ["age"], {"min": 0, "max": 120})])
print(baba.validate_rules().to_frame()[["status", "rule", "violations"]])

baba.add_feature("minmax_scale", ["age"])
print(baba.results().observations)
baba.undo()  # takes the new column back
```

The [API reference](https://github.com/falconinformatics/baba/blob/main/docs/api-reference.md) lists every loading option, chart type, configuration field, export option and exception.

## Cleaning and data integrity

- **Original data is protected.** BABA keeps the data as loaded apart from the working copy and records its SHA-256 fingerprint. The source file is only read, and a DataFrame you pass in is copied.
- **Safe by default.** `clean()` without a plan runs only operations that fix representation without changing meaning: invisible characters, whitespace, blank text, empty rows and columns, and exact duplicates.
- **Approval for everything else.** Operations that can change the meaning of data are skipped unless approved, and running one directly without approval raises `ApprovalRequiredError`. A plan is checked completely before anything runs.
- **Atomic operations.** If an operation fails, the data stays as it was before it, and the failure is recorded.
- **Audit history and validation.** Every executed operation is recorded with its parameters, affected rows and cells and a post-condition check. `validate()` fails if the original changed or if any removed row, removed column or changed column is not explained by the history. `reset()` returns to the data as loaded.

Details: [Cleaning and validation](https://github.com/falconinformatics/baba/blob/main/docs/cleaning-and-validation.md), including every operation, its parameters and the rules behind each quality finding.

## Security and privacy

- **Local processing.** BABA processes data on your computer. It contains no networking code and sends no telemetry. The desktop application opens a browser or mail client only when you click a link on its About page.
- **Outputs contain data.** Exports contain your data, and HTML reports contain original values from it (examples, frequent values), so share them with the same care as the data.
- **Safe exports.** Text that a spreadsheet program could run as a formula (starting with `=`, `+`, `-` or `@`) is neutralised in CSV and XLSX exports by default. Files are written atomically, and the loaded dataset is never overwritten.
- **Safe reading and reports.** Excel files are checked against ZIP-bomb limits before reading. HTML reports escape every value and contain no scripts or external resources.

Details: [Security and privacy](https://github.com/falconinformatics/baba/blob/main/docs/security-and-privacy.md). To report a vulnerability, see the [security policy](https://github.com/falconinformatics/baba/blob/main/SECURITY.md).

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

The desktop application contains presentation code only. Every analysis, cleaning and export call goes through `baba.BABA`, so both interfaces give identical results for the same input and the same approved operations; a test checks this.

## Compatibility

| | |
|---|---|
| **Python** | 3.10, 3.11, 3.12, 3.13 and 3.14 |
| **Operating systems** | 64-bit Windows and Linux. Every supported Python version is tested on both in continuous integration. macOS is not tested. |
| **Dependencies** | The minimum versions listed under [Installation](https://github.com/falconinformatics/baba#installation) are tested in continuous integration, as are the newest releases. |

## Documentation and support

- [Documentation index](https://github.com/falconinformatics/baba/blob/main/docs/README.md): API reference, desktop guide, cleaning and validation, security and privacy
- [Examples](https://github.com/falconinformatics/baba/tree/main/examples): runnable scripts using synthetic data
- [Development guide](https://github.com/falconinformatics/baba/blob/main/docs/DEVELOPMENT.md): setup, tests and contribution rules
- [Changelog](https://github.com/falconinformatics/baba/blob/main/CHANGELOG.md)
- [Issue tracker](https://github.com/falconinformatics/baba/issues)

## Authors and contributors

BABA is written by Zabiullah Khan, Syeda Zoya, Juveria Talha, Insiya Maryam, Raju Kumar Allam and Sasi Kumar A. Contributions are welcome; see the [development guide](https://github.com/falconinformatics/baba/blob/main/docs/DEVELOPMENT.md).

## Falcon Informatics

BABA is developed and maintained by [Falcon Informatics](https://falconinformatics.com/).

## Licence

BABA is free software released under the [GNU General Public License v3.0 (GPL-3.0-only)](https://github.com/falconinformatics/baba/blob/main/LICENSE). The licence text is also installed with the package.
