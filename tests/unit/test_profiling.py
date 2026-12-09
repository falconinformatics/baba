from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from baba.config import BABAConfig
from baba.eda.inference import (
    BOOLEAN,
    CATEGORICAL,
    DATETIME,
    EMPTY,
    MIXED,
    NUMERIC,
    infer_column_type,
    probe_dates,
)
from baba.eda.overview import dataset_overview
from baba.eda.profiling import profile_dataset
from baba.eda.statistics import datetime_statistics, numeric_statistics


def test_numeric_statistics_known_values() -> None:
    s = numeric_statistics(pd.Series([1, 2, 3, 4, 5]))
    assert s.count == 5
    assert s.mean == 3
    assert s.median == 3
    assert s.variance == pytest.approx(2.5)
    assert s.std == pytest.approx(math.sqrt(2.5))
    assert (s.min, s.max, s.range) == (1, 5, 4)
    assert (s.q1, s.q2, s.q3, s.iqr) == (2, 3, 4, 2)
    assert s.skewness == pytest.approx(0.0)
    assert s.kurtosis == pytest.approx(-1.2)
    assert s.mode is None  # no repeated value


def test_numeric_statistics_skew_and_mode() -> None:
    s = numeric_statistics(pd.Series([1, 1, 1, 2, 10]))
    assert s.mode == 1 and s.mode_frequency == 3
    assert s.skewness is not None and s.skewness > 1


def test_numeric_statistics_insufficient_and_constant() -> None:
    one = numeric_statistics(pd.Series([5.0]))
    assert one.mean == 5 and one.std is None and one.skewness is None
    assert any("observations" in n for n in one.notes)
    const = numeric_statistics(pd.Series([2.0] * 10))
    assert const.std == 0 and const.skewness is None and const.kurtosis is None
    assert any("Constant" in n for n in const.notes)
    three = numeric_statistics(pd.Series([1.0, 2.0, 4.0]))
    assert three.skewness is not None and three.kurtosis is None
    empty = numeric_statistics(pd.Series([np.nan, np.nan]))
    assert empty.count == 0 and empty.mean is None


def test_numeric_statistics_infinite_and_missing() -> None:
    s = numeric_statistics(pd.Series([1.0, np.inf, -np.inf, np.nan, 3.0]))
    assert s.count == 2 and s.infinite_count == 2
    assert s.mean == 2
    assert all(v is None or math.isfinite(v) for v in (s.mean, s.std, s.max))


def test_nullable_integer_statistics() -> None:
    s = numeric_statistics(pd.Series([1, None, 3], dtype="Int64"))
    assert s.count == 2 and s.mean == 2


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ([1, 2, 3], NUMERIC),
        ([1.5, None], NUMERIC),
        ([True, False, None], BOOLEAN),
        (["a", "b", "a"], CATEGORICAL),
        ([None, None], EMPTY),
        ([1, "a", 2.5], MIXED),
        (pd.to_datetime(["2020-01-01", "2021-01-01"]), DATETIME),
    ],
)
def test_semantic_types(values: object, expected: str) -> None:
    series = pd.Series(values, dtype=object) if expected in (BOOLEAN, MIXED) else pd.Series(values)
    assert infer_column_type(series).semantic_type == expected


def test_numeric_text_is_flagged_not_converted() -> None:
    series = pd.Series(["1.5", "2", "1,200", "-3e2"])
    info = infer_column_type(series)
    assert info.semantic_type == CATEGORICAL
    assert info.numeric_as_text
    assert series.dtype != float  # untouched


def test_partially_numeric_text_not_flagged() -> None:
    info = infer_column_type(pd.Series(["1", "2", "abc", "def"]))
    assert not info.numeric_as_text
    assert info.numeric_text_ratio == 0.5


def test_date_probe_unambiguous_and_ambiguous() -> None:
    iso = probe_dates(pd.Series(["2023-01-05", "2023-02-17", "bad"]), threshold=0.6)
    assert iso is not None and iso.format == "%Y-%m-%d" and iso.invalid_count == 1
    ambiguous = probe_dates(pd.Series(["01/02/2023", "03/04/2023", "05/06/2023"]), 0.9)
    assert ambiguous is not None and ambiguous.ambiguous and ambiguous.format is None
    resolved = probe_dates(pd.Series(["01/02/2023", "25/04/2023", "13/06/2023"]), 0.6)
    assert resolved is not None and resolved.format == "%d/%m/%Y" and not resolved.ambiguous
    assert probe_dates(pd.Series(["apple", "pear"]), 0.9) is None


def test_datetime_statistics() -> None:
    stats = datetime_statistics(pd.Series(pd.to_datetime(["2020-01-01", "2020-01-11", None])))
    assert stats.valid_count == 2 and stats.range_days == 10
    text = datetime_statistics(pd.Series(["2020-01-01", "nope"]), fmt="%Y-%m-%d")
    assert text.valid_count == 1 and text.invalid_count == 1 and text.parsed_from_text
    amb = datetime_statistics(pd.Series(["01/02/2020"]), ambiguous=True)
    assert amb.min is None and amb.ambiguous


def test_profile_messy(messy_df: pd.DataFrame) -> None:
    profile = profile_dataset(messy_df)
    assert len(profile) == messy_df.shape[1]
    age = profile["age"]
    assert age.semantic_type == NUMERIC
    assert age.missing == 4  # 3 + blank row
    assert age.numeric is not None and age.numeric.max == 300
    assert profile["customer_id"].is_potential_identifier
    assert not profile["income"].is_potential_identifier  # continuous floats are not ids
    assert profile["constant"].is_constant
    assert profile["empty"].semantic_type == EMPTY
    assert profile["score_text"].numeric_as_text
    assert profile["signup_date"].date_candidate
    assert profile["signup_date"].date_format == "%Y-%m-%d"
    city = profile["city"]
    assert city.categorical is not None and city.categorical.distinct == 7
    frame = profile.to_frame()
    assert list(frame["column"]) == list(messy_df.columns)


def test_high_cardinality_bounded() -> None:
    df = pd.DataFrame({"text": [f"value {i}" for i in range(500)]})
    profile = profile_dataset(df, BABAConfig(top_categories=10))
    stats = profile["text"].categorical
    assert stats is not None
    assert len(stats.top_values) == 10 and stats.truncated
    assert stats.other_count == 490


def test_boolean_profile() -> None:
    profile = profile_dataset(pd.DataFrame({"flag": [True, False, True, None]}))
    assert profile["flag"].boolean == {"true": 2, "false": 1}


def test_overview(messy_df: pd.DataFrame) -> None:
    o = dataset_overview(messy_df)
    assert o.rows == 63 and o.columns == 9
    assert o.duplicate_rows == 2
    assert o.empty_rows == 1
    assert o.empty_columns == ["empty"]
    assert o.missing_cells == int(messy_df.isna().sum().sum())
    assert o.missing_percent == pytest.approx(100 * o.missing_cells / (63 * 9))
    assert o.numeric_columns == 3
    assert o.memory_bytes > 0
    assert set(o.summary_frame()["metric"]) >= {"Rows", "Duplicate rows", "Memory usage"}
