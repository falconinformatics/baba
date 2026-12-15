# Baba documentation

This page is the entry point to the Baba documentation. Baba does not have a separately hosted documentation website; the guides below live in this repository.

## User guide

The [project README](https://github.com/falconinformatics/baba#readme) is the main user guide. It covers:

| Topic | Section |
|---|---|
| Installing the library and the desktop interface | [Installation](https://github.com/falconinformatics/baba#installation) |
| A first analysis in a few lines of Python | [Quick start](https://github.com/falconinformatics/baba#quick-start) |
| Starting and using the desktop interface | [Desktop GUI](https://github.com/falconinformatics/baba#desktop-gui) |
| What Baba analyses, checks and cleans | [Features](https://github.com/falconinformatics/baba#features) |
| Loading, profiling, cleaning, validating and exporting from Python | [Python API](https://github.com/falconinformatics/baba#python-api) |
| How cleaning approval and the audit trail work | [Cleaning safety and approval model](https://github.com/falconinformatics/baba#cleaning-safety-and-approval-model) |
| Output files and reports | [Export and reporting](https://github.com/falconinformatics/baba#export-and-reporting) |
| Run time and memory use | [Performance](https://github.com/falconinformatics/baba#performance) |
| What stays on your computer and what the outputs contain | [Local processing and privacy](https://github.com/falconinformatics/baba#local-processing-and-privacy) |
| Command-line options | [Command line](https://github.com/falconinformatics/baba#command-line) |
| Loading options (encoding, delimiter, header, sheet, na_values, on_bad_lines) | [Loading options](https://github.com/falconinformatics/baba#loading-options) |
| Chart types | [Charts](https://github.com/falconinformatics/baba#charts) |
| Every `BABAConfig` field, its default and meaning | [Configuration](https://github.com/falconinformatics/baba#configuration) |
| Every cleaning operation and its parameters | [Cleaning operations and their parameters](https://github.com/falconinformatics/baba#cleaning-operations-and-their-parameters) |
| CSV/XLSX export, formula protection, overwrite rules, HTML reports | [Export behaviour](https://github.com/falconinformatics/baba#export-behaviour), [Overwrite behaviour](https://github.com/falconinformatics/baba#overwrite-behaviour), [HTML reports](https://github.com/falconinformatics/baba#html-reports) |
| How each data quality finding is detected | [Detection rules and thresholds](https://github.com/falconinformatics/baba#detection-rules-and-thresholds) |
| Exceptions and error handling | [Error handling and exceptions](https://github.com/falconinformatics/baba#error-handling-and-exceptions) |

The public API also has docstrings: `help(baba.BABA)` in Python shows the methods and their parameters.

## Examples

Runnable scripts using synthetic data are in [`examples/`](https://github.com/falconinformatics/baba/tree/main/examples):

| Script | Shows |
|---|---|
| [`csv_workflow.py`](https://github.com/falconinformatics/baba/blob/main/examples/csv_workflow.py) | A complete workflow on a CSV file |
| [`xlsx_workflow.py`](https://github.com/falconinformatics/baba/blob/main/examples/xlsx_workflow.py) | Listing and selecting Excel worksheets, cleaning and exporting XLSX |
| [`dataframe_workflow.py`](https://github.com/falconinformatics/baba/blob/main/examples/dataframe_workflow.py) | Analysing a pandas DataFrame already in memory |
| [`cleaning_configuration.py`](https://github.com/falconinformatics/baba/blob/main/examples/cleaning_configuration.py) | Reviewing, configuring and approving cleaning operations |
| [`report_generation.py`](https://github.com/falconinformatics/baba/blob/main/examples/report_generation.py) | Generating the HTML report and the cleaning log |
| [`gui_launch.py`](https://github.com/falconinformatics/baba/blob/main/examples/gui_launch.py) | Launching the desktop interface from Python |

`sample_data.py` creates the sample datasets the other scripts use.

## For contributors

- [Development guide](https://github.com/falconinformatics/baba/blob/main/docs/DEVELOPMENT.md): setup, project structure, adding a cleaning operation, brand and theme rules, and the quality checks.

## Release history and support

- [Changelog](https://github.com/falconinformatics/baba/blob/main/CHANGELOG.md)
- [Security policy](https://github.com/falconinformatics/baba/blob/main/SECURITY.md): how to report a vulnerability
- [Issue tracker](https://github.com/falconinformatics/baba/issues)
- [Falcon Informatics](https://falconinformatics.com/)
