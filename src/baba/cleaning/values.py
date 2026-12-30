"""Value-level corrections that need knowledge of the data. All require explicit approval."""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

from baba._numbers import shown_value
from baba._series import is_finite
from baba.cleaning.base import (
    APPROVAL,
    OperationOutcome,
    blank_where,
    check_columns,
    column_outcome,
    has_large_integers,
    register,
    require,
    rows_removed_outcome,
    transform_strings,
)
from baba.cleaning.data_types import grouped_correctly
from baba.eda.inference import is_text_like
from baba.exceptions import CleaningError

_QUANTITY_RE = re.compile(r"^\s*([+-]?\d[\d,]*(?:\.\d+)?|[+-]?\.\d+)\s*(\D.*?)?\s*$")


def _is_number(series: pd.Series) -> bool:
    return bool(ptypes.is_numeric_dtype(series.dtype) and not ptypes.is_bool_dtype(series.dtype))


def _as_float(value: Any, what: str) -> float:
    try:
        number = float(value)
        if isinstance(value, bool) or np.isnan(number):
            raise ValueError
        return number
    except (TypeError, ValueError):
        raise CleaningError(f"{what} must be a number.") from None


def _exact(value: Any, what: str) -> float | int:
    """The number a value stands for; whole numbers are read without passing through float,
    which cannot tell neighbouring numbers above 9,007,199,254,740,992 apart."""
    if isinstance(value, (int, np.integer)) and not isinstance(value, bool):
        return int(value)
    if isinstance(value, str) and re.fullmatch(r"\s*[+-]?\d+\s*", value):
        return int(value)
    return _as_float(value, what)


def _room_for(series: pd.Series, *, fractions: bool, gaps: bool) -> pd.Series:
    """A copy whose type can hold the new values; whole numbers stay whole if they can."""
    if ptypes.is_integer_dtype(series.dtype):
        if fractions:
            require(
                not has_large_integers(series),
                f"Column {series.name!r} holds whole numbers that a decimal column would round. "
                "Nothing was changed.",
            )
            return series.astype("float64")
        if gaps:
            return series.astype("Int64")
    return series.copy()


def _replace_numbers(series: pd.Series, numbers: dict[float | int, Any]) -> pd.Series:
    hits = {old: (series == old).fillna(False).astype(bool) for old in numbers}
    used = [numbers[old] for old, hit in hits.items() if hit.any()]
    if not used:
        return series
    result = _room_for(
        series,
        fractions=any(v is not None and v != int(v) for v in used if v is None or np.isfinite(v)),
        gaps=None in used,
    )
    for old, hit in hits.items():
        if hit.any():
            result[hit] = np.nan if numbers[old] is None else numbers[old]
    return result


@register(
    "replace_values",
    category=APPROVAL,
    label="Replace values",
    description="Replace exact values with others, e.g. {'N.Y.': 'New York'} or {'0': '1'}. "
    "Works on text and on numbers; an empty replacement makes the value missing.",
    requires_columns=True,
    required_params=("mapping",),
)
def replace_values(
    df: pd.DataFrame, columns: list[str], mapping: dict[str, Any]
) -> OperationOutcome:
    require(isinstance(mapping, dict) and bool(mapping), "mapping must be a non-empty dict.")
    cols = check_columns(df, columns)
    out = df.copy()
    for col in cols:
        series = df[col]
        if _is_number(series):
            numbers = {
                _exact(k, f"{col!r} is numeric, so every value to replace"): (
                    None if v in (None, "") else _exact(v, f"{col!r}: every replacement")
                )
                for k, v in mapping.items()
            }
            out[col] = _replace_numbers(series, numbers)
        else:
            require(is_text_like(series), f"Column {col!r} holds neither text nor numbers.")
            texts = {str(k): (np.nan if v in (None, "") else str(v)) for k, v in mapping.items()}
            out[col] = transform_strings(series, lambda v, t=texts: t.get(v, v))  # type: ignore[misc]
    return column_outcome(df, out, cols)


