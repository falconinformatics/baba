"""Regression tests from the pre-0.6.1 subject-matter audit.

Statistics are checked against independent SciPy/NumPy/pandas calculations,
and analytical recommendations against what a data analyst would accept.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from baba import BABA
from baba.eda.outliers import detect_column_outliers
from baba.eda.statistics import numeric_statistics

RNG = np.random.default_rng(123)
DISTRIBUTIONS = {
    "normal": RNG.normal(100, 15, 2000),
    "lognormal": RNG.lognormal(3, 1, 2000),
    "bimodal": np.r_[RNG.normal(0, 1, 1000), RNG.normal(10, 1, 1000)],
    "large_magnitude": RNG.normal(1e12, 1e6, 500),
    "tiny": np.array([3.0, 7.0, 8.0, 21.0]),
}


@pytest.mark.parametrize("name", list(DISTRIBUTIONS))
def test_numeric_statistics_match_reference(name: str) -> None:
    arr = DISTRIBUTIONS[name]
    s = numeric_statistics(pd.Series(arr))
    ref = pd.Series(arr)
    assert math.isclose(s.mean, float(np.mean(arr)), rel_tol=1e-12)
    assert math.isclose(s.variance, float(stats.describe(arr).variance), rel_tol=1e-9)
    assert math.isclose(s.median, float(np.median(arr)), rel_tol=1e-12)
    q1, q3 = np.percentile(arr, [25, 75])
    assert math.isclose(s.q1, q1, rel_tol=1e-12) and math.isclose(s.q3, q3, rel_tol=1e-12)
    assert math.isclose(s.skewness, float(ref.skew()), rel_tol=1e-7, abs_tol=1e-12)
    assert math.isclose(s.kurtosis, float(ref.kurt()), rel_tol=1e-7, abs_tol=1e-12)


def test_correlations_match_scipy() -> None:
    x = RNG.normal(size=400)
    y = 0.6 * x + RNG.normal(size=400)
    df = pd.DataFrame({"x": x, "y": y, "z": np.exp(x)})
    df.loc[::13, "y"] = np.nan
    b = BABA(data=df)
    pearson = b.correlations("pearson").matrix
    spearman = b.correlations("spearman").matrix
    pair = df[["x", "y"]].dropna()
    assert math.isclose(pearson.loc["x", "y"], stats.pearsonr(pair.x, pair.y)[0], rel_tol=1e-10)
    assert math.isclose(spearman.loc["x", "z"], 1.0, rel_tol=1e-12)


def test_outlier_counts_match_manual_rules() -> None:
    arr = RNG.normal(0, 1, 1000)
    arr[:5] = [8, 9, -10, 12, 15]
    q1, q3 = np.percentile(arr, [25, 75])
    iqr = q3 - q1
    manual_iqr = int(((arr < q1 - 1.5 * iqr) | (arr > q3 + 1.5 * iqr)).sum())
    manual_z = int((np.abs((arr - arr.mean()) / arr.std(ddof=1)) > 3).sum())
    assert detect_column_outliers(pd.Series(arr), "iqr").count == manual_iqr
    assert detect_column_outliers(pd.Series(arr), "zscore").count == manual_z


# --- decimal comma (European notation) -------------------------------------


def _convert(values: list[str]) -> tuple[list[float], dict]:
    b = BABA(data=pd.DataFrame({"x": values}))
    issue = next(i for i in b.check_quality().issues if i.check == "numeric_as_text")
    plan = b.suggest_cleaning()
    for op in plan:
        if op.operation == "convert_type":
            op.approve()
    assert b.clean(plan).ok
    return b.data["x"].tolist(), issue.params


def test_decimal_comma_detected_and_converted() -> None:
    values, params = _convert(["1,50", "2,75", "10,00"])
    assert values == [1.5, 2.75, 10.0]
    assert params["decimal_separator"] == ","


def test_decimal_comma_with_dot_thousands() -> None:
    values, params = _convert(["1.234,50", "12,5", "3"])
    assert values == [1234.5, 12.5, 3.0]
    assert params["thousands_separator"] == "."


def test_comma_three_digits_stays_thousands_separator() -> None:
    """'1,500' is ambiguous; without evidence of decimal commas it means 1500."""
    values, params = _convert(["1,500", "2,000", "3,250"])
    assert values == [1500, 2000, 3250]
    assert params.get("decimal_separator", ".") == "."


def test_semicolon_csv_with_decimal_comma(tmp_path: Path) -> None:
    path = tmp_path / "eu.csv"
    path.write_text("name;price\nA;1,50\nB;2,75\n", encoding="utf-8")
    b = BABA(path)
    assert b.source_info.delimiter == ";"
    assert b.profile()["price"].numeric_as_text


def test_leading_zero_codes_are_called_out() -> None:
    b = BABA(data=pd.DataFrame({"zip": ["007", "010", "123"]}))
    issue = next(i for i in b.check_quality().issues if i.check == "numeric_as_text")
    assert "leading zeros" in issue.description


# --- constant columns vs. single-value flags --------------------------------


def test_single_value_flag_is_not_proposed_for_removal() -> None:
    df = pd.DataFrame(
        {
            "currency": ["USD"] * 10,
            "coupon": ["SAVE10", None, None, None, None, None, None, None, "SAVE10", None],
            "v": range(10),
        }
    )
    b = BABA(data=df)
    issues = {i.check: i for i in b.check_quality().issues}
    assert issues["constant_columns"].columns == ["currency"]
    assert issues["single_value_with_missing"].columns == ["coupon"]
    assert issues["single_value_with_missing"].operation is None
    assert issues["high_missingness"].operation is None  # a flag, not junk
    dropped = [op.columns for op in b.suggest_cleaning() if op.operation == "drop_columns"]
    assert dropped == [["currency"]]


def test_empty_rows_do_not_turn_constant_into_flag() -> None:
    df = pd.DataFrame({"currency": ["USD"] * 5 + [None], "v": [1, 2, 3, 4, 5, None]})
    issues = {i.check: i for i in BABA(data=df).check_quality().issues}
    assert issues["constant_columns"].columns == ["currency"]
    assert "single_value_with_missing" not in issues


# --- encodings ---------------------------------------------------------------


def test_utf16_file_keeps_accents(tmp_path: Path) -> None:
    path = tmp_path / "u16.csv"
    path.write_text("name,city\nZoë,Kraków\n", encoding="utf-16")
    b = BABA(path)
    assert b.source_info.encoding == "utf-16"
    assert b.original.iloc[0].tolist() == ["Zoë", "Kraków"]
