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
(SciPy is only a reference implementation for the statistics tests; BABA does not use it).
PySide6-Essentials is a normal runtime dependency, so the GUI is always installed.

## Project structure

| Path | Purpose |
|---|---|
| `src/baba/engine.py` | `BABA` class — the only entry point the API and GUI use |
| `src/baba/io/` | readers and atomic exporters |
| `src/baba/eda/` | type inference, overview, profiling, statistics, missing values, correlation, outliers, distributions, time, projection, the basic charts |
| `src/baba/charts/` | the chart library: distributions, relationships, composition, time, quality, before/after, 3-D |
| `src/baba/quality/` | quality checks, dimensions, score, candidate keys |
| `src/baba/features/` | feature operations (`base.py` holds the registry), advice on choosing columns |
| `src/baba/expressions.py` | the safe expression language of rules and formulas |
| `src/baba/results.py` | original against current data |
| `src/baba/cleaning/` | operation registry (`base.py`), operations, plans, recommendations, executor |
| `src/baba/history/`, `validation/`, `reporting/` | audit trail, validation checks and rules, HTML report (one function per section in `sections.py`) |
| `src/baba/gui/` | PySide6 front-end; presentation only |
| `src/baba/theme.py` | design tokens: the official palette and every colour used by the GUI stylesheet, the charts and the HTML report |
| `src/baba/assets/`, `src/baba/_brand.py` | packaged official logo and icon (SVG + PNG), the Falcon Informatics logo and the tagline, used by the GUI |
| `src/baba/_about.py` | product, company, author and licence details shown on the About page |
| `src/baba/gui/guide.py` | the texts of the Documentation page; change them together with the controls they name (a test checks the names) |
| `src/baba/gui/widgets/article.py` | the parts a topic of the Documentation page is built from (steps, tables, notes, cards) |
| `src/baba/gui/widgets/motion.py` | every animation: the new content is in place at once and a picture of the old one fades out above it; off without a screen and when Windows shows no animations |
| `src/baba/gui/titlebar.py` | the custom Windows title bar (native resizing, snapping and window controls are kept) |
| `src/baba/gui/resources/` | Qt stylesheet template (`style.qss`, filled from `baba.theme`) and small UI icons |
| `branding/source/` | the official logo and icon artwork as supplied (kept unchanged) |
| `branding/exported/` | verified vector traces (SVG) and transparent PNG exports used by the README and the package |
| `tests/unit`, `tests/integration`, `tests/gui`, `tests/end_to_end` | test suites |
| `examples/` | runnable examples using synthetic data |
| `docs/` | user and developer documentation (index: [docs/README.md](README.md)) |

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

### Adding a feature operation, a rule or a chart

* A feature operation is registered with `@feature` in `features/operations.py`. It returns new columns only, and everything it learns from the data goes into `fitted`, so that a pipeline can repeat it.
* A validation rule is registered with `@_rule` in `validation/rules.py` and returns the number of checked records, a mask of violations and a message.
* A chart is a function in `charts/` that returns a `Figure`. Give its marks hover texts with `eda/_hover.py`, sample large data and say so in the chart, and add it to `tests/unit/test_charts.py` (a test fails when one is missing).

All three appear in the desktop application without changes there, except charts, which a page has to ask for with `FigureWidget.load(...)`: it draws in the background.

## Brand and theme

* The tagline is `Make Data Trustworthy.`, defined once in `src/baba/_brand.py` with its
  second line `Make Data Reliable.` (desktop sidebar and About page). Reports carry the
  user's title and data only: no Baba name, logo or tagline.
* The palette is deep navy `#012050`, classic blue `#105FB6`, pale sky blue `#B1D6F0`,
  cool light grey `#DFE2E8` and burnt orange `#D14726`, defined once in `src/baba/theme.py`.
  Navy and blue are primary, sky blue, grey and white are secondary, and orange is an accent
  for warnings only. A test fails if a hex colour appears in any other Python module or in
  `style.qss`, and another checks WCAG AA text contrast for every text/background token pair.
* The logo artwork's shapes are used unchanged in their original colour (`#0F013C`); the one
  exception is the navy sidebar, where the same shapes are drawn in white (no plate). Never
  redraw or stretch it.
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
The Python examples in the README and in `docs/*.md` are run by `tests/end_to_end`, and the
links between the documentation files are checked there too.

## Continuous integration

`.github/workflows/ci.yml` runs on every push and pull request:

| Job | What it checks |
|---|---|
| `lint` | `ruff check`, `ruff format --check` and `mypy`. |
| `test` | The whole test suite, GUI tests included, on Python 3.10, 3.11, 3.12, 3.13 and 3.14 on Ubuntu and Windows. |
| `minimum-dependencies` | The whole suite against the oldest supported versions in `ci/constraints-min.txt` (pandas 2.2.0, NumPy 1.26.0, openpyxl 3.1.0, Matplotlib 3.8.1, PySide6-Essentials 6.6.0) on Python 3.10. |
| `headless-core` | A plain install on Linux without a display: the library tests pass, and `baba --smoke-test` exits with code 2 and an explanatory message instead of crashing. |
| `package` | Builds the wheel and sdist with Python 3.10 and 3.14 on Ubuntu and Windows, runs `twine check --strict`, checks the archive contents, installs each archive into a clean environment with a plain `pip install`, starts the GUI with `baba --smoke-test`, and checks that upgrading from 0.6.9 removes its old `baba-gui` launcher so that only `baba` remains. |

Every Python version listed in the package classifiers must be in the CI matrix; a test
enforces this.

## Packaging

```bash
python -m build             # dist/baba-<version>-py3-none-any.whl and dist/baba-<version>.tar.gz
twine check --strict dist/*  # metadata and README render as PyPI will show them
```

Verify in clean environments before any release (Linux/macOS paths; on Windows use
`.venv-check\Scripts\python.exe` and so on):

```bash
python -m venv .venv-check && .venv-check/bin/pip install dist/baba-<version>-py3-none-any.whl
.venv-check/bin/python -c "import baba, sys; assert 'PySide6' not in sys.modules"
.venv-check/bin/baba --smoke-test
.venv-check/bin/python -m baba --smoke-test
ls .venv-check/bin | grep baba   # exactly one launcher: baba (never baba-gui)
```

Repeat with `dist/baba-<version>.tar.gz` in a second clean environment. A plain install of the
local file resolves the same dependencies as `pip install baba` from PyPI.

`--smoke-test` builds the main window with every page and exits; on a headless machine set
`QT_QPA_PLATFORM=offscreen`.

## Releasing

1. Set the version in `src/baba/_version.py` and `LATEST_UPDATE` in `src/baba/_about.py`, and
   update the table of supported versions in `SECURITY.md`.
2. Write the publication date under the new changelog heading.
3. Make sure every quality command passes and CI is green on `main`, including the
   minimum-dependencies job. The README images
   load from `https://raw.githubusercontent.com/falconinformatics/baba/main/...`, so
   `branding/exported/` (logo) and `docs/images/` (GUI screenshots) must be on `main` before
   publishing, or the images will not show on PyPI. Screenshots are captured from the real
   application (`QWidget.grab()` on the running `MainWindow`), never mocked up.
4. Build from a clean checkout (`rm -rf dist build src/*.egg-info`, then `python -m build`),
   run `twine check --strict dist/*` and the clean-environment checks above.
5. Tag the release commit on `main` and push the tag, for example
   `git tag -a v0.9.15 -m "Baba v0.9.15"` then `git push origin v0.9.15`. Pushing a tag that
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
