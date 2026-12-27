# Security and privacy

This page describes what BABA does with your data and the protections it applies when reading and writing files. Each statement is checked by the project's tests or by reading the code. These are engineering measures, not certifications or guarantees. To report a vulnerability, follow the [security policy](../SECURITY.md).

## Contents

- [Local processing](#local-processing)
- [What the outputs contain](#what-the-outputs-contain)
- [File reading](#file-reading)
- [Export protections](#export-protections)
- [HTML reports](#html-reports)
- [Error messages and logs](#error-messages-and-logs)

## Local processing

| Question | Answer |
|---|---|
| Where is data processed? | On your computer, in the Python process that runs BABA or the desktop application. |
| Is data uploaded or transmitted? | No. BABA contains no networking code: it imports no network library and makes no requests. |
| Is a database or cloud storage involved? | No. Datasets are held in memory while BABA runs; nothing is stored in a database, a cloud service or an application cache. Closing the program releases the data. |
| Telemetry, analytics, update checks or licence checks? | None. |
| Is the source file modified? | No. It is only read, the data as loaded is kept separately from the working copy, and exports refuse to overwrite it. |
| Where are files written? | Only where you ask: the path you pass to `export()`, `export_cleaning_log()` or `generate_report()` (the defaults `cleaning_log.csv` and `eda_report.html` are relative to the current working directory), or the file or folder you choose in the desktop dialogs. |
| Anything else written to disk? | Matplotlib, which draws the charts, keeps its own font cache in your user cache folder. BABA writes nothing else. |

The desktop application adds only actions you start yourself: choosing files in the open and save dialogs, and clicking the website, LinkedIn or email links on the About page, which your operating system opens in your default browser or mail client.

## What the outputs contain

- **Exported CSV and XLSX files** contain your data.
- **HTML reports contain original values from the dataset** (value examples, most frequent values, category tables). Treat a report with the same care as the data, and do not publish it if the data is personal or confidential.
- **Cleaning logs** contain operation names, columns, counts and the parameters you set (for example a fill value or a category mapping), not dataset cells.

## File reading

- **ZIP-bomb limits.** An XLSX file is a ZIP archive. Before reading, BABA refuses a workbook that claims to unpack to more than 4 GB, contains more than 10,000 parts, or has a part larger than 64 MB once unpacked that is compressed more than 250 times. These limits are far above real workbooks; export very large data to CSV instead.
- **Binary files.** A file with many control bytes that is not UTF-16 is refused as binary unless you pass `encoding=`. A file whose content does not match its extension (for example a CSV renamed to `.xlsx`) is refused.
- **Hidden worksheets** are never loaded unless you select one by name or position.
- **Large files** (over 500 MB) produce a warning, because BABA loads the whole dataset into memory.

## Export protections

- **Formula protection** (`protect_formulas=True`, the default for `export()` and `export_cleaning_log()`). Spreadsheet programs run text that starts with `=`, `+`, `-` or `@` as a formula, which can be used to run commands or leak data. The same applies to text starting with a tab or carriage return, or with those characters after leading spaces or invisible characters. BABA neutralises such text in values and column headers:
  - in CSV it is written with a leading apostrophe (`'=1+1`);
  - in XLSX the value is stored unchanged as a string with Excel's "quote prefix" style, so it can never become a formula.

  Numbers, including negative ones, dates and numbers written as text such as `"-5"` are never changed. `ExportResult.warnings` reports how many cells were protected, without quoting them. Pass `protect_formulas=False` only for data you trust and want byte-for-byte: a CSV written that way can run formulas when opened in Excel, and in XLSX a text value starting with `=` is then stored as a formula.
- **NUL characters.** CSV cannot store NUL portably (Python 3.10's csv module refuses it, and spreadsheet programs truncate text at it), so CSV exports remove NUL from cells, headers and row labels, before formula protection checks the text, and `ExportResult.warnings` reports how many were changed. The data in BABA is not changed. XLSX cannot store NUL either; there the export stops with `ExportError`. Other text, including line breaks, tabs, quotes, delimiters and Unicode, is written unchanged.
- **Atomic writes.** Each output is written to a temporary file named `.baba-*` in the destination folder and moved into place only when complete. A failed export removes the temporary file and never leaves a truncated output.
- **Source protection.** Exports and reports never overwrite the dataset that was loaded, also under another spelling of its path or through a hard or symbolic link.
- **No surprise locations.** The destination folder must already exist; BABA does not create folders. The project name used for a complete export cannot contain a path.

## HTML reports

The report is one self-contained file. Column names, cell values, the title and every other piece of text taken from the data are HTML-escaped, so a dataset containing `<script>` tags, event handlers or SVG markup is shown as text and cannot run. The report contains no scripts and loads no external resources; charts are embedded as images.

In the desktop application, text taken from the data is displayed as plain text, never interpreted as markup.

## Error messages and logs

BABA does not write log files and does not use Python's `logging`. Its own error messages name columns, counts and file paths, not cell values. Messages raised by pandas, NumPy or openpyxl can quote a value, so BABA replaces anything in quotes and shortens those messages before storing them in the cleaning history or showing them in the desktop application. This is a best-effort measure.
