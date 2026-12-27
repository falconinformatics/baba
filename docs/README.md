# BABA documentation

The guides below live in this repository; there is no separately hosted documentation site. Start with the [project README](../README.md) for an overview, installation and a quick start.

## Guides

| Guide | Contents |
|---|---|
| [API reference](api-reference.md) | Loading options, analysis methods, chart types, every `BABAConfig` field, export and report options, exceptions. |
| [Desktop application guide](gui-guide.md) | Starting the application, command-line options, every page of the workflow, screenshots. |
| [Cleaning and validation](cleaning-and-validation.md) | The approval model, cleaning plans, every cleaning operation and its parameters, operation outcomes, validation checks, your own validation rules, the quality score, quality detection rules and thresholds. |
| [Feature engineering](feature-engineering.md) | New columns from existing ones: every operation, previews, pipelines, target leakage, advice on choosing columns. |
| [Security and privacy](security-and-privacy.md) | Local processing, what outputs contain, file-reading limits, formula protection, atomic writes, HTML escaping, error-message hygiene. |
| [Development guide](DEVELOPMENT.md) | Setup, source layout, adding a cleaning operation, quality commands, continuous integration, packaging and releasing. |

The public API also has docstrings: `help(baba.BABA)` shows every method and its parameters.

## Examples

Runnable scripts using synthetic data are in [`examples/`](../examples):

| Script | Shows |
|---|---|
| [`csv_workflow.py`](../examples/csv_workflow.py) | A complete workflow on a CSV file |
| [`xlsx_workflow.py`](../examples/xlsx_workflow.py) | Listing and selecting Excel worksheets, cleaning and exporting XLSX |
| [`dataframe_workflow.py`](../examples/dataframe_workflow.py) | Analysing a pandas DataFrame already in memory |
| [`cleaning_configuration.py`](../examples/cleaning_configuration.py) | Reviewing, configuring and approving cleaning operations |
| [`report_generation.py`](../examples/report_generation.py) | Generating the HTML report and the cleaning log |
| [`gui_launch.py`](../examples/gui_launch.py) | Launching the desktop application from Python |

`sample_data.py` creates the sample datasets the other scripts use.

## Release history and support

- [Changelog](../CHANGELOG.md)
- [Security policy](../SECURITY.md): how to report a vulnerability
- [Issue tracker](https://github.com/falconinformatics/baba/issues)
