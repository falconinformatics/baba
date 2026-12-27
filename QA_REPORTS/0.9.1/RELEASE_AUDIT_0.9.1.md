# Release audit, Baba 0.9.1

27 December 2026, based on `main` at `a44632e`. This report describes the local audit made before the changes were committed to `main`. No tag was created and nothing was published.

## Verdict: READY WITH DOCUMENTED LIMITATIONS

The code, the documentation and the packages are ready. The limitations below remain; the first must be cleared before the tag is pushed.

## Limitations

1. **The local audit covers Windows with Python 3.10 and 3.12 only.** Linux and Python 3.11, 3.13 and 3.14 are tested by CI, which runs on the commit that contains this report. Required: a green run on GitHub Actions for the commit that is tagged.
2. **The README images load from `main`.** They are part of the same commit; look at them on GitHub before publishing.
3. **XLSX is slow for large data**: about 25 seconds for 100,000 rows, nearly all of it in the Excel libraries. CSV takes 1 to 2 seconds.
4. **The HTML report takes about a minute for 1,000,000 rows.**
5. **Dates before 1677 or after 2262 need pandas 3.** With pandas 2 the conversion is refused, and the data stays unchanged.
6. **Undo goes back ten steps** or 1 GB of data.
7. **Accessibility was checked by automated tests only**, not with a screen reader.

## Readiness gate

| Area | Status | Evidence |
|---|---|---|
| Architecture | Pass | GUI contains presentation only; one engine for both interfaces; unused code removed |
| Backend logic | Pass | 25 defects fixed; [bug fix report](BUG_FIX_REPORT_0.9.1.md) |
| Data integrity | Pass | 967 operation runs, random workflows, exact CSV and XLSX round trips |
| Statistical accuracy | Pass | Independent calculation tests, SciPy as reference |
| All 12 GUI pages | Pass | [GUI audit](GUI_UX_AUDIT_0.9.1.md) |
| Complete workflow | Pass | Automated and from the installed packages |
| UI/UX | Pass | Two window sizes, 150% scaling, very long names |
| Charts | Pass | Every public chart tested |
| State management | Pass | Second dataset, undo and reset tested; one leftover fixed |
| Security | Pass | Path escape fixed; probes and scans clean |
| Performance | Pass with limitations 3 and 4 | [Test report](TEST_REPORT_0.9.1.md) |
| Python API | Pass | Additions only; behaviour changes are in the changelog |
| Version numbering | Pass | 0.9.1 from one place; package, program and documents agree; no tag `v0.9.1` yet |
| Documentation | Pass | Compared with the code; examples and links are tested |
| Repository | Pass | [Cleanup report](REPOSITORY_CLEANUP_REPORT_0.9.1.md) |
| Dependencies | Pass | See below |
| Regression tests | Pass | 982 passed, 3 skipped, 0 failed |
| CI/CD | Workflows reviewed; result on GitHub Actions | Limitation 1 |
| Wheel build | Pass | [Packaging report](PACKAGING_REPORT_0.9.1.md) |
| Source distribution | Pass | Same |
| Clean installation | Pass on Windows | Python 3.10 and 3.12 |

## Dependencies

Of the packages Baba installs, only Pillow (through Matplotlib) had known vulnerabilities, in the older version 12.2.0 of the development environment. A new installation on Python 3.12 gets 13.0.0; Python 3.10 gets 12.3.0. One entry, CVE-2026-137940, lists no fixed version. Baba does not open image files supplied by users. Other findings concern development tools. No dependency was added.

## Changes that users notice

Listed in `CHANGELOG.md` under "Behaviour changes to be aware of". The most important ones: text cells in Excel files stay text, and very long whole numbers are written to Excel as text.

## Before the release

1. Wait until every CI job for the commit on `main` is green.
2. Look at the README on GitHub.
3. Tag `v0.9.1` on `main` and push the tag. This publishes to PyPI and cannot be undone.
