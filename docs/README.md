# BABA documentation

This page is the entry point to the BABA documentation. BABA does not have a separately hosted documentation website; the guides below live in this repository.

## User guide

The [project README](https://github.com/falconinformatics/baba#readme) is the main user guide. It covers:

| Topic | Section |
|---|---|
| Installing the library and the desktop interface | [Installation](https://github.com/falconinformatics/baba#installation) |
| A first analysis in a few lines of Python | [Quick start](https://github.com/falconinformatics/baba#quick-start) |
| Starting and using the desktop interface | [Desktop GUI](https://github.com/falconinformatics/baba#desktop-gui) |
| What BABA analyses, checks and cleans | [Features](https://github.com/falconinformatics/baba#features) |
| Loading, profiling, cleaning, validating and exporting from Python | [Python API](https://github.com/falconinformatics/baba#python-api) |
| How cleaning approval and the audit trail work | [Cleaning safety and approval model](https://github.com/falconinformatics/baba#cleaning-safety-and-approval-model) |
| Output files and reports | [Export and reporting](https://github.com/falconinformatics/baba#export-and-reporting) |
| Run time and memory use | [Performance](https://github.com/falconinformatics/baba#performance) |
| What BABA does not do | [Known limitations](https://github.com/falconinformatics/baba#known-limitations) |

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
- [Issue tracker](https://github.com/falconinformatics/baba/issues)
- [Falcon Informatics](https://falconinformatics.com/)
