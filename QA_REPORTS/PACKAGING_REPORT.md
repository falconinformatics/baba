# Packaging Report — Baba 0.8.9

Source: a clean `git archive HEAD` snapshot of commit `e084447` (tag `v0.8.9`), extracted to a scratch folder on E:. It was built there so that uncommitted edits in the working copy could not leak into the artifacts. Nothing was uploaded; no tag or release was created.

## Build

| Check | Command | Result |
|---|---|---|
| Build wheel + sdist | `python -m build --outdir <scratch>/dist` (venv312, build 1.x, setuptools backend) | PASS — `baba-0.8.9-py3-none-any.whl` (377,371 bytes), `baba-0.8.9.tar.gz` (1,375,792 bytes) |
| Metadata rendering | `twine check dist/*` | PASS for both |
| Metadata version | `Metadata-Version: 2.4`, `License-Expression: GPL-3.0-only`, `License-File: LICENSE` | PASS |
| Version consistency | `src/baba/_version.py` = `0.8.9`. pyproject reads it dynamically. Wheel and sdist named 0.8.9. `baba --version` prints `baba 0.8.9`. About page shows 0.8.9 (screenshot 27) | PASS |
| Summary (PyPI tagline) | `Summary: Make Data Trustworthy. Make Data Reliable.` | PASS (exact wording) |
| Changelog | `CHANGELOG.md` heading `## 0.8.9` followed by "Not yet released." although 0.8.9 is tagged and published | **FAIL → BUG-012** |

## Wheel contents (88 files)

63 `.py`, 14 `.svg`, 3 `.png`, 1 `.qss`, `baba/py.typed`, 2 `.txt` (entry points, top level), `dist-info/licenses/LICENSE`, METADATA, WHEEL, RECORD.

- `py.typed` present → `Typing :: Typed` classifier is honest. PASS
- LICENSE included in `dist-info/licenses/`. PASS
- Theme stylesheet and SVG icons included (the GUI started from the installed wheel in all three venvs, so they resolve at runtime). PASS
- No tests, caches, `.pyc`, virtualenvs or QA artifacts in the wheel. PASS
- Exactly one console script: `baba = baba.gui.main:main`. No `baba-gui` or other launchers. PASS

## sdist contents (175 files)

`src` 103, `tests` 33, `docs` 14, `examples` 8, `branding` 6, `ci` 2, plus README, CHANGELOG, LICENSE, SECURITY, MANIFEST.in, pyproject, setup.cfg, PKG-INFO. The only generated file is `src/baba.egg-info/SOURCES.txt`, which setuptools adds to every sdist. No `.venv`, `__pycache__`, `QA_REPORTS`, or secrets. PASS

## Dependencies declared

`pandas>=2.2`, `numpy>=1.26`, `openpyxl>=3.1`, `matplotlib>=3.8.1`, `PySide6-Essentials>=6.6`; `dev` extra for tooling. `Requires-Python >=3.10`. Classifiers list 3.10–3.14, Windows and Linux. PASS (consistent with README line 50 and line 213).

## Clean-environment installation (wheel only, new venvs)

Each venv was created with `python -m venv`, then `pip install dist/baba-0.8.9-py3-none-any.whl`, then `pip check`, `baba --version`, `baba --smoke-test` (×3, timed), and an API round trip (load CSV → analyze → quality → clean → validate → export XLSX → HTML report).

| Python | Resolved deps | pip check | `baba --version` | `--smoke-test` | API round trip | Launchers in Scripts |
|---|---|---|---|---|---|---|
| 3.10.22 | pandas 2.3.3, numpy 2.2.6, PySide6 6.12.1, matplotlib 3.10.9, openpyxl 3.1.5 | No broken requirements | `baba 0.8.9` | rc 0, "9 pages", 16.6 s / 3.3 s / 3.4 s | PASS | `baba.exe` only |
| 3.12.7 | pandas 3.1.2, numpy 2.5.5, PySide6 6.12.1, matplotlib 3.11.2, openpyxl 3.1.5 | No broken requirements | `baba 0.8.9` | rc 0, 25.5 s / 3.0 s / 3.0 s | PASS | `baba.exe` only |
| 3.14.11 | pandas 3.1.2, numpy 2.5.5, PySide6 6.12.1, matplotlib 3.11.2, openpyxl 3.1.5 | No broken requirements | `baba 0.8.9` | rc 0, 4.7 s / 3.0 s / 2.7 s | PASS | `baba.exe` only |

The first smoke run after each install is slow (5–26 s). Later runs take about 3 s. This pattern matches first-run module compilation and antivirus scanning of freshly installed binaries. It was not investigated further, and it is not attributed to Baba.

**Not tested locally:** Python 3.11 and 3.13 (interpreters exist in the review folder but were not used for lack of time; CI covers them according to `.github/workflows/ci.yml`, but CI runs were not observed in this audit). Linux and macOS installs. Installation from PyPI itself (deliberately not downloaded; the local build of the tagged commit was used). Whether the PyPI artifacts are byte-identical to this rebuild was not verified.

## Static analysis (on the HEAD snapshot)

| Tool | Result |
|---|---|
| `ruff check src tests` | All checks passed |
| `ruff format --check src tests` | 91 files already formatted |
| `mypy src` (settings from the project's pyproject.toml) | Success: no issues found in 63 source files |
| `bandit -r src` | 4 issues, all LOW/B101 `assert` used for type narrowing (`cleaning/recommendations.py:52`, `gui/pages/eda.py:312`, `gui/window.py:338`, `reporting/html_report.py:271`). Each assert guards a value the preceding code already guarantees; under `python -O` they would vanish and the next line would raise `AttributeError` instead of `AssertionError`. Not a security issue. 0 MEDIUM, 0 HIGH |
| `vulture src --min-confidence 60` | Reports the cleaning operation functions and some `_about`/`_brand` constants as unused. These functions are registered through a decorator and looked up by name; the constants are read by tests/branding checks. False positives; no dead code confirmed |
| `pip-audit -l` (venv312 environment, same dependency versions as the clean 3.12 install) | No known vulnerabilities found |
| Audit AST scan (`test_qa_engine_security.py::test_no_dangerous_calls_or_modules`) | No `eval`, `exec`, `pickle`, `subprocess`, `os.system`, `shell=True`, network modules in `src/` |
| Hard-coded secrets scan (`test_no_hardcoded_secrets`) | None found |

## Environment finding

The repository's own `.venv` (not shipped) is stale: `include-system-site-packages = true`, an editable baba 0.5.0b1 pointing at a path that no longer exists, and a leftover `baba-gui.exe`. Running tests from it actually imports a different copy of baba from the system site-packages. The audit used a fresh venv. Recommendation: delete and recreate `.venv` (INFO-06).
