"""Independent verification of Baba's descriptive statistics, correlation, outliers,
missing-value and overview arithmetic.

References: hand calculation, :mod:`statistics` (exact rational arithmetic for mean and
variance), NumPy and SciPy. No expected value is taken from Baba's own output.
"""

from __future__ import annotations

import math
import statistics as st
from fractions import Fraction

import numpy as np
import pandas as pd
import pytest
from scipy import stats as sps

from baba import BABA, BABAConfig
from baba.eda.correlation import correlation_analysis
from baba.eda.inference import infer_types
from baba.eda.missing import missing_value_analysis
from baba.eda.outliers import detect_column_outliers, outlier_bounds
from baba.eda.overview import dataset_overview
from baba.eda.profiling import profile_dataset
from baba.eda.statistics import (
    categorical_statistics,
    datetime_statistics,
    numeric_statistics,
    sample_excess_kurtosis,
    sample_skewness,
)

# ---------------------------------------------------------------------------
# Hand-calculated cases
# ---------------------------------------------------------------------------


def test_hand_calculated_five_values():
    # [1, 2, 3, 4, 100]: mean 22; deviations -21 -20 -19 -18 78; SS = 7610;
    # sample variance 7610/4 = 1902.5; quartiles (linear) 2, 3, 4; IQR 2.
    s = numeric_statistics(pd.Series([1, 2, 3, 4, 100]))
    assert s.count == 5
    assert s.mean == pytest.approx(22.0)
    assert s.median == pytest.approx(3.0)
    assert s.variance == pytest.approx(1902.5)
    assert s.std == pytest.approx(math.sqrt(1902.5))
    assert (s.q1, s.q2, s.q3, s.iqr) == pytest.approx((2.0, 3.0, 4.0, 2.0))
    assert (s.min, s.max, s.range) == pytest.approx((1.0, 100.0, 99.0))
    assert s.zeros == 0 and s.negatives == 0
    # every value is unique: no mode
    assert s.mode is None


def test_hand_calculated_skew_kurtosis_small_sample():
    # x = [2, 4, 4, 4, 5, 5, 7, 9]: n=8, mean 5, m2 = 32/8 = 4, m3 = 42/8 = 5.25,
    # m4 = 4.0 * ... computed exactly below with Fractions.
    x = [2, 4, 4, 4, 5, 5, 7, 9]
    n = len(x)
    mean = Fraction(sum(x), n)
    m2 = sum((Fraction(v) - mean) ** 2 for v in x) / n
    m3 = sum((Fraction(v) - mean) ** 3 for v in x) / n
    m4 = sum((Fraction(v) - mean) ** 4 for v in x) / n
    g1 = float(m3) / float(m2) ** 1.5
    big_g1 = math.sqrt(n * (n - 1)) / (n - 2) * g1
    g2 = float(m4) / float(m2) ** 2 - 3
    big_g2 = (n - 1) / ((n - 2) * (n - 3)) * ((n + 1) * g2 + 6)
    s = numeric_statistics(pd.Series(x))
    assert s.skewness == pytest.approx(big_g1, rel=1e-12)
    assert s.kurtosis == pytest.approx(big_g2, rel=1e-12)
    assert s.mode == 4.0 and s.mode_frequency == 3


def test_multimodal_reports_smallest_mode_and_note():
    s = numeric_statistics(pd.Series([3, 3, 1, 1, 2]))
    assert s.mode == 1.0 and s.mode_frequency == 2
    assert any("Multimodal" in n for n in s.notes)


@pytest.mark.parametrize(
    "values, expect",
    [
        ([], {"count": 0, "mean": None}),
        ([7.0], {"count": 1, "mean": 7.0, "std": None, "mode": 7.0, "skewness": None}),
        ([1.0, 3.0], {"count": 2, "std": math.sqrt(2.0), "skewness": None}),
        ([1.0, 2.0, 4.0], {"count": 3, "kurtosis": None}),
    ],
)
def test_sample_size_thresholds(values, expect):
    s = numeric_statistics(pd.Series(values, dtype=float))
    for key, value in expect.items():
        got = getattr(s, key)
        if value is None:
            assert got is None, key
        else:
            assert got == pytest.approx(value), key


