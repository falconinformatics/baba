"""Missing-value treatments. All of them require explicit approval."""

from __future__ import annotations

from fractions import Fraction
from typing import Any

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

from baba._series import is_finite, is_infinite
from baba.cleaning.base import (
    APPROVAL,
    OperationOutcome,
    as_numeric,
    check_columns,
    column_outcome,
    has_large_integers,
    register,
    require,
    rows_removed_outcome,
)
from baba.eda.inference import is_text_like
from baba.exceptions import CleaningError


def _verify_no_missing(df: pd.DataFrame, columns: list[str], _: dict[str, Any]) -> list[str]:
    bad = [c for c in columns if c in df.columns and df[c].isna().any()]
    return [f"Missing values remain in: {', '.join(bad)}"] if bad else []


def _exact_centre(series: pd.Series, statistic: str) -> tuple[int, bool]:
    """Mean or median of whole numbers too large for a float, and whether it was rounded."""
    values = sorted(int(v) for v in series.dropna().tolist())
    half = len(values) // 2
    if statistic == "mean":
        exact = Fraction(sum(values), len(values))
    elif len(values) % 2:
        exact = Fraction(values[half])
    else:
        exact = Fraction(values[half - 1] + values[half], 2)
    return round(exact), exact.denominator != 1


def _fill(series: pd.Series, value: Any, warnings: list[str], col: str) -> pd.Series:
    """Fill missing values, widening integer dtypes when the fill is fractional."""
    dtype = series.dtype
    if not series.isna().any():
        return series.copy()
    if (
        ptypes.is_integer_dtype(dtype)
        and isinstance(value, float)
        and not float(value).is_integer()
    ):
        warnings.append(f"{col!r}: fill value is fractional, column converted to float.")
        series = series.astype(
            "Float64" if isinstance(dtype, pd.api.extensions.ExtensionDtype) else "float64"
        )
    return series.fillna(value)


def _impute(df: pd.DataFrame, columns: list[str], statistic: str) -> OperationOutcome:
    cols = check_columns(df, columns)
    out = df.copy()
    warnings: list[str] = []
    for col in cols:
        series = as_numeric(df[col], col)
        finite = pd.to_numeric(series, errors="coerce").astype("float64")
        finite = finite[is_finite(finite)]
        if finite.empty:
            raise CleaningError(f"Column {col!r} has no finite values to compute a {statistic}.")
        if is_infinite(pd.to_numeric(series, errors="coerce").astype("float64")).any():
            warnings.append(f"{col!r}: infinite values are not missing and were left unchanged.")
        value: float = float(finite.mean()) if statistic == "mean" else float(finite.median())
        if ptypes.is_integer_dtype(series.dtype) and has_large_integers(series):
            value, rounded = _exact_centre(series, statistic)
            if rounded:  # a column with decimals would round its other values
                warnings.append(f"{col!r}: the {statistic} was rounded to a whole number.")
        out[col] = _fill(series, value, warnings, col)
    outcome = column_outcome(df, out, cols)
    outcome.warnings.extend(warnings)
    return outcome


@register(
    "impute_mean",
    category=APPROVAL,
    label="Impute with mean",
    description="Fill missing numeric values with the column mean (sensitive to outliers).",
    requires_columns=True,
    verify=_verify_no_missing,
)
def impute_mean(df: pd.DataFrame, columns: list[str]) -> OperationOutcome:
    return _impute(df, columns, "mean")


@register(
    "impute_median",
    category=APPROVAL,
    label="Impute with median",
    description="Fill missing numeric values with the column median (robust to outliers).",
    requires_columns=True,
    verify=_verify_no_missing,
)
def impute_median(df: pd.DataFrame, columns: list[str]) -> OperationOutcome:
    return _impute(df, columns, "median")


@register(
    "impute_mode",
    category=APPROVAL,
    label="Impute with mode",
    description="Fill missing values with the most frequent value of the column.",
    requires_columns=True,
    verify=_verify_no_missing,
)
def impute_mode(df: pd.DataFrame, columns: list[str]) -> OperationOutcome:
    cols = check_columns(df, columns)
    out = df.copy()
    warnings: list[str] = []
    for col in cols:
        counts = df[col].value_counts(dropna=True)
        if counts.empty:
            raise CleaningError(f"Column {col!r} has no values to compute a mode.")
        if len(counts) > 1 and counts.iloc[0] == counts.iloc[1]:
            warnings.append(f"{col!r}: several values tie for most frequent; used the first.")
        value = counts.index[0]
        if isinstance(value, np.generic):
            value = value.item()
        out[col] = df[col].fillna(value)
    outcome = column_outcome(df, out, cols)
    outcome.warnings.extend(warnings)
    return outcome


@register(
    "fill_value",
    category=APPROVAL,
    label="Fill with custom value",
    description="Fill missing values with a value you choose.",
    requires_columns=True,
    required_params=("value",),
    verify=_verify_no_missing,
)
def fill_value(df: pd.DataFrame, columns: list[str], value: Any) -> OperationOutcome:
    require(value is not None, "value must not be None.")
    cols = check_columns(df, columns)
    out = df.copy()
    warnings: list[str] = []
    for col in cols:
        series = df[col]
        fill: Any = value
        if ptypes.is_bool_dtype(series.dtype):
            require(isinstance(value, bool), f"Column {col!r} is boolean; value must be a bool.")
        elif ptypes.is_numeric_dtype(series.dtype):
            # bool is a subclass of int in Python: True would silently become 1.
            require(
                not isinstance(value, (bool, np.bool_)),
                f"Column {col!r} is numeric; fill value must be a number, not True/False.",
            )
            try:
                fill = float(value) if not isinstance(value, (int, np.integer)) else int(value)
            except (TypeError, ValueError):
                raise CleaningError(
                    f"Column {col!r} is numeric; fill value must be a number."
                ) from None
        elif ptypes.is_datetime64_any_dtype(series.dtype):
            try:
                fill = pd.Timestamp(value)
            except (TypeError, ValueError):
                raise CleaningError(
                    f"Column {col!r} holds dates; fill value must be a date."
                ) from None
        elif isinstance(series.dtype, pd.CategoricalDtype) and value not in series.cat.categories:
            series = series.cat.add_categories([value])
        out[col] = _fill(series, fill, warnings, col)
    outcome = column_outcome(df, out, cols)
    outcome.warnings.extend(warnings)
    return outcome


@register(
    "fill_missing_category",
    category=APPROVAL,
    label="Fill with 'Missing' category",
    description="Fill missing text/categorical values with an explicit label.",
    requires_columns=True,
    defaults={"label": "Missing"},
    verify=_verify_no_missing,
)
def fill_missing_category(
    df: pd.DataFrame, columns: list[str], label: str = "Missing"
) -> OperationOutcome:
    cols = check_columns(df, columns)
    for col in cols:
        require(
            bool(is_text_like(df[col]) or df[col].isna().all()),
            f"Column {col!r} is not a text/categorical column.",
        )
    return fill_value(df, cols, str(label))


@register(
    "drop_missing_rows",
    category=APPROVAL,
    label="Drop rows with missing values",
    description="Remove rows that have a missing value in the selected columns.",
    requires_columns=True,
    verify=_verify_no_missing,
)
def drop_missing_rows(df: pd.DataFrame, columns: list[str]) -> OperationOutcome:
    cols = check_columns(df, columns)
    out = df.dropna(subset=cols)
    return rows_removed_outcome(df, out)
