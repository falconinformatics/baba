# Feature Test Matrix — Baba 0.8.9

Inventory built by reading every module in `src/baba` (63 files, 11,880 lines including the GUI) and cross-checked in the self-review against the public API (`baba.__all__`: 19 names), the cleaning registry (20 operations: 6 SAFE, 14 APPROVAL, confirmed by `available_operations()` returning 20 in every clean venv) and the 9 GUI pages listed by `baba --smoke-test`.

Status key: **PASS** = verified against an independent expectation · **FAIL** = defect reproduced (bug ID) · **PARTIAL** = some aspects verified, some not · **NOT TESTED** = no evidence in this audit. "Existing" = the project's own suite; "Audit" = `QA_REPORTS/audit_tests`; "GUI-real" = real desktop walkthrough step (GUI_TEST_REPORT.md).

## Library: loading

| Feature | Evidence | Status |
|---|---|---|
| CSV: UTF-8, UTF-8-SIG, UTF-16 LE/BE (with and without BOM) detection | Audit `test_unicode_encodings_detected` (parametrised: utf-8, utf-8-sig, utf-16, utf-16-le) | PASS |
| CSV: cp1252 fallback with warning | Audit `test_cp1252_fallback_warns` | PASS |
| CSV: delimiter sniffing `, ; \t \|` and `sep=` directive | Audit `test_delimiters_sniffed`, `test_excel_sep_directive` | PASS |
| CSV: quoted newlines and delimiters | Audit `test_quoted_newlines_and_delimiters_preserved` | PASS |
| CSV: header auto mode | Audit `test_numeric_first_row_is_treated_as_data`, `test_numeric_header_names_are_lost_in_auto_mode` | PASS (documented behaviour, INFO-01) |
| CSV: type fidelity of code-like values | Audit `test_leading_zero_codes_survive_csv_load`; GUI-real G21 | **FAIL BUG-001** |
| CSV: duplicate and blank headers renamed | Audit `test_duplicate_and_blank_headers_renamed` | PASS |
| CSV: malformed rows error / skip, unclosed quote, wider first row | Audit tests (see list in TEST_EXECUTION_LOG.md) | PASS |
| Empty, binary, PNG-renamed, unsupported extension, missing path, bad types | Audit tests (see list in TEST_EXECUTION_LOG.md); GUI-real G20 (corrupt xlsx) | PASS |
| `na_values`, `nrows` options | Audit `test_na_values_and_nrows` | PASS |
| NUL bytes warned | Audit `test_nul_bytes_warned` | PASS |
| Excel: sheets, hidden sheets, `list_sheets`, dates | Audit `test_excel_sheets_hidden_and_dates` | PASS |
| Excel: formulas without cached values | Audit `test_excel_formulas_without_cached_values` | **FAIL BUG-003** |
| Excel: corrupted, truncated, ZIP bomb, ZIP without workbook, header-only, CSV-as-xlsx | Audit tests (see list in TEST_EXECUTION_LOG.md) | PASS |
| `.xls` (old format) | Existing `test_reader` (rejection message) | PASS |

## Library: analysis

