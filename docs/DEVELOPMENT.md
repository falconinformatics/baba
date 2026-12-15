# Development guide

## Setup

```bash
git clone https://github.com/falconinformatics/baba.git
cd baba
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
```

`dev` adds pytest, pytest-qt, pytest-cov, ruff, mypy, pandas-stubs, build, twine and SciPy
(SciPy is only a reference implementation for the statistics tests; Baba does not use it).
PySide6-Essentials is a normal runtime dependency, so the GUI is always installed.

## Project structure

| Path | Purpose |
|---|---|
| `src/baba/engine.py` | `BABA` class — the only entry point the API and GUI use |
| `src/baba/io/` | readers and atomic exporters |
| `src/baba/eda/` | type inference, overview, profiling, statistics, missing values, correlation, outliers, charts |
| `src/baba/quality/` | quality checks |
| `src/baba/cleaning/` | operation registry (`base.py`), operations, plans, recommendations, executor |
| `src/baba/history/`, `validation/`, `reporting/` | audit trail, validation, HTML report |
| `src/baba/gui/` | PySide6 front-end; presentation only |
| `src/baba/theme.py` | design tokens: the official palette and every colour used by the GUI stylesheet, the charts and the HTML report |
| `src/baba/assets/`, `src/baba/_brand.py` | packaged official logo and icon (SVG + PNG), the Falcon Informatics logo and the tagline, shared by the GUI and the HTML report |
| `src/baba/_about.py` | product, company, author and licence details shown on the About page |
| `src/baba/gui/titlebar.py` | the custom Windows title bar (native resizing, snapping and window controls are kept) |
| `src/baba/gui/resources/` | Qt stylesheet template (`style.qss`, filled from `baba.theme`) and small UI icons |
| `branding/source/` | the official logo and icon artwork as supplied (kept unchanged) |
| `branding/exported/` | verified vector traces (SVG) and transparent PNG exports used by the README and the package |
| `tests/unit`, `tests/integration`, `tests/gui`, `tests/end_to_end` | test suites |
| `examples/` | runnable examples using synthetic data |

### Adding a cleaning operation

Register a function in one of the `cleaning/` modules:

```python
@register(
    "my_op",
    category=APPROVAL,
    label="My op",
    description="...",
    requires_columns=True,
    defaults={"x": 1},
    verify=_verify_my_op,
)
def my_op(df: pd.DataFrame, columns: list[str], x: int = 1) -> OperationOutcome: ...
```

It must not modify `df`, must return an `OperationOutcome` with accurate affected counts, and becomes available to plans, the GUI "Add operation" dialog and the history automatically. Anything that can change interpretation of data must be `APPROVAL`.

## Brand and theme

* The tagline is `Make Data Trustworthy.` (secondary line: `Understand. Clean. Analyze.`),
  defined once in `src/baba/_brand.py`.
* The palette is deep navy `#012050`, classic blue `#105FB6`, pale sky blue `#B1D6F0`,
  cool light grey `#DFE2E8` and burnt orange `#D14726`, defined once in `src/baba/theme.py`.
  Navy and blue are primary, sky blue, grey and white are secondary, and orange is an accent
  for warnings only. A test fails if a hex colour appears in any other Python module or in
  `style.qss`, and another checks WCAG AA text contrast for every text/background token pair.
* The logo artwork is used unchanged in its original colour (`#0F013C`). On the navy sidebar
  it sits on a white plate; never recolour, redraw or stretch it.
* The SVGs in `branding/exported/` were traced from the supplied artwork and checked against
  it (98.8% pixel overlap for the logo, 99.6% for the icon; the rest is edge anti-aliasing).
  `src/baba/assets/` holds byte-identical copies plus smaller PNGs.

## Quality commands

```bash
ruff check .
ruff format --check .
mypy src/
pytest                      # all suites; GUI tests run offscreen
pytest -m "not gui"         # skip the Qt widget tests
pytest --cov=baba --cov-report=term-missing   # coverage
```

GUI tests set `QT_QPA_PLATFORM=offscreen` automatically (see `tests/conftest.py`).

## Packaging

```bash
python -m build             # dist/baba-<version>-py3-none-any.whl and dist/baba-<version>.tar.gz
twine check --strict dist/*  # metadata and README render as PyPI will show them
```

Verify in clean environments before any release (Linux/macOS paths; on Windows use
`.venv-core\Scripts\python.exe` and so on):

```bash
python -m venv .venv-check && .venv-check/bin/pip install dist/baba-<version>-py3-none-any.whl
.venv-check/bin/python -c "import baba, sys; assert 'PySide6' not in sys.modules"
.venv-check/bin/baba --smoke-test
.venv-check/bin/baba-gui --smoke-test
.venv-check/bin/python -m baba --smoke-test
```

Repeat with `dist/baba-<version>.tar.gz` in a second clean environment. A plain install of the
local file resolves the same dependencies as `pip install baba` from PyPI.

`--smoke-test` builds the main window with every page and exits; on a headless machine set
`QT_QPA_PLATFORM=offscreen`.

## Releasing

1. Set the version in `src/baba/_version.py` and `LATEST_UPDATE` in `src/baba/_about.py`.
2. Move the changelog entry from "pending" to the publication date.
3. Make sure every quality command passes and CI is green on `main`, including the
   minimum-dependencies job. The README images
   load from `https://raw.githubusercontent.com/falconinformatics/baba/main/...`, so
   `branding/exported/` (logo) and `docs/images/` (GUI screenshots) must be on `main` before
   publishing, or the images will not show on PyPI. Screenshots are captured from the real
   application (`QWidget.grab()` on the running `MainWindow`), never mocked up.
4. Build from a clean checkout (`rm -rf dist build src/*.egg-info`, then `python -m build`),
   run `twine check --strict dist/*` and the clean-environment checks above.
5. Tag the release commit on `main` and push the tag, for example
   `git tag -a v0.6.9 -m "Baba v0.6.9"` then `git push origin v0.6.9`. Pushing a tag that
   starts with `v` runs the **Publish to PyPI** workflow
   (`.github/workflows/publish.yml`), which publishes automatically with PyPI Trusted
   Publishing (no API token). The workflow checks that the tag equals
   `v` + `baba._version.__version__`, that the checked-out commit is the tagged commit and
   that the build contains exactly the wheel and the sdist, runs `twine check --strict`, runs
   ruff, mypy and the whole test suite on the tagged commit (Linux, Python 3.12), and only
   if all of that passes publishes through the `pypi` environment. Only maintainers authorised by Falcon
   Informatics push release tags.
6. A version that is on PyPI can never be replaced. If a release has a problem, fix it in a
   new version. If a run fails before the upload (for example a temporary outage), re-run
   the failed run from the Actions tab; do not create a second workflow or upload by hand.

## Contributing

* Keep business logic out of `gui/`; GUI code calls `BABA` methods.
* Never modify the caller's data or the original dataset; never log cell values.
* Add tests with known expected values for every statistic or operation you add.
* Run the four quality commands above before opening a pull request.
