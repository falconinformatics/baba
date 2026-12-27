# Release Readiness — Baba 0.8.9

## Verdict: **NOT READY**

0.8.9 is already tagged and published to PyPI (2026-12-16). This verdict therefore means: **the published build should be followed by a corrective patch release (for example 0.8.10)**. It does not mean "do not publish". Nothing was published, tagged or pushed by this audit.

The verdict rests on one rule applied to the evidence: a tool whose stated purpose is "Make Data Trustworthy. Make Data Reliable." must not silently change the user's data in its most common workflow. BUG-001 does exactly that, and BUG-002, BUG-003 and BUG-006 are further silent data changes. Engineering quality is otherwise high: static analysis is clean, packaging is correct, the statistics are verified, and 544/546 existing tests pass. That is why this is close to "ready with fixes" and not a failing product.

## The 8 points behind the verdict

1. **Silent data corruption on CSV import (HIGH, BUG-001).** `00123` becomes `123`, `+441234` becomes `441234`, `1.10` becomes `1.1`, `TRUE` becomes `True`, with no warning and no quality finding; export writes the changed values. Reproduced by a failing test, a script and the real GUI (screenshot 26). ZIP codes, account numbers and phone numbers are common in the CSV files Baba targets.
2. **Three more silent changes (MEDIUM).** The default *safe* clean deletes ZWNJ/ZWJ and alters Persian, Arabic and Indic words and emoji (BUG-002). Excel formula columns without cached values load as empty and are then deleted by the safe clean (BUG-003). Integer IDs with a gap are written back as `1000.0` (BUG-006).
3. **The GUI shows numbers that differ from the data (MEDIUM/LOW).** The Explorer rounds to 6 significant digits (`1234567.891` → `1.23457e+06`; BUG-004). The column-detail panel uses 4 digits and disagrees with the Statistics tab for the same column (BUG-007). Both were seen in the real GUI.
4. **One destructive action without confirmation (MEDIUM, BUG-005).** "Export everything to a folder…" replaces existing files in that folder without asking.
5. **Core analytics are correct.** Every statistic, correlation and outlier bound checked matched scipy/numpy/pandas or exact hand calculations (70 statistics tests, 69 pass; the one failure is exactness above 2^53, BUG-010). GUI values were cross-checked independently.
6. **Robustness and security are good.** Hostile, corrupt and oversized inputs are rejected cleanly (ZIP bomb, truncated xlsx, binary data, NUL bytes). The source file is protected, writes are atomic, the HTML report escapes hostile content, there are no dangerous calls, bandit reports only 4 LOW asserts, and pip-audit finds no known vulnerabilities.
7. **Packaging is correct on Windows for 3.10, 3.12 and 3.14.** Build and twine pass, metadata is right, there is exactly one launcher, and clean installs pass `--version`, `--smoke-test` and an API round trip. The CHANGELOG still says "Not yet released" for 0.8.9 (BUG-012).
8. **Remaining risk is in what was not tested.** macOS and Linux were not run locally. Python 3.11 and 3.13 were not installed locally. Parts of the custom title bar, real drag and drop, XLSX/log/folder export in the real GUI, and GUI responsiveness at 1M rows were not exercised (see QA_REPORT.md, Limitations). The existing suite's 89.26% coverage (lines 91.06%) caught none of the 10 test-reproduced bugs, although it executed their defect lines, so coverage alone is not evidence of readiness.

## Minimum to reach "READY WITH MINOR FIXES"

| Must fix | Bug | Effort (estimate, not measured) |
|---|---|---|
| Preserve code-like CSV values or warn | BUG-001 | Medium (reader + inference change, regression tests exist) |
| Keep ZWNJ/ZWJ in the safe clean | BUG-002 | Small (character class + risk text) |
| Warn on formula cells without cached values | BUG-003 | Small |
| Show full precision in the Explorer | BUG-004 | Small |
| Ask before Export everything overwrites | BUG-005 | Small |
| Keep integer columns with gaps as integers on export | BUG-006 | Small–medium |
| Correct the CHANGELOG | BUG-012 | Trivial |

The 10 failing tests in `QA_REPORTS/audit_tests/` are ready-made acceptance tests for these fixes. LOW items (BUG-007…BUG-011, BUG-013, BUG-014) can follow in a later release.

## Note on concurrent work

During the audit a separate session began uncommitted GUI changes in the same checkout (a GUI change-requirements brief that includes Statistics formatting). Those changes are **not** part of the audited 0.8.9 and were not tested here. They may address BUG-007 and possibly BUG-004; that needs re-testing once they are committed.
