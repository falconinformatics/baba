# Test Execution Log — Baba 0.8.9 audit

> Edited on 27 December 2026 for publication: local folders are written as `<scratch>`, and the screenshots were cropped to the application window with folder paths covered. No finding, number or result was changed. The raw tool output named here (`QA_REPORTS/raw/`) contains machine paths and is kept locally, not in the repository.

Dates: 2026-12-16/17. Machine: Windows 10 Home 19045. Shell: Git Bash and PowerShell, driven by Claude Code.
Scratch folder (all venvs, builds, caches, generated data): `<scratch>` (emptied at the end of the audit except `venv312`, which another session is still using; see the note on the shared virtual environment). Raw evidence was copied first to `QA_REPORTS/raw/`: both JUnit XML files, both coverage JSON files, full pytest outputs, `perf.jsonl`, the install/smoke matrices, reproduction outputs and the two synthetic test datasets. Reproduction and timing scripts are in `QA_REPORTS/audit_tests/`.
Repository state preserved: no file outside `QA_REPORTS/` was created or modified by the audit; nothing was committed, pushed, tagged or published.

The audit ran in two Claude Code sessions. The first session did discovery, the baseline run, wrote the audit tests and did the real GUI walkthrough. The second session took over when the user started separate GUI-change work in the same checkout. From then on, everything ran against a clean `git archive HEAD` snapshot installed non-editable, so uncommitted edits in the working copy could not affect results.

## Commands (in order)

### Session 1 — discovery, baseline, audit tests, GUI walkthrough
| # | Command (abridged paths) | Purpose | Outcome |
|---|---|---|---|
| 1 | `git status`, `git log`, file listing, reading every file under `src/baba`, `pyproject.toml`, README, CHANGELOG, docs, CI workflow | Discovery and feature inventory | Inventory in FEATURE_TEST_MATRIX.md |
| 2 | Inspect `.venv\pyvenv.cfg`, `pip list` in repo `.venv` | Environment check | Stale venv found (INFO-06); not used |
| 3 | `uv venv venv312 -p 3.12` + `pip install -e ".[dev]" bandit pip-audit vulture` | Fresh test environment | pandas 3.1.2, numpy 2.5.5, PySide6 6.12.1, matplotlib 3.11.2, openpyxl 3.1.5, scipy 1.18.1, pytest 9.2.0 |
| 4 | (2026-12-17 ~18:00, before any GUI-change edits existed) `QT_QPA_PLATFORM=offscreen python -m pytest tests --junitxml junit-existing.xml --cov=baba --cov-branch --cov-report json:...` | Baseline: existing suite | 546 tests: 544 passed, 2 skipped (X11/Wayland-only; POSIX permissions), 325 s wall |
| 5 | `python -m pytest QA_REPORTS/audit_tests/test_qa_<module>.py` (iteratively, per module) | Develop audit tests | Test bugs fixed (not Baba bugs): pandas-3 mixed date parsing in a test, `nul.csv` reserved name on Windows, non-unique index construction, a `waitUntil` helper. Each fix changed only the audit test, never the expectation about Baba |
| 6 | `python -m baba "...\data\customers_qa.csv"` (background) + computer use (full-screen control approved by the user) | Real GUI walkthrough | 23 steps, GUI_TEST_REPORT.md; process `exit=0`, empty stdout/stderr |

