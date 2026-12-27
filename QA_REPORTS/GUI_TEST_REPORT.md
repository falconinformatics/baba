# GUI Test Report — Baba 0.8.9 desktop application

> Edited on 27 December 2026 for publication: local folders are written as `<scratch>`, and the screenshots were cropped to the application window with folder paths covered. No finding, number or result was changed. The raw tool output named here (`QA_REPORTS/raw/`) contains machine paths and is kept locally, not in the repository.

Audited build: commit `e084447` (tag `v0.8.9`). Platform: Windows 10 Home 19045, Python 3.12, PySide6 6.12.1.
Two independent kinds of GUI testing were done; they are reported separately because they prove different things.

| Kind | How | What it proves | What it does not prove |
|---|---|---|---|
| A. Real desktop walkthrough | `python -m baba <file>` started from a terminal, driven with real mouse clicks through Claude computer use, screenshots captured from the screen | The shipped entry point starts, renders on a real Windows desktop, native dialogs work, and real clicks reach the widgets | Anything not clicked; behaviour on Linux/macOS; HiDPI scaling other than this laptop's |
| B. Automated widget tests | `QA_REPORTS/audit_tests/test_qa_gui.py` with pytest-qt, `QT_QPA_PLATFORM=offscreen`, message boxes stubbed | The page logic, signal wiring, guards and error paths respond correctly | Native look, native file dialogs, real drag and drop, real window manager |

## A. Real desktop walkthrough (2026-12-17, 18:05–18:24 local)

Launch command (recorded in TEST_EXECUTION_LOG.md):
`venv312\Scripts\python.exe -m baba "<scratch>\data\customers_qa.csv"`. Exit code at close was 0, and stdout/stderr were empty (no warnings or tracebacks).

Test data: `customers_qa.csv` (123 rows × 12 columns, synthetic messy data: 2 duplicate rows, 1 blank row, an empty column, a constant column, inconsistent case and spelling, a `-999` sentinel, NBSP and whitespace-only text, an age outlier of 410). `precision_qa.csv` (3 rows: `1234567.891`, zip `00123`, Persian text with ZWNJ, `<b>bold</b>`). `broken.xlsx` (plain text renamed `.xlsx`).