def test_constant_column_has_zero_spread_and_no_shape():
    s = numeric_statistics(pd.Series([5.0] * 10))
    assert s.std == 0.0 and s.variance == 0.0
    assert s.skewness is None and s.kurtosis is None
    assert any("Constant" in n for n in s.notes)


def test_infinities_are_excluded_and_counted():
    s = numeric_statistics(pd.Series([1.0, 2.0, np.inf, -np.inf, 3.0, np.nan]))
    assert s.count == 3 and s.infinite_count == 2
    assert s.mean == pytest.approx(2.0)


def test_zeros_and_negatives_counted():
    s = numeric_statistics(pd.Series([-2, -1, 0, 0, 1, 2, 3]))
    assert s.zeros == 2 and s.negatives == 2
    assert s.mean == pytest.approx(3 / 7)


# ---------------------------------------------------------------------------
# Randomised comparison with exact / trusted references
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("seed", range(8))
@pytest.mark.parametrize(
    "dist", ["normal", "lognormal", "exponential", "uniform_int", "offset_large"]
)
def test_numeric_statistics_match_references(seed, dist):
    rng = np.random.default_rng(seed)
    n = int(rng.integers(5, 400))
    if dist == "normal":
        x = rng.normal(10, 3, n)
    elif dist == "lognormal":
        x = rng.lognormal(0, 1.5, n)
    elif dist == "exponential":
        x = rng.exponential(2.0, n)
    elif dist == "uniform_int":
        x = rng.integers(-50, 50, n).astype(float)
    else:  # large offset: tests cancellation in the variance
        x = 1e9 + rng.normal(0, 1e-3, n)
    s = numeric_statistics(pd.Series(x))
    exact_mean = float(st.fmean(x))
    assert s.mean == pytest.approx(exact_mean, rel=1e-12, abs=1e-12)
    # statistics.variance uses exact rational arithmetic on the float inputs
    ref_var = st.variance(x.tolist())
    assert s.variance == pytest.approx(ref_var, rel=1e-6 if dist == "offset_large" else 1e-10)
    assert s.median == pytest.approx(st.median(x.tolist()), rel=1e-12)
    q = pd.Series(x).quantile([0.25, 0.5, 0.75]).to_numpy()  # pandas linear interpolation
    assert (s.q1, s.q2, s.q3) == pytest.approx(tuple(q), rel=1e-12)
    if np.ptp(x) > 0:
        assert s.skewness == pytest.approx(sps.skew(x, bias=False), rel=1e-7, abs=1e-9)
        assert s.kurtosis == pytest.approx(
            sps.kurtosis(x, fisher=True, bias=False), rel=1e-7, abs=1e-9
        )


def test_skew_kurtosis_helpers_match_pandas():
    x = np.array([0.5, 1.5, 2.0, 2.0, 9.0, 11.0, 0.1])
    assert sample_skewness(x) == pytest.approx(pd.Series(x).skew(), rel=1e-12)
    assert sample_excess_kurtosis(x) == pytest.approx(pd.Series(x).kurt(), rel=1e-12)


# ---------------------------------------------------------------------------
# Extreme magnitudes
# ---------------------------------------------------------------------------


def test_overflowing_values_do_not_crash_and_are_reported():
    s = numeric_statistics(pd.Series([1.7e308, 1.7e308, -1.7e308, 1.0]))
    assert s.count == 4
    assert s.min == pytest.approx(-1.7e308) and s.max == pytest.approx(1.7e308)
    assert s.range is None  # 3.4e308 overflows float64
    assert any("too large" in n for n in s.notes)


def test_subnormal_values():
    tiny = np.array([5e-324, 1e-320, 2e-320, 3e-320, 4e-320])
    s = numeric_statistics(pd.Series(tiny))
    assert s.mean == pytest.approx(float(np.mean(tiny)))
    assert s.min == 5e-324


