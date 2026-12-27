# Bug Report — Baba 0.8.9 (commit e084447)

Every bug below was reproduced. "Evidence" names the failing audit test (in `QA_REPORTS/audit_tests/`), a screenshot from the real GUI session, or both. File and line numbers refer to the audited commit, read from a clean `git archive HEAD` snapshot. **No production code was changed.** Fixes are suggestions only.

Severity scale: CRITICAL (data loss/security/crash in a core path, no workaround), HIGH (silent wrong data in a common workflow), MEDIUM (wrong or misleading result, or silent destructive behaviour in a less common path), LOW (minor inaccuracy, cosmetic, or an edge case), INFO (observation, documentation, or design note). Priority: P1 fix before the next release, P2 next minor release, P3 backlog.

Totals: CRITICAL 0 · HIGH 1 · MEDIUM 5 · LOW 8 · INFO 7 (21 entries).

---

## BUG-001 — CSV import silently changes code-like values; export then writes the changed values
- **Severity:** HIGH · **Priority:** P1
- **Where:** `src/baba/io/reader.py:397` (`pd.read_csv(..., **read_kwargs)` with pandas' default type inference). The safeguard `src/baba/quality/checks.py:504` (leading-zero check) only looks at text columns, so it can never fire for a column that pandas has already turned into numbers.
- **Reproduce:**
  ```python
  open("zip.csv","w").write("zip,phone,ver,flag\n00123,+441234,1.10,TRUE\n04567,+449999,2.00,FALSE\n")
  b = BABA("zip.csv"); b.data   # zip 123/4567, phone 441234, ver 1.1/2.0, flag bool
  b.export("out.csv")           # out.csv holds 123, 441234, 1.1 ...
  ```
- **Expected:** Leading zeros, a leading `+` and trailing decimal zeros are kept (or the user is warned and can choose text), as the product promise "Make Data Trustworthy" implies.
- **Actual:** The values are changed on load with no warning in `source_info.warnings` and no quality finding. Exporting writes the changed values, so ZIP codes, account numbers, phone numbers and version strings are corrupted round-trip.
- **Evidence:** `test_qa_io.py::test_leading_zero_codes_survive_csv_load` FAILS. Reproduction (`repro_claims`, TEST_EXECUTION_LOG.md): loaded `zip [123, 4567] int64, phone [441234, 449999] int64, ver [1.1, 2.0], flag [True, False] bool`; warnings `[]`; quality checks `[]`; exported lines `123,441234,1.1,True` / `4567,449999,2.0,False` (so `TRUE` also comes back as `True`). Real GUI: `screenshots/26_explorer_precision_leading_zeros.jpg` (zip `00123` shown as `123`, `04567` as `4567`).
- **Suggested fix:** Read with `dtype=str` (or `dtype_backend` plus an object pass for columns matching `^[+-]?0\d|^\+`), then infer numeric types in Baba's own inference, which already detects numeric text. At minimum add a load warning when a column parsed as numeric had leading zeros or a `+` in the raw text.

## BUG-002 — The default "safe" clean removes ZWNJ/ZWJ, changing the meaning of Persian, Arabic, Indic text and emoji
- **Severity:** MEDIUM · **Priority:** P1
- **Where:** `src/baba/_unicode.py:19-20` (`INVISIBLE_REMOVED` includes `​-‏`, so U+200C ZWNJ and U+200D ZWJ). Used by `normalize_unicode_spaces` (`src/baba/cleaning/text.py`), which is a SAFE operation and runs on `b.clean()` with no plan. `src/baba/cleaning/recommendations.py:18` states the risk as "None expected: only invisible characters change."
- **Reproduce:** `BABA(data=pd.DataFrame({"t":["می‌خواهم","👨‍👩‍👧"]})).clean()` → the Persian word loses its ZWNJ (a different spelling) and the family emoji splits into three emoji.
- **Expected:** ZWNJ/ZWJ are kept: they are meaningful in these scripts and in emoji sequences. Only zero-width space, BOM and similar characters should go.
- **Actual:** They are removed silently by a step described as risk-free.
- **Evidence:** `test_qa_cleaning.py::test_normalize_unicode_spaces_keeps_meaningful_joiners` FAILS.
- **Suggested fix:** Remove U+200C and U+200D from `INVISIBLE_REMOVED` (keep U+200B, U+200E/F handling under review), and correct the risk text.

## BUG-003 — Excel formula cells without cached values load as all-missing with no warning
- **Severity:** MEDIUM · **Priority:** P2
- **Where:** `src/baba/io/reader.py:510` (`load_workbook(..., data_only=True)`).
- **Reproduce:** Create an xlsx with openpyxl containing `=A2*2` in column B (never opened in Excel, so it has no cached values) → `BABA("f.xlsx").data["B"]` is all NaN. `source_info.warnings` is empty.
- **Expected:** A warning that formula cells had no stored results (open and save the file in Excel first), or the formula text loaded with a warning.
- **Actual:** The column looks like a genuinely empty column. The safe clean then deletes it as an "empty column".
- **Evidence:** `test_qa_io.py::test_excel_formulas_without_cached_values` FAILS. Reproduction (`repro_claims`): column b `[nan, nan, nan, nan]`, warnings `[]`; after `clean()` the columns are `['a']` (the formula column was deleted as empty).
- **Suggested fix:** When a cell's value is `None` under `data_only=True`, check the same cell in a `data_only=False` pass (or check the formula cell type) and add a warning.

## BUG-004 — Data Explorer shows floating-point values with only 6 significant digits
- **Severity:** MEDIUM · **Priority:** P1
- **Where:** `src/baba/gui/widgets/common.py:74-80` (`_format`: `f"{value:.6g}"`).
- **Reproduce:** Load `precision_qa.csv`, open Explorer.
- **Expected:** Values shown as stored (`1234567.891`, `50123.45`, `43788.79`).
- **Actual:** `1.23457e+06`, `50123.4`, `43788.8`. Users inspecting or checking data see wrong numbers. Search on the displayed text also cannot find `50123.45`.
- **Evidence:** `test_qa_gui.py::test_explorer_displays_values_faithfully` FAILS. Real GUI: `screenshots/03_explorer_income_6sig.jpg`, `26_explorer_precision_leading_zeros.jpg`.
- **Suggested fix:** Use `repr`-style shortest round-trip formatting (`format(value, "")` or `numpy.format_float_positional(value, trim="-")`), with no exponent below about 1e15.
- **Note:** The separate GUI-change requirements work in progress in the main checkout (uncommitted, not part of the audited 0.8.9) targets Statistics formatting. It may or may not cover this Explorer formatter.

## BUG-005 — "Export everything to a folder…" silently overwrites existing files
- **Severity:** MEDIUM · **Priority:** P2
- **Where:** `src/baba/gui/pages/export.py:136-155` (`export_all` writes `<stem>_cleaned.csv`, `eda_report.html`, `cleaning_log.csv` with the engine default `overwrite=True`, and does not check for existing files or ask).
- **Reproduce:** Put an `eda_report.html` with your own content in a folder, then choose that folder in Export everything.
- **Expected:** A confirmation listing the files that will be replaced (the single-file exports get the OS "replace?" prompt from the native save dialog; the folder export has no equivalent).
- **Actual:** The existing files are replaced without a prompt.
- **Evidence:** `test_qa_gui.py::test_export_all_overwrites_existing_files_without_asking` FAILS (the test asserts the user's file survives or is asked about).
- **Suggested fix:** Check for existing targets and ask once (Replace all / Cancel), or write into a new timestamped subfolder.

## BUG-006 — Exported cleaned data writes integer IDs as floats when a column has a gap
- **Severity:** MEDIUM · **Priority:** P2
- **Where:** pandas widens an integer column that contains a missing value to `float64` on load (`io/reader.py:397`), and `io/exporter.py` writes floats as they are.
- **Reproduce:** CSV with `customer_id` `1000, (blank), 1002` → `b.export("out.csv")` writes `1000.0`, `1002.0`. Found during the real GUI session: `baba-qa-scratch/data/customers_qa_cleaned.csv` started with `1000.0,86.0,43788.79,...`.
- **Expected:** `1000` (the value as it appeared in the source).
- **Actual:** `1000.0`. Every ID and integer column with a gap changes its text form, which breaks joins and lookups downstream.
- **Evidence:** `test_qa_io.py::test_integer_ids_with_a_gap_are_exported_unchanged` (added in the self-review) FAILS. Exported file seen in the GUI session (G16).
- **Suggested fix:** Convert float columns whose non-missing values are all integral to nullable `Int64` before export, or read with `dtype_backend="numpy_nullable"`.

## BUG-007 — Column detail panel shows statistics with 4 significant digits or scientific notation
- **Severity:** LOW · **Priority:** P2
- **Where:** `src/baba/gui/pages/eda.py:30-36` (`_fmt`: `f"{value:,.4g}"` below 1e6, `.4e` above).
- **Reproduce:** Analyze → Column detail → income.
- **Expected:** The same precision as the Statistics tab.
- **Actual:** `mean 2.313e+04`, `max 8.47e+04`. For customer_id: mean `1,059` while the Statistics tab shows `1058.7` (pandas: 1058.6967) for the same column. Median `1,058` vs `1058.5`. Self-review correction: an earlier draft attributed these numbers to the age column; the screenshot shows customer_id (different numbers for the same statistic on two tabs).
- **Evidence:** `test_qa_gui.py::test_column_detail_number_format` FAILS. Real GUI: `screenshots/07_column_detail_income_4sig.jpg`, `06_column_detail_customer_id.jpg`.
- **Note:** This is the exact item named in the GUI-change requirements (section 5). It is open in 0.8.9.

## BUG-008 — Safe clean removes more duplicate rows than the plan says
- **Severity:** LOW · **Priority:** P3
- **Where:** the plan is built on the raw data (`cleaning/recommendations.py`), but execution runs `trim_whitespace` and `whitespace_to_missing` before `drop_duplicates`, so rows that only differed by spaces become duplicates.
- **Reproduce:** Rows `"a"`, `"a "`, `"a"` → the plan says "1 duplicate row", and execution removes 2.
- **Expected:** The reported number matches what happens, or the description says "at least".
- **Actual:** The history records 2 and the plan said 1. The result is correct, but the preview is wrong.
- **Evidence:** `test_qa_cleaning.py::test_drop_duplicates_after_trimming_removes_more_than_reported` FAILS (asserts they agree). Reproduction (`repro_claims`): quality says "1 row(s) (33.3%) exactly repeat an earlier row"; after `clean()` the shape is (1, 2), so 2 rows were removed.

## BUG-009 — `fill_value=True` into a numeric column silently writes 1
- **Severity:** LOW · **Priority:** P3
- **Where:** `src/baba/cleaning/missing_values.py:146` (`int(value)` accepts `bool` because `bool` is a subclass of `int`).
- **Reproduce:** `fill_value` with `value=True` on a float column → the gaps become `1.0`, with no warning.
- **Expected:** Rejected, as the boolean-column branch (line 142-143) rejects non-bools.
- **Evidence:** `test_qa_cleaning.py::test_fill_value_bool_into_numeric_column` FAILS.

## BUG-010 — Statistics of int64 values above 2^53 lose precision
- **Severity:** LOW · **Priority:** P3
- **Where:** `src/baba/eda/statistics.py` converts to float64 before computing min/max.
- **Reproduce:** Column `[9007199254740993, 9007199254740995]` → min reported as `9007199254740992`.
- **Expected:** Exact min/max for integer columns (IDs, snowflake keys).
- **Evidence:** `test_qa_statistics.py::test_large_integer_ids_are_reported_exactly` FAILS.

## BUG-011 — Safe clean can reduce a dataset to 0 × 0, producing an export Baba itself cannot reopen
- **Severity:** LOW · **Priority:** P3
- **Where:** `src/baba/cleaning/duplicates.py:117-118` (`drop_empty_columns` drops every all-missing column with no "keep at least one" guard). By contrast `drop_columns` (line 137) refuses to drop all columns.
- **Reproduce:** `BABA(data=pd.DataFrame({"a":[None,None]})).clean()` → shape `(0, 0)`. Export writes a file containing only `\r\n`. Reopening it raises `EmptyDatasetError`.
- **Expected:** Consistent with `drop_columns`: refuse or warn.
- **Evidence:** reproduction script output (TEST_EXECUTION_LOG.md, `repro_bug011`): `after safe clean shape: (0, 0) ok: True`, `exported bytes: b'\r\n'`, `reopen: EmptyDatasetError The file contains no data`. The opposite behaviour of `drop_columns` is confirmed by `test_qa_cleaning.py::test_drop_columns_refuses_all_and_logs` (passes). Self-review correction: an earlier draft cited `test_edge_shaped_datasets` as evidence, but that test only asserts `shape[1] >= 0` and proves nothing about this bug.

## BUG-012 — CHANGELOG says 0.8.9 is "Not yet released"
- **Severity:** LOW · **Priority:** P2
- **Where:** `CHANGELOG.md:5-7`. Tag `v0.8.9` exists and 0.8.9 is on PyPI (published 2026-12-16). The release checklist step in `docs/DEVELOPMENT.md` (set the date) was skipped. The sdist on PyPI ships this text.

## BUG-013 — Cleaning page: approval table shows only 2–3 rows at a common laptop size, even maximised
- **Severity:** LOW (usability) · **Priority:** P2
- **Where:** `src/baba/gui/pages/cleaning.py` layout: three stacked panels share the height equally.
- **Evidence:** `screenshots/13_cleaning_initial_cramped.jpg` (1 safe row, ~2 approval rows visible), `22_cleaning_maximized_cramped.jpg` (maximised: still ~2.5 rows). With 20+ proposals the user has to scroll a tiny table.
- **Suggested fix:** Give the approval table a stretch factor, or put the panels in a splitter.

## BUG-014 — Missing-value distribution buckets ignore the configured thresholds
- **Severity:** LOW · **Priority:** P3
- **Where:** `src/baba/eda/missing.py:157-168` hardcodes 5 / 30 / 50 percent. `BABAConfig.moderate_missing_threshold` (30) and `high_missing_threshold` (50), `config.py:80-81`, are used elsewhere but not here. Changing the config changes the quality findings but not this distribution, so the two disagree. (Verified in the self-review: the claim "hardcoded" was re-checked against the source and holds.)

---

## INFO items

| ID | Observation | Evidence |
|---|---|---|
| INFO-01 | CSV header `auto` mode treats a numeric header row (`2023,2024`) as data and names the columns `column_1…`. This is documented and a warning is emitted, but users may not notice it | `test_qa_io.py::test_numeric_header_names_are_lost_in_auto_mode` (passes: asserts the documented behaviour) |
| INFO-02 | About page shows "© Falcon Informatics. All rights reserved." next to "GNU General Public License v3.0". Not legally contradictory (copyright notice plus licence), but confusing wording for a GPL project | screenshots/27_about.jpg |
| INFO-03 | The correlation heatmap includes the identifier column `customer_id` even though the profile flags it as a potential identifier | screenshots/09_correlation.jpg |
| INFO-04 | EDA charts are drawn on the GUI thread in the Analyze page. Not measurable as a freeze at 123 rows; at 1M rows GUI responsiveness was NOT TESTED | code: `gui/pages/eda.py` |
| INFO-05 | Overview "Missing cells" card text wraps to two lines at the default window size (cosmetic) | screenshots/02_overview.jpg |
| INFO-07 | Self-review correction: first drafted as a LOW bug. Auto-proposed operation parameters (for example `{"mapping": {"london": "London"}}`, placeholder lists `["?", "unknown"]`) are derived from cell values and are written to the cleaning history and `cleaning_log.csv`. `history/operations.py:3-4` says records hold "parameters only; cell contents of the dataset are never copied" and CHANGELOG.md:414 says "no cell contents logged". Because parameters are explicitly recorded, this is a wording tension, not a defect. Users who share logs should know that parameter values can contain data values | screenshots/16_cleaning_approved_run.jpg |
| INFO-06 | The repository's own `.venv` is stale: `include-system-site-packages = true`, an editable baba 0.5.0b1 pointing to a folder that no longer exists, and a leftover `baba-gui.exe`. Not shipped. The audit used a fresh venv | environment check, TEST_EXECUTION_LOG.md |