| Feature | Evidence | Status |
|---|---|---|
| Numeric statistics (count, mean, sample std/var ddof=1, min, quartiles linear, max, IQR, zeros, negatives, infinities) | Audit: hand calculation, randomised comparison to `statistics`/scipy/pandas, constant column, ±inf, overflow, subnormal; GUI-real G5 | PASS |
| Skewness/kurtosis (bias-corrected, min observations 3/4) | Audit: exact `Fraction` hand calculation, scipy `bias=False` | PASS |
| Large integer exactness (>2^53) | Audit `test_large_integer_ids_are_reported_exactly` | **FAIL BUG-010** |
| Mode (multimodal → smallest + note) | Audit `test_multimodal_reports_smallest_mode_and_note` | PASS |
| Categorical proportions, top-N, other count | Audit `test_categorical_proportions_and_other_count` | PASS |
| Datetime range, text dates with explicit format | Audit tests (see list in TEST_EXECUTION_LOG.md) | PASS |
| Type inference (numeric text, dates, identifiers, booleans) | Existing `test_profiling`, `test_functional_069`; Audit overview checks | PASS (existing tests; not independently re-derived for every rule) |
| Correlation Pearson/Spearman pairwise, min obs 3, strong pairs | Audit vs scipy pairwise; GUI-real G8 | PASS (INFO-03) |
| Outliers IQR 1.5 / z-score 3 (ddof=1), not applicable for small/binary | Audit tests (see list in TEST_EXECUTION_LOG.md); GUI-real G10 vs numpy | PASS |
| Missing-value analysis: counts, patterns | Audit `test_missing_analysis_counts`; GUI-real G7 | PASS |
| Missing distribution buckets follow config | Code reading `eda/missing.py:157-168` | **FAIL BUG-014** (no test written) |
| Overview counts (rows, cols, types, duplicates, empty rows/cols, memory) | Audit `test_overview_counts_hand_checked`; GUI-real G2 vs pandas | PASS |
| Caching and invalidation, `which="original"` | Audit `test_which_original_vs_current_and_cache_invalidation` | PASS |
| Plots (7 kinds) incl. degenerate columns | Audit tests (see list in TEST_EXECUTION_LOG.md) | PASS (images not compared pixel by pixel) |

## Library: quality, cleaning, validation, history

| Feature | Evidence | Status |
|---|---|---|
| 14 quality checks, severities, recommendations | Existing `test_quality`, `test_functional_069`; GUI-real G11 | PASS |
| Leading-zero quality check | Unreachable for CSV-loaded numeric columns | **FAIL (part of BUG-001)** |
| SAFE ops: normalize_unicode_spaces | Audit `test_normalize_unicode_spaces_basic` PASS; `..._keeps_meaningful_joiners` FAIL | **FAIL BUG-002** |
| SAFE ops: trim_whitespace, whitespace_to_missing, drop_empty_rows | Audit tests (see list in TEST_EXECUTION_LOG.md) | PASS |
| SAFE ops: drop_empty_columns | Reproduction `repro_bug011` (0 × 0 result) | **FAIL BUG-011** |
| SAFE ops: drop_duplicates count vs plan | Audit `test_drop_duplicates_after_trimming_removes_more_than_reported` | **FAIL BUG-008** |
| APPROVAL ops: impute mean/median/mode, fill_missing_category, drop_missing_rows | Audit tests (see list in TEST_EXECUTION_LOG.md) | PASS |
| APPROVAL op: fill_value | Audit `test_fill_value_types` PASS; `..._bool_into_numeric_column` FAIL | **FAIL BUG-009** |
| APPROVAL ops: convert_type (numeric/integer/boolean/string/category), parse_dates, map_categories, standardize_case, replace_with_missing, drop_columns, drop_duplicates_by_keys, treat_outliers | Audit tests (see list in TEST_EXECUTION_LOG.md); GUI-real G14 (map_categories) | PASS |
| Plan JSON round trip, strict approval, validation of parameters/columns, unapproved ops never run | Audit tests (see list in TEST_EXECUTION_LOG.md) | PASS |
| stop_on_error, failed op leaves data unchanged, SKIPPED when no change, input never mutated | Audit tests (see list in TEST_EXECUTION_LOG.md) | PASS |
| Reset to original | Existing; GUI-real G19 | PASS |
| Validation report and detection of unrecorded changes | Audit tests (see list in TEST_EXECUTION_LOG.md); GUI-real G15 | PASS |
| History records and cleaning log export | Audit `test_cleaning_log_export_and_reopen` | PASS (INFO-07) |

## Library: export and reporting