def test_large_integer_ids_are_reported_exactly():
    """int64 values above 2**53 cannot all be represented as float64."""
    big = 2**53
    values = pd.Series([big + 1, big + 3, big + 5], dtype="int64")
    s = numeric_statistics(values)
    # The exact minimum is 9007199254740993. A float64 statistic cannot hold it.
    assert s.min == big + 1


# ---------------------------------------------------------------------------
# Categorical and date statistics
# ---------------------------------------------------------------------------


def test_categorical_proportions_and_other_count():
    s = pd.Series(["a"] * 5 + ["b"] * 3 + ["c"] * 2 + [None])
    cfg = BABAConfig(top_categories=2)
    stats = categorical_statistics(s, cfg)
    assert stats.distinct == 3
    assert stats.top_values == [("a", 5, 0.5), ("b", 3, 0.3)]
    assert stats.other_count == 2
    assert stats.truncated is True
    assert stats.cardinality_ratio == pytest.approx(3 / 10)


def test_datetime_range_days():
    s = pd.Series([pd.Timestamp("2024-01-01"), pd.Timestamp("2024-03-01 12:00"), pd.NaT])
    d = datetime_statistics(s)
    # 2024 is a leap year: Jan 31 + Feb 29 = 60 days, plus 12 hours.
    assert d.range_days == pytest.approx(60.5)
    assert d.valid_count == 2


def test_text_dates_parsed_with_explicit_format():
    s = pd.Series(["2024-01-05", "2024-01-15", "bad", None])
    d = datetime_statistics(s, fmt="%Y-%m-%d")
    assert d.valid_count == 2 and d.invalid_count == 1
    assert d.range_days == pytest.approx(10.0)


# ---------------------------------------------------------------------------
# Correlation
# ---------------------------------------------------------------------------


def _pairwise(a: np.ndarray, b: np.ndarray):
    m = ~(np.isnan(a) | np.isnan(b))
    return a[m], b[m]


@pytest.mark.parametrize("seed", range(5))
def test_pearson_and_spearman_match_scipy_pairwise(seed):
    rng = np.random.default_rng(seed)
    n = 80
    a = rng.normal(size=n)
    b = 0.6 * a + rng.normal(size=n)
    c = np.round(rng.exponential(size=n), 1)  # ties for Spearman
    for arr, k in ((a, 5), (b, 9), (c, 3)):
        arr[rng.choice(n, k, replace=False)] = np.nan
    df = pd.DataFrame({"a": a, "b": b, "c": c})
    for method, ref in (("pearson", sps.pearsonr), ("spearman", sps.spearmanr)):
        res = correlation_analysis(df, method)
        for x, y in (("a", "b"), ("a", "c"), ("b", "c")):
            xa, ya = _pairwise(df[x].to_numpy(), df[y].to_numpy())
            expected = ref(xa, ya)[0]
            assert res.matrix.loc[x, y] == pytest.approx(expected, rel=1e-10, abs=1e-12)
            assert res.matrix.loc[x, y] == pytest.approx(res.matrix.loc[y, x])
        assert np.allclose(np.diag(res.matrix.to_numpy()), 1.0)


def test_correlation_strong_pairs_and_exclusions():
    df = pd.DataFrame(
        {
            "x": [1, 2, 3, 4, 5, 6],
            "y": [2, 4, 6, 8, 10, 12.5],
            "const": [1, 1, 1, 1, 1, 1],
            "inf_only": [np.inf, 1, np.inf, np.inf, np.inf, np.inf],
        }
    )
    res = correlation_analysis(df, "pearson")
    assert "const" in res.excluded and "inf_only" in res.excluded
    assert len(res.strong_pairs) == 1 and res.strong_pairs[0][:2] == ("x", "y")
    assert res.strong_pairs[0][2] == pytest.approx(sps.pearsonr(df.x, df.y)[0])