### Session 2 — performance, packaging, final runs, self-review
| # | Command | Purpose | Outcome |
|---|---|---|---|
| 7 | `git archive HEAD -o head.tar`; `tar -xf head.tar -C head-src`; `pip install --force-reinstall --no-deps ./head-src` | Isolate from the other session's uncommitted edits | `baba 0.8.9` imported from `venv312\Lib\site-packages\baba` |
| 8 | `python perf_benchmark.py 10000 <dir>` (first run) | Performance | Memory probe returned 0 (ctypes 64-bit handle bug in the audit script); script fixed, results discarded |
| 9 | `python perf_benchmark.py {10000,100000,1000000} <dir>` | Performance (rerun) | PERFORMANCE_REPORT.md. An attempt using `/usr/bin/time` failed (not installed) and was rerun without it |
| 10 | `python -m build --outdir dist` (in head-src); `twine check dist/*` | Packaging | Both PASSED |
| 11 | Python `zipfile`/`tarfile` listing of wheel and sdist; `unzip -p ... METADATA` | Artifact inspection | PACKAGING_REPORT.md |
| 12 | `uv venv ...` | Clean venvs | Failed: `uv` not on PATH in this session; replaced by `python -m venv` |
| 13 | `<py3.10.22/3.12.7/3.14.11> -m venv cleanXX`; `pip install baba-0.8.9-py3-none-any.whl`; `pip check`; `baba --version` | Clean install matrix | All pass |
| 14 | `smoke_time.py` (3 × `baba --smoke-test`, then an API round trip) per venv | GUI start-up and API smoke | All rc 0; first attempt failed only because the script used a relative exe path |
| 15 | `ruff check src tests`; `ruff format --check src tests`; `mypy src`; `bandit -q -r src`; `vulture src --min-confidence 60`; `pip-audit -l` | Static analysis | PACKAGING_REPORT.md |
| 16 | `python -m pytest -c audit-pytest.ini --rootdir QA_REPORTS/audit_tests QA_REPORTS/audit_tests --junitxml junit-audit.xml --cov --cov-config audit-coveragerc --cov-report json:cov-audit.json` (offscreen) | Full audit suite, one run | 209 tests: 199 passed, 10 failed, 120.7 s wall |
| 17 | `python junit_summary.py junit-*.xml` | Counts from logs | Tables below |
| 18 | Coverage union script (merging executed lines/arcs from both JSON files) | Combined coverage | COVERAGE_REPORT.md |
| 19 | `repro_bug011.py`, `repro_claims.py` | Self-review: confirm bug details not covered by tests | Output quoted in BUG_REPORT.md |
| 20 | Independent pandas/numpy checks of GUI values (search count, IQR bounds, overview counts, Statistics tab) | Self-review of GUI claims | All matched; one mislabelled screenshot corrected |
| 21 | `pip install --no-deps -e <checkout>` in venv312 | Restore venv312 to its original editable state | Done (see the note on the shared virtual environment) |
| 22 | `rm -rf` of every scratch item except `venv312`; `git status --short` | Cleanup | Scratch emptied except `venv312`; the audit added only `QA_REPORTS/` (the other `M`/`??` entries belong to the separate GUI-change session) |

## Note: shared virtual environment

At the end of the audit, a process check showed the separate GUI-change session launching Baba from the audit's `venv312` (started 18:55), while `venv312` held the non-editable HEAD snapshot (about 18:27–19:05). The audit restored the editable install and alerted that session. That session replied that its runs were **not** affected: every launch set `PYTHONPATH` to the checkout's `src`, which Python searches before site-packages, and its screenshots show features that exist only in the edited code. The second Python process was the base-interpreter child process that the Windows venv launcher starts, not a separate launch. This rests on that session's report; the audit did not check it independently. `venv312` was left in place because that session still uses it to run the app; it will delete the scratch folder when it is no longer needed. The audit's own results are unaffected: every audit run finished before the restore and imported the intended snapshot.

## Self-review corrections made to the reports
1. Walkthrough tally corrected from "19 PASS / 4 FAIL" to 20 / 3 (it did not match the table).
2. Screenshot 06 shows `customer_id`, not `age`; renamed and BUG-007 text corrected.
3. Feature-matrix totals were typed (84 rows) and wrong; recounted by script (73 rows).
4. BUG-011 cited a test that does not prove it; replaced with a recorded reproduction.
5. Draft LOW bug "history copies cell values" downgraded to INFO-07 after re-reading the exact documentation wording.
6. Unverified statements removed from PERFORMANCE_REPORT.md and COVERAGE_REPORT.md (cache explanation, branch-miss explanation); the claim that bug lines were already executed by the existing suite was verified line by line.
7. The "missing buckets hardcoded" claim was re-checked in source and holds (BUG-014).

## Per-test results

### <scratch>/out/junit-existing.xml

Total 546: PASS 544, SKIP 2; summed test time 285.0 s

