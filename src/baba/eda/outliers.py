"""Statistical outlier detection (IQR and z-score).

Outliers are *reported*, never removed here. A flagged value is unusual
relative to the rest of the column, which does not make it wrong.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, cast

import numpy as np
import pandas as pd

from baba._series import is_finite, is_infinite
from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda.inference import NUMERIC, ColumnTypeInfo, infer_types
from baba.eda.statistics import arithmetic_overflows

OutlierMethod = Literal["iqr", "zscore"]
INTERPRETATION_NOTE = (
    "An outlier is a value far from the bulk of the data. It may be a valid extreme, "
    "a rare event or an error; it is reported for review, not removed."
)


@dataclass
class ColumnOutliers:
    column: str
    method: str
    count: int
    percent: float
    lower: float | None
    upper: float | None
    indexes: list[Any]
    applicable: bool = True
    reason: str | None = None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "column": self.column,
            "method": self.method,
            "count": self.count,
            "percent": self.percent,
            "lower": self.lower,
            "upper": self.upper,
            "indexes": [str(i) for i in self.indexes],
            "applicable": self.applicable,
            "reason": self.reason,
            "notes": list(self.notes),
        }


@dataclass
class OutlierReport:
    method: str
    columns: dict[str, ColumnOutliers]
    notes: list[str] = field(default_factory=lambda: [INTERPRETATION_NOTE])

    @property
    def total_flagged(self) -> int:
        return sum(c.count for c in self.columns.values())

    def flagged_columns(self) -> list[ColumnOutliers]:
        return [c for c in self.columns.values() if c.applicable and c.count > 0]

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame.from_records(
            [
                {
                    "column": c.column,
                    "method": c.method,
                    "outliers": c.count,
                    "percent": round(c.percent, 2),
                    "lower": c.lower,
                    "upper": c.upper,
                    "applicable": c.applicable,
                    "note": c.reason or "; ".join(c.notes),
                }
                for c in self.columns.values()
            ]
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "columns": {k: v.to_dict() for k, v in self.columns.items()},
            "total_flagged": self.total_flagged,
            "notes": list(self.notes),
        }


def outlier_bounds(
    values: pd.Series, method: OutlierMethod, config: BABAConfig = DEFAULT_CONFIG
) -> tuple[float, float] | str:
    """Lower/upper bounds for ``values`` or a string explaining why none apply."""
    finite = values[is_finite(values)]
    n = len(finite)
    if n < config.min_obs_outliers:
        return f"fewer than {config.min_obs_outliers} finite values"
    if finite.nunique() < 3:
        return "fewer than 3 distinct values (discrete/binary data)"
    too_large = "values are too large in magnitude for 64-bit arithmetic"
    if arithmetic_overflows(finite.to_numpy(dtype=float)):
        return too_large
    with np.errstate(over="ignore", invalid="ignore"):
        if method == "iqr":
            q1, q3 = np.percentile(finite, [25, 75])
            iqr = q3 - q1
            if iqr == 0:
                return "interquartile range is zero (most values identical)"
            lower = float(q1 - config.iqr_multiplier * iqr)
            upper = float(q3 + config.iqr_multiplier * iqr)
        else:
            mean = float(finite.mean())
            std = float(finite.std(ddof=1))
            if std == 0:
                return "standard deviation is zero"
            k = config.zscore_threshold
            lower, upper = mean - k * std, mean + k * std
    if not (np.isfinite(lower) and np.isfinite(upper)):
        return too_large
    return lower, upper


def detect_column_outliers(
    series: pd.Series,
    method: OutlierMethod = "iqr",
    config: BABAConfig = DEFAULT_CONFIG,
    name: str | None = None,
) -> ColumnOutliers:
    """Flag outliers in a single numeric column."""
    col = str(name if name is not None else series.name)
    values = pd.to_numeric(series, errors="coerce").astype("float64").dropna()
    bounds = outlier_bounds(values, method, config)
    if isinstance(bounds, str):
        return ColumnOutliers(col, method, 0, 0.0, None, None, [], applicable=False, reason=bounds)
    lower, upper = bounds
    finite = values[is_finite(values)]
    mask = (finite < lower) | (finite > upper)
    count = int(mask.sum())
    result = ColumnOutliers(
        column=col,
        method=method,
        count=count,
        percent=100.0 * count / len(finite) if len(finite) else 0.0,
        lower=lower,
        upper=upper,
        indexes=list(finite.index[mask][: config.max_outlier_indexes]),
    )
    inf_count = int(is_infinite(values).sum())
    if inf_count:
        result.notes.append(f"{inf_count} infinite value(s) excluded.")
    if method == "zscore":
        skew = float(cast(float, finite.skew())) if len(finite) > 2 else 0.0
        if abs(skew) > 1:
            result.notes.append(
                f"Distribution is skewed (skewness {skew:.2f}); the z-score method assumes "
                "rough symmetry, so the IQR method is more reliable here."
            )
    if count > config.max_outlier_indexes:
        result.notes.append(f"Only the first {config.max_outlier_indexes} indexes are listed.")
    return result


def detect_outliers(
    df: pd.DataFrame,
    method: OutlierMethod = "iqr",
    config: BABAConfig = DEFAULT_CONFIG,
    types: dict[str, ColumnTypeInfo] | None = None,
    columns: list[str] | None = None,
) -> OutlierReport:
    """Outlier report for numeric columns (all numeric columns by default)."""
    if method not in ("iqr", "zscore"):
        raise ValueError("method must be 'iqr' or 'zscore'")
    types = types if types is not None else infer_types(df, config)
    targets = columns or [n for n, i in types.items() if i.semantic_type == NUMERIC]
    return OutlierReport(
        method=method,
        columns={c: detect_column_outliers(df[c], method, config, name=c) for c in targets},
    )