def test_correlation_with_too_few_overlapping_rows_is_nan():
    df = pd.DataFrame(
        {"a": [1, 2, np.nan, np.nan, 5, 6], "b": [np.nan, np.nan, 3, 4, 5, 7.5]}
    )
    res = correlation_analysis(df, "pearson")  # only 2 overlapping rows < min 3
    assert np.isnan(res.matrix.loc["a", "b"])


# ---------------------------------------------------------------------------
# Outliers
# ---------------------------------------------------------------------------


def test_iqr_bounds_hand_calculated():
    # 1..10 plus 100: n=11, Q1 at position 2.5 -> 3.5, Q3 at position 7.5 -> 8.5, IQR 5
    s = pd.Series([*range(1, 11), 100], dtype=float)
    lo, hi = outlier_bounds(s, "iqr")
    assert (lo, hi) == pytest.approx((3.5 - 7.5, 8.5 + 7.5))
    res = detect_column_outliers(s, "iqr")
    assert res.count == 1 and res.indexes == [10]
    assert res.percent == pytest.approx(100 / 11)


def test_zscore_bounds_use_sample_std():
    rng = np.random.default_rng(1)
    s = pd.Series(np.concatenate([rng.normal(0, 1, 200), [12.0]]))
    lo, hi = outlier_bounds(s, "zscore")
    mean, sd = float(np.mean(s)), float(np.std(s, ddof=1))
    assert (lo, hi) == pytest.approx((mean - 3 * sd, mean + 3 * sd))
    res = detect_column_outliers(s, "zscore")
    expected = int(((s < lo) | (s > hi)).sum())
    assert res.count == expected and 200 in res.indexes


def test_outliers_not_applicable_small_or_binary():
    assert isinstance(outlier_bounds(pd.Series([1.0, 2, 3]), "iqr"), str)
    assert isinstance(outlier_bounds(pd.Series([0.0, 1] * 20), "iqr"), str)


# ---------------------------------------------------------------------------
# Missing values and overview
# ---------------------------------------------------------------------------


def test_missing_analysis_counts():
    df = pd.DataFrame(
        {
            "a": [1, np.nan, 3, np.nan],
            "b": [np.nan, np.nan, "x", "y"],
            "c": [1, np.nan, 3, np.nan],  # same pattern as a
            "d": [1, 2, 3, 4],
        }
    )
    types = infer_types(df)
    prof = profile_dataset(df, types=types)
    m = missing_value_analysis(df, prof)
    assert m.total_missing == 6
    assert m.missing_percent == pytest.approx(100 * 6 / 16)
    assert m.affected_columns == 3
    assert m.rows_with_missing == 3 and m.complete_rows == 1
    assert [sorted(p.columns) for p in m.patterns] == [["a", "c"]]
    assert m.distribution == {"0%": 1, "0-5%": 0, "5-30%": 0, "30-50%": 0, ">=50%": 3}


def test_overview_counts_hand_checked():
    df = pd.DataFrame(
        {
            "a": [1, 1, np.nan, 2, np.nan],
            "b": ["x", "x", None, "y", None],
        }
    )
    o = dataset_overview(df)
    assert (o.rows, o.columns, o.total_cells) == (5, 2, 10)
    assert o.missing_cells == 4
    assert o.missing_percent == pytest.approx(40.0)
    assert o.completeness_percent == pytest.approx(60.0)
    # row1 repeats row0; row4 (all missing) repeats row2 (all missing)
    assert o.duplicate_rows == 2
    assert o.empty_rows == 2 and o.complete_rows == 3


def test_engine_profile_percentages(mixed_df):
    b = BABA(data=mixed_df)
    p = b.profile()
    assert p["x"].missing == 1 and p["x"].missing_percent == pytest.approx(100 / 6)
    assert p["city"].distinct == 4  # 'Paris', 'paris', ' Paris', 'Rome'
    assert p["city"].mode == "Rome" and p["city"].mode_frequency == 2
    assert p["flag"].boolean == {"true": 4, "false": 2}
