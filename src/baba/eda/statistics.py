"""Descriptive statistics with explicit sample-size requirements.

A statistic that cannot be computed reliably (too few observations, zero
variance) is returned as ``None`` and the reason is added to ``notes``
instead of producing ``nan`` or a misleading number.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

from baba.config import DEFAULT_CONFIG, BABAConfig


def finite_values(series: pd.Series) -> tuple[np.ndarray, int]:
    """Return finite float values of a numeric series and the count of +/-inf."""
    non_null = series.dropna()
    if non_null.empty:
        return np.array([], dtype=float), 0
    arr = non_null.to_numpy(dtype=float, na_value=np.nan)
    inf_mask = np.isinf(arr)
    arr = arr[~np.isnan(arr)]
    return arr[np.isfinite(arr)], int(inf_mask.sum())


def arithmetic_overflows(values: np.ndarray) -> bool:
    """True when sums or spreads of ``values`` exceed the float64 range.

    Values near +/-1.8e308 are finite but their mean, variance or range is
    not, so moment-based statistics cannot be computed for them.
    """
    if values.size == 0:
        return False
    with np.errstate(over="ignore", invalid="ignore"):
        spread = float(values.max()) - float(values.min())
        total = float(np.sum(np.abs(values)))
        square = float(np.sum(np.square(values - values.mean())))
    return not (np.isfinite(spread) and np.isfinite(total) and np.isfinite(square))


def _central_moments(
    values: np.ndarray,
) -> tuple[np.float64, np.float64, np.float64, np.float64]:
    """Mean and the 2nd, 3rd and 4th central moments (population, divisor n).

    The arithmetic follows ``scipy.stats`` (deviations from the mean, cubed as
    ``d**2 * d`` and raised to the 4th power as ``(d**2)**2``) so the shape
    statistics below agree with SciPy to floating-point rounding. NumPy
    scalars are kept (not Python floats) so overflow and underflow give
    ``inf``/``nan`` instead of raising.
    """
    mean = values.mean()
    dev = values - mean
    dev2 = dev**2
    return (
        np.float64(mean),
        np.float64(dev2.mean()),
        np.float64((dev2 * dev).mean()),
        np.float64((dev2**2).mean()),
    )


def _zero_variance(m2: np.float64, mean: np.float64) -> bool:
    """SciPy's test for a variance lost to rounding (treated as a constant sample)."""
    return bool(m2 <= (np.finfo(np.float64).eps * mean) ** 2)


def sample_skewness(values: np.ndarray) -> float:
    """Bias-corrected sample skewness (adjusted Fisher-Pearson G1).

    Equivalent to ``scipy.stats.skew(values, bias=False)``:
    ``sqrt(n(n-1)) / (n-2) * m3 / m2**1.5``. Returns ``nan`` for fewer than 3
    values or (numerically) zero variance.
    """
    n = values.size
    if n < 3:
        return float("nan")
    mean, m2, m3, _ = _central_moments(values)
    if _zero_variance(m2, mean):
        return float("nan")
    return float(np.sqrt((n - 1.0) * n) / (n - 2.0) * m3 / m2**1.5)


def sample_excess_kurtosis(values: np.ndarray) -> float:
    """Bias-corrected excess kurtosis (Fisher definition, G2).

    Equivalent to ``scipy.stats.kurtosis(values, fisher=True, bias=False)``:
    ``((n**2-1) * m4/m2**2 - 3(n-1)**2) / ((n-2)(n-3))``. Returns ``nan`` for
    fewer than 4 values or (numerically) zero variance.
    """
    n = values.size
    if n < 4:
        return float("nan")
    mean, m2, _, m4 = _central_moments(values)
    if _zero_variance(m2, mean):
        return float("nan")
    return float(1.0 / (n - 2) / (n - 3) * ((n**2 - 1.0) * m4 / m2**2.0 - 3 * (n - 1) ** 2.0))


def _num(value: Any) -> float | None:
    if value is None:
        return None
    result = float(value)
    return None if not np.isfinite(result) else result


#: Percentiles reported besides the quartiles.
PERCENTILE_LEVELS = (1, 5, 10, 90, 95, 99)


