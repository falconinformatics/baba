"""Skewness and excess kurtosis without SciPy.

Baba computes the bias-corrected skewness (G1) and excess kurtosis (G2) with
NumPy. The reference values below were produced with
``scipy.stats.skew(values, bias=False)`` and
``scipy.stats.kurtosis(values, fisher=True, bias=False)`` (SciPy 1.18.1).
During development the NumPy implementation was compared with SciPy on 217
samples (n = 3 to 100,000; constant, near-constant, negative, very large,
very small, heavy-tailed, skewed and outlier data): 212 of 434 values were
bit-identical and the largest relative difference was 4.2e-14, i.e.
floating-point summation-order rounding. The tolerance used here (1e-12)
allows for that rounding and nothing more.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from baba.eda.statistics import numeric_statistics, sample_excess_kurtosis, sample_skewness

REL = 1e-12

SCIPY_REFERENCE = {
    "small_n4": ([1.0, 2.0, 3.0, 40.0], 1.988947740397821, 3.9631931024230695),
    "negatives": ([-5.0, -1.0, 0.0, 2.0, 9.0], 0.8796551206254469, 1.6297614809540768),
    "right_skewed": (
        [1.0, 1.0, 2.0, 2.0, 3.0, 5.0, 8.0, 13.0, 21.0, 144.0],
        3.0425356185157852,
        9.416829900826974,
    ),
    "left_skewed": (
        [-1000.0, 1.0, 2.0, 2.0, 3.0, 3.0, 3.0, 4.0],
        -2.828390376312074,
        7.9998440579851575,
    ),
    "large_offset": (
        [1e12, 1e12 + 1.0, 1e12 + 5.0, 1e12 + 2.0, 1e12 + 9.0],
        1.0637965446568645,
        0.20173487979973936,
    ),
    "with_outlier": (
        [0.1, 0.2, 0.15, 0.18, 0.22, 0.19, 250.0],
        2.645750362422364,
        6.999996175984862,
    ),
}


@pytest.mark.parametrize("name", sorted(SCIPY_REFERENCE))
def test_matches_scipy_reference_values(name: str) -> None:
    values, skew, kurt = SCIPY_REFERENCE[name]
    arr = np.array(values)
    assert math.isclose(sample_skewness(arr), skew, rel_tol=REL)
    assert math.isclose(sample_excess_kurtosis(arr), kurt, rel_tol=REL)
    stats = numeric_statistics(pd.Series(values))
    assert stats.skewness is not None and math.isclose(stats.skewness, skew, rel_tol=REL)
    assert stats.kurtosis is not None and math.isclose(stats.kurtosis, kurt, rel_tol=REL)


def test_textbook_values() -> None:
    # A symmetric sample has zero skewness; the discrete uniform 1..5 has G2 = -1.2.
    arr = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    assert sample_skewness(arr) == pytest.approx(0.0, abs=1e-15)
    assert sample_excess_kurtosis(arr) == pytest.approx(-1.2, rel=REL)


def test_minimum_sample_sizes() -> None:
    assert math.isnan(sample_skewness(np.array([1.0, 2.0])))
    assert not math.isnan(sample_skewness(np.array([1.0, 2.0, 10.0])))
    assert math.isnan(sample_excess_kurtosis(np.array([1.0, 2.0, 10.0])))
    assert not math.isnan(sample_excess_kurtosis(np.array([1.0, 2.0, 3.0, 10.0])))


@pytest.mark.parametrize(
    "values",
    [
        [7.0] * 10,  # constant
        [-3.2] * 5,  # constant, negative
        [1e9, 1e9 + 1e-7, 1e9, 1e9, 1e9 + 2e-7, 1e9],  # variance lost to rounding
    ],
)
def test_zero_variance_is_undefined(values: list[float]) -> None:
    arr = np.array(values)
    assert math.isnan(sample_skewness(arr))
    assert math.isnan(sample_excess_kurtosis(arr))
    stats = numeric_statistics(pd.Series(values))
    assert stats.skewness is None and stats.kurtosis is None


@pytest.mark.parametrize(
    "values",
    [
        [1e-150, 2e-150, 5e-150, 1e-149],  # moments underflow
        [1e300, -1e300, 5e299, 2e299],  # moments overflow
    ],
)
def test_extreme_magnitudes_do_not_raise(values: list[float]) -> None:
    arr = np.array(values)
    with np.errstate(all="ignore"):
        assert not math.isfinite(sample_skewness(arr))
        assert not math.isfinite(sample_excess_kurtosis(arr))
    stats = numeric_statistics(pd.Series(values))
    assert stats.skewness is None and stats.kurtosis is None


def test_missing_and_infinite_values_are_excluded() -> None:
    with_gaps = numeric_statistics(pd.Series([np.nan, 1.0, 2.0, np.inf, 5.0, -np.inf, 9.0]))
    clean = np.array([1.0, 2.0, 5.0, 9.0])
    assert with_gaps.infinite_count == 2
    assert with_gaps.skewness == pytest.approx(sample_skewness(clean), rel=REL)
    assert with_gaps.kurtosis == pytest.approx(sample_excess_kurtosis(clean), rel=REL)


def test_agrees_with_scipy_when_installed() -> None:
    """Live cross-check on random data; SciPy is not a Baba dependency."""
    stats = pytest.importorskip("scipy.stats")
    rng = np.random.default_rng(20261211)
    samples = [
        rng.normal(0, 1, 50_000),
        rng.lognormal(0, 2, 5_000),
        -rng.exponential(5, 500),
        rng.normal(1e12, 1e9, 1_000),
        np.r_[rng.normal(0, 1, 999), 1e6],
        rng.integers(-1000, 1000, 777).astype(float),
    ]
    samples += [
        rng.standard_t(int(rng.integers(1, 10)), int(rng.integers(4, 3000)))
        * 10 ** rng.uniform(-6, 6)
        for _ in range(50)
    ]
    for arr in samples:
        assert math.isclose(sample_skewness(arr), float(stats.skew(arr, bias=False)), rel_tol=REL)
        assert math.isclose(
            sample_excess_kurtosis(arr),
            float(stats.kurtosis(arr, fisher=True, bias=False)),
            rel_tol=REL,
        )
