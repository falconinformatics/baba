"""Baba's numbers against the same numbers worked out another way (standard library only),
and the awkward inputs on which a silent mistake is easiest."""

from __future__ import annotations

import math
import random
import statistics as st
from collections import Counter
from typing import Any

import numpy as np
import pandas as pd
import pytest

from baba import BABA, CleaningPlan, charts
from baba.charts.radar import group_radar
from baba.cleaning import CleaningOperation
from baba.exceptions import BABAError
from baba.features import FeatureStep
from baba.validation.rules import ValidationRule


def sample(n: int = 120) -> pd.DataFrame:
    draw = random.Random(4)
    x = [round(draw.gauss(50, 12), 3) for _ in range(n)]
    frame = pd.DataFrame(
        {
            "x": x,
            "y": [round(2 * v + draw.gauss(0, 9), 2) for v in x],
            "z": [draw.randint(-3, 9) * 1.0 for _ in range(n)],
            "g": [draw.choice("abc") for _ in range(n)],
        }
    )
    frame.loc[[3, 17, 40], "x"] = np.nan
    frame.loc[[5, 40], "z"] = [400.0, np.nan]
    return frame


def quantile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    place = (len(ordered) - 1) * share
    low = int(place)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (place - low) * (ordered[high] - ordered[low])


def pearson(a: list[float], b: list[float]) -> float:
    ma, mb = st.fmean(a), st.fmean(b)
    top = sum((p - ma) * (q - mb) for p, q in zip(a, b, strict=True))
    return top / math.sqrt(sum((p - ma) ** 2 for p in a) * sum((q - mb) ** 2 for q in b))


def ranks(values: list[float]) -> list[float]:
    ordered = sorted(values)
    return [ordered.index(v) + (ordered.count(v) + 1) / 2 for v in values]


def cleaned(values: Any, operation: str, **params: Any) -> pd.Series:
    engine = BABA(data=pd.DataFrame({"c": values, "g": ["a"] * len(values)}))
    step = CleaningOperation(operation, ["c"], params, approved=True)
    result = engine.clean(CleaningPlan([step]))
    if result.failed:
        raise BABAError(str(result.failed[0].error))
    return engine.data["c"]


@pytest.mark.parametrize("column", ["x", "y", "z"])
def test_statistics_and_outliers(column: str) -> None:
    frame = sample()
    engine = BABA(data=frame)
    values = frame[column].dropna().tolist()
    n, mean, sd = len(values), st.fmean(values), st.stdev(values)
    m2, m3, m4 = (sum((v - mean) ** p for v in values) / n for p in (2, 3, 4))
    q1, q3 = quantile(values, 0.25), quantile(values, 0.75)
    expected = {
        "count": n,
        "mean": mean,
        "median": st.median(values),
        "std": sd,
        "variance": st.variance(values),
        "q1": q1,
        "q3": q3,
        "iqr": q3 - q1,
        "cv": sd / abs(mean),
        "zeros": values.count(0),
        "negatives": sum(v < 0 for v in values),
        "skewness": m3 / m2**1.5 * math.sqrt(n * (n - 1)) / (n - 2),
        "kurtosis": (n - 1) / ((n - 2) * (n - 3)) * ((n + 1) * (m4 / m2**2 - 3) + 6),
    }
    numeric = engine.profile()[column].numeric
    assert numeric is not None
    for name, value in expected.items():
        assert getattr(numeric, name) == pytest.approx(value), name
    limits = {"iqr": (q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)), "zscore": (mean - 3 * sd,)}
    limits["zscore"] += (mean + 3 * sd,)
    for method, (low, high) in limits.items():
        found = engine.outliers(method).columns[column]  # type: ignore[arg-type]
        assert (found.lower, found.upper) == pytest.approx((low, high))
        assert found.count == sum(not low <= v <= high for v in values)


@pytest.mark.parametrize("method", ["pearson", "spearman"])
def test_correlations(method: str) -> None:
    frame = sample()
    result = BABA(data=frame).correlations(method)  # type: ignore[arg-type]
    for a, b in (("x", "y"), ("x", "z"), ("y", "z")):
        pair = frame[[a, b]].dropna()
        left, right = pair[a].tolist(), pair[b].tolist()
        if method == "spearman":
            left, right = ranks(left), ranks(right)
        assert result.matrix.loc[a, b] == pytest.approx(pearson(left, right))
        assert result.pair_counts is not None and result.pair_counts.loc[a, b] == len(pair)