@register(
    "find_replace_text",
    category=APPROVAL,
    label="Find and replace in text",
    description="Replace part of a text everywhere it occurs, literally or as a regular "
    "expression.",
    requires_columns=True,
    defaults={"replacement": "", "regex": False, "match_case": True},
    required_params=("find",),
    choices={"regex": (True, False), "match_case": (True, False)},
)
def find_replace_text(
    df: pd.DataFrame,
    columns: list[str],
    find: str,
    replacement: str = "",
    *,
    regex: bool = False,
    match_case: bool = True,
) -> OperationOutcome:
    require(isinstance(find, str) and find != "", "find must be a non-empty text.")
    replacement = str(replacement)
    try:
        pattern = re.compile(find if regex else re.escape(find), 0 if match_case else re.I)
        pattern.sub(replacement if regex else lambda _: replacement, "")
    except (re.error, IndexError) as exc:
        raise CleaningError(f"The regular expression is not valid: {exc}.") from None
    cols = check_columns(df, columns)
    out = df.copy()
    for col in cols:
        require(is_text_like(df[col]), f"Column {col!r} is not a text column.")
        if regex:
            out[col] = transform_strings(df[col], lambda v: _expand(pattern, replacement, v))
        else:
            out[col] = transform_strings(df[col], lambda v: pattern.sub(lambda _: replacement, v))
    return column_outcome(df, out, cols)


def _expand(pattern: re.Pattern[str], replacement: str, text: str) -> str:
    try:
        return pattern.sub(replacement, text)
    except (re.error, IndexError) as exc:
        raise CleaningError(f"The replacement is not valid: {exc}.") from None


@register(
    "invalid_to_missing",
    category=APPROVAL,
    label="Invalid values to missing",
    description="Turn values outside a numeric range, or text that does not match a pattern, "
    "into missing values.",
    requires_columns=True,
    defaults={"min": None, "max": None, "pattern": None},
)
def invalid_to_missing(
    df: pd.DataFrame, columns: list[str], min: Any = None, max: Any = None, pattern: Any = None
) -> OperationOutcome:
    require(
        min is not None or max is not None or bool(pattern),
        "Set a minimum, a maximum or a pattern that valid values must match.",
    )
    cols = check_columns(df, columns)
    out = df.copy()
    regex = None
    if pattern:
        try:
            regex = re.compile(str(pattern))
        except re.error as exc:
            raise CleaningError(f"The pattern is not valid: {exc}.") from None
    for col in cols:
        series = df[col]
        if min is not None or max is not None:
            require(_is_number(series), f"Column {col!r} is not numeric; a range needs numbers.")
            values = series.astype("float64")
            bad = pd.Series(False, index=df.index)
            if min is not None:
                bad |= values < _as_float(min, "min")
            if max is not None:
                bad |= values > _as_float(max, "max")
        else:
            bad = pd.Series(False, index=df.index)
        if regex is not None:
            present = series.dropna().unique()
            bad |= series.isin([v for v in present if regex.fullmatch(shown_value(v)) is None])
        if bad.any():
            out[col] = blank_where(series, bad.astype(bool))
    return column_outcome(df, out, cols)


