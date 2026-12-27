# QA Report — Baba 0.8.9 (independent end-to-end audit)

| | |
|---|---|
| Product | Baba — Python library and PySide6 desktop application for EDA, data quality, cleaning and validation |
| Audited build | commit `e084447`, tag `v0.8.9` (published to PyPI 2026-12-16) |
| Audit dates | 2026-12-16 to 2026-12-17 |
| Platform | Windows 10 Home 19045; Python 3.12.7 main env (also 3.10.22 and 3.14.11 clean installs) |
| Verdict | **NOT READY** → corrective patch release recommended (RELEASE_READINESS.md) |
| Rules kept | No production code changed; no existing test changed; nothing committed, pushed, tagged or published; all artifacts in `QA_REPORTS/` |

## Report index

| File | Content |
|---|---|
| EXECUTIVE_SUMMARY.md | One-page summary and key numbers |
| RELEASE_READINESS.md | Verdict, 8 supporting points, minimum fix list |
| BUG_REPORT.md | 14 bugs + 7 INFO items, with file:line, reproduction, expected/actual, evidence, severity, priority, fix |
| FEATURE_TEST_MATRIX.md | 73 features × evidence × status |
| GUI_TEST_REPORT.md | Real desktop walkthrough (23 steps, 27 screenshots) and offscreen widget tests |
| PERFORMANCE_REPORT.md | 10k / 100k / 1M rows timings and memory; GUI start-up |
| PACKAGING_REPORT.md | Build, artifact contents, clean installs, static analysis |
| COVERAGE_REPORT.md | Existing, audit and union coverage; missing tests |
| TEST_EXECUTION_LOG.md | Every command, every audit test result, raw outputs, self-review corrections |
| `audit_tests/` | 209 audit tests + benchmark, reproduction and summary scripts |
| `screenshots/` | 27 genuine screen captures from the real GUI session |
| `raw/` | JUnit XML, coverage JSON, pytest output, perf data, test datasets |

## Method by phase

| Phase | What was done | Result |
|---|---|---|
| 1 Discovery | Read every module (63 files); inventory of the API, 20 cleaning ops, 14 quality checks, 7 validation checks, 9 GUI pages, CLI flags | FEATURE_TEST_MATRIX.md |
| 2 Functional | Existing suite + audit tests per feature | 544/546 existing pass; audit 199/209 |
| 3 Mathematical validation | Hand calculations (incl. exact `Fraction` skew/kurtosis), randomised comparison against `statistics`, scipy and pandas; correlation vs scipy pairwise; outlier bounds; GUI values recomputed independently | All match except int64 > 2^53 (BUG-010) |
| 4 Data and edge cases | Encodings, delimiters, malformed CSV, hostile/corrupt/oversized files, Unicode, NUL, empty/one-row/one-column/high-dimensional data, inf/overflow/subnormal | BUG-001, -002, -003, -006, -011 found |
| 5 Real GUI | `python -m baba <file>` driven by real mouse clicks; native dialogs; screenshots | 20/23 steps pass; BUG-004, -007, -013 seen on screen |
| 6 Integration | End-to-end load → analyze → quality → clean (safe + approved) → validate → export → report, in API and GUI | PASS apart from the listed data-fidelity bugs |
| 7 Performance | Benchmark at 10k, 100k, 1M rows; 5 repeated cycles; GUI start-up | PERFORMANCE_REPORT.md |
| 8 Error handling | Error paths in reader/exporter/cleaning; engine still usable after errors; error dialog in the real GUI | PASS |
| 9 Security / static | AST scan for dangerous calls, secrets scan, HTML escaping, bandit, pip-audit, ruff, mypy, vulture | No security defects found |
| 10 Packaging | Build from a clean HEAD snapshot, twine, artifact listing, clean venvs 3.10/3.12/3.14 | PASS; CHANGELOG wrong (BUG-012) |
| 11 Coverage | Branch coverage of both suites and their union | 93.30% lines / 85.87% branches (union) |
| 12 Bug classification | Severity and priority per bug | BUG_REPORT.md |
| 13 Reports | This folder | — |
| 14 Verdict | Evidence-based | NOT READY (patch release) |

## Results at a glance (counted from logs)