def test_learned_features_use_the_training_rows_only() -> None:
    frame = sample()
    frame["part"] = ["train" if i % 3 else "test" for i in range(len(frame))]
    engine = BABA(data=frame)
    engine.set_modeling(split_column="part", train_values=["train"])
    learn = [v for v, p in zip(frame.x, frame.part, strict=True) if p == "train" and pd.notna(v)]
    new = engine.preview_feature(FeatureStep("standard_scale", ["x"])).data.iloc[:, 0]
    wanted = [(v - st.fmean(learn)) / st.pstdev(learn) for v in frame.x]
    assert new.tolist() == pytest.approx(wanted, nan_ok=True)


# -- mistakes that used to be silent ---------------------------------------------------
def test_a_decimal_comma_is_never_read_as_a_thousands_separator() -> None:
    with pytest.raises(BABAError, match="1 value"):
        cleaned(["1,5", "2,000"], "convert_type", target="numeric", thousands_separator=",")
    with pytest.raises(BABAError, match="1 value"):
        cleaned(["1,5 kg", "2 kg"], "standardize_units", factors={"kg": 1})
    options = {"target": "numeric", "thousands_separator": ",", "errors": "coerce"}
    read = cleaned(
        ["1,234,567.5", "12,34,567", "-1,000", "7", "1,5", "1.5,000"], "convert_type", **options
    )
    assert read.tolist() == pytest.approx(
        [1234567.5, 1234567, -1000, 7, math.nan, math.nan], nan_ok=True
    )
    assert cleaned(
        ["1,250 g", "2 kg"], "standardize_units", factors={"kg": 1000, "g": 1}
    ).tolist() == [1250, 2000]


def test_untouched_large_whole_numbers_stay_exact() -> None:
    big = 2**60 + 1
    changed = cleaned([big, 5, big + 1], "replace_values", mapping={"5": "6"})
    assert changed.tolist() == [big, 6, big + 1]
    one = cleaned([big, big + 1], "replace_values", mapping={str(big): str(big + 6)})
    assert one.tolist() == [big + 6, big + 1]
    filled = cleaned(pd.array([big, None, big], dtype="Int64"), "impute_by_group", group_by="g")
    assert filled.dtype == "Int64" and filled.iloc[0] == big and filled.notna().all()


@pytest.mark.parametrize(
    ("values", "mapping", "after"),
    [
        ([0, 1, 0], {0: 1, 1: 0}, [1, 0, 1]),  # both ways at once
        ([1, 2], {"1": "1.5"}, [1.5, 2.0]),
        ([1, 2], {"1": ""}, [None, 2]),
        ([0.5, 1.0], {7: 1}, [0.5, 1.0]),
    ],
)
def test_replacing_numbers(values: list[Any], mapping: dict[Any, Any], after: list[Any]) -> None:
    got = cleaned(values, "replace_values", mapping=mapping).tolist()
    assert [None if pd.isna(v) else v for v in got] == after


def test_one_hot_keeps_a_category_called_other() -> None:
    frame = pd.DataFrame({"c": ["Other"] * 5 + ["a"] * 4 + ["b"] * 2 + ["d"]})
    step = FeatureStep("one_hot", ["c"], {"max_categories": 2})
    new = BABA(data=frame).preview_feature(step).data
    assert new.sum().to_dict() == {"c_Other": 5, "c_a": 4, "c_Other categories": 3}


def test_the_group_count_counts_values_not_rows() -> None:
    frame = pd.DataFrame({"v": [1.0, None, 3.0, 4.0], "g": ["a", "a", "a", "b"]})
    step = FeatureStep("group_statistic", ["v"], {"group_by": "g", "statistic": "count"})
    assert BABA(data=frame).preview_feature(step).data.iloc[:, 0].tolist() == [2, 2, 2, 1]


def test_filling_true_false_columns_with_a_constant() -> None:
    frame = pd.DataFrame({"f": pd.array([True, None, False], dtype="boolean")})
    engine = BABA(data=frame)
    for value, wanted in (("yes", True), ("False", False), (0, False)):
        step = FeatureStep("fill_constant", ["f"], {"value": value})
        assert engine.preview_feature(step).data.iloc[:, 0].tolist() == [True, wanted, False]
    with pytest.raises(BABAError, match="true or false"):
        engine.preview_feature(FeatureStep("fill_constant", ["f"], {"value": "maybe"}))