| Module | Tests | PASS | FAIL | ERROR | SKIP |
|---|---|---|---|---|---|
| test_about | 8 | 8 | 0 | 0 | 0 |
| test_api | 8 | 8 | 0 | 0 | 0 |
| test_audit_089 | 43 | 43 | 0 | 0 | 0 |
| test_audit_regressions | 15 | 15 | 0 | 0 | 0 |
| test_branding | 33 | 33 | 0 | 0 | 0 |
| test_cleaning | 24 | 24 | 0 | 0 | 0 |
| test_docs | 15 | 15 | 0 | 0 | 0 |
| test_eda | 16 | 16 | 0 | 0 | 0 |
| test_examples | 7 | 7 | 0 | 0 | 0 |
| test_functional_069 | 147 | 147 | 0 | 0 | 0 |
| test_gui | 8 | 8 | 0 | 0 | 0 |
| test_gui_about | 11 | 11 | 0 | 0 | 0 |
| test_gui_audit_089 | 2 | 2 | 0 | 0 | 0 |
| test_gui_branding | 23 | 23 | 0 | 0 | 0 |
| test_gui_security_069 | 4 | 4 | 0 | 0 | 0 |
| test_packaging | 7 | 6 | 0 | 0 | 1 |
| test_profiling | 20 | 20 | 0 | 0 | 0 |
| test_quality | 8 | 8 | 0 | 0 | 0 |
| test_reader | 22 | 22 | 0 | 0 | 0 |
| test_readme | 3 | 3 | 0 | 0 | 0 |
| test_release_069 | 15 | 15 | 0 | 0 | 0 |
| test_release_regressions | 22 | 21 | 0 | 0 | 1 |
| test_result_helpers | 5 | 5 | 0 | 0 | 0 |
| test_security_069 | 56 | 56 | 0 | 0 | 0 |
| test_shape_statistics | 15 | 15 | 0 | 0 | 0 |
| test_validation_export | 9 | 9 | 0 | 0 | 0 |

| Status | Test | Message |
|---|---|---|
| SKIP | tests.unit.test_packaging::test_missing_display_gives_an_actionable_error | X11/Wayland only |
| SKIP | tests.unit.test_release_regressions::test_exported_file_has_normal_permissions | POSIX permissions |

### <scratch>/out/junit-audit.xml

Total 209: FAIL 10, PASS 199; summed test time 91.0 s

| Module | Tests | PASS | FAIL | ERROR | SKIP |
|---|---|---|---|---|---|
| test_qa_cleaning | 39 | 36 | 3 | 0 | 0 |
| test_qa_engine_security | 26 | 26 | 0 | 0 | 0 |
| test_qa_gui | 22 | 19 | 3 | 0 | 0 |
| test_qa_io | 52 | 49 | 3 | 0 | 0 |
| test_qa_statistics | 70 | 69 | 1 | 0 | 0 |

