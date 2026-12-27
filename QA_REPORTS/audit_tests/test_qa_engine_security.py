"""Engine API contract, caching, concurrency, robustness, report escaping and static
security checks."""

from __future__ import annotations

import ast
import re
import threading
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import baba
from baba import BABA, BABAConfig, BABAError, ColumnNotFoundError, ConfigurationError
from conftest_data import messy

SRC = Path(baba.__file__).resolve().parent


def test_public_api_exports():
    for name in baba.__all__:
        assert hasattr(baba, name), name
    assert baba.__version__ == "0.8.9"


def test_constructor_contract(tmp_path):
    df = pd.DataFrame({"a": [1, 2]})
    with pytest.raises(BABAError):
        BABA()
    with pytest.raises(BABAError):
        BABA(df, data=df)
    with pytest.raises(BABAError):
        BABA(data=pd.DataFrame())
    with pytest.raises(BABAError):
        BABA(data=pd.DataFrame({"a": []}))
    with pytest.raises(BABAError):
        BABA(data=df, encoding="utf-8")
    with pytest.raises(ConfigurationError):
        BABA(data=df, config={"iqr_multiplier": 2})  # type: ignore[arg-type]


def test_caller_dataframe_never_modified():
    df = messy()
    snapshot = df.copy(deep=True)
    b = BABA(data=df)
    b.analyze()
    b.clean(b.suggest_cleaning().approve_all())
    pd.testing.assert_frame_equal(df, snapshot)
    d = b.data
    d.iloc[0, 0] = -1  # returned copies are independent
    assert b.data.iloc[0, 0] != -1
    assert b.validate().checks[0].passed  # original intact


def test_non_unique_index_and_non_string_columns_normalised():
    df = pd.DataFrame([[1, 2, 9], [3, 4, 9]], columns=pd.Index([0, "", "b"], dtype=object), index=[5, 5])
    b = BABA(data=df)
    assert b.columns == ["0", "unnamed_2", "b"]
    assert list(b.data.index) == [0, 1]
    assert len(b.source_info.warnings) >= 2


@pytest.mark.parametrize(
    "kwargs",
    [
        {"iqr_multiplier": 0},
        {"high_missing_threshold": 0},
        {"high_missing_threshold": 101},
        {"strong_correlation": float("nan")},
        {"top_categories": 0},
        {"top_categories": 2.5},
        {"min_obs_std": True},
        {"moderate_missing_threshold": 60, "high_missing_threshold": 50},
        {"extra": []},
    ],
)
def test_config_rejects_invalid(kwargs):
    with pytest.raises(ConfigurationError):
        BABAConfig(**kwargs)


def test_config_changes_results():
    df = pd.DataFrame({"x": [*range(1, 11), 25]})
    assert BABA(data=df).outliers("iqr").total_flagged == 1
    assert BABA(data=df, config=BABAConfig(iqr_multiplier=5)).outliers("iqr").total_flagged == 0


def test_which_original_vs_current_and_cache_invalidation():
    df = pd.DataFrame({"a": [" x", "x", "x", None], "n": [1, 1, 1, 2]})
    b = BABA(data=df)
    before = b.overview()
    assert b.overview() is before  # cached
    b.clean()
    after = b.overview()
    assert after is not before and after.rows < before.rows
    assert b.overview("original").rows == 4
    with pytest.raises(BABAError):
        b.overview("both")  # type: ignore[arg-type]
    with pytest.raises(ConfigurationError):
        b.correlations("kendall")  # type: ignore[arg-type]
    with pytest.raises(ConfigurationError):
        b.outliers("mad")  # type: ignore[arg-type]


def test_plot_kinds_and_errors():
    b = BABA(data=messy())
    for kind, col, y in [
        ("histogram", "age", None),
        ("boxplot", "income", None),
        ("bar", "city", None),
        ("scatter", "age", "income"),
        ("correlation", None, None),
        ("missing", None, None),
        ("missing_matrix", None, None),
    ]:
        fig = b.plot(kind, col, y=y)  # type: ignore[arg-type]
        assert fig.axes
    with pytest.raises(ColumnNotFoundError):
        b.plot("histogram", "nope")
    with pytest.raises(BABAError):
        b.plot("histogram")
    with pytest.raises(BABAError):
        b.plot("scatter", "age")
    with pytest.raises(ConfigurationError):
        b.plot("pie", "age")  # type: ignore[arg-type]
    b.plot("histogram", "city")  # text column: must not crash


def test_plots_on_degenerate_columns():
    df = pd.DataFrame(
        {"allnan": [np.nan] * 5, "inf": [np.inf] * 5, "const": [1] * 5, "one": [1, 2, 3, 4, 5]}
    )
    b = BABA(data=df)
    for col in df.columns:
        b.plot("histogram", col)
        b.plot("boxplot", col)
    b.plot("correlation")
    b.plot("scatter", "allnan", y="inf")


