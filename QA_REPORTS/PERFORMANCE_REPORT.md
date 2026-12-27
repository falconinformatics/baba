# Performance Report — Baba 0.8.9

## Method

- Script: `QA_REPORTS/audit_tests/perf_benchmark.py <rows> <workdir>`. One fresh Python process per size.
- Data: synthetic messy CSV, 12 columns (int id, float age with 7% gaps, lognormal income, city with case and spelling variants and gaps, dates, float score, yes/no/Y/N, codes with `?`/`unknown`, an all-empty column, a constant column, whitespace and NBSP text, a `-999` sentinel), plus 1% duplicate rows.
- Stages timed with `time.perf_counter()` through the public API (`BABA(path)`, `analyze`, `check_quality`, `suggest_cleaning`, `clean`, `validate`, `export`, `generate_report`). Memory = process working set and peak working set from Win32 `GetProcessMemoryInfo`, read after each stage.
- Repeated-use test: 5 cycles of `reset(); clean(); analyze(); check_quality()` on the same object.
- Machine: the user's Windows 10 laptop. Other applications were running, including another Claude session that may have been running Baba, so timings carry noise of roughly ±20% (see cycle variance). Python 3.12.7, pandas 3.1.2, numpy 2.5.5, baba installed non-editable from the audited commit.
- Correction during the audit: the first run reported 0 MB for all memory values because the ctypes call lacked a 64-bit handle type. The script was fixed and **all sizes were re-run**. The broken output is kept as `perf_run1_memprobe_broken.jsonl` in the scratch log (not used here).

## Results

Times in seconds. RSS/peak in MB (working set after the stage / process peak so far).

| Stage | 10k rows (0.72 MB CSV) | 100k rows (7.3 MB) | 1M rows (74 MB) |
|---|---|---|---|
| `import baba` | 0.50 (cold) | 0.14 | 0.15 |
| Load CSV | 0.07 | 0.26 | 2.62 (peak 421) |
| analyze (first) | 1.00 | 4.43 | 51.4 |
| analyze (cached) | 0.00 | 0.00 | 0.00 |
| check_quality | 0.18 | 1.41 | 14.4 |
| suggest_cleaning (uses cached quality) | 0.00 | 0.00 | 0.00 |
| clean (safe) | 0.08 | 0.58 | 6.80 (peak 541) |
| validate | 1.45 | 6.89 | 63.0 |
| export CSV | 0.14 | 1.12 | 13.4 |
| export XLSX | 5.13 (peak 117) | 41.2 (peak 472) | not run (over 1,048,576-row Excel limit) |
| HTML report, no charts | 3.03 | 5.65 | 33.2 |
| HTML report, charts | 5.60 | 5.69 | 9.25 |
| Reset+clean+analyze+quality cycle (5 runs) | 1.81–1.90 | 10.8–12.6 | 70.4–135.0 |
| Working set after cycles 0→4 | 119.8 → 120.1 | 426.3 → 421.0 | 319.8 → 350.9 |
| Peak working set overall | 129 | 472 | 618 |

(The report with charts was not slower than the one without, and at 1M rows it was much faster. It ran second, so it most likely reused analysis cached by the first report. This explanation was not verified by profiling.)

## Findings

1. **Scales roughly linearly.** Load, quality, clean and CSV export grow about 10× per 10× rows. A 1M-row × 12-column file is usable through the API: load 2.6 s, full analysis about 51 s.
2. **`validate()` is the slowest analysis step** (63 s at 1M, more than `analyze`). It recomputes before/after metrics. Users of the GUI wait for this after every cleaning run. Not a bug; an optimisation candidate (reuse cached profiles).
3. **XLSX export is the slowest path**: 41 s and +370 MB at 100k rows. The memory was not returned to the OS afterwards (working set stayed at about 420 MB), though it stayed flat in later cycles. This is typical for openpyxl. Worth a progress note in the GUI for large exports.
4. **Repeated use:** no growth at 10k or 100k across 5 cycles. At 1M the working set rose 31 MB over 5 cycles (319.8→350.9 MB) and peak from 585→618 MB. Five points are not enough to tell allocator fragmentation from a leak. **Not classified as a bug**; recorded as an observation needing a longer soak test.
5. **Caching works:** repeated `analyze()` and `suggest_cleaning()` returned in under 1 ms; the cache is invalidated after cleaning (verified functionally in `test_qa_engine_security.py::test_which_original_vs_current_and_cache_invalidation`).
6. **GUI startup:** `baba --smoke-test` (creates the window and all 9 pages, then exits) took 2.7–3.4 s warm on 3.10, 3.12 and 3.14; the first run after installation took 4.7–25.5 s (see PACKAGING_REPORT.md).
7. **GUI with 120k rows × 4 columns** (offscreen test `test_qa_gui.py::test_large_dataset_through_gui`): loading and visiting Overview, Explorer, Analyze, Quality, Cleaning and Validation completed with no error. Its duration is in TEST_EXECUTION_LOG.md.

## Not tested

- GUI responsiveness (event-loop blocking) at 1M rows in the real desktop session. EDA charts are drawn on the GUI thread (INFO-04), so long freezes are possible but were **not measured**.
- Wide data (more than 12 columns at 1M rows). Wide CSV round trip was functionally tested at 300 columns × 2k rows (`test_large_wide_csv_round_trip`) without timing.
- Excel import performance for large workbooks.
- Long soak test (hours) for memory growth.
- Linux/macOS performance.
