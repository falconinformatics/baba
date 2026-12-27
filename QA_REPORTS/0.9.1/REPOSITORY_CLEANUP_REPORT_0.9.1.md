# Repository cleanup report, Baba 0.9.1

Based on `main` at `a44632e`. Existing branches, tags and history are unchanged.

## Removed

| Item | Reason |
|---|---|
| `build/` | Old setuptools output, ignored by Git; every file still exists in `src/` |
| `.mypy_cache/`, `.pytest_cache/`, `.ruff_cache/`, `examples/__pycache__/` | Caches, created again when needed |
| `PRODUCT_LOGO_SVG`, `LICENSE_URL`, `LICENSE_REPO_URL` (`_about.py`), `asset_data_uri` (`_brand.py`), `params_text` (`gui/widgets/forms.py`), `Period`, `CalendarPart` (`eda/temporal.py`) | No reference in source, tests, documentation or examples |

No tracked file was deleted.

## Changed

- `.gitignore` now also covers local secrets, editor and system files, coverage output, logs, temporary files, distributions and `QA_REPORTS/raw/`. No tracked file is affected.
- Ruff skips `QA_REPORTS/`: the audit scripts of 0.8.9 there would otherwise fail the lint job once committed.

## Kept on purpose

| Item | Reason |
|---|---|
| `QA_REPORTS/` (0.8.9 audit) | Historical evidence; edited for publication as described below |
| `branding/source/` | Original artwork; not part of the packages |
| Logos in `branding/exported/` and `src/baba/assets/` | Identical by design: one for the README, one for the package; a test compares them |
| `SUBLINE`, `FULL_TAGLINE`, `LICENSE_SPDX`, `license_file` | Used by tests that protect the official wording and licence |
| All 15 images in `docs/images/` | All are referenced |

## Prepared for publication

- `GUI_TEST_REPORT.md` and `TEST_EXECUTION_LOG.md` of the 0.8.9 audit contained folders of the audit computer. These are now written as `<scratch>`; findings, numbers and results are unchanged, and a note in both files says so.
- The 27 screenshots of that audit showed the desktop and folder paths. They are cropped to the application window, and paths are covered.
- The raw tool output and the unedited originals stay on the audit computer in `QA_REPORTS/raw/`, which Git ignores.
- `SECURITY.md` said that only the latest release gets security fixes, while its table marked 0.8.91 and 0.8.9 as supported. The table now names 0.9.1 only.

## Security of the repository

No keys, tokens, `.env` files or machine paths in tracked files or in the packages.
