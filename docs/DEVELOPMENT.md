# Development guide

## Setup

```bash
git clone https://github.com/falconinformatics/baba.git
cd baba
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
```

`dev` installs pytest, pytest-qt, ruff, mypy, pandas-stubs, build and PySide6.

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
| `src/baba/assets/`, `src/baba/_brand.py` | logo and app icon (SVG) shared by the GUI and the HTML report; tagline |
| `docs/assets/` | logo files for the README and other docs |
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

## Quality commands

```bash
ruff check .
ruff format --check .
mypy src/
pytest                      # all suites; GUI tests run offscreen
pytest -m "not gui"         # without Qt
```

GUI tests set `QT_QPA_PLATFORM=offscreen` automatically (see `tests/conftest.py`).

## Packaging

```bash
python -m build             # dist/baba-0.6.1-py3-none-any.whl and dist/baba-0.6.1.tar.gz
twine check --strict dist/*  # metadata and README render as PyPI will show them
```

Verify in clean environments before any release:

```bash
python -m venv /tmp/core && /tmp/core/bin/pip install dist/baba-0.6.1-py3-none-any.whl
/tmp/core/bin/python -c "import baba, sys; assert 'PySide6' not in sys.modules"
python -m venv /tmp/gui && /tmp/gui/bin/pip install "dist/baba-0.6.1-py3-none-any.whl[gui]"
/tmp/gui/bin/baba-gui --smoke-test
/tmp/gui/bin/python -m baba.gui --smoke-test
```

The version lives in `src/baba/_version.py`. Do not publish to PyPI without the maintainers' authorisation.

## Contributing

* Keep business logic out of `gui/`; GUI code calls `BABA` methods.
* Never modify the caller's data or the original dataset; never log cell values.
* Add tests with known expected values for every statistic or operation you add.
* Run the four quality commands above before opening a pull request.