@register(
    "standardize_units",
    category=APPROVAL,
    label="Standardise units",
    description="Turn texts such as '1.5 kg' and '900 g' into numbers in one unit, using the "
    "conversion factors you give, e.g. {'kg': 1, 'g': 0.001}.",
    requires_columns=True,
    required_params=("factors",),
    defaults={"no_unit_factor": None, "errors": "raise"},
    choices={"errors": ("raise", "coerce")},
)
def standardize_units(
    df: pd.DataFrame,
    columns: list[str],
    factors: dict[str, Any],
    no_unit_factor: Any = None,
    errors: str = "raise",
) -> OperationOutcome:
    require(isinstance(factors, dict) and bool(factors), "factors must be a non-empty dict.")
    table = {str(k).strip(): _as_float(v, f"The factor of {k!r}") for k, v in factors.items()}
    plain = None if no_unit_factor is None else _as_float(no_unit_factor, "no_unit_factor")
    cols = check_columns(df, columns)
    out = df.copy()
    warnings: list[str] = []

    def convert(value: Any) -> float:
        if isinstance(value, str):
            match = _QUANTITY_RE.match(value)
            if match is None:
                return np.nan
            if "," in match.group(1) and not grouped_correctly(match.group(1), ","):
                return np.nan  # "1,5 kg" is not 15 kg
            number, unit = float(match.group(1).replace(",", "")), (match.group(2) or "").strip()
        elif isinstance(value, (int, float, np.integer, np.floating)):
            number, unit = float(value), ""
        else:
            return np.nan
        factor = table.get(unit) if unit else plain
        return np.nan if factor is None else number * factor

    for col in cols:
        converted = df[col].astype(object).map(convert).astype("float64")
        failed = int((df[col].notna() & converted.isna()).sum())
        if failed and errors == "raise":
            raise CleaningError(
                f"{failed} value(s) in {col!r} have a unit without a factor or no readable "
                "number. Add the missing units, or set errors='coerce' to make them missing."
            )
        if failed:
            warnings.append(f"{col!r}: {failed} value(s) could not be converted; now missing.")
        out[col] = converted
    outcome = column_outcome(df, out, cols)
    outcome.warnings.extend(warnings)
    return outcome


@register(
    "clean_identifier",
    category=APPROVAL,
    label="Clean identifiers",
    description="Write identifiers one way: remove separators, change case and pad with "
    "leading zeros. Refused when two different identifiers would become the same.",
    requires_columns=True,
    defaults={"remove": " -", "case": "upper", "width": None},
    choices={"case": ("upper", "lower", "keep")},
)
def clean_identifier(
    df: pd.DataFrame, columns: list[str], remove: str = " -", case: str = "upper", width: Any = None
) -> OperationOutcome:
    cols = check_columns(df, columns)
    pad = 0
    if width is not None:
        pad = int(_as_float(width, "width"))
        require(0 < pad <= 64, "width must be between 1 and 64.")
    drop = str.maketrans("", "", str(remove or ""))

    def fix(text: str) -> str:
        text = text.strip().translate(drop)
        text = text.upper() if case == "upper" else text.lower() if case == "lower" else text
        return text.zfill(pad) if pad else text

    out = df.copy()
    for col in cols:
        require(is_text_like(df[col]), f"Column {col!r} is not text; identifiers must be text.")
        fixed = transform_strings(df[col], fix)
        before = df[col].dropna().map(lambda v: v.strip() if isinstance(v, str) else v).nunique()
        if fixed.nunique() < before:
            raise CleaningError(
                f"{before - fixed.nunique()} different identifier(s) in {col!r} would become "
                "the same. Nothing was changed; remove fewer characters or keep the case."
            )
        out[col] = fixed
    return column_outcome(df, out, cols)