def test_a_rule_over_several_columns_counts_records() -> None:
    frame = pd.DataFrame({"a": ["x", "q", None, None], "b": ["x", "q", "x", None]})
    engine = BABA(data=frame)
    engine.set_rules([ValidationRule("allowed_values", ["a", "b"], {"values": ["x"]})])
    result = next(iter(engine.validate_rules()))
    assert (result.checked, result.violations) == (3, 1)


def test_mixed_types_count_everything_but_the_main_type() -> None:
    frame = pd.DataFrame({"m": ["a"] * 6 + [1, 2] + [2.5]})
    issue = BABA(data=frame).check_quality().by_check("mixed_types")[0]
    kinds = Counter(type(v).__name__ for v in frame["m"])
    assert issue.affected_count == len(frame) - max(kinds.values()) == 3


def test_text_dates_are_not_called_free_text() -> None:
    days = pd.date_range("2021-01-01", periods=300).strftime("%Y-%m-%d")
    report = BABA(data=pd.DataFrame({"day": days, "v": range(300)})).check_quality()
    assert report.by_check("dates_as_text") and not report.by_check("high_cardinality")


# -- order of the work ------------------------------------------------------------------
def test_the_suggested_plan_treats_values_before_it_learns_from_them() -> None:
    draw = random.Random(1)
    frame = pd.DataFrame(
        {
            "v": [draw.gauss(100, 5) for _ in range(60)],
            "city": [draw.choice(["Rome", "Oslo"]) for _ in range(60)],
        }
    )
    frame.loc[[1, 2, 3], "v"] = np.nan
    frame.loc[4, "v"] = 9000
    frame.loc[[5, 6], "city"] = [" ROME", "?"]
    names = [op.operation for op in BABA(data=frame).suggest_cleaning().operations]
    wanted = ["trim_whitespace", "replace_with_missing", "treat_outliers", "impute_median"]
    assert [n for n in names if n in wanted] == wanted
    mixed = CleaningPlan(
        [
            CleaningOperation("impute_median", ["v"]),
            CleaningOperation("treat_outliers", ["v"]),
            CleaningOperation("trim_whitespace", ["city"]),
        ]
    )
    ordered = [op.operation for op in mixed.in_run_order().operations]
    assert ordered == ["trim_whitespace", "treat_outliers", "impute_median"]
    assert next(op.operation for op in mixed.operations) == "impute_median"  # not reordered


def test_undo_says_what_it_would_undo() -> None:
    engine = BABA(data=pd.DataFrame({"v": [1.0, 2.0, 2.0]}))
    assert engine.undo_kind is None
    engine.clean(CleaningPlan([CleaningOperation("drop_duplicates", [], approved=True)]))
    assert engine.undo_kind == "cleaning"
    engine.add_feature("sqrt_transform", ["v"])
    assert engine.undo_kind == "feature"
    engine.undo()
    engine.undo()
    pd.testing.assert_frame_equal(engine.data, engine.original)


# -- spider chart -----------------------------------------------------------------------
def test_the_group_spider_shows_average_ranks() -> None:
    frame = pd.DataFrame({"a": range(10), "b": range(10, 0, -1), "c": [1.0] * 5 + [2.0] * 5})
    frame["g"] = ["low"] * 5 + ["high"] * 5
    figure = group_radar(frame, ["a", "b", "c"], "g")
    shapes = {str(line.get_label()): line.get_ydata() for line in figure.axes[0].lines}
    assert list(shapes["low (5)"])[:3] == pytest.approx([25, 75, 25])
    assert list(shapes["high (5)"])[:3] == pytest.approx([75, 25, 75])  # 50 on average


def test_bars_with_a_gradient_keep_their_values() -> None:
    changes = [("Rows", 1234567, 1234000), ("Columns", 12, 15)]
    figure = charts.counts_change(changes, "Size")
    figure.canvas.draw()
    shown = {bar.get_height() for ax in figure.axes for bar in ax.patches}
    shown |= {bar.get_width() for ax in figure.axes for bar in ax.patches}
    assert {float(v) for _, *pair in changes for v in pair} <= {float(v) for v in shown}


def test_dates_and_measurements_are_not_identifiers() -> None:
    frame = pd.DataFrame(
        {
            "day": pd.date_range("2021-01-01", periods=60).strftime("%Y-%m-%d"),
            "amount": [f"{v}.25" for v in range(60)],
            "code": [f"K{v:03d}" for v in range(60)],
        }
    )
    profile = BABA(data=frame).profile()
    assert [p.name for p in profile if p.is_potential_identifier] == ["code"]