| Status | Test | Message |
|---|---|---|
| FAIL | test_qa_cleaning::test_normalize_unicode_spaces_keeps_meaningful_joiners | AssertionError: safe default clean altered text; quality flagged ['invisible_characters'] assert ['میخواهم', '👨👩👧', 'ok'] == ['می\u200cخوا...u200d👧', 'ok']      |
| FAIL | test_qa_cleaning::test_drop_duplicates_after_trimming_removes_more_than_reported | AssertionError: plan said 1 duplicate(s); clean removed 2 assert 2 == 1  +  where 1 = QualityIssue(check='duplicate_rows', title='Exact duplicate rows', descrip |
| FAIL | test_qa_cleaning::test_fill_value_bool_into_numeric_column | AssertionError: assert ('success' == 'failed'      - failed   + success or np.float64(1.0) != 1) |
| FAIL | test_qa_gui::test_explorer_displays_values_faithfully | AssertionError: explorer shows ['1.23457e+06', '50123.4'] assert ['1.23457e+06', '50123.4'] == ['1234567.891', '50123.45']      At index 0 diff: '1.23457e+06' ! |
| FAIL | test_qa_gui::test_column_detail_number_format | AssertionError: a mean of 50,123.45 is shown in scientific notation assert '5.012e+04' not in '<table widt.../tr></table>'      '5.012e+04' is contained here: [ |
| FAIL | test_qa_gui::test_export_all_overwrites_existing_files_without_asking | AssertionError: an existing eda_report.html was replaced without confirmation assert (False or '<!DOCTYPE ht.../body></html>' == "someone else's report"      -  |
| FAIL | test_qa_io::test_leading_zero_codes_survive_csv_load | AssertionError: assert [123, 4567, 10001] == ['00123', '04567', '10001']      At index 0 diff: 123 != '00123'   Use -v to get more diff |
| FAIL | test_qa_io::test_integer_ids_with_a_gap_are_exported_unchanged | AssertionError: assert '1000.0' == '1000'      - 1000   + 1000.0   ?     ++ |
| FAIL | test_qa_io::test_excel_formulas_without_cached_values | AssertionError: formula cells were loaded as missing values without any warning assert False  +  where False = any(<generator object test_excel_formulas_without |
| FAIL | test_qa_statistics::test_large_integer_ids_are_reported_exactly | AssertionError: assert 9007199254740992.0 == (9007199254740992 + 1)  +  where 9007199254740992.0 = NumericStats(count=3, infinite_count=0, mean=9007199254740994 |

### Every audit test (from junit-audit.xml)

| Module | Test | Result | Time (s) |
|---|---|---|---|
| test_qa_cleaning | `test_registry_counts_match_readme` | PASS | 0.00 |
| test_qa_cleaning | `test_trim_whitespace_only_strings_touched` | PASS | 0.03 |
| test_qa_cleaning | `test_whitespace_to_missing` | PASS | 0.01 |
| test_qa_cleaning | `test_normalize_unicode_spaces_basic` | PASS | 0.01 |
| test_qa_cleaning | `test_normalize_unicode_spaces_keeps_meaningful_joiners` | FAIL | 0.07 |
| test_qa_cleaning | `test_drop_empty_rows_and_columns` | PASS | 0.08 |
| test_qa_cleaning | `test_drop_duplicates_after_trimming_removes_more_than_reported` | FAIL | 0.04 |
| test_qa_cleaning | `test_drop_duplicates_refuses_columns` | PASS | 0.01 |
| test_qa_cleaning | `test_unapproved_operation_never_runs` | PASS | 0.00 |
| test_qa_cleaning | `test_impute_mean_median_values` | PASS | 0.02 |
| test_qa_cleaning | `test_impute_on_integer_nullable_with_fraction_widens` | PASS | 0.36 |
| test_qa_cleaning | `test_impute_text_column_fails_and_data_unchanged` | PASS | 0.01 |
| test_qa_cleaning | `test_impute_mode_tie_warns` | PASS | 0.01 |
| test_qa_cleaning | `test_fill_value_types[col0-0-0.0]` | PASS | 0.01 |
| test_qa_cleaning | `test_fill_value_types[col1-Z-Z]` | PASS | 0.01 |
| test_qa_cleaning | `test_fill_value_types[col2-2024-02-02-expected2]` | PASS | 0.80 |
| test_qa_cleaning | `test_fill_value_types[col3-new-new]` | PASS | 0.01 |
| test_qa_cleaning | `test_fill_value_bool_into_numeric_column` | FAIL | 0.01 |
| test_qa_cleaning | `test_fill_missing_category_and_drop_missing_rows` | PASS | 0.03 |
| test_qa_cleaning | `test_convert_type_numeric_with_separators` | PASS | 0.24 |
| test_qa_cleaning | `test_convert_type_integer_rejects_fraction_and_inf` | PASS | 0.01 |
| test_qa_cleaning | `test_convert_type_boolean_mapping` | PASS | 0.01 |
| test_qa_cleaning | `test_convert_type_string_and_category` | PASS | 0.17 |
| test_qa_cleaning | `test_parse_dates_explicit_and_ambiguous` | PASS | 0.20 |
| test_qa_cleaning | `test_map_categories_and_standardize_case` | PASS | 0.02 |
| test_qa_cleaning | `test_replace_with_missing_numeric_and_text` | PASS | 0.01 |
| test_qa_cleaning | `test_drop_columns_refuses_all_and_logs` | PASS | 0.01 |
| test_qa_cleaning | `test_drop_duplicates_by_keys_keep_last` | PASS | 0.01 |
| test_qa_cleaning | `test_treat_outliers_actions[clip]` | PASS | 0.02 |
| test_qa_cleaning | `test_treat_outliers_actions[set_missing]` | PASS | 0.02 |
| test_qa_cleaning | `test_treat_outliers_actions[remove_rows]` | PASS | 0.02 |
| test_qa_cleaning | `test_plan_json_round_trip_and_strict_approval` | PASS | 0.00 |
| test_qa_cleaning | `test_plan_validation_rejects_bad_parameters_and_columns` | PASS | 0.00 |
| test_qa_cleaning | `test_clean_rejects_non_plan` | PASS | 0.00 |
| test_qa_cleaning | `test_stop_on_error_and_failed_op_leaves_data` | PASS | 0.03 |
| test_qa_cleaning | `test_no_change_is_recorded_as_skipped` | PASS | 0.02 |
| test_qa_cleaning | `test_execute_plan_does_not_mutate_input` | PASS | 0.02 |
| test_qa_cleaning | `test_history_and_validation_after_full_workflow` | PASS | 0.57 |
| test_qa_cleaning | `test_validation_detects_unrecorded_change` | PASS | 0.05 |
| test_qa_engine_security | `test_public_api_exports` | PASS | 0.00 |
| test_qa_engine_security | `test_constructor_contract` | PASS | 0.00 |
| test_qa_engine_security | `test_caller_dataframe_never_modified` | PASS | 0.52 |
| test_qa_engine_security | `test_non_unique_index_and_non_string_columns_normalised` | PASS | 0.01 |
| test_qa_engine_security | `test_config_rejects_invalid[kwargs0]` | PASS | 0.00 |
| test_qa_engine_security | `test_config_rejects_invalid[kwargs1]` | PASS | 0.00 |
| test_qa_engine_security | `test_config_rejects_invalid[kwargs2]` | PASS | 0.00 |
| test_qa_engine_security | `test_config_rejects_invalid[kwargs3]` | PASS | 0.00 |
| test_qa_engine_security | `test_config_rejects_invalid[kwargs4]` | PASS | 0.00 |
| test_qa_engine_security | `test_config_rejects_invalid[kwargs5]` | PASS | 0.00 |
| test_qa_engine_security | `test_config_rejects_invalid[kwargs6]` | PASS | 0.00 |
| test_qa_engine_security | `test_config_rejects_invalid[kwargs7]` | PASS | 0.00 |
| test_qa_engine_security | `test_config_rejects_invalid[kwargs8]` | PASS | 0.00 |
| test_qa_engine_security | `test_config_changes_results` | PASS | 0.01 |
| test_qa_engine_security | `test_which_original_vs_current_and_cache_invalidation` | PASS | 0.06 |
| test_qa_engine_security | `test_plot_kinds_and_errors` | PASS | 0.78 |
| test_qa_engine_security | `test_plots_on_degenerate_columns` | PASS | 0.37 |
| test_qa_engine_security | `test_repeated_and_concurrent_execution` | PASS | 0.41 |
| test_qa_engine_security | `test_concurrent_clean_and_analyze_consistent` | PASS | 3.05 |
| test_qa_engine_security | `test_engine_usable_after_errors` | PASS | 0.19 |
| test_qa_engine_security | `test_edge_shaped_datasets` | PASS | 0.21 |
| test_qa_engine_security | `test_high_dimensional_and_mixed_types` | PASS | 38.20 |
| test_qa_engine_security | `test_report_escapes_hostile_names_and_values` | PASS | 1.64 |
| test_qa_engine_security | `test_report_without_charts_and_after_cleaning` | PASS | 6.72 |
| test_qa_engine_security | `test_no_dangerous_calls_or_modules` | PASS | 0.83 |
| test_qa_engine_security | `test_no_hardcoded_secrets` | PASS | 0.06 |
| test_qa_gui | `test_startup_state` | PASS | 0.23 |
| test_qa_gui | `test_import_csv_details` | PASS | 0.19 |
| test_qa_gui | `test_import_errors_shown` | PASS | 0.13 |
| test_qa_gui | `test_delimiter_and_encoding_overrides` | PASS | 0.14 |
| test_qa_gui | `test_excel_sheet_choice_and_cancel` | PASS | 0.23 |
| test_qa_gui | `test_ctrl_o_shortcut_and_browse` | PASS | 0.17 |
| test_qa_gui | `test_drop_file_on_home` | PASS | 0.27 |
| test_qa_gui | `test_overview_cards_match_engine` | PASS | 0.92 |
| test_qa_gui | `test_explorer_search_paging_hiding` | PASS | 1.88 |
| test_qa_gui | `test_explorer_displays_values_faithfully` | FAIL | 0.15 |
| test_qa_gui | `test_eda_controls` | PASS | 3.82 |
| test_qa_gui | `test_column_detail_number_format` | FAIL | 0.01 |
| test_qa_gui | `test_quality_table_and_detail` | PASS | 0.33 |
| test_qa_gui | `test_cleaning_page_workflow` | PASS | 1.09 |
| test_qa_gui | `test_cleaning_method_switch_and_add_dialog` | PASS | 0.41 |
| test_qa_gui | `test_validation_page` | PASS | 0.71 |
| test_qa_gui | `test_export_buttons` | PASS | 5.12 |
| test_qa_gui | `test_export_all_overwrites_existing_files_without_asking` | FAIL | 5.06 |
| test_qa_gui | `test_busy_guard_and_repeated_clicks` | PASS | 0.28 |
| test_qa_gui | `test_close_while_busy_asks` | PASS | 0.62 |
| test_qa_gui | `test_resize_minimum_and_maximize` | PASS | 2.30 |
| test_qa_gui | `test_large_dataset_through_gui` | PASS | 4.39 |
| test_qa_io | `test_unicode_encodings_detected[utf-8-utf-8]` | PASS | 0.02 |
| test_qa_io | `test_unicode_encodings_detected[utf-8-sig-utf-8-sig]` | PASS | 0.02 |
| test_qa_io | `test_unicode_encodings_detected[utf-16-utf-16]` | PASS | 0.02 |
| test_qa_io | `test_unicode_encodings_detected[utf-16-le-utf-16-le]` | PASS | 0.02 |
| test_qa_io | `test_cp1252_fallback_warns` | PASS | 0.02 |
| test_qa_io | `test_delimiters_sniffed[,]` | PASS | 0.01 |
| test_qa_io | `test_delimiters_sniffed[;]` | PASS | 0.01 |
| test_qa_io | `test_delimiters_sniffed[\t]` | PASS | 0.02 |
| test_qa_io | `test_delimiters_sniffed[|]` | PASS | 0.01 |
| test_qa_io | `test_excel_sep_directive` | PASS | 0.01 |
| test_qa_io | `test_quoted_newlines_and_delimiters_preserved` | PASS | 0.01 |
| test_qa_io | `test_numeric_first_row_is_treated_as_data` | PASS | 0.01 |
| test_qa_io | `test_numeric_header_names_are_lost_in_auto_mode` | PASS | 0.02 |
| test_qa_io | `test_leading_zero_codes_survive_csv_load` | FAIL | 0.02 |
| test_qa_io | `test_integer_ids_with_a_gap_are_exported_unchanged` | FAIL | 0.03 |
| test_qa_io | `test_duplicate_and_blank_headers_renamed` | PASS | 0.01 |
| test_qa_io | `test_malformed_rows_error_then_skip` | PASS | 0.02 |
| test_qa_io | `test_first_data_row_wider_than_header_refused` | PASS | 0.01 |
| test_qa_io | `test_unclosed_quote` | PASS | 0.01 |
| test_qa_io | `test_empty_and_binary_files[-EmptyDatasetError]` | PASS | 0.00 |
| test_qa_io | `test_empty_and_binary_files[   \n\n  \n-EmptyDatasetError]` | PASS | 0.01 |
| test_qa_io | `test_empty_and_binary_files[a,b,c\n-EmptyDatasetError]` | PASS | 0.01 |
| test_qa_io | `test_empty_and_binary_files[content3-DataLoadError]` | PASS | 0.01 |
| test_qa_io | `test_png_renamed_to_csv_refused` | PASS | 0.01 |
| test_qa_io | `test_unsupported_extensions[x.json]` | PASS | 0.01 |
| test_qa_io | `test_unsupported_extensions[x.xls]` | PASS | 0.01 |
| test_qa_io | `test_unsupported_extensions[x.parquet]` | PASS | 0.01 |
| test_qa_io | `test_unsupported_extensions[noext]` | PASS | 0.01 |
| test_qa_io | `test_missing_path_directory_and_bad_types` | PASS | 0.01 |
| test_qa_io | `test_na_values_and_nrows` | PASS | 0.01 |
| test_qa_io | `test_nul_bytes_warned` | PASS | 0.01 |
| test_qa_io | `test_excel_sheets_hidden_and_dates` | PASS | 0.48 |
| test_qa_io | `test_excel_formulas_without_cached_values` | FAIL | 0.06 |
| test_qa_io | `test_corrupted_xlsx[not a zip at all]` | PASS | 0.01 |
| test_qa_io | `test_corrupted_xlsx[payload1]` | PASS | 0.01 |
| test_qa_io | `test_truncated_xlsx` | PASS | 0.04 |
| test_qa_io | `test_zip_bomb_guard` | PASS | 0.03 |
| test_qa_io | `test_zip_without_workbook` | PASS | 0.01 |
| test_qa_io | `test_header_only_sheet` | PASS | 0.04 |
| test_qa_io | `test_read_excel_rejects_csv` | PASS | 0.01 |
| test_qa_io | `test_csv_round_trip_with_formula_protection` | PASS | 0.09 |
| test_qa_io | `test_csv_export_without_protection_is_exact` | PASS | 0.02 |
| test_qa_io | `test_xlsx_round_trip_formula_stored_as_text` | PASS | 0.08 |
| test_qa_io | `test_export_refuses_source_file_including_case_variant` | PASS | 0.53 |
| test_qa_io | `test_export_errors` | PASS | 0.01 |
| test_qa_io | `test_export_to_read_only_file_fails_cleanly` | PASS | 0.03 |
| test_qa_io | `test_excel_limits_enforced` | PASS | 0.01 |
| test_qa_io | `test_timezone_aware_dates_to_excel` | PASS | 0.21 |
| test_qa_io | `test_control_characters_xlsx_export_error_message` | PASS | 0.05 |
| test_qa_io | `test_nul_removed_from_csv_export` | PASS | 0.04 |
| test_qa_io | `test_cleaning_log_export_and_reopen` | PASS | 0.09 |
| test_qa_io | `test_large_wide_csv_round_trip` | PASS | 3.17 |
| test_qa_statistics | `test_hand_calculated_five_values` | PASS | 0.00 |
| test_qa_statistics | `test_hand_calculated_skew_kurtosis_small_sample` | PASS | 0.00 |
| test_qa_statistics | `test_multimodal_reports_smallest_mode_and_note` | PASS | 0.00 |
| test_qa_statistics | `test_sample_size_thresholds[values0-expect0]` | PASS | 0.00 |
| test_qa_statistics | `test_sample_size_thresholds[values1-expect1]` | PASS | 0.00 |
| test_qa_statistics | `test_sample_size_thresholds[values2-expect2]` | PASS | 0.00 |
| test_qa_statistics | `test_sample_size_thresholds[values3-expect3]` | PASS | 0.00 |
| test_qa_statistics | `test_constant_column_has_zero_spread_and_no_shape` | PASS | 0.00 |
| test_qa_statistics | `test_infinities_are_excluded_and_counted` | PASS | 0.00 |
| test_qa_statistics | `test_zeros_and_negatives_counted` | PASS | 0.00 |
| test_qa_statistics | `test_numeric_statistics_match_references[normal-0]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[normal-1]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[normal-2]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[normal-3]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[normal-4]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[normal-5]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[normal-6]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[normal-7]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[lognormal-0]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[lognormal-1]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[lognormal-2]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[lognormal-3]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[lognormal-4]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[lognormal-5]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[lognormal-6]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[lognormal-7]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[exponential-0]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[exponential-1]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[exponential-2]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[exponential-3]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[exponential-4]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[exponential-5]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[exponential-6]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[exponential-7]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[uniform_int-0]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[uniform_int-1]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[uniform_int-2]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[uniform_int-3]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[uniform_int-4]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[uniform_int-5]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[uniform_int-6]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[uniform_int-7]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[offset_large-0]` | PASS | 0.11 |
| test_qa_statistics | `test_numeric_statistics_match_references[offset_large-1]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[offset_large-2]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[offset_large-3]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[offset_large-4]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[offset_large-5]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[offset_large-6]` | PASS | 0.01 |
| test_qa_statistics | `test_numeric_statistics_match_references[offset_large-7]` | PASS | 0.01 |
| test_qa_statistics | `test_skew_kurtosis_helpers_match_pandas` | PASS | 0.00 |
| test_qa_statistics | `test_overflowing_values_do_not_crash_and_are_reported` | PASS | 0.00 |
| test_qa_statistics | `test_subnormal_values` | PASS | 0.00 |
| test_qa_statistics | `test_large_integer_ids_are_reported_exactly` | FAIL | 0.00 |
| test_qa_statistics | `test_categorical_proportions_and_other_count` | PASS | 0.00 |
| test_qa_statistics | `test_datetime_range_days` | PASS | 0.00 |
| test_qa_statistics | `test_text_dates_parsed_with_explicit_format` | PASS | 0.00 |
| test_qa_statistics | `test_pearson_and_spearman_match_scipy_pairwise[0]` | PASS | 0.30 |
| test_qa_statistics | `test_pearson_and_spearman_match_scipy_pairwise[1]` | PASS | 0.03 |
| test_qa_statistics | `test_pearson_and_spearman_match_scipy_pairwise[2]` | PASS | 0.03 |
| test_qa_statistics | `test_pearson_and_spearman_match_scipy_pairwise[3]` | PASS | 0.04 |
| test_qa_statistics | `test_pearson_and_spearman_match_scipy_pairwise[4]` | PASS | 0.03 |
| test_qa_statistics | `test_correlation_strong_pairs_and_exclusions` | PASS | 0.01 |
| test_qa_statistics | `test_correlation_with_too_few_overlapping_rows_is_nan` | PASS | 0.01 |
| test_qa_statistics | `test_iqr_bounds_hand_calculated` | PASS | 0.01 |
| test_qa_statistics | `test_zscore_bounds_use_sample_std` | PASS | 0.01 |
| test_qa_statistics | `test_outliers_not_applicable_small_or_binary` | PASS | 0.00 |
| test_qa_statistics | `test_missing_analysis_counts` | PASS | 0.03 |
| test_qa_statistics | `test_overview_counts_hand_checked` | PASS | 0.01 |
| test_qa_statistics | `test_engine_profile_percentages` | PASS | 0.02 |

## Reproduction outputs

```
after safe clean shape: (0, 0) ok: True
exported bytes: b'\r\n'
reopen: EmptyDatasetError The file contains no data: out.csv
drop_columns all on a 2-col frame:
BUG-001 loaded: {'zip': [123, 4567], 'phone': [441234, 449999], 'ver': [1.1, 2.0], 'flag': [True, False]} dtypes {'zip': 'int64', 'phone': 'int64', 'ver': 'float64', 'flag': 'bool'}
BUG-001 warnings: [] quality checks: []
BUG-001 export: ['zip,phone,ver,flag', '123,441234,1.1,True', '4567,449999,2.0,False']
BUG-003 b column: [nan, nan, nan, nan] warnings: []
BUG-003 after safe clean columns: ['a']
BUG-008 quality duplicate desc: ['1 row(s) (33.3%) exactly repeat an earlier row.']
BUG-008 rows after: (1, 2)
```

## Install / smoke matrix raw output

```
== 3.10.22
3.10.22 baba 0.8.9 pandas 2.3.3 numpy 2.2.6 PySide6 6.12.1 mpl 3.10.9 openpyxl 3.1.5
baba 0.8.9
baba.exe
No broken requirements found.
== 3.12
3.12.7 baba 0.8.9 pandas 3.1.2 numpy 2.5.5 PySide6 6.12.1 mpl 3.11.2 openpyxl 3.1.5
baba 0.8.9
baba.exe
No broken requirements found.
== 3.14.11
3.14.11 baba 0.8.9 pandas 3.1.2 numpy 2.5.5 PySide6 6.12.1 mpl 3.11.2 openpyxl 3.1.5
baba 0.8.9
baba.exe
No broken requirements found.
== clean31022
smoke rc 0 stdout 'Baba GUI smoke test OK: 9 pages (Import dataset, Dataset overview, Data explorer, Exploratory data analysis, Data quality, Data cleaning, Validation, ' stderr '' seconds [16.62, 3.3, 3.39]
api ok (4, 2) 2 ops 20
== clean312
smoke rc 0 stdout 'Baba GUI smoke test OK: 9 pages (Import dataset, Dataset overview, Data explorer, Exploratory data analysis, Data quality, Data cleaning, Validation, ' stderr '' seconds [25.53, 2.97, 2.95]
api ok (4, 2) 2 ops 20
== clean31411
smoke rc 0 stdout 'Baba GUI smoke test OK: 9 pages (Import dataset, Dataset overview, Data explorer, Exploratory data analysis, Data quality, Data cleaning, Validation, ' stderr '' seconds [4.68, 2.98, 2.7]
api ok (4, 2) 2 ops 20
```
