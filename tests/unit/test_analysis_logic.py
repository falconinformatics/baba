"""What charts, keys and results claim about the data must be true of the data."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from baba import BABA
from baba.eda.visualization import are_whole, bin_texts, histogram_edges
from baba.quality.keys import NEARLY, WITHOUT_DUPLICATES


@pytest.mark.parametrize(("low", "high"), [(1, 11), (18, 85), (0, 1), (-5, 900), (1, 200_000)])
def test_bars_of_whole_numbers_cover_equally_many_of_them(low: int, high: int) -> None:
    values = np.random.default_rng(0).integers(low, high + 1, 3000).astype(float)
    edges = histogram_edges(values, 60)
    widths = np.diff(edges)
    assert len(widths) <= 60 and np.allclose(widths, widths[0]) and widths[0] == int(widths[0])
    assert np.all(edges % 1 == 0.5)  # no bar begins or ends on a value
    counts = np.histogram(values, edges)[0]
    assert counts.sum() == len(values)
    if high - low < 60:  # an even spread shows no gaps
        assert counts.min() > 0


def test_every_number_of_a_short_range_has_a_bar_of_its_own() -> None:
    values = np.repeat(np.arange(1.0, 12.0), 50)
    edges = histogram_edges(values, 60)
    assert np.histogram(values, edges)[0].tolist() == [50] * 11
    assert bin_texts(edges, whole=True) == [str(n) for n in range(1, 12)]


def test_numbers_with_decimals_keep_their_automatic_bars() -> None:
    values = np.random.default_rng(0).normal(0, 1, 500)
    assert not are_whole(values)
    assert np.array_equal(histogram_edges(values, 60), np.histogram_bin_edges(values, "auto"))
    assert len(histogram_edges(values, 5)) == 6
    assert histogram_edges(np.array([4.0, 4.0]), 60).size >= 2  # a constant column


def test_dots_that_hide_each_other_grow_with_their_rows() -> None:
    frame = pd.DataFrame({"score": [1, 1, 1, 1, 1, 1, 1, 1, 1, 2], "stars": [5] * 9 + [3]})
    ax = BABA(data=frame).plot("scatter", "score", y="stars").axes[0]
    dots = ax.collections[0]
    assert len(dots.get_offsets()) == 2
    small, large = sorted(dots.get_sizes())
    assert large > 3 * small and "larger dot" in ax.get_xlabel()


def test_dots_that_stand_alone_are_one_per_row() -> None:
    frame = pd.DataFrame(np.random.default_rng(0).normal(size=(80, 2)), columns=["a", "b"])
    ax = BABA(data=frame).plot("scatter", "a", y="b").axes[0]
    assert len(ax.collections[0].get_offsets()) == 80 and ax.get_xlabel() == "a"


def orders() -> pd.DataFrame:
    frame = pd.DataFrame(
        {
            "order": [f"SO-{i}" for i in range(200)],
            "sales": np.random.default_rng(0).lognormal(4, 1, 200).round(4),
            "city": ["Riyadh", "Jeddah"] * 100,
        }
    )
    return pd.concat([frame, frame.iloc[:3]], ignore_index=True)


def test_a_measured_amount_is_no_identifier() -> None:
    keys = BABA(data=orders()).candidate_keys().set_index("columns")
    assert not any("sales" in name for name in keys.index)


def test_exact_duplicates_do_not_hide_the_identifier() -> None:
    engine = BABA(data=orders())
    keys = engine.candidate_keys().set_index("columns")
    assert keys.loc["order", "verdict"] == WITHOUT_DUPLICATES
    different = orders()
    different.loc[200, "city"] = "Mecca"  # now one order number stands for two records
    keys = BABA(data=different).candidate_keys().set_index("columns")
    assert keys.loc["order", "verdict"] == NEARLY


def test_results_count_findings_like_the_quality_inspection() -> None:
    frame = orders().assign(a=[" x", "y"] * 101 + ["x"], b=["y ", "z"] * 101 + ["z"])
    engine = BABA(data=frame)
    results = engine.results()
    assert results.findings_before == results.findings_after == len(engine.check_quality().issues)
    assert len(results.issues) >= results.findings_after
