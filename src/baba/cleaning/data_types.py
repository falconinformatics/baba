"""Type conversions and outlier treatment. All require explicit approval."""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

from baba._numbers import loses_digits, shown_value
from baba.cleaning.base import (
    APPROVAL,
    MAX_EXACT_FLOAT_INT,
    OperationOutcome,
    blank_where,
    check_columns,
    column_outcome,
    register,
    require,
    rows_removed_outcome,
)
from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda.inference import BOOLEAN_TOKENS, probe_dates, string_values
from baba.eda.outliers import outlier_bounds
from baba.exceptions import CleaningError

TARGET_TYPES = ("numeric", "integer", "string", "boolean", "category")
_BOOL_EXTRA = {"1": True, "0": False, "1.0": True, "0.0": False}


def _failures(before: pd.Series, after: pd.Series) -> int:
    return int((before.notna() & after.isna()).sum())


def _handle_failures(col: str, count: int, errors: str, what: str, warnings: list[str]) -> None:
    if not count:
        return
    if errors == "raise":
        raise CleaningError(
            f"{count} value(s) in {col!r} could not be converted to {what}. Inspect them, or "
            "set errors='coerce' to turn them into missing values."
        )
    warnings.append(f"{col!r}: {count} value(s) could not be converted and became missing.")


def grouped_correctly(text: str, separator: str, decimal: str = ".") -> bool:
    """Whether ``separator`` stands where a thousands separator can stand.

    "1,234,567" and "12,34,567" are written correctly; "1,5" is not, and dropping its comma
    would silently turn one and a half into fifteen.
    """
    whole, _, fraction = text.partition(decimal)
    first, *groups = whole.lstrip("+-").split(separator)
    if not groups:
        return separator not in fraction
    return (
        1 <= len(first) <= 3
        and all(len(g) in (2, 3) for g in groups[:-1])
        and len(groups[-1]) == 3
        and separator not in fraction
    )


def _to_numeric(
    series: pd.Series, thousands_separator: str | None, decimal_separator: str = "."
) -> pd.Series:
    if ptypes.is_numeric_dtype(series.dtype) and not ptypes.is_bool_dtype(series.dtype):
        return series

    def normalise(value: Any) -> Any:
        if not isinstance(value, str):
            return value
        text = value.strip()
        if thousands_separator and thousands_separator in text:
            if not grouped_correctly(text, thousands_separator, decimal_separator):
                return None  # counted as a value that could not be converted
            text = text.replace(thousands_separator, "")
        if decimal_separator != ".":
            text = text.replace(decimal_separator, ".")
        return text

    texts = series.astype(object).map(normalise)
    numbers = pd.to_numeric(texts, errors="coerce")
    if (numbers.abs() >= MAX_EXACT_FLOAT_INT).any():
        whole = _exact_integers(texts)
        if whole is not None:
            return whole
    if not ptypes.is_float_dtype(numbers.dtype):
        return numbers
    # pandas' parser can be off by one unit in the last place; float() never is.
    exact = [
        float(text) if isinstance(text, str) and not np.isnan(number) else number
        for text, number in zip(texts.tolist(), numbers.tolist(), strict=True)
    ]
    return pd.Series(exact, index=series.index, dtype=float)


def _exact_integers(texts: pd.Series) -> pd.Series | None:
    """Whole numbers read without passing through a float, which would round large ones.
    ``None`` when a value is no whole number or does not fit a 64-bit integer."""
    values: list[Any] = []
    for value in texts.tolist():
        if pd.isna(value):
            values.append(pd.NA)
        elif (isinstance(value, str) and re.fullmatch(r"[+-]?\d+", value)) or (
            isinstance(value, (int, np.integer)) and not isinstance(value, bool)
        ):
            values.append(int(value))
        else:
            return None
    try:
        return pd.Series(pd.array(values, dtype="Int64"), index=texts.index)
    except (OverflowError, TypeError, ValueError):
        return None


def _rounded_values(before: pd.Series, after: pd.Series) -> int:
    """How many texts have more digits than the float they became."""
    if not ptypes.is_float_dtype(after.dtype):
        return 0
    count = 0
    for text, number in zip(before.astype(object).tolist(), after.tolist(), strict=True):
        if isinstance(text, str) and re.fullmatch(r"\s*[+-]?\d+(\.\d*)?\s*", text):
            count += loses_digits(text.strip(), number)
    return count


