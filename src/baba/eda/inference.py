"""Conservative semantic type inference.

Inference never converts data. It labels each column with one semantic type
and records *hints* (for example "numeric stored as text") that the quality
checks and the cleaning recommender can act on with user approval.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

from baba.config import DEFAULT_CONFIG, BABAConfig

NUMERIC = "numeric"
CATEGORICAL = "categorical"
BOOLEAN = "boolean"
DATETIME = "datetime"
MIXED = "mixed"
EMPTY = "empty"
OTHER = "other"
#: Explicit date formats tried on text columns. Only explicit formats are
#: used so that pandas never guesses an interpretation silently.
DATE_FORMATS: tuple[str, ...] = (
    "%Y-%m-%d",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y/%m/%d",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%d-%m-%Y",
    "%m-%d-%Y",
    "%d.%m.%Y",
    "%d/%m/%Y %H:%M",
    "%m/%d/%Y %H:%M",
    "%d/%m/%Y %H:%M:%S",
    "%m/%d/%Y %H:%M:%S",
    "%d %b %Y",
    "%d %B %Y",
    "%b %d, %Y",
    "%B %d, %Y",
)
#: Pairs of formats that read the same text with day and month swapped.
_AMBIGUOUS_PAIRS = {
    "%d/%m/%Y": "%m/%d/%Y",
    "%d-%m-%Y": "%m-%d-%Y",
    "%d/%m/%Y %H:%M": "%m/%d/%Y %H:%M",
    "%d/%m/%Y %H:%M:%S": "%m/%d/%Y %H:%M:%S",
}
_AMBIGUOUS_PAIRS.update({v: k for k, v in list(_AMBIGUOUS_PAIRS.items())})

_NUMBER_RE = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")
_THOUSANDS_RE = re.compile(r"^[+-]?\d{1,3}(,\d{3})+(\.\d+)?$")
#: European style: "1,5", "12,75", "1.234,50" (comma as decimal separator).
_DECIMAL_COMMA_RE = re.compile(r"^[+-]?(\d{1,3}(\.\d{3})+|\d+),\d+$")
#: A comma followed by exactly three digits could be a thousands separator.
_COMMA_THREE_RE = re.compile(r"^[+-]?\d{1,3},\d{3}$")
_DATE_SHAPE_RE = re.compile(r"\d{1,4}[-/.\s]\w{1,9}[-/.\s,]+\d{1,4}")
BOOLEAN_TOKENS = {
    "true": True,
    "false": False,
    "yes": True,
    "no": False,
    "y": True,
    "n": False,
    "t": True,
    "f": False,
}


@dataclass
class DateParseInfo:
    """Result of probing a text column for dates."""

    format: str | None
    parsed_ratio: float
    valid_count: int
    invalid_count: int
    ambiguous: bool
    alternative_format: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "format": self.format,
            "parsed_ratio": self.parsed_ratio,
            "valid_count": self.valid_count,
            "invalid_count": self.invalid_count,
            "ambiguous": self.ambiguous,
            "alternative_format": self.alternative_format,
        }


@dataclass
class ColumnTypeInfo:
    """Semantic type of a column plus non-binding hints."""

    name: str
    storage_dtype: str
    semantic_type: str
    numeric_as_text: bool = False
    numeric_text_ratio: float = 0.0
    decimal_comma: bool = False
    date_info: DateParseInfo | None = None
    boolean_like_text: bool = False
    value_types: dict[str, int] = field(default_factory=dict)

    @property
    def date_candidate(self) -> bool:
        return self.date_info is not None


def is_text_like(series: pd.Series) -> bool:
    """True for object, string and categorical columns."""
    dtype = series.dtype
    return bool(
        dtype == np.dtype(object)
        or isinstance(dtype, (pd.StringDtype, pd.CategoricalDtype))
        or ptypes.is_string_dtype(dtype)
    )


#: ``pandas.api.types.infer_dtype`` results (missing values skipped) for which every
#: value has one Python type label; the per-value scan is skipped for them.
_UNIFORM_LABELS = {"string": "str", "boolean": "bool", "integer": "int", "floating": "float"}


def _uniform_label(values: pd.Series) -> str | None:
    """The single type label of an object column's values, or None if mixed/other.

    ``infer_dtype`` runs in C, so this avoids a Python-level pass over the column
    in the common case of a column holding only strings (or only numbers).
    """
    return _UNIFORM_LABELS.get(ptypes.infer_dtype(values, skipna=True))


def string_values(series: pd.Series) -> pd.Series:
    """Non-null values of a text-like column that are Python strings."""
    values = series.dropna()
    if isinstance(values.dtype, pd.CategoricalDtype):
        values = values.astype(object)
    if values.dtype == object and _uniform_label(values) != "str":
        values = values[values.map(lambda v: isinstance(v, str))]
    return values.astype(str)


def python_value_types(series: pd.Series) -> dict[str, int]:
    """Count Python types of the non-null values of an object column."""
    values = series.dropna()
    if values.dtype != object:
        return {}
    if values.empty:
        return {}
    label = _uniform_label(values)
    if label is not None:
        return {label: len(values)}
    counts = values.map(_type_label).value_counts()
    return {str(k): int(v) for k, v in counts.items()}


def _type_label(value: Any) -> str:
    if isinstance(value, (bool, np.bool_)):
        return "bool"
    if isinstance(value, (int, np.integer)):
        return "int"
    if isinstance(value, (float, np.floating)):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, (pd.Timestamp, np.datetime64)) or hasattr(value, "isoformat"):
        return "datetime"
    return type(value).__name__


def numeric_text_mask(
    values: pd.Series, *, allow_thousands: bool = True, decimal_comma: bool = False
) -> pd.Series:
    """Boolean mask of string values that look like plain numbers.

    With ``decimal_comma`` the European notation ("1.234,50") is recognised
    instead of the comma-thousands notation.
    """
    stripped = values.str.strip()
    mask = stripped.str.match(_NUMBER_RE)
    if decimal_comma:
        mask = mask | stripped.str.match(_DECIMAL_COMMA_RE)
    elif allow_thousands:
        mask = mask | stripped.str.match(_THOUSANDS_RE)
    return mask.fillna(False).astype(bool)


def detect_decimal_comma(values: pd.Series, threshold: float) -> bool:
    """True when text values are numbers written with a decimal comma.

    Conservative: at least one value must be unambiguous (a comma followed by
    other than exactly three digits, e.g. "1,5"), otherwise "1,500" could be
    one thousand five hundred.
    """
    stripped = values.str.strip()
    euro = numeric_text_mask(values, decimal_comma=True)
    if float(euro.mean()) < threshold:
        return False
    with_comma = stripped[stripped.str.contains(",", regex=False)]
    return bool((~with_comma.str.match(_COMMA_THREE_RE)).any()) if len(with_comma) else False


def probe_dates(values: pd.Series, threshold: float) -> DateParseInfo | None:
    """Try the explicit :data:`DATE_FORMATS` on string values.

    Returns ``None`` when no format reaches ``threshold``. When two formats
    that swap day and month both reach the threshold and disagree on at least
    one value, the result is flagged as ambiguous and ``format`` is ``None``.
    """
    if values.empty:
        return None
    sample = values.str.strip()
    sample = sample[sample != ""]
    if sample.empty:
        return None
    if len(sample) > 5000:
        sample = sample.sample(5000, random_state=0)
    if sample.str.contains(_DATE_SHAPE_RE, regex=True).mean() < threshold:
        return None
    scores: dict[str, float] = {}
    parsed: dict[str, pd.Series] = {}
    for fmt in DATE_FORMATS:
        result = pd.to_datetime(sample, format=fmt, errors="coerce")
        ratio = float(result.notna().mean())
        if ratio > 0:
            scores[fmt] = ratio
            parsed[fmt] = result
    if not scores:
        return None
    best = max(scores, key=lambda f: scores[f])
    if scores[best] < threshold:
        return None
    alternative = _AMBIGUOUS_PAIRS.get(best)
    ambiguous = False
    if alternative and scores.get(alternative, 0.0) >= threshold:
        both = parsed[best].notna() & parsed[alternative].notna()
        ambiguous = bool((parsed[best][both] != parsed[alternative][both]).any())
    # Re-count on the full column for the chosen format.
    full = pd.to_datetime(values.str.strip(), format=best, errors="coerce")
    valid = int(full.notna().sum())
    return DateParseInfo(
        format=None if ambiguous else best,
        parsed_ratio=valid / len(values) if len(values) else 0.0,
        valid_count=valid,
        invalid_count=int(len(values) - valid),
        ambiguous=ambiguous,
        alternative_format=alternative if ambiguous else None,
    )


def infer_column_type(
    series: pd.Series, config: BABAConfig = DEFAULT_CONFIG, name: str | None = None
) -> ColumnTypeInfo:
    """Infer the semantic type of one column without modifying it."""
    col_name = str(name if name is not None else series.name)
    info = ColumnTypeInfo(name=col_name, storage_dtype=str(series.dtype), semantic_type=OTHER)
    non_null = series.dropna()
    if non_null.empty:
        info.semantic_type = EMPTY
        return info
    dtype = series.dtype
    if ptypes.is_bool_dtype(dtype):
        info.semantic_type = BOOLEAN
        return info
    if ptypes.is_numeric_dtype(dtype) and not isinstance(dtype, pd.CategoricalDtype):
        info.semantic_type = NUMERIC
        return info
    if ptypes.is_datetime64_any_dtype(dtype):
        info.semantic_type = DATETIME
        return info
    if ptypes.is_timedelta64_dtype(dtype):
        info.semantic_type = OTHER
        return info
    if isinstance(dtype, pd.CategoricalDtype):
        info.semantic_type = CATEGORICAL
        return info
    if not is_text_like(series):
        return info

    value_types = python_value_types(series)
    info.value_types = value_types
    if value_types:
        kinds = set(value_types)
        if kinds == {"bool"}:
            info.semantic_type = BOOLEAN
            return info
        if kinds <= {"int", "float"}:
            info.semantic_type = NUMERIC
            return info
        if kinds == {"datetime"}:
            info.semantic_type = DATETIME
            return info
        if kinds != {"str"}:
            info.semantic_type = MIXED
            return info

    texts = string_values(series)
    if texts.empty:
        return info
    lowered = texts.str.strip().str.lower()
    if lowered.isin(BOOLEAN_TOKENS).all():
        info.boolean_like_text = True
    numeric_mask = numeric_text_mask(texts)
    ratio = float(numeric_mask.mean())
    info.numeric_text_ratio = ratio
    if ratio >= config.numeric_text_threshold:
        info.numeric_as_text = True
    elif detect_decimal_comma(texts, config.numeric_text_threshold):
        info.numeric_as_text = True
        info.decimal_comma = True
        info.numeric_text_ratio = float(numeric_text_mask(texts, decimal_comma=True).mean())
    else:
        info.date_info = probe_dates(texts, config.date_text_threshold)
    info.semantic_type = CATEGORICAL
    return info


def infer_types(df: pd.DataFrame, config: BABAConfig = DEFAULT_CONFIG) -> dict[str, ColumnTypeInfo]:
    """Infer semantic types for every column."""
    return {str(col): infer_column_type(df[col], config, name=str(col)) for col in df.columns}
