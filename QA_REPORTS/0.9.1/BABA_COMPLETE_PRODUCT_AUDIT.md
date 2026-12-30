# Baba complete product audit

30 December 2026. Baba was first installed from PyPI into an empty environment and tested as a new user would get it. Defects were then fixed in the repository, and the fixed package was built, installed into another empty environment and tested again.

| Report | Content |
|---|---|
| `BABA_FINAL_QA_REPORT.md` | Totals, open issues, recommendation |
| `BABA_FEATURE_TEST_MATRIX.md` | Every feature and control with its result |
| `BABA_GUI_UX_AUDIT.md` | The window |
| `BABA_LOGIC_AND_OUTPUT_VALIDATION.md` | Calculations, defects and their causes, files |
| `BABA_PERFORMANCE_REPORT.md` | Measurements |

## PyPI package and repository

- The published 0.9.1 equals the last commit (`94df1ca`).
- The working tree is ahead of it. It holds a larger interface update that existed before this audit (Documentation page, Clear button, animations, new navigation) and now also the fixes of this audit.
- Nothing is committed and the version number is still 0.9.1. PyPI does not accept a second 0.9.1, so a release needs a new number.

## What Baba contains

13 pages (12 on PyPI), 29 cleaning operations, 33 feature operations, 13 kinds of validation rules, 17 report sections, 35 chart functions, one Python class (`baba.BABA`) and one command (`baba`).

## Installation and compatibility

| Environment | Tested |
|---|---|
| Windows 10, Python 3.12 | Everything in these reports |
| Windows 10, Python 3.10, 3.11, 3.13, 3.14 | Installation; cleaning, rules, import/export and quality scripts with the final package: same results as 3.12 |
| Windows 10, Python 3.10 and 3.14, window | Complete session with the PyPI package only |
| Ubuntu | Not run here. The CI workflow is set up for it; its results were not checked |
| macOS | Not tested, and not part of CI |

`pip install baba` took 2 min 39 s with an empty cache. `pip check` is clean. `baba`, `python -m baba`, `--version`, `--help` and `--smoke-test` work. `import baba` loads neither Qt nor Matplotlib. The wheel and the source archive pass `twine check --strict`. The five runtime dependencies are all used. The CI and publish workflows were read and no fault was found; they were not run.

## Workflows

| Workflow | Result with the final package |
|---|---|
| Import CSV, text and Excel; empty, damaged and malformed files | Works |
| Explore, search, filter, sort, copy | Works |
| Analyse and draw charts | Works |
| Quality findings to cleaning | Works |
| Plan, approve, run, undo, reset, save and load a plan | Works |
| Rules: suggest, add, edit, remove, save, load, run | Works |
| Features and saved pipelines | Works |
| Results and before/after comparison | Works |
| Report as HTML and PDF | Works |
| Single exports and complete project | Works |

## Are all parts needed?

This section is a judgement, not a measurement. Nothing was removed.

| Part | Overlap | Worth changing? |
|---|---|---|
| HTML report on both Report and Export | Same file, two places; Export offers fewer choices | Yes, small: let Export link to Report |
| Cleaning history in Validation, Steps in Results | Largely the same list | Perhaps: keep Steps and link to it |
| Before/after in Validation and in Results | Validation gives counts, Results gives charts | Keep |
| Filling gaps in Cleaning and in Feature Engineering | The second learns from training rows only and keeps the original | Keep; the difference matters for modelling |
| Label and ordinal encoding, rare groups and consolidation | Similar results, different control | Keep |
| 35 chart functions | Some are used only on certain pages | Keep; removal would break the Python interface |

### 3D charts

Three columns and principal components show groups that a flat chart can hide, and they can be rotated. In a printed report they are hard to read. The joint distribution in 3D says little that a flat density or scatter chart does not say better. Recommendation: keep them as an option in Analyze and do not add more.
