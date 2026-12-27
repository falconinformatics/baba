# Executive Summary — Baba 0.8.9 QA audit

**Verdict: NOT READY** → ship a corrective patch release. 0.8.9 is already on PyPI; this audit published nothing.

**Why:** Baba's core analysis is accurate and well engineered. But the most common workflow, loading a CSV, silently changes values such as ZIP codes and phone numbers (`00123` → `123`) and writes the changed values back out on export. Three more cases of silent data change were found. For a product promising "Make Data Trustworthy. Make Data Reliable.", that outweighs the strengths.

## Numbers (all counted from execution logs)

| Measure | Result |
|---|---|
| Existing project tests | 546: **544 passed**, 2 skipped (Linux-only), 0 failed |
| New audit tests | 209: **199 passed, 10 failed**; every failure is a reproduced Baba bug |
| Real desktop GUI walkthrough | 23 steps: **20 passed, 3 failed**; 27 genuine screenshots |
| Feature matrix | 73 features: 53 PASS, 14 FAIL, 2 PARTIAL, 4 NOT TESTED |
| Coverage (existing + audit) | Lines 93.30%, branches 85.87% |
| Bugs | 0 critical, **1 high**, 5 medium, 8 low, 7 info |
| Static analysis | ruff, ruff format, mypy clean; bandit 4 LOW (asserts); pip-audit 0 known vulnerabilities |
| Clean installs | Windows, Python 3.10 / 3.12 / 3.14: install, `baba --version`, `baba --smoke-test` and API round trip all pass |
| Performance | 1M rows × 12 columns: load 2.6 s, full analysis 51 s, validation 63 s, peak memory about 620 MB |

## Top issues

1. **HIGH — BUG-001:** CSV import silently converts code-like text to numbers (leading zeros, `+`, trailing zeros, `TRUE`); export writes the changed values.
2. **MEDIUM — BUG-002:** the default "safe" clean removes ZWNJ/ZWJ, changing Persian, Arabic and Indic words and emoji.
3. **MEDIUM — BUG-003:** Excel formula columns without cached values load as empty with no warning, and the safe clean then deletes them.
4. **MEDIUM — BUG-004:** the Data Explorer shows 6 significant digits (`1234567.891` → `1.23457e+06`).
5. **MEDIUM — BUG-005 / BUG-006:** "Export everything" overwrites files without asking; integer IDs with gaps are exported as `1000.0`.

## What was verified well

Statistics, correlations and outlier bounds against scipy/numpy/pandas and exact hand calculations; hostile and corrupt inputs; source-file protection and atomic writes; HTML report escaping; packaging metadata and a single launcher; the real GUI end to end (import, analysis tabs, quality, cleaning with approval, validation, CSV and HTML export, reset, error dialog, maximise, close).

## What was not verified

macOS and Linux (not run locally); Python 3.11 and 3.13; minimise, drag and edge-resize of the custom title bar; real drag and drop; XLSX, cleaning-log and folder export in the real GUI; GUI responsiveness at 1M rows; long-running memory behaviour.

Full details: QA_REPORT.md · BUG_REPORT.md · RELEASE_READINESS.md.