def test_repeated_and_concurrent_execution():
    b = BABA(data=messy(n=2000))
    results: list = []
    errors: list = []

    def work():
        try:
            results.append(
                (b.overview().missing_cells, len(b.check_quality()), b.correlations().matrix.shape)
            )
        except Exception as exc:  # pragma: no cover - would be a finding
            errors.append(exc)

    threads = [threading.Thread(target=work) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors and len(set(results)) == 1


def test_concurrent_clean_and_analyze_consistent():
    b = BABA(data=messy(n=3000))
    errors: list = []

    def cleaner():
        try:
            for _ in range(3):
                b.clean()
                b.reset()
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    def reader():
        try:
            for _ in range(10):
                b.analyze()
                b.validate()
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    ts = [threading.Thread(target=cleaner), threading.Thread(target=reader)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert not errors, errors


def test_engine_usable_after_errors(tmp_path):
    b = BABA(data=messy())
    with pytest.raises(BABAError):
        b.export(tmp_path / "nodir" / "x.csv")
    with pytest.raises(BABAError):
        b.plot("histogram", "nope")
    assert b.clean().ok
    assert b.export(tmp_path / "x.csv").rows == b.shape[0]


def test_edge_shaped_datasets():
    one_row = BABA(data=pd.DataFrame({"a": [1], "b": ["x"]}))
    one_row.analyze()
    one_row.check_quality()
    one_row.clean()
    assert one_row.validate().passed
    one_col = BABA(data=pd.DataFrame({"a": [1.0, np.nan, 3.0]}))
    one_col.analyze()
    plan = one_col.suggest_cleaning()
    one_col.clean(plan.approve_all())
    # all-missing single column: safe clean would remove the only column
    allnan = BABA(data=pd.DataFrame({"a": [np.nan, np.nan]}))
    r = allnan.clean()
    assert r.ok
    assert allnan.shape[1] >= 0


def test_high_dimensional_and_mixed_types():
    rng = np.random.default_rng(0)
    df = pd.DataFrame(rng.normal(size=(50, 600)), columns=[f"c{i}" for i in range(600)])
    df["mixed"] = [1, "a", 2.5, None, True] * 10
    df["dict"] = [{"k": 1}] * 50
    df["lists"] = [[1, 2]] * 50
    b = BABA(data=df)
    b.analyze()
    q = b.check_quality()
    assert any(i.check == "mixed_types" for i in q)
    b.clean()
    b.plot("correlation")


def test_report_escapes_hostile_names_and_values(tmp_path):
    evil = "<script>alert(1)</script>"
    df = pd.DataFrame(
        {
            evil: [evil, "<img src=x onerror=alert(2)>", "a", "a", "?"],
            "n": [1, 2, 3, 4, 5],
        }
    )
    b = BABA(data=df)
    path = b.generate_report(tmp_path / "r.html", title=evil)
    html = Path(path).read_text(encoding="utf-8")
    assert "<script>alert" not in html and "<img src=x" not in html
    assert "&lt;script&gt;" in html
    assert "http://" not in html.replace("http://www.w3.org", "")  # self-contained
    assert not re.search(r"<script\b", html)


def test_report_without_charts_and_after_cleaning(tmp_path):
    b = BABA(data=messy())
    p1 = Path(b.generate_report(tmp_path / "a.html", include_charts=False))
    assert "data:image/png" not in p1.read_text(encoding="utf-8")
    b.clean()
    html = Path(b.generate_report(tmp_path / "b.html")).read_text(encoding="utf-8")
    for section in ("Before / after", "Validation", "Cleaning performed"):
        assert section.split()[0] in html


# ---------------------------------------------------------------------------
# Static security checks over the shipped source
# ---------------------------------------------------------------------------

FORBIDDEN_CALLS = {"eval", "exec", "compile", "__import__"}
FORBIDDEN_MODULES = {"pickle", "marshal", "shelve", "subprocess", "yaml", "socket", "urllib"}


def _py_files():
    return [p for p in SRC.rglob("*.py")]


def test_no_dangerous_calls_or_modules():
    hits = []
    for path in _py_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id in FORBIDDEN_CALLS:
                    hits.append(f"{path.name}:{node.lineno} {node.func.id}")
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] in FORBIDDEN_MODULES:
                        hits.append(f"{path.name}:{node.lineno} import {alias.name}")
            if isinstance(node, ast.ImportFrom) and node.module:
                if node.module.split(".")[0] in FORBIDDEN_MODULES:
                    hits.append(f"{path.name}:{node.lineno} from {node.module}")
            if (
                isinstance(node, ast.Attribute)
                and node.attr in ("read_pickle", "system", "popen")
            ):
                hits.append(f"{path.name}:{node.lineno} .{node.attr}")
    assert not hits, hits


def test_no_hardcoded_secrets():
    pattern = re.compile(
        r"(api[_-]?key|secret|password|token)\s*=\s*['\"][^'\"]{6,}['\"]", re.IGNORECASE
    )
    hits = [
        f"{p.name}" for p in _py_files() if pattern.search(p.read_text(encoding="utf-8"))
    ]
    assert not hits, hits