@dataclass
class NumericStats:
    count: int
    infinite_count: int = 0
    mean: float | None = None
    median: float | None = None
    mode: float | None = None
    mode_frequency: int | None = None
    std: float | None = None
    variance: float | None = None
    min: float | None = None
    max: float | None = None
    range: float | None = None
    q1: float | None = None
    q2: float | None = None
    q3: float | None = None
    iqr: float | None = None
    skewness: float | None = None
    kurtosis: float | None = None
    zeros: int = 0
    negatives: int = 0
    notes: list[str] = field(default_factory=list)
    #: Coefficient of variation: ``std / |mean|``, or ``None`` when the mean is zero
    #: or only rounding error.
    cv: float | None = None
    #: ``{"p1": ..., "p5": ..., "p10": ..., "p90": ..., "p95": ..., "p99": ...}``
    percentiles: dict[str, float | None] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def numeric_statistics(series: pd.Series, config: BABAConfig = DEFAULT_CONFIG) -> NumericStats:
    """Descriptive statistics of the finite values of a numeric column.

    ``std``/``variance`` use the sample estimator (ddof=1). Skewness and
    excess kurtosis use the bias-corrected estimators (Fisher definition).
    Infinite values are counted separately and excluded.
    """
    values, inf_count = finite_values(series)
    n = int(values.size)
    result = NumericStats(count=n, infinite_count=inf_count)
    if inf_count:
        result.notes.append(f"{inf_count} infinite value(s) excluded from statistics.")
    if n < config.min_obs_mean:
        result.notes.append("No finite values: statistics unavailable.")
        return result
    if arithmetic_overflows(values):
        result.notes.append(
            "Values are too large in magnitude for 64-bit floating-point arithmetic; "
            "statistics that overflow (such as the mean, variance or range) are left empty."
        )
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        _fill_numeric(result, values, n, config)
    _exact_integers(result, series)
    return result


def _exact_integers(result: NumericStats, series: pd.Series) -> None:
    """Replace float statistics of an integer column with exact integers where possible.

    Floats hold integers exactly only up to 2**53, so large IDs (snowflake keys, for
    example) would be rounded. Minimum, maximum, range, mode and the median of an odd
    count are values of the column (or differences of them) and are computed exactly.
    """
    if not ptypes.is_integer_dtype(series.dtype) or ptypes.is_bool_dtype(series.dtype):
        return
    ints = series.dropna()
    if ints.empty:
        return
    values = [int(v) for v in ints.to_numpy()]
    low, high = min(values), max(values)
    if max(abs(low), abs(high)) < 2**53:
        return  # floats are already exact
    result.min, result.max, result.range = low, high, high - low
    result.mean = sum(values) / len(values)  # int / int is correctly rounded
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        result.median = result.q2 = ordered[middle]
    elif (ordered[middle - 1] + ordered[middle]) % 2 == 0:
        result.median = result.q2 = (ordered[middle - 1] + ordered[middle]) // 2
    # Distinct large integers can share one float, so count them again exactly.
    counts = pd.Series(values).value_counts()
    top = int(counts.max())
    if top > 1:
        result.mode = min(int(v) for v in counts.index[counts == top])
        result.mode_frequency = top
    elif len(values) > 1:
        result.mode = result.mode_frequency = None


def _fill_numeric(result: NumericStats, values: np.ndarray, n: int, config: BABAConfig) -> None:
    result.mean = _num(values.mean())
    result.min = _num(values.min())
    result.max = _num(values.max())
    result.range = _num(values.max() - values.min())
    q1, q2, q3 = np.percentile(values, [25, 50, 75])
    result.q1, result.q2, result.q3 = _num(q1), _num(q2), _num(q3)
    result.median = result.q2
    result.iqr = _num(q3 - q1)
    levels = np.percentile(values, PERCENTILE_LEVELS)
    result.percentiles = {
        f"p{level}": _num(value) for level, value in zip(PERCENTILE_LEVELS, levels, strict=True)
    }
    result.zeros = int((values == 0).sum())
    result.negatives = int((values < 0).sum())

    uniques, counts = np.unique(values, return_counts=True)
    top = int(np.max(counts))
    if top > 1:
        modes = uniques[counts == top]
        result.mode = _num(modes[0])
        result.mode_frequency = top
        if modes.size > 1:
            result.notes.append(f"Multimodal: {modes.size} values share the highest frequency.")
    elif n > 1:
        result.notes.append("No repeated values: mode is not meaningful.")
    else:
        result.mode, result.mode_frequency = _num(values[0]), 1

    constant = uniques.size == 1
    if n >= config.min_obs_std:
        result.variance = _num(values.var(ddof=1))
        result.std = _num(values.std(ddof=1))
    else:
        result.notes.append(f"Standard deviation needs at least {config.min_obs_std} observations.")
    # A mean that is only the rounding error of a sum around zero is no measure to divide by.
    rounding = 8 * np.finfo(float).eps * float(np.abs(values).max())
    if result.std is not None and result.mean and abs(result.mean) > rounding:
        result.cv = _num(result.std / abs(result.mean))
    if constant:
        result.notes.append("Constant column: shape statistics are undefined.")
        return
    if n >= config.min_obs_skew:
        result.skewness = _num(sample_skewness(values))
    else:
        result.notes.append(f"Skewness needs at least {config.min_obs_skew} observations.")
    if n >= config.min_obs_kurtosis:
        result.kurtosis = _num(sample_excess_kurtosis(values))
    else:
        result.notes.append(f"Kurtosis needs at least {config.min_obs_kurtosis} observations.")