@register(
    "parse_dates_mixed",
    category=APPROVAL,
    label="Parse dates in several formats",
    description="Convert text to dates with a list of formats tried in your order, e.g. "
    "['%Y-%m-%d', '%d/%m/%Y'].",
    requires_columns=True,
    required_params=("formats",),
    defaults={"errors": "raise"},
    choices={"errors": ("raise", "coerce")},
)
def parse_dates_mixed(
    df: pd.DataFrame, columns: list[str], formats: list[str], errors: str = "raise"
) -> OperationOutcome:
    require(
        isinstance(formats, (list, tuple))
        and bool(formats)
        and all("%" in str(f) for f in formats),
        "formats must be a list of date formats such as '%Y-%m-%d'.",
    )
    cols = check_columns(df, columns)
    out = df.copy()
    warnings: list[str] = []
    for col in cols:
        series = df[col]
        if ptypes.is_datetime64_any_dtype(series.dtype):
            continue
        text = series.astype(object).map(lambda v: v.strip() if isinstance(v, str) else v)
        pieces: list[pd.Series] = []
        used = []
        open_rows = series.notna()
        for fmt in formats:
            found = pd.to_datetime(text[open_rows], format=str(fmt), errors="coerce").dropna()
            if len(found):
                pieces.append(found)
                open_rows[found.index] = False
                used.append(f"{fmt} ({len(found)})")
        result = (
            pd.concat(pieces).reindex(series.index)
            if pieces
            else pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
        )
        failed = int((series.notna() & result.isna()).sum())
        if failed and errors == "raise":
            raise CleaningError(
                f"{failed} value(s) in {col!r} match none of the formats. Add their format, or "
                "set errors='coerce' to make them missing."
            )
        if failed:
            warnings.append(f"{col!r}: {failed} value(s) matched no format; now missing.")
        warnings.append(f"{col!r}: read with {', '.join(used) or 'no format'}.")
        out[col] = result
    outcome = column_outcome(df, out, cols)
    outcome.warnings.extend(warnings)
    return outcome


@register(
    "round_numbers",
    category=APPROVAL,
    label="Round numbers",
    description="Round numbers to a fixed number of decimal places.",
    requires_columns=True,
    required_params=("decimals",),
)
def round_numbers(df: pd.DataFrame, columns: list[str], decimals: int) -> OperationOutcome:
    places = _as_float(decimals, "decimals")
    require(places == int(places) and -12 <= places <= 12, "decimals must be a whole number.")
    cols = check_columns(df, columns)
    out = df.copy()
    for col in cols:
        require(_is_number(df[col]), f"Column {col!r} is not numeric.")
        out[col] = df[col].round(int(places))
    return column_outcome(df, out, cols)


@register(
    "impute_by_group",
    category=APPROVAL,
    label="Impute by group",
    description="Fill missing numbers with the mean or median of the rows in the same group.",
    requires_columns=True,
    required_params=("group_by",),
    defaults={"statistic": "median"},
    choices={"statistic": ("median", "mean")},
)
def impute_by_group(
    df: pd.DataFrame, columns: list[str], group_by: str, statistic: str = "median"
) -> OperationOutcome:
    cols = check_columns(df, columns)
    check_columns(df, [group_by])
    require(group_by not in cols, "The group column cannot be one of the filled columns.")
    out = df.copy()
    warnings: list[str] = []
    for col in cols:
        require(_is_number(df[col]), f"Column {col!r} is not numeric.")
        values = df[col].astype("float64")
        finite = values.where(is_finite(values))
        fill = finite.groupby(df[group_by]).transform(statistic)
        needed = values.isna()
        if not needed.any():
            continue
        found = needed & fill.notna()
        filled = _room_for(df[col], fractions=bool((fill[found] % 1 != 0).any()), gaps=False)
        filled[found] = fill[found].astype(filled.dtype)
        out[col] = filled
        left = int(out[col].isna().sum())
        if left:
            warnings.append(
                f"{col!r}: {left} value(s) stay missing because their group is unknown or has "
                "no values."
            )
    outcome = column_outcome(df, out, cols)
    outcome.warnings.extend(warnings)
    return outcome


@register(
    "drop_sparse_rows",
    category=APPROVAL,
    label="Drop sparse rows",
    description="Remove rows in which at least the given percentage of cells is missing.",
    requires_columns=False,
    defaults={"missing_percent": 50.0},
)
def drop_sparse_rows(
    df: pd.DataFrame, columns: list[str] | None = None, missing_percent: Any = 50.0
) -> OperationOutcome:
    limit = _as_float(missing_percent, "missing_percent")
    require(0 < limit <= 100, "missing_percent must be greater than 0 and at most 100.")
    cols = check_columns(df, columns) if columns else list(df.columns)
    share = df[cols].isna().mean(axis=1) * 100.0
    return rows_removed_outcome(df, df[share < limit])
