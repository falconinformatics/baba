# Baba final QA report

30 December 2026. Package under test: 0.9.1 from PyPI, then the repository with fixes.

## Verdict

**The published 0.9.1 is usable for ordinary tables, but it has defects that should be resolved in the next release.** The most serious one makes charts, reports and the project export fail for some data with large numbers. **The fixed working tree is ready for a release on Windows** once the steps below are done. No P0 or P1 defect is known in it.

## Features

The matrix has 240 rows. A row is a control, an operation or a group of similar choices.

| | PyPI 0.9.1 | Final package |
|---|---|---|
| Working as expected | – | 214 |
| Defective, now fixed | 18 | 0 (19 fixed, one of them only in the working tree) |
| Works, improvement suggested | – | 4 |
| Works as documented, with a remark | – | 1 |
| Partly tested | – | 2 (file chooser via Ctrl+O, links on About) |
| Broken | – | 0 known |

A dash means that no separate total was made: some rows exist only in the working tree, and not every control was operated in both packages.

## Defects

14 were found and fixed: 1 × P1, 6 × P2, 7 × P3. No P0. 13 are in the published package; D13 was only in the working tree. Details are in `BABA_LOGIC_AND_OUTPUT_VALIDATION.md` and `BABA_GUI_UX_AUDIT.md`.

| No. | Priority | Short |
|---|---|---|
| D1 | P1 | Charts, report and project export fail for large numbers close together |
| D2 | P2 | Export of cells with lists fails |
| D3 | P2 | Quality score fails for interval columns |
| D4 | P2 | Steps for number columns stored as objects always fail |
| D5 | P2 | Title case writes "It'S" |
| D6 | P2 | Correct category swaps reported as failed |
| D7 | P2 | Category mapping on numbers silently does nothing |
| D8 | P3 | Imputing rounds integers above 2^53 |
| D9 | P3 | Rules with minimum above maximum fail every record |
| D10 | P3 | Scatter chart fails near ±1e308 |
| D11 | P3 | Wrong advice for unreadable numbers and dates |
| D12 | P3 | Old status after a damaged workbook |
| D13 | P3 | Guide text cut off in a narrow window |
| D14 | P3 | Meaningless coefficient of variation |

Two fixes change behaviour on purpose: `map_categories` now refuses number columns (D7), and rules with reversed limits are reported as errors (D9).

## Open, all P3

| No. | Issue |
|---|---|
| R1 | Columns with less than 30% missing give no quality finding (documented) |
| R2 | Six pages scroll sideways at the smallest window size |
| R3 | Axis title touches labels in 3D charts of very large numbers |
| R4 | Cleaning shows parameters as JSON |
| R5 | Reports contain the full path of the source file |
| R6 | Labels of the quality score are cramped in a low window |
| R7 | `impute_by_group` does not have the fixes D4 and D8 |
| R8 | Once, three Time charts were reported as not drawn; not seen again in seven passes and 60 quick chart changes |

## Tests

| Check | Result |
|---|---|
| Unit, integration and end-to-end tests | 878 passed, 2 skipped (Linux only) |
| GUI tests | 174 passed, 1 skipped (needs fonts; passes with the Windows display) |
| New regression tests | 30. Of the 29 unit tests, 23 fail with the code from before the audit; the other 6 guard behaviour that was already right |
| `ruff check`, `ruff format`, `mypy` | Clean |
| Audit scripts, Python 3.12 | 1,592 passed, 11 failed; the 11 are wrong expectations of the scripts, explained in the logic report |
| Fresh wheel in a new environment | Installs, starts, passes the same checks, runs outside the repository |

No existing test was changed to hide a fault. After the last build only the line break of one code comment was changed.

## Limits of this audit

- macOS and Linux were not run.
- The Windows file chooser and message boxes were replaced by stand-ins.
- On Python 3.10, 3.11, 3.13 and 3.14 the final package was checked without the window, and before the last fix (D14). Statistics, features and charts were not compared separately there.
- No screen reader, no data above 300,000 rows.
- No person outside the project has tried it.

## Before the release

1. Review and commit the working tree: the interface update and the fixes.
2. Choose a new version number and move the entries at the top of `CHANGELOG.md` under it. They describe the fixes only; the interface update still needs its own entries.
3. Let CI run on Ubuntu and Windows, all Python versions.
4. Publish through the existing workflow.