def _to_boolean(series: pd.Series) -> pd.Series:
    lookup = {**BOOLEAN_TOKENS, **_BOOL_EXTRA}

    def convert(value: Any) -> Any:
        if isinstance(value, (bool, np.bool_)):
            return bool(value)
        if isinstance(value, (int, float, np.integer, np.floating)) and value in (0, 1):
            return bool(value)
        if isinstance(value, str):
            return lookup.get(value.strip().lower(), pd.NA)
        return pd.NA

    converted = series.astype(object).map(lambda v: pd.NA if pd.isna(v) else convert(v))
    return converted.astype("boolean")


def _verify_type(df: pd.DataFrame, columns: list[str], params: dict[str, Any]) -> list[str]:
    target = params.get("target")
    checks = {
        "numeric": lambda s: ptypes.is_numeric_dtype(s.dtype) and not ptypes.is_bool_dtype(s.dtype),
        "integer": lambda s: ptypes.is_integer_dtype(s.dtype),
        "boolean": lambda s: ptypes.is_bool_dtype(s.dtype),
        "category": lambda s: isinstance(s.dtype, pd.CategoricalDtype),
    }
    check = checks.get(str(target))
    if check is None:
        return []
    bad = [c for c in columns if c in df.columns and not check(df[c])]
    return [f"Column(s) not converted to {target}: {', '.join(bad)}"] if bad else []


@register(
    "convert_type",
    category=APPROVAL,
    label="Convert data type",
    description="Convert columns to numeric, integer, string, boolean or category.",
    requires_columns=True,
    defaults={
        "target": "numeric",
        "errors": "raise",
        "thousands_separator": None,
        "decimal_separator": ".",
    },
    required_params=("target",),
    verify=_verify_type,
    choices={"target": TARGET_TYPES, "errors": ("raise", "coerce")},
)
def convert_type(
    df: pd.DataFrame,
    columns: list[str],
    target: str,
    errors: str = "raise",
    *,
    thousands_separator: str | None = None,
    decimal_separator: str = ".",
) -> OperationOutcome:
    require(target in TARGET_TYPES, f"target must be one of {', '.join(TARGET_TYPES)}")
    require(errors in ("raise", "coerce"), "errors must be 'raise' or 'coerce'.")
    cols = check_columns(df, columns)
    out = df.copy()
    warnings: list[str] = []
    for col in cols:
        series = df[col]
        if target in ("numeric", "integer"):
            require(
                decimal_separator != thousands_separator,
                "decimal_separator and thousands_separator must differ.",
            )
            converted = _to_numeric(series, thousands_separator, decimal_separator)
            _handle_failures(col, _failures(series, converted), errors, "numbers", warnings)
            rounded = _rounded_values(series, converted)
            if rounded and target == "integer":
                raise CleaningError(
                    f"{rounded} value(s) in {col!r} have more digits than a number can store. "
                    "Keep the column as text."
                )
            if rounded:
                warnings.append(
                    f"{col!r}: {rounded} value(s) have more digits than a number can store; the "
                    "nearest number was used. Keep identifiers as text."
                )
            if target == "integer":
                present = converted.dropna().to_numpy(dtype=float)
                if not np.isfinite(present).all():
                    raise CleaningError(
                        f"Column {col!r} has infinite values, which an integer column cannot "
                        "hold. Replace them with missing values first."
                    )
                if not np.all(np.mod(present, 1) == 0):
                    raise CleaningError(
                        f"Column {col!r} has fractional values; it cannot become integer "
                        "without rounding."
                    )
                converted = converted.astype("Int64")
        elif target == "boolean":
            converted = _to_boolean(series)
            _handle_failures(col, _failures(series, converted), errors, "true/false", warnings)
        elif target == "category":
            converted = series.astype("category")
        else:  # string
            converted = series.astype(object).map(lambda v: v if pd.isna(v) else shown_value(v))
        out[col] = converted
    outcome = column_outcome(df, out, cols)
    outcome.warnings.extend(warnings)
    return outcome


def _verify_dates(df: pd.DataFrame, columns: list[str], _: dict[str, Any]) -> list[str]:
    bad = [c for c in columns if c in df.columns and not ptypes.is_datetime64_any_dtype(df[c])]
    return [f"Column(s) not converted to dates: {', '.join(bad)}"] if bad else []