| Feature | Evidence | Status |
|---|---|---|
| CSV/XLSX round trip, formula protection on/off | Audit tests (see list in TEST_EXECUTION_LOG.md) | PASS |
| Integer columns with gaps exported unchanged | Audit `test_integer_ids_with_a_gap_are_exported_unchanged`; GUI-real G16 file | **FAIL BUG-006** |
| Source file protected (incl. case variant on Windows) | Audit `test_export_refuses_source_file_including_case_variant` | PASS |
| Atomic writes, read-only target, Excel limits, tz-aware dates, control chars, NUL removal | Audit tests (see list in TEST_EXECUTION_LOG.md) | PASS |
| HTML report: self-contained, escaping hostile names/values, without charts, after cleaning | Audit tests (see list in TEST_EXECUTION_LOG.md); GUI-real G17 | PASS |
| Concurrency: threads analysing and cleaning | Audit tests (see list in TEST_EXECUTION_LOG.md) | PASS (threads in one process only) |
| Large data (1M rows) | PERFORMANCE_REPORT.md | PASS for the API (timings recorded); GUI NOT TESTED |

## Desktop GUI

| Feature | Evidence | Status |
|---|---|---|
| Launch `python -m baba <file>` / `baba` console script | GUI-real G1, G23; 3 clean venvs `--smoke-test` | PASS |
| Import page: Open dialog, error dialog, details | GUI-real G1, G20, G21; Audit GUI tests | PASS |
| Import: encoding/delimiter override, sheet picker, Ctrl+O, drag & drop | Audit GUI tests only (offscreen, synthetic drop) | PARTIAL |
| Overview cards and charts | GUI-real G2; Audit | PASS |
| Explorer: search, paging, hide columns | GUI-real G4; Audit | PASS |
| Explorer: number display | GUI-real G3, G21; Audit | **FAIL BUG-004** |
| Analyze: 6 tabs | GUI-real G5–G10; Audit | PASS except column detail **FAIL BUG-007** |
| Quality page | GUI-real G11 | PASS |
| Cleaning page: run safe, approve + confirm, reset, invalid JSON, add operation | GUI-real G12–G14, G19; Audit | PASS (usability **BUG-013**) |
| Validation page | GUI-real G15 | PASS |
| Export: CSV, HTML report | GUI-real G16, G17 | PASS |
| Export: XLSX, cleaning log | Audit GUI tests only | PARTIAL |
| Export everything to a folder | Audit only | **FAIL BUG-005** (real GUI NOT TESTED) |
| About page | GUI-real G22; Existing `test_gui_about` | PASS (INFO-02) |
| Custom title bar: maximise, close | GUI-real G18, G23 | PASS |
| Custom title bar: minimise, drag, edge resize, double-click | — | NOT TESTED |
| Busy guard, close while busy | Audit; observed once in GUI-real | PASS |
| Keyboard navigation, accessibility, HiDPI variants | — | NOT TESTED |
| Linux / macOS GUI | — | NOT TESTED |

## Packaging

| Feature | Evidence | Status |
|---|---|---|
| Build, twine check, metadata, one launcher, LICENSE, py.typed | PACKAGING_REPORT.md | PASS |
| Clean install + smoke on Python 3.10, 3.12, 3.14 (Windows) | PACKAGING_REPORT.md | PASS |
| Python 3.11, 3.13 | — | NOT TESTED locally |
| CHANGELOG matches release | `CHANGELOG.md:5-7` | **FAIL BUG-012** |

## Totals (counted by script from the rows above)

| Status | Rows |
|---|---|
| PASS | 53 |
| FAIL | 14 |
| PARTIAL | 2 |
| NOT TESTED | 4 |
| **Total** | **73** |

A row with any reproduced defect counts as FAIL (for example "Analyze: 6 tabs" fails because of the column-detail tab). Self-review correction: the first draft of this table showed typed totals (62/15/3/4 = 84) that did not match the rows; the numbers above were produced by parsing the table.
