"""Defects found by testing the published 0.9.1 package as a new user would."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from matplotlib.text import Text

from baba import BABA, charts
from baba.cleaning import CleaningOperation, CleaningPlan
from baba.eda import visualization as viz
from baba.validation.rules import ValidationRule, check_rules

BIG = 2**60  # float64 can only tell every 256th number of this size apart


def _clean(df: pd.DataFrame, operation: str, columns: list[str], **params: object) -> BABA:
    baba = BABA(df)
    op = CleaningOperation(operation=operation, columns=columns, params=params, approved=True)
    result = baba.clean(CleaningPlan([op]))
    assert not result.failed, [r.error for r in result.failed]
    return baba


# -- numbers that are close to each other for their size -------------------------------------
@pytest.mark.parametrize(
    "values",
    [
        BIG + np.arange(400.0) * 256,
        1e9 + np.linspace(-1e-7, 1e-7, 400),
        np.append(np.random.default_rng(0).normal(0, 1, 400), 1e15),
        np.full(5, float(BIG)),
    ],
    ids=["large", "narrow", "far away", "constant"],
)
def test_histogram_limits_exist_for_every_range(values: np.ndarray) -> None:
    edges = viz.histogram_edges(values, 60)
    assert 2 <= len(edges) <= 61
    assert (np.diff(edges) > 0).all()
    assert np.histogram(values, edges)[0].sum() == len(values)


def test_charts_and_report_of_large_close_numbers(tmp_path: Path) -> None:
    df = pd.DataFrame({"id": BIG + np.arange(200) * 3, "v": np.arange(200) % 17})
    for figure in (
        viz.histogram(df["id"]),
        charts.density(df["id"]),
        charts.distribution_change(df["id"], df["id"], "id"),
        charts.pair_plot(df, ["id", "v"]),
    ):
        figure.savefig(tmp_path / "chart.png")
    assert Path(BABA(df).generate_report(tmp_path / "report.html")).stat().st_size > 10_000


def test_scatter_of_numbers_at_the_end_of_the_float_range_says_so() -> None:
    df = pd.DataFrame({"x": [-1e308, 0.0, 1e308], "y": [1.0, 2.0, 3.0]})
    texts = [t.get_text() for t in viz.scatter_plot(df, "x", "y").findobj(Text)]
    assert any("too large in magnitude" in t for t in texts)


# -- cleaning ----------------------------------------------------------------------------------
def test_title_case_keeps_word_endings_small() -> None:
    texts = ["it's here", "o'neil", "don\u2019t", "3rd street", "d'angelo", "we'll", "mary ann's"]
    baba = _clean(pd.DataFrame({"t": texts}), "standardize_case", ["t"], case="title")
    assert baba.data["t"].tolist() == [
        "It's Here",
        "O'Neil",
        "Don\u2019t",
        "3rd Street",
        "D'Angelo",
        "We'll",
        "Mary Ann's",
    ]
    assert baba.validate().passed


@pytest.mark.parametrize(
    ("mapping", "expected"),
    [({"a": "b", "b": "a"}, ["b", "a", "c"]), ({"a": "b", "b": "c"}, ["b", "c", "c"])],
)
def test_swapped_and_chained_categories_pass_their_check(
    mapping: dict[str, str], expected: list[str]
) -> None:
    baba = _clean(pd.DataFrame({"g": ["a", "b", "c"]}), "map_categories", ["g"], mapping=mapping)
    assert baba.data["g"].tolist() == expected
    assert baba.last_cleaning_result is not None
    assert all(record.verified for record in baba.last_cleaning_result.records)


def test_mapping_categories_of_a_number_column_is_refused() -> None:
    baba = BABA(pd.DataFrame({"n": [1, 2, 2]}))
    op = CleaningOperation("map_categories", ["n"], {"mapping": {"1": "9"}}, approved=True)
    failed = baba.clean(CleaningPlan([op])).failed
    assert len(failed) == 1 and "replace_values" in str(failed[0].error)


@pytest.mark.parametrize(("operation", "expected"), [("impute_mean", 5), ("impute_median", 3)])
def test_large_whole_numbers_are_imputed_exactly(operation: str, expected: int) -> None:
    df = pd.DataFrame({"n": pd.array([BIG + 1, BIG + 3, None, BIG + 11], dtype="Int64")})
    data = _clean(df, operation, ["n"]).data["n"]
    assert [int(v) - BIG for v in data] == [1, 3, expected, 11]


@pytest.mark.parametrize("operation", ["impute_median", "impute_mean", "treat_outliers"])
def test_object_column_of_numbers_can_be_treated(operation: str) -> None:
    values = [*([1.0, 2.0, 3.0, 2.5] * 5), 500.0, None]
    data = _clean(pd.DataFrame({"n": pd.Series(values, dtype=object)}), operation, ["n"]).data
    assert pd.api.types.is_numeric_dtype(data["n"])
    if operation == "treat_outliers":
        assert data["n"].max() < 500
    else:
        assert data["n"].notna().all()


@pytest.mark.parametrize("values", [["x", 1, None], [True, False, None]])
def test_object_column_of_other_values_is_still_refused(values: list[object]) -> None:
    op = CleaningOperation("impute_mean", ["n"], approved=True)
    baba = BABA(pd.DataFrame({"n": pd.Series(values, dtype=object)}))
    assert baba.clean(CleaningPlan([op])).failed


# -- statistics --------------------------------------------------------------------------------
def test_a_mean_of_rounding_error_has_no_coefficient_of_variation() -> None:
    values = np.random.default_rng(1).normal(100, 10, 400)
    df = pd.DataFrame({"z": (values - values.mean()) / values.std(), "v": values, "w": values - 99})
    profile = BABA(df).profile()
    assert profile["z"].numeric is not None and profile["z"].numeric.cv is None
    for name in ("v", "w"):
        numeric, expected = profile[name].numeric, df[name].std() / abs(df[name].mean())
        assert numeric is not None and numeric.cv == pytest.approx(expected)


# -- quality and rules -------------------------------------------------------------------------
@pytest.mark.parametrize("as_category", [False, True])
def test_quality_of_a_column_of_intervals(as_category: bool) -> None:
    bins = pd.cut(pd.Series([1, 5, 9, None]), [0, 4, 8, 12])
    df = pd.DataFrame({"bin": bins if as_category else bins.astype(object), "n": [1, 2, 3, 4]})
    score = BABA(df).quality_score()
    assert score.overall is not None and 0 <= score.overall <= 100


@pytest.mark.parametrize(
    ("kind", "columns", "low", "high"),
    [
        ("range", ["n"], 5, 1),
        ("text_length", ["t"], 5, 1),
        ("row_count", [], 5, 1),
        ("date_range", ["d"], "2024-02-01", "2024-01-01"),
    ],
)
def test_limits_the_wrong_way_round_are_reported(
    kind: str, columns: list[str], low: object, high: object
) -> None:
    df = pd.DataFrame({"n": [1, 2], "t": ["a", "b"], "d": pd.to_datetime(["2024-01-05"] * 2)})
    result = next(iter(check_rules(df, [ValidationRule(kind, columns, {"min": low, "max": high})])))
    assert result.status == "ERROR"
    assert "greater than" in result.message or "is after" in result.message


def test_equal_date_limits_mean_that_day() -> None:
    df = pd.DataFrame({"d": pd.to_datetime(["2024-01-05 14:30"])})
    rule = ValidationRule("date_range", ["d"], {"min": "2024-01-05", "max": "2024-01-05"})
    assert check_rules(df, [rule]).passed


@pytest.mark.parametrize("bad", ["2024-13-45", "soon"])
def test_recommendation_says_what_happens_to_unreadable_dates(bad: str) -> None:
    dates = [f"2024-01-{day:02d}" for day in range(1, 29)] + [bad]
    baba = BABA(pd.DataFrame({"d": dates}))
    issue = next(i for i in baba.check_quality().issues if i.check == "invalid_dates")
    assert "stops at them" in issue.recommendation
    op = CleaningOperation("parse_dates", ["d"], dict(issue.params), approved=True)
    assert baba.clean(CleaningPlan([op])).failed


# -- export --------------------------------------------------------------------------------------
@pytest.mark.parametrize("suffix", ["csv", "xlsx"])
def test_cells_that_hold_lists_are_exported(tmp_path: Path, suffix: str) -> None:
    df = pd.DataFrame({"tags": [["a", "b"], ["c"], "=1+1"], "n": [1, 2, 3]})
    path = tmp_path / f"out.{suffix}"
    BABA(df).export(path)
    back = pd.read_csv(path) if suffix == "csv" else pd.read_excel(path)
    assert back["tags"].tolist()[:2] == ["['a', 'b']", "['c']"]
    assert back["tags"].iloc[2] == "'=1+1" or suffix == "xlsx"  # still protected
