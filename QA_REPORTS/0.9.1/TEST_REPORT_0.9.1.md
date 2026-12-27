# Test report, Baba 0.9.1

All runs on 64-bit Windows 10, 27 December 2026. No test was removed, weakened or newly skipped in this audit. One existing test now reads exported numbers with Python itself, because the pandas option it used is deprecated since 3.1; it checks the same values.

## Automated tests

| Environment | Result |
|---|---|
| Python 3.12, pandas 3.0.3 (development environment), final code | **982 passed, 3 skipped, 0 failed** |
| Python 3.12, pandas 3.1.2, NumPy 2.5.5 (what a new installation gets) | Complete run: 2 failures (number 23 in the bug report), fixed; affected files repeated and passed |
| Python 3.10, pandas 2.3.3 | Complete run: 2 failures (24, and one test expectation), fixed; affected files repeated and passed |
| Python 3.12 with the oldest supported versions (pandas 2.2.0, NumPy 1.26.0, Matplotlib 3.8.1, openpyxl 3.1.0, PySide6 6.6.0) | Same as the row above |

Skipped in the first row:

| Test | Reason | How to run it |
|---|---|---|
| Message without a display | Linux only | `pytest tests/unit/test_packaging.py` on Linux |
| File permissions | POSIX only | `pytest tests/unit/test_release_regressions.py` on Linux |
| Text in PDF reports | The offscreen platform has no fonts | Run with `QT_QPA_PLATFORM=windows`: done, passed |

## Static checks

| Check | Result |
|---|---|
| `ruff check .`, `ruff format --check .` | Clean |
| `mypy` | Clean, 99 files |
| `compileall`, `pip check` | Clean |
| Bandit | No medium or high findings; 15 low ones, all assertions or words taken for passwords |
| pandas deprecation warnings as errors (pandas 3.1.2) | Unit and integration tests pass after the fixes |

## Checks beyond the test suite

| Check | Size | Result |
|---|---|---|
| Every cleaning operation on 17 kinds of columns | 653 runs | Preview equals result; other columns and the source unchanged; undo restores |
| Every feature operation on the same columns | 314 runs, 212 of them refused as not applicable | Originals unchanged; saved pipelines repeat the result |
| Random workflows with cleaning, features and undo | 8 seeds | Data, caches, undo and history agree with a new calculation |
| Hostile names, cells, formulas and files | About 20 cases | No active HTML, no formula escape; damaged files and a ZIP bomb refused; no temporary files left |
| CSV and XLSX export and import of random decimals | 100% identical | XLSX was 57% before the fix |

## Performance

Seconds on the audit computer, 10 columns. The run with 1,000,000 rows shared the computer with other work.

| Step | 10,000 rows | 100,000 rows | 1,000,000 rows |
|---|---|---|---|
| Import CSV | 0.23 | 1.94 | 25.7 |
| Overview | 0.09 | 0.30 | 3.6 |
| Column profiles | 0.03 | 0.19 | 3.0 |
| Quality check | 0.14 | 0.63 | 8.3 |
| Quality score | 0.06 | 0.31 | 4.3 |
| Correlations | 0.01 | 0.05 | 0.8 |
| Safe cleaning | 0.01 | 0.05 | 0.6 |
| Validation | 0.20 | 0.81 | 10.7 |
| HTML report with charts | 8.9 | 13.6 | 56 |
| Export CSV | 0.12 | 0.99 | 9.6 |
| Export XLSX | 3.2 | 27.2 | not measured |
| Import XLSX | 4.5 (before the speed fix) | 24.4 (35.6 before; pandas alone 21.7) | not measured |

## Not tested

- Linux, and Python 3.11, 3.13 and 3.14: not tested locally. CI covers them; see GitHub Actions for the commit that contains this report.
- macOS (not supported).
- Test coverage was not measured again.
- Files over 103 MB and data beyond 1,000,000 rows.
