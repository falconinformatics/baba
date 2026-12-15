"""Text and categorical cleaning operations."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd

from baba._unicode import normalize_invisible
from baba.cleaning.base import (
    APPROVAL,
    SAFE,
    OperationOutcome,
    check_columns,
    column_outcome,
    register,
    require,
    text_columns,
    transform_strings,
)
from baba.eda.inference import is_text_like


def _verify_trim(df: pd.DataFrame, columns: list[str], _: dict[str, Any]) -> list[str]:
    bad = []
    for col in columns:
        if col in df.columns:
            values = df[col].dropna()
            texts = values[values.map(lambda v: isinstance(v, str))].astype(str)
            if (texts != texts.str.strip()).any():
                bad.append(col)
    return [f"Whitespace remains in: {', '.join(bad)}"] if bad else []


@register(
    "trim_whitespace",
    category=SAFE,
    label="Trim whitespace",
    description="Remove leading and trailing whitespace from text values.",
    requires_columns=False,
    verify=_verify_trim,
)
def trim_whitespace(df: pd.DataFrame, columns: list[str] | None = None) -> OperationOutcome:
    cols = text_columns(df, columns)
    out = df.copy()
    for col in cols:
        out[col] = transform_strings(df[col], str.strip)
    return column_outcome(df, out, cols)


def _verify_blank(df: pd.DataFrame, columns: list[str], _: dict[str, Any]) -> list[str]:
    bad = []
    for col in columns:
        if col in df.columns:
            values = df[col].dropna()
            texts = values[values.map(lambda v: isinstance(v, str))].astype(str)
            if (texts.str.strip() == "").any():
                bad.append(col)
    return [f"Blank strings remain in: {', '.join(bad)}"] if bad else []


@register(
    "whitespace_to_missing",
    category=SAFE,
    label="Blank text to missing",
    description="Convert empty and whitespace-only strings to missing values.",
    requires_columns=False,
    verify=_verify_blank,
)
def whitespace_to_missing(df: pd.DataFrame, columns: list[str] | None = None) -> OperationOutcome:
    cols = text_columns(df, columns)
    out = df.copy()
    for col in cols:
        out[col] = transform_strings(df[col], lambda v: np.nan if v.strip() == "" else v)
    return column_outcome(df, out, cols)


@register(
    "normalize_unicode_spaces",
    category=SAFE,
    label="Remove invisible characters",
    description="Remove zero-width, bidirectional-control and other control characters and "
    "replace non-breaking and other special spaces with plain spaces.",
    requires_columns=False,
)
def normalize_unicode_spaces(
    df: pd.DataFrame, columns: list[str] | None = None
) -> OperationOutcome:
    cols = text_columns(df, columns)
    out = df.copy()
    for col in cols:
        out[col] = transform_strings(df[col], normalize_invisible)
    return column_outcome(df, out, cols)


_CASES = {
    "lower": str.lower,
    "upper": str.upper,
    "title": str.title,
    "capitalize": str.capitalize,
}


def _verify_case(df: pd.DataFrame, columns: list[str], params: dict[str, Any]) -> list[str]:
    func = _CASES[params.get("case", "lower")]
    bad = []
    for col in columns:
        if col in df.columns:
            values = df[col].dropna()
            texts = values[values.map(lambda v: isinstance(v, str))].astype(str)
            if (texts != texts.map(func)).any():
                bad.append(col)
    return [f"Case not standardised in: {', '.join(bad)}"] if bad else []


@register(
    "standardize_case",
    category=APPROVAL,
    label="Standardise text case",
    description="Convert text values to lower, upper, title or capitalised case.",
    requires_columns=True,
    defaults={"case": "lower"},
    verify=_verify_case,
    choices={"case": tuple(_CASES)},
)
def standardize_case(df: pd.DataFrame, columns: list[str], case: str = "lower") -> OperationOutcome:
    require(case in _CASES, f"case must be one of {', '.join(_CASES)}")
    cols = check_columns(df, columns)
    for col in cols:
        require(is_text_like(df[col]), f"Column {col!r} is not a text column.")
    out = df.copy()
    for col in cols:
        out[col] = transform_strings(df[col], _CASES[case])
    return column_outcome(df, out, cols)


def _verify_mapping(df: pd.DataFrame, columns: list[str], params: dict[str, Any]) -> list[str]:
    mapping = params.get("mapping") or {}
    keys = {k for k, v in mapping.items() if k != v}
    bad = [c for c in columns if c in df.columns and df[c].isin(list(keys)).any()]
    return [f"Unmapped values remain in: {', '.join(bad)}"] if bad else []


@register(
    "map_categories",
    category=APPROVAL,
    label="Map category values",
    description="Replace specific category values with others (e.g. 'NY' -> 'New York').",
    requires_columns=True,
    required_params=("mapping",),
    verify=_verify_mapping,
)
def map_categories(
    df: pd.DataFrame, columns: list[str], mapping: dict[str, Any]
) -> OperationOutcome:
    require(isinstance(mapping, dict) and bool(mapping), "mapping must be a non-empty dict.")
    cols = check_columns(df, columns)
    out = df.copy()
    lookup = {str(k): v for k, v in mapping.items()}
    for col in cols:
        out[col] = transform_strings(df[col], lambda v: lookup.get(v, v))
    return column_outcome(df, out, cols)


def _as_number(value: Any) -> float | None:
    if isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("inf", "+inf", "infinity"):
            return math.inf
        if text in ("-inf", "-infinity"):
            return -math.inf
        try:
            return float(text)
        except ValueError:
            return None
    return None


def _blank_if_in(targets: set[str]) -> Callable[[str], Any]:
    return lambda v: np.nan if v.strip() in targets else v


@register(
    "replace_with_missing",
    category=APPROVAL,
    label="Replace values with missing",
    description="Turn placeholder values (e.g. '?', 'unknown', -999, inf) into missing values.",
    requires_columns=True,
    required_params=("values",),
)
def replace_with_missing(
    df: pd.DataFrame, columns: list[str], values: list[Any]
) -> OperationOutcome:
    require(isinstance(values, (list, tuple)) and len(values) > 0, "values must be a list.")
    cols = check_columns(df, columns)
    out = df.copy()
    for col in cols:
        series = df[col]
        if pd.api.types.is_numeric_dtype(series.dtype) and not pd.api.types.is_bool_dtype(
            series.dtype
        ):
            targets = [n for n in (_as_number(v) for v in values) if n is not None]
            mask = series.isin(targets)
            if any(math.isinf(t) for t in targets):
                as_float = pd.to_numeric(series, errors="coerce").astype("float64")
                mask = mask | as_float.isin([t for t in targets if math.isinf(t)])
            out[col] = series.where(~mask)
        else:
            out[col] = transform_strings(series, _blank_if_in({str(v).strip() for v in values}))
    return column_outcome(df, out, cols)