| # | Step (real clicks) | Expected | Observed | Result | Evidence |
|---|---|---|---|---|---|
| G1 | Start with file argument | Window opens with the file loaded | Opened, 123 × 12, utf-8, `,` detected | PASS | screenshots/01_import_loaded.jpg |
| G2 | Overview page | Cards and charts match the data | 123 rows, 12 cols, 2 duplicates, 1/1 empty row/col, 145 missing (9.8%) | PASS — an independent pandas calculation gives the same: (123, 12), 145 missing = 9.82%, 2 duplicates, 1 empty row, 1 empty column | 02_overview.jpg |
| G3 | Explorer: scroll, number display | Values shown faithfully | income `43788.79` shown as `43788.8` (6 significant digits) | **FAIL → BUG-004** | 03_explorer_income_6sig.jpg |
| G4 | Explorer: search "paris" | Matching rows only | 28 rows; an independent pandas count (case-insensitive substring over all columns) also gives 28 | PASS | 04_explorer_search_paris.jpg |
| G5 | Analyze → Statistics | Table of statistics | Shown; customer_id mean 1058.7 / median 1058.5 / std 35.0577 and income mean 23132 match an independent pandas calculation (1058.6967 / 1058.5 / 35.0577; 23132.04) to display precision | PASS | 05_analyze_statistics.jpg |
| G6 | Analyze → Column detail (customer_id, income) | Detail panel + chart | Chart correct. Statistics shown with 4 significant digits / scientific notation (income `2.313e+04`; customer_id mean `1,059` vs `1058.7` in the Statistics tab, pandas reference 1058.6967) | **FAIL → BUG-007** | 06_column_detail_customer_id.jpg, 07_column_detail_income_4sig.jpg |
| G7 | Analyze → Missing values | Table, chart, pattern | 145 missing cells, the shared pattern (1 blank row) listed, chart legend High/Low | PASS | 08_missing_values.jpg |
| G8 | Analyze → Correlation | Pearson heatmap | Rendered. Includes the identifier column `customer_id` | PASS (INFO-03) | 09_correlation.jpg |
| G9 | Analyze → Scatter | age vs customer_id plot | Rendered, outlier 410 visible | PASS | 10_scatter.jpg |
| G10 | Analyze → Outliers (IQR) | Per-column bounds | All shown bounds and counts match an independent numpy calculation: age −13.125/123.875 (1), income −4974.1/47419.7 (6), sentinel 36.8126/63.1691 (9) | PASS | 11_outliers.jpg |
| G11 | Quality page | Findings ranked by severity, details | 14 findings (7 medium, 6 low, 1 info); detail panel works | PASS | 12_quality.jpg |
| G12 | Cleaning: initial | Safe ops pre-selected, approval list | Works, but at this window size only 1 safe row and ~2 approval rows are visible; also when maximised | PASS functionally / **usability BUG-013** | 13_cleaning_initial_cramped.jpg, 22_cleaning_maximized_cramped.jpg |
| G13 | Run safe operations | Safe ops applied, no confirmation needed | 6 succeeded; rows 123→120, cols 12→11 | PASS | 14_cleaning_safe_run.jpg |
| G14 | Tick one approval, Run safe + approved | Confirmation dialog listing the op | Dialog listed "Map category values on city (mapping=1 value(s))"; Yes ran it | PASS | 15_cleaning_confirm_dialog.jpg, 16_cleaning_approved_run.jpg |
| G15 | Validation → Run validation | Before/after comparison | "Validation passed", 11 metrics; numbers consistent with G13/G14 | PASS | 17_validation.jpg |
| G16 | Export → Export data as CSV | Native save dialog, file written | Native Windows dialog, default name `customers_qa_cleaned`; 120 rows saved | PASS (file content: see BUG-006) | 18–20 |
| G17 | Export → Generate HTML report | Report written | `eda_report.html` 364 KB written; progress shown in status bar | PASS | 21_report_saved_maximized.jpg |
| G18 | Maximise button (custom title bar) | Window maximises, layout reflows | Maximised and reflowed correctly | PASS | 21, 22 |
| G19 | Reset to original data | Confirmation, then original data | Dialog shown; Yes restored 123 × 12 | PASS | 23_reset_confirm.jpg, 24_overview_after_reset.jpg |
| G20 | Open corrupt `.xlsx` via Open dialog | Clear error, previous dataset kept | "broken.xlsx is not a readable XLSX workbook…"; previous data still loaded | PASS | 25_import_corrupt_xlsx_error.jpg |
| G21 | Open `precision_qa.csv` via Open dialog | Values shown faithfully | `1234567.891` → `1.23457e+06`, `50123.45` → `50123.4`, zip `00123` → `123`, `04567` → `4567`; `<b>bold</b>` shown as literal text (safe); Persian text with ZWNJ intact on load | **FAIL → BUG-001, BUG-004** | 26_explorer_precision_leading_zeros.jpg |
| G22 | About page | Version, licence, authors | 0.8.9, GPL-3.0, authors listed; shows "© Falcon Informatics. All rights reserved." next to GPL-3.0 | PASS (INFO-02) | 27_about.jpg |
| G23 | Close button (custom title bar) | Clean exit | Window closed; process exit code 0 | PASS | gui_stdout.txt: `exit=0` |

Real-walkthrough totals: 23 steps, 20 PASS, 3 FAIL (G3, G6, G21: display and data-fidelity bugs). G12 counts as PASS functionally; its usability defect is logged separately as BUG-013. Self-review correction: the first draft said "19 PASS, 4 FAIL", which did not match the table. The counts above were recounted from the table rows.

### Observations made during the walkthrough

- In the Qt "Open dataset" dialog a double-click on a file only selected it; Open had to be clicked. Seen twice. This may be a computer-use timing artefact (two fast clicks) rather than a Baba defect, so it is **not** logged as a bug.
- Once, clicking a page while the report was being generated showed the status-bar text "Please wait for the current task to finish." The busy guard works.
- Safe cleaning ran without a confirmation dialog, which matches the documented design ("Safe steps are pre-selected").

