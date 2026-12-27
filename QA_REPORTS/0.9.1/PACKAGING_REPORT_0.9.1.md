# Packaging report, Baba 0.9.1

Built with `python -m build` on Windows with Python 3.12 from the final working tree. Not uploaded. These are test builds; the release builds come from the publishing workflow.

| File | SHA-256 |
|---|---|
| `baba-0.9.1-py3-none-any.whl` | `a7dbf3b0d9af2ce5c21b00049ca4ac53c04dae80119885398600e07880550aeb` |
| `baba-0.9.1.tar.gz` | `bb0aad3852ec29205dd4095ae36bfde0109b3c220f6c5cdea35e955cd2caaf35` |

| Check | Result |
|---|---|
| `twine check --strict` | Both pass |
| Wheel contents | 128 files; exactly the package sources and resources, nothing missing or extra |
| Source archive | 241 entries; no reports, caches, secrets or machine paths |
| Metadata | Version 0.9.1, Python 3.10 or newer, five runtime dependencies, unchanged tagline |
| Commands | One: `baba` |
| Wheel in a new Python 3.12 environment | pandas 3.1.2, NumPy 2.5.5, Matplotlib 3.11.2, PySide6 6.12.1: `pip check` clean, program starts, round trip passes |
| Source archive in a new Python 3.10 environment | pandas 2.3.3, NumPy 2.2.6, Matplotlib 3.10.9: same result |
| Upgrade from 0.8.91 (PyPI) | 0.9.1 replaces it, one command remains |
| Uninstall | Removes the package and the command |
| `import baba` | Loads neither Qt nor Matplotlib nor openpyxl |

The round trip ran outside the project folder: import CSV and XLSX, clean, rule, feature, undo, validate, chart, project export, read back; the source file stayed unchanged.

## Workflows

- `ci.yml` covers Python 3.10 to 3.14 on Ubuntu and Windows, the oldest dependencies, a system without display, and the packages. No change was needed.
- `publish.yml` starts only when a `v*` tag is pushed, checks that tag and version agree, runs the tests and publishes without stored tokens. No change was needed. It does not check that the tagged commit is on `main`; the release steps in `docs/DEVELOPMENT.md` ask for that.
- The README shows images from `main`; they are part of the same commit as this report.