@register(
    "parse_dates",
    category=APPROVAL,
    label="Parse dates",
    description="Convert text to dates using an explicit format (e.g. '%d/%m/%Y').",
    requires_columns=True,
    defaults={"format": None, "errors": "raise"},
    verify=_verify_dates,
    choices={"errors": ("raise", "coerce")},
)
def parse_dates(
    df: pd.DataFrame,
    columns: list[str],
    format: str | None = None,
    errors: str = "raise",
    config: BABAConfig | None = None,
) -> OperationOutcome:
    require(errors in ("raise", "coerce"), "errors must be 'raise' or 'coerce'.")
    cols = check_columns(df, columns)
    out = df.copy()
    warnings: list[str] = []
    for col in cols:
        series = df[col]
        if ptypes.is_datetime64_any_dtype(series.dtype):
            continue
        fmt = format
        if fmt is None:
            info = probe_dates(
                string_values(series), (config or DEFAULT_CONFIG).date_text_threshold
            )
            if info is None or info.ambiguous or info.format is None:
                raise CleaningError(
                    f"The date format of {col!r} is ambiguous or unknown; pass format=... "
                    "(e.g. '%d/%m/%Y' or '%m/%d/%Y')."
                )
            fmt = info.format
            warnings.append(f"{col!r}: parsed with detected format {fmt!r}.")
        text = series.astype(object).map(lambda v: v.strip() if isinstance(v, str) else v)
        converted = pd.to_datetime(text, format=fmt, errors="coerce")
        _handle_failures(col, _failures(series, converted), errors, f"dates ({fmt})", warnings)
        out[col] = converted
    outcome = column_outcome(df, out, cols)
    outcome.warnings.extend(warnings)
    return outcome


OUTLIER_ACTIONS = ("clip", "set_missing", "remove_rows")


@register(
    "treat_outliers",
    category=APPROVAL,
    label="Treat outliers",
    description="Clip, blank or remove values outside IQR or z-score bounds.",
    requires_columns=True,
    defaults={"method": "iqr", "action": "clip"},
    choices={"method": ("iqr", "zscore"), "action": OUTLIER_ACTIONS},
)
def treat_outliers(
    df: pd.DataFrame,
    columns: list[str],
    method: str = "iqr",
    action: str = "clip",
    config: BABAConfig | None = None,
) -> OperationOutcome:
    require(method in ("iqr", "zscore"), "method must be 'iqr' or 'zscore'.")
    require(action in OUTLIER_ACTIONS, f"action must be one of {', '.join(OUTLIER_ACTIONS)}")
    cols = check_columns(df, columns)
    out = df.copy()
    warnings: list[str] = []
    remove = pd.Series(False, index=df.index)
    for col in cols:
        series = df[col]
        require(
            ptypes.is_numeric_dtype(series.dtype) and not ptypes.is_bool_dtype(series.dtype),
            f"Column {col!r} is not numeric.",
        )
        values = series.astype("float64")
        bounds = outlier_bounds(values.dropna(), method, config or DEFAULT_CONFIG)  # type: ignore[arg-type]
        if isinstance(bounds, str):
            warnings.append(f"{col!r} skipped: {bounds}.")
            continue
        lower, upper = bounds
        # Only finite values can be outliers: detection excludes +/-inf, so treatment must
        # too (clipping would silently turn an infinite value into a finite number).
        finite = np.isfinite(values.to_numpy(dtype="float64", na_value=np.nan))
        mask = pd.Series(
            finite & ((values < lower) | (values > upper)).to_numpy(dtype=bool, na_value=False),
            index=df.index,
        )
        infinite = int((np.isinf(values.to_numpy(dtype="float64", na_value=np.nan))).sum())
        if infinite:
            warnings.append(
                f"{col!r}: {infinite} infinite value(s) are not outliers and were left "
                "unchanged; use replace_with_missing to handle them."
            )
        if not mask.any():
            continue  # nothing outside the bounds: leave the column (and its dtype) alone
        if action == "clip":
            out[col] = values.where(~mask, values.clip(lower, upper))
        elif action == "set_missing":
            out[col] = blank_where(series, mask)
        else:
            remove |= mask
    if action == "remove_rows":
        outcome = rows_removed_outcome(df, df[~remove])
    else:
        outcome = column_outcome(df, out, cols)
    outcome.warnings.extend(warnings)
    outcome.warnings.append(
        "Outlier treatment changes real observations; extreme values may be valid."
    )
    return outcome