### Not tested in the real GUI (explicitly)

| Item | Reason |
|---|---|
| Export data as XLSX, Export cleaning log, Export everything to a folder | Not clicked in the real session. Covered only by the offscreen tests (B) with the dialogs stubbed |
| Real drag and drop of a file onto the window | Computer use cannot drag from File Explorer reliably; covered only by synthetic `QDropEvent` in (B) |
| Minimise, restore by double-clicking the title bar, dragging and resizing window edges | Not exercised; only maximise and close were clicked |
| Keyboard-only navigation, screen reader | Not tested |
| CSV encoding/delimiter override and Excel sheet picker in the real GUI | Covered only in (B) |
| Linux (X11/Wayland) and macOS | No such machine available; existing CI runs on Linux offscreen only |
| HiDPI scaling other than this laptop (about 105% effective) | Single machine |
| Very large file (≥1M rows) in the GUI | Measured only through the API (PERFORMANCE_REPORT.md); GUI responsiveness at that size is NOT TESTED |

## B. Automated widget tests (offscreen)

Run: 2026-12-17, one pytest run of the whole audit suite against baba installed non-editable from the audited commit (`QT_QPA_PLATFORM=offscreen`, PySide6 6.12.1, pytest-qt). Counts are taken from `junit-audit.xml`.

**22 tests: 19 PASS, 3 FAIL, 0 skipped.** Each failure is a reproduced Baba defect, not a test error.

| Test | Result | Time (s) | Bug |
|---|---|---|---|
| test_startup_state | PASS | 0.2  |
| test_import_csv_details | PASS | 0.2  |
| test_import_errors_shown | PASS | 0.1  |
| test_delimiter_and_encoding_overrides | PASS | 0.1  |
| test_excel_sheet_choice_and_cancel | PASS | 0.2  |
| test_ctrl_o_shortcut_and_browse | PASS | 0.2  |
| test_drop_file_on_home | PASS | 0.3  |
| test_overview_cards_match_engine | PASS | 0.9  |
| test_explorer_search_paging_hiding | PASS | 1.9  |
| test_explorer_displays_values_faithfully | FAIL | 0.2  BUG-004 |
| test_eda_controls | PASS | 3.8  |
| test_column_detail_number_format | FAIL | 0.0  BUG-007 |
| test_quality_table_and_detail | PASS | 0.3  |
| test_cleaning_page_workflow | PASS | 1.1  |
| test_cleaning_method_switch_and_add_dialog | PASS | 0.4  |
| test_validation_page | PASS | 0.7  |
| test_export_buttons | PASS | 5.1  |
| test_export_all_overwrites_existing_files_without_asking | FAIL | 5.1  BUG-005 |
| test_busy_guard_and_repeated_clicks | PASS | 0.3  |
| test_close_while_busy_asks | PASS | 0.6  |
| test_resize_minimum_and_maximize | PASS | 2.3  |
| test_large_dataset_through_gui | PASS | 4.4  |

What these cover beyond the real walkthrough: CSV encoding/delimiter overrides, Excel sheet choice and cancel, Ctrl+O, synthetic file drop, explorer paging and column hiding, EDA method switches, the "Add operation" dialog, invalid JSON parameters, refusal to export over the source file, cancelling dialogs, the busy guard, closing while a task runs, minimum size and maximise, and a 120k-row dataset.

How they could mislead: message boxes and file dialogs are stubbed, so these tests prove the code path, not the dialog wording or the native dialog. Offscreen rendering does not show clipping or overlap, which is why the cramped cleaning page (BUG-013) was found only in the real walkthrough.

## Existing project GUI tests

The project's own suite contains 48 GUI tests (`test_gui`, `test_gui_about`, `test_gui_audit_089`, `test_gui_branding`, `test_gui_security_069`). All 48 passed in the baseline run (see TEST_EXECUTION_LOG.md). Their coverage of `gui/titlebar.py` is 36%, and the audit tests did not raise it (17% alone), so the custom title bar is mostly verified only through the real walkthrough (maximise, close).