- Existing suite: 546 tests → 544 passed, 2 skipped (`test_packaging.py:87` X11/Wayland only; `test_release_regressions.py:222` POSIX permissions), 0 failed, 325.4 s.
- Audit suite: 209 tests → 199 passed, 10 failed, 120.7 s. By module: statistics 70 (69/1), io 52 (49/3), cleaning 39 (36/3), engine & security 26 (26/0), GUI 22 (19/3).
- Real GUI: 23 steps → 20 PASS, 3 FAIL.
- Bugs: HIGH 1 · MEDIUM 5 · LOW 8 · INFO 7.

## Self-review (independent critique of this audit)

After the first draft, the audit was reviewed as if by a second QA engineer. What changed:

**Claims corrected**
1. The GUI walkthrough tally did not match its own table (corrected to 20/3).
2. A screenshot labelled "age" actually showed `customer_id`; BUG-007's numbers were attributed to the wrong column.
3. The feature-matrix totals were typed, not counted, and were wrong (84 → 73 rows; recounted by script).
4. BUG-011's cited test did not prove the bug; a recorded reproduction replaced it.
5. A LOW bug about cell values in the cleaning history was downgraded to INFO-07 after re-reading the exact documentation wording (parameters are explicitly recorded).
6. Explanations that had not been verified (cache effect in the report timings, causes of uncovered branches) were removed or marked unverified. The statement that the existing tests executed every bug's defect line was verified line by line against the coverage data.
7. The statement that 91.77% coverage "did not prevent" the bugs was misleading (that figure includes the audit tests that found them); it now refers to the existing suite's 89.26%.

**Claims re-verified independently** (pandas/numpy, not Baba): explorer search count (28), overview card values, Statistics-tab values for `customer_id` and `income`, every IQR bound and outlier count shown in the GUI, and the BUG-001/003/008 details beyond what the tests assert (all matched). The "missing buckets hardcoded" claim was re-read in source and holds (BUG-014).

**Possible false positives considered**
- BUG-008 (duplicate count): the final data is correct; only the preview number disagrees. Kept as LOW.
- BUG-011 (0 × 0): arguably intended ("remove empty columns"); kept as LOW because `drop_columns` refuses the same outcome.
- The Qt Open dialog double-click that only selected a file is probably a computer-use timing artefact, so it is **not** logged.
- INFO-01 (numeric headers) is documented behaviour and is not counted as a bug.

**Possible false negatives (areas where bugs could still hide)**
- Type inference rules were tested through the existing suite and examples, not re-derived rule by rule.
- Plot images were checked for existence, not compared pixel by pixel; chart content correctness was checked visually in five screenshots only.
- Excel import of large or unusual workbooks (merged cells, rich text, very wide sheets) was not tested.
- Concurrency was tested with threads in one process only.
- Uncovered branches in `io/reader.py` and `io/exporter.py` were not reviewed one by one.

## Limitations (what this audit cannot claim)

| Area | Status | Why |
|---|---|---|
| macOS | NOT TESTED | No machine. README states macOS is untested; that is consistent |
| Linux | NOT TESTED locally | No machine. Existing CI targets Linux, but CI runs were not observed in this audit |
| Python 3.11, 3.13 | NOT TESTED locally | Interpreters available but not used (time) |
| Real drag and drop | NOT TESTED | Synthetic `QDropEvent` only |
| Title bar: minimise, drag-move, edge resize, double-click | NOT TESTED | Only maximise and close were clicked |
| XLSX, cleaning-log and folder export in the real GUI | NOT TESTED in the real GUI | Offscreen tests only (dialogs stubbed) |
| GUI responsiveness at 1M rows | NOT TESTED | API timed only |
| Keyboard navigation, screen readers, HiDPI other than this laptop | NOT TESTED | |
| PyPI artifacts byte-identical to the tagged commit | NOT VERIFIED | Rebuilt locally; PyPI files not downloaded |
| Long soak / memory leak | NOT TESTED | 5 cycles only; mild growth at 1M rows is unexplained (PERFORMANCE_REPORT.md) |
| Uncommitted GUI changes made by another session during the audit | OUT OF SCOPE | Not part of 0.8.9; results isolated from them via a clean HEAD snapshot |

## Environment notes

- The repository's `.venv` is stale and imports a different copy of baba (INFO-06). All results here come from fresh virtual environments.
- Timing measurements were taken on a laptop with other applications running (including another Claude session). Treat them as indicative (±20%).