@dataclass
class CategoricalStats:
    distinct: int
    top_values: list[tuple[str, int, float]]  # value, count, proportion of non-null
    other_count: int
    high_cardinality: bool
    cardinality_ratio: float
    truncated: bool
    #: Least frequent values: value, count, proportion of non-null.
    least_values: list[tuple[str, int, float]] = field(default_factory=list)
    #: Categories below ``BABAConfig.rare_category_ratio`` and the rows they cover.
    rare_categories: int = 0
    rare_rows: int = 0
    #: Share of the present values held by the most frequent category.
    top_share: float = 0.0
    #: Count of the most frequent category divided by that of the least frequent one.
    imbalance: float | None = None
    #: Shannon entropy divided by its maximum: 1 = equally frequent, 0 = a single value.
    evenness: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "distinct": self.distinct,
            "top_values": [
                {"value": v, "count": c, "proportion": p} for v, c, p in self.top_values
            ],
            "other_count": self.other_count,
            "high_cardinality": self.high_cardinality,
            "cardinality_ratio": self.cardinality_ratio,
            "truncated": self.truncated,
            "least_values": [
                {"value": v, "count": c, "proportion": p} for v, c, p in self.least_values
            ],
            "rare_categories": self.rare_categories,
            "rare_rows": self.rare_rows,
            "top_share": self.top_share,
            "imbalance": self.imbalance,
            "evenness": self.evenness,
        }


def categorical_statistics(
    series: pd.Series,
    config: BABAConfig = DEFAULT_CONFIG,
    value_counts: pd.Series | None = None,
) -> CategoricalStats:
    """Bounded frequency table for a categorical/text column."""
    counts = value_counts if value_counts is not None else safe_value_counts(series)
    non_null = int(counts.sum())
    distinct = len(counts)
    limit = config.top_categories
    top = counts.head(limit)
    top_values = [
        (str(value), int(count), float(count) / non_null if non_null else 0.0)
        for value, count in top.items()
    ]
    ratio = distinct / non_null if non_null else 0.0
    numbers = counts.to_numpy(dtype=float)
    shares = numbers / non_null if non_null else numbers
    rare = shares < config.rare_category_ratio
    evenness = None
    if distinct > 1:
        present = shares[shares > 0]
        evenness = float(-(present * np.log(present)).sum() / np.log(distinct))
    return CategoricalStats(
        distinct=distinct,
        top_values=top_values,
        other_count=int(non_null - top.sum()),
        high_cardinality=distinct > config.categorical_max_distinct
        and ratio >= config.high_cardinality_ratio,
        cardinality_ratio=ratio,
        truncated=distinct > limit,
        least_values=[
            (str(value), int(count), float(count) / non_null if non_null else 0.0)
            for value, count in counts.tail(min(5, max(distinct - 1, 0))).iloc[::-1].items()
        ],
        rare_categories=int(rare.sum()),
        rare_rows=int(numbers[rare].sum()),
        top_share=float(shares[0]) if distinct else 0.0,
        imbalance=float(numbers[0] / numbers[-1]) if distinct > 1 and numbers[-1] else None,
        evenness=evenness,
    )


def safe_value_counts(series: pd.Series) -> pd.Series:
    """``value_counts`` that tolerates unhashable values (lists, dicts)."""
    try:
        return series.value_counts(dropna=True)
    except TypeError:
        return series.dropna().astype(str).value_counts()


@dataclass
class DatetimeStats:
    valid_count: int
    invalid_count: int
    min: str | None
    max: str | None
    range_days: float | None
    parsed_from_text: bool
    format: str | None
    ambiguous: bool = False
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def datetime_statistics(
    series: pd.Series, *, fmt: str | None = None, ambiguous: bool = False
) -> DatetimeStats:
    """Date range of a datetime column, or of a text column parsed with ``fmt``.

    When the text format is ambiguous no parsing is done and only counts are
    reported, so no day/month interpretation is assumed.
    """
    non_null = series.dropna()
    parsed_from_text = not pd.api.types.is_datetime64_any_dtype(series.dtype)
    notes: list[str] = []
    if parsed_from_text:
        if ambiguous or fmt is None:
            notes.append(
                "Date format is ambiguous (day/month order); range not computed. "
                "Choose a format explicitly before parsing."
            )
            return DatetimeStats(
                valid_count=0,
                invalid_count=0,
                min=None,
                max=None,
                range_days=None,
                parsed_from_text=True,
                format=None,
                ambiguous=True,
                notes=notes,
            )
        parsed = pd.to_datetime(non_null.astype(str).str.strip(), format=fmt, errors="coerce")
    else:
        parsed = non_null
    valid = parsed.dropna()
    if valid.empty:
        return DatetimeStats(0, len(non_null), None, None, None, parsed_from_text, fmt, notes=notes)
    lo, hi = valid.min(), valid.max()
    return DatetimeStats(
        valid_count=len(valid),
        invalid_count=len(non_null) - len(valid),
        min=str(lo),
        max=str(hi),
        range_days=float((hi - lo).total_seconds() / 86400.0),
        parsed_from_text=parsed_from_text,
        format=fmt,
        notes=notes,
    )
