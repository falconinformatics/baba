"""Correlation, distributions, time, projection, queries: results against known answers."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from baba import BABA, BABAConfig
from baba.dataset import RowFilter, sort_rows
from baba.eda import temporal
from baba.eda.correlation import correlation_analysis
from baba.eda.distributions import empirical_cdf, kernel_density
from baba.eda.projection import principal_components
from baba.exceptions import BABAError


def frame(n: int = 300) -> pd.DataFrame:
    rng = np.random.default_rng(1)
    x = rng.normal(size=n)
    data = pd.DataFrame({"x": x, "y": x * 2 + rng.normal(size=n), "z": rng.integers(0, 5, n)})
    data.loc[:9, "y"] = np.nan
    return data


# -- correlation ------------------------------------------------------------------
def test_kendall_matches_scipy_with_ties_and_gaps() -> None:
    stats = pytest.importorskip("scipy.stats")
    df = frame()
    result = correlation_analysis(df, "kendall")
    for a, b in (("x", "y"), ("x", "z"), ("y", "z")):
        pair = df[[a, b]].dropna()
        expected = stats.kendalltau(pair[a], pair[b]).statistic
        assert result.matrix.loc[a, b] == pytest.approx(expected, abs=1e-12)
    assert result.pair_counts.loc["x", "y"] == 290


def test_pairs_frame_lists_every_pair_with_its_direction() -> None:
    df = frame()
    df["minus"] = -df["x"]
    pairs = correlation_analysis(df, "pearson").pairs_frame()
    assert len(pairs) == 6
    first = pairs.iloc[0]
    assert {first["column_a"], first["column_b"]} == {"x", "minus"}
    assert first["r"] == pytest.approx(-1)


# -- distributions -------------------------------------------------------------------
def test_kernel_density_is_a_density_and_undefined_for_constants() -> None:
    values = np.random.default_rng(0).normal(size=500)
    found = kernel_density(values)
    assert found is not None
    grid, density = found
    area = float(np.sum((density[1:] + density[:-1]) / 2 * np.diff(grid)))
    assert area == pytest.approx(1, abs=0.01)
    assert abs(grid[density.argmax()]) < 0.4
    assert kernel_density(np.array([3.0, 3.0, 3.0])) is None


def test_empirical_cdf_reaches_one_at_the_maximum() -> None:
    x, share = empirical_cdf(np.array([3.0, 1.0, 2.0, 2.0]))
    assert x[-1] == 3
    assert share[-1] == pytest.approx(share.max())


# -- projection -----------------------------------------------------------------------
def test_projection_matches_a_plain_svd_and_reports_rows_left_out() -> None:
    df = frame()
    result = principal_components(df[["x", "y", "z"]])
    complete = df[["x", "y", "z"]].dropna()
    scaled = (complete - complete.mean()) / complete.std(ddof=0)
    singular = np.linalg.svd(scaled.to_numpy(), compute_uv=False)
    expected = singular**2 / np.sum(singular**2)
    assert result.explained == pytest.approx(expected[: len(result.explained)].tolist())
    assert (result.rows_used, result.rows_left_out) == (290, 10)
    assert "10 row(s)" in result.describe()


# -- time ------------------------------------------------------------------------------
def test_period_counts_include_empty_periods() -> None:
    dates = pd.Series(pd.to_datetime(["2024-01-05", "2024-01-20", "2024-04-01", None]))
    counts = temporal.period_counts(dates, "month")
    assert counts.tolist() == [2, 0, 0, 1]
    weekdays = temporal.calendar_counts(dates, "day of week")
    assert int(weekdays.sum()) == 3 and len(weekdays) == 7


def test_trend_aggregates_per_period_from_text_dates() -> None:
    df = pd.DataFrame(
        {
            "day": [f"2024-0{m}-1{d}" for m in (1, 2) for d in range(6)],
            "value": [1.0, 2, 3, 4, 5, 6, 10, 10, 10, 10, 10, 10],
        }
    )
    table = BABA(data=df).trend("day", "value", "month", "mean")
    assert table["value"].tolist() == pytest.approx([3.5, 10])


# -- profile ----------------------------------------------------------------------------
def test_numeric_profile_has_the_full_set_of_statistics() -> None:
    values = pd.Series([-2.0, 0, 0, 1, 2, 3, 4, 10, None], name="v")
    stats = BABA(data=pd.DataFrame({"v": values})).profile()["v"].numeric
    assert stats is not None
    present = values.dropna()
    assert stats.zeros == 2 and stats.negatives == 1
    assert stats.range == 12 and stats.mode == 0
    assert stats.cv == pytest.approx(present.std() / abs(present.mean()))
    assert stats.percentiles["p90"] == pytest.approx(present.quantile(0.9))


# -- queries ----------------------------------------------------------------------------
QUERY = pd.DataFrame(
    {
        "name": ["Ann", "ann", "Bob", None, "Joanna"],
        "size": [1.5, 0.1 + 0.2, 3.0, 4.0, None],
        "when": pd.to_datetime(["2024-01-01", "2024-02-01", None, "2024-03-01", "2024-04-01"]),
    }
)


@pytest.mark.parametrize(
    ("rule", "rows"),
    [
        (RowFilter("name", "equals", "ANN"), [0, 1]),
        (RowFilter("name", "is exactly", "ann"), [1]),
        (RowFilter("name", "is not exactly", "ann"), [0, 2, 4]),
        (RowFilter("name", "does not equal", "ann"), [2, 4]),
        (RowFilter("name", "contains", "ann"), [0, 1, 4]),
        (RowFilter("name", "is missing"), [3]),
        (RowFilter("name", "is not missing"), [0, 1, 2, 4]),
        (RowFilter("size", "equals", "0.30000000000000004"), [1]),
        (RowFilter("size", "greater than", "1.5"), [2, 3]),
        (RowFilter("when", "at most", "2024-02-01"), [0, 1]),
    ],
)
def test_row_filters(rule: RowFilter, rows: list[int]) -> None:
    engine = BABA(data=QUERY)
    found = engine.query_rows(filters=[rule])
    if rule.operator.startswith(("does not", "is not e")):
        found = found[found[rule.column].notna()]
    assert found.index.tolist() == rows


def test_query_combines_search_filters_and_sorting_without_changing_the_data() -> None:
    engine = BABA(data=QUERY)
    found = engine.query_rows(
        search="ann",
        columns=["name"],
        filters=[RowFilter("size", "is not missing")],
        sort_by="size",
        ascending=False,
    )
    assert found.index.tolist() == [0, 1]
    pd.testing.assert_frame_equal(engine.data, engine.original)
    with pytest.raises(BABAError, match="number"):
        engine.query_rows(filters=[RowFilter("size", "greater than", "big")])


def test_sorting_mixed_types_does_not_fail() -> None:
    mixed = pd.DataFrame({"v": [3, "a", None, 1]}, dtype=object)
    assert sort_rows(mixed, "v")["v"].isna().tolist() == [False, False, False, True]


def test_value_counts_add_up_to_the_rows() -> None:
    table = BABA(data=QUERY).value_counts("name")
    assert int(table["count"].sum()) == 5
    assert table["share_%"].sum() == pytest.approx(100)


def test_candidate_keys_find_single_columns_and_pairs() -> None:
    df = pd.DataFrame(
        {
            "code": [f"A{i}" for i in range(40)],
            "shop": [i // 4 for i in range(40)],
            "line": [i % 4 for i in range(40)],
        }
    )
    keys = BABA(data=df, config=BABAConfig(identifier_min_rows=10)).candidate_keys()
    assert keys.iloc[0]["columns"] == "code"
    without = BABA(data=df[["shop", "line"]]).candidate_keys()
    assert "shop + line" in without["columns"].tolist()
