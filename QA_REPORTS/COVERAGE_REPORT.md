# Coverage Report — Baba 0.8.9

All numbers come from coverage.py JSON output (`branch = True`, source `baba`). Raw files: `cov-existing.json`, `cov-audit.json` in the scratch log folder. The union was computed by merging executed lines and arcs per module (paths normalised to `baba/...`), because the two runs imported baba from different locations (editable source vs installed snapshot of the same commit). The source code is identical (same commit), so line numbers align.

| Run | Tests | Line coverage | Branch coverage | Combined (coverage.py %) |
|---|---|---|---|---|
| Existing project suite (`tests/`) | 546 (544 pass, 2 skip) | 5655 / 6210 = **91.06%** | 1329 / 1614 = **82.34%** | 89.26% |
| Audit suite alone (`QA_REPORTS/audit_tests/`) | 209 (199 pass, 10 fail) | 5502 / 6210 = 88.60% | 1256 / 1614 = 77.82% | 86.38% |
| **Union of both** | 755 | 5794 / 6210 = **93.30%** | 1386 / 1614 = **85.87%** | **91.77%** |

The audit tests added 139 covered lines and 57 covered branches that the project's own tests do not reach.

## Least-covered modules (union)

| Module | Union line coverage | Notes |
|---|---|---|
| `baba/__main__.py` | 0/3 | Executed for real by `python -m baba` in the GUI walkthrough, but not under coverage |
| `baba/gui/main.py` | 12/39 (28.9% combined) | CLI entry. `--version` and `--smoke-test` were executed in three clean venvs (PACKAGING_REPORT.md), outside coverage |
| `baba/gui/titlebar.py` | 102/245 (36.0%) | Custom frameless title bar (Windows). Drag-to-move, edge resize, double-click maximise and native hit-testing are untested by any automated test. Maximise and close were verified by real clicks only |
| `baba/gui/__init__.py` | 11/21 (48.0%) | Display/dependency checks; the "no display" branch runs only on headless Linux |
| `baba/gui/workers.py` | 48/58 | Error and cancellation paths of the background runner |
| `baba/gui/pages/export.py` | 89/101 | Raised from 59.7% (existing suite alone) by the audit tests |
| `baba/cleaning/text.py` | 102/112 | |

## What coverage does not tell you

- The existing suite's 89.26% coverage did **not** catch BUG-001…BUG-010 (they were found only by the new audit tests). The defect line of every bug checked was already executed by the existing suite: reader.py:397 (BUG-001), _unicode.py:29 (BUG-002), reader.py:510 (BUG-003), widgets/common.py:80 (BUG-004), pages/export.py:144 (BUG-005), pages/eda.py:36 (BUG-007), missing_values.py:146 (BUG-009), duplicates.py:118 (BUG-011), missing.py:162 (BUG-014). This was checked against `cov-existing.json`. Execution is not verification: the existing tests ran those lines without asserting the property that fails.
- GUI coverage is from offscreen rendering. Layout defects (BUG-013) do not show up in coverage at all.
- `io/exporter.py` and `io/reader.py` matter most for data fidelity. Their remaining uncovered branches were not individually reviewed in this audit.

## Missing tests recommended (all now exist in `QA_REPORTS/audit_tests/` as failing tests, except where noted)

| Area | Test | Status |
|---|---|---|
| CSV code fidelity | `test_leading_zero_codes_survive_csv_load` | added, FAILS (BUG-001) |
| Integer IDs with gaps | `test_integer_ids_with_a_gap_are_exported_unchanged` | added, FAILS (BUG-006) |
| Formula cells without cache | `test_excel_formulas_without_cached_values` | added, FAILS (BUG-003) |
| Joiner characters | `test_normalize_unicode_spaces_keeps_meaningful_joiners` | added, FAILS (BUG-002) |
| Display precision | `test_explorer_displays_values_faithfully`, `test_column_detail_number_format` | added, FAIL (BUG-004, BUG-007) |
| Export-all overwrite | `test_export_all_overwrites_existing_files_without_asking` | added, FAILS (BUG-005) |
| Plan/result agreement | `test_drop_duplicates_after_trimming_removes_more_than_reported` | added, FAILS (BUG-008) |
| Title bar interactions | — | **not written** (needs a real window manager; recommend a manual checklist) |
| Missing distribution vs config | — | **not written**; BUG-014 confirmed by code reading only |
| Memory soak | — | **not written**; see PERFORMANCE_REPORT.md finding 4 |
