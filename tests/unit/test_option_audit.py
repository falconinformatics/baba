"""Results that were wrong or misleading in the check of every option."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from baba import BABA, charts
from baba.dataset import RowFilter, search_rows
from baba.eda import visualization as viz
from baba.eda.temporal import calendar_counts, has_times, period_counts, suggest_period
from baba.exceptions import BABAError
from baba.validation.rules import ValidationRule

FRAME = pd.DataFrame(
    {
        "n": [3.0, 30.0, 2.5, np.nan],
        "text_number": ["9", "1,000", "10", None],
        "moment": pd.to_datetime(
            ["2024-01-31 14:30", "2024-02-01 00:00", "2024-01-31 00:00", None], format="mixed"
        ),
        "size": ["12 kg", "a", "b", "c"],
        "mixed": pd.Series([3.0, "x", None, 2], dtype=object),
    }
)


@pytest.mark.parametrize(
    ("rule", "rows"),
    [
        # what the table shows is what is compared: 3, not 3.0
        (RowFilter("n", "ends with", "3"), [0]),
        (RowFilter("n", "contains", "0"), [1]),
        (RowFilter("mixed", "equals", "3"), [0]),
        # numbers stored as text are numbers: "9" is not larger than "1,000"
        (RowFilter("text_number", "greater than", "9"), [1, 2]),
        (RowFilter("text_number", "at most", "10"), [0, 2]),
        # a date without a time is the whole day
        (RowFilter("moment", "equals", "2024-01-31"), [0, 2]),
        (RowFilter("moment", "at most", "2024-01-31"), [0, 2]),
        (RowFilter("moment", "greater than", "2024-01-31"), [1]),
        (RowFilter("moment", "less than", "2024-02-01"), [0, 2]),
        (RowFilter("moment", "is exactly", "2024-01-31"), [2]),
        (RowFilter("moment", "at most", "2024-01-31 14:00"), [2]),
    ],
)
def test_filters_compare_what_the_user_sees(rule: RowFilter, rows: list[int]) -> None:
    assert FRAME.index[rule.mask(FRAME)].tolist() == rows


@pytest.mark.parametrize("value", ["5", "31/01/2024"])
def test_text_is_not_compared_with_a_number_or_a_date(value: str) -> None:
    with pytest.raises(BABAError, match="Cleaning page"):
        RowFilter("size", "greater than", value).mask(FRAME)


def test_search_finds_what_is_shown_also_with_repeated_row_labels() -> None:
    assert search_rows(FRAME, ".0").empty
    repeated = FRAME.set_axis([0, 0, 1, 1], axis=0)
    assert len(search_rows(repeated, "30", "n")) == 1
    tiny = pd.DataFrame({"v": [0.0000001, 5.0]})
    assert len(search_rows(tiny, "0.0000001")) == 1 and search_rows(tiny, "e-").empty


def _violations(frame: pd.DataFrame, rule: ValidationRule) -> int:
    engine = BABA(data=frame)
    engine.set_rules([rule])
    return engine.validate_rules().results[0].violations


def test_a_date_limit_includes_its_whole_day() -> None:
    assert _violations(FRAME, ValidationRule("date_range", ["moment"], {"max": "2024-02-01"})) == 0
    assert _violations(FRAME, ValidationRule("date_range", ["moment"], {"max": "2024-01-31"})) == 1
    late = {"max": "2024-01-31 14:00"}
    assert _violations(FRAME, ValidationRule("date_range", ["moment"], late)) == 2


@pytest.mark.parametrize(("strict", "found"), [(True, 2), (False, 1)])
def test_ignoring_letter_case_does_not_ignore_spaces(strict: bool, found: int) -> None:
    frame = pd.DataFrame({"city": ["Rome", "ROME", "rome "]})
    rule = ValidationRule(
        "allowed_values", ["city"], {"values": ["Rome"], "case_sensitive": strict}
    )
    assert _violations(frame, rule) == found


# -- charts -----------------------------------------------------------------------------
def _with_a_typo() -> pd.Series:
    ages = np.random.default_rng(1).normal(50, 10, 400).round()
    ages[7] = 999
    return pd.Series(ages, name="age")


def test_one_extreme_value_does_not_flatten_the_chart_and_is_reported() -> None:
    ages = _with_a_typo()
    ax = viz.histogram(ages).axes[0]
    assert ax.get_xlim()[1] < 120
    assert "1 extreme value not drawn (999)" in ax.get_xlabel()
    assert sum(p.get_height() for p in ax.patches) == 399
    frame = pd.DataFrame({"age": ages, "y": np.arange(400.0), "g": ["a", "b"] * 200})
    figures = [
        charts.density(ages),
        charts.violin(frame, "age", "g"),
        charts.density_by_group(frame, "age", "g"),
        charts.distribution_change(ages, ages, "age"),
        viz.scatter_plot(frame, "age", "y"),
        charts.bubble(frame, "age", "y", color="g"),
    ]
    for figure in figures:
        ax = figure.axes[0]
        assert ax.get_xlim()[1] < 200 and "xtreme" in ax.get_xlabel()


def test_extreme_values_stay_where_they_are_the_subject_or_are_not_rare() -> None:
    assert viz.boxplot(_with_a_typo()).axes[0].get_xlim()[1] > 999
    many = pd.Series([1.0, 2, 3, 4] * 50 + [500.0] * 20, name="v")  # 9% are no typing errors
    assert "not drawn" not in viz.histogram(many).axes[0].get_xlabel()
    few = pd.Series([1.0, 2, 3, 4, 5, 6, 7, 500], name="v")  # too few to call it extreme
    assert viz.histogram(few).axes[0].get_xlim()[1] > 499


def test_category_labels_are_readable() -> None:
    frame = pd.DataFrame({"score": [3.0, 3.0, 4.0], "note": ["  ", "ok", "  "]})
    scores = [t.get_text() for t in viz.bar_chart(frame["score"]).axes[0].get_yticklabels()]
    notes = [t.get_text() for t in viz.bar_chart(frame["note"]).axes[0].get_yticklabels()]
    assert scores == ["4", "3"] and notes == ["ok", "(blank)"]


def test_hours_are_only_suggested_for_dates_with_a_time() -> None:
    days = pd.Series(pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03"]))
    assert not has_times(days) and suggest_period(days) == "day"
    times = days + pd.Timedelta(hours=5)
    assert has_times(times) and suggest_period(times) == "hour"
    assert calendar_counts(times, "hour of day")["5"] == 3


def test_too_many_periods_are_refused_even_when_most_are_empty() -> None:
    dates = pd.Series(pd.to_datetime(["2000-01-01", "2020-01-01 05:00"], format="mixed"))
    figure = charts.period_area(period_counts(dates, "hour"), "when", "hour")
    texts = " ".join(t.get_text() for ax in figure.axes for t in ax.texts) + " ".join(
        t.get_text() for t in figure.texts
    )
    assert "too many" in texts
