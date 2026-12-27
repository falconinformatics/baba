"""Dataset state: protected original, working copy, metadata and helpers."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

from baba._dates import typed_date
from baba._numbers import shown_value
from baba.exceptions import BABAError, ColumnNotFoundError
from baba.io.reader import SourceInfo


def fingerprint(df: pd.DataFrame) -> str:
    """Content hash of a DataFrame (values, index, column names and dtypes)."""
    digest = hashlib.sha256()
    digest.update(repr([(str(c), str(t)) for c, t in df.dtypes.items()]).encode())
    try:
        hashed = pd.util.hash_pandas_object(df, index=True)
    except TypeError:
        hashed = pd.util.hash_pandas_object(df.astype(str), index=True)
    digest.update(hashed.to_numpy().tobytes())
    return digest.hexdigest()


@dataclass
class DatasetState:
    """Holds the original data (never modified) and the current working data."""

    original: pd.DataFrame
    working: pd.DataFrame
    source: SourceInfo
    original_fingerprint: str
    version: int = 0

    @classmethod
    def create(cls, data: pd.DataFrame, source: SourceInfo) -> DatasetState:
        return cls(
            original=data,
            working=data.copy(deep=True),
            source=source,
            original_fingerprint=fingerprint(data),
        )

    def original_intact(self) -> bool:
        return fingerprint(self.original) == self.original_fingerprint

    def replace_working(self, data: pd.DataFrame) -> None:
        self.working = data
        self.version += 1

    def reset(self) -> None:
        self.working = self.original.copy(deep=True)
        self.version += 1

    def metadata(self) -> dict[str, Any]:
        return {
            **self.source.to_dict(),
            "original_shape": list(self.original.shape),
            "working_shape": list(self.working.shape),
            "version": self.version,
        }


def search_rows(
    df: pd.DataFrame, query: str, column: str | Sequence[str] | None = None
) -> pd.DataFrame:
    """Rows where ``query`` occurs (case-insensitive substring) in a column, in one of
    several columns, or in any column."""
    if not query:
        return df
    columns = [column] if isinstance(column, str) and column else list(column or df.columns)
    mask = pd.Series(False, index=df.index)
    needle = query.casefold()
    for col in columns:
        found = _shown(df[col].dropna()).str.casefold().str.contains(needle, regex=False)
        present = df[col].notna().to_numpy()
        hits = np.zeros(len(df), dtype=bool)
        hits[present] = found.to_numpy(dtype=bool)
        mask |= hits
    return df[mask]


def _shown(present: pd.Series) -> pd.Series:
    """Values as tables show them: a search or filter finds what can be read on screen."""
    if ptypes.is_float_dtype(present.dtype):
        text = present.astype(str).str.removesuffix(".0")
        exponent = text.str.contains("e", regex=False).astype(bool)
        return text.where(~exponent, present.map(shown_value)) if exponent.any() else text
    if ptypes.is_object_dtype(present.dtype):
        return present.map(shown_value)
    return present.astype(str)


def _typed_number(text: str) -> float | int | None:
    try:
        return int(text) if text.strip().lstrip("+-").isdigit() else float(text)
    except ValueError:
        return None


def _numbers_in_text(present: pd.Series) -> pd.Series | None:
    """Text values as numbers (``1,250.5`` included), or ``None`` when one is no number."""
    from baba.cleaning.data_types import grouped_correctly  # noqa: PLC0415 (circular import)

    text = present.astype(str).str.strip()
    grouped = text.str.contains(",", regex=False).astype(bool)
    if grouped.any() and all(grouped_correctly(v, ",") for v in text[grouped]):
        text = text.str.replace(",", "", regex=False)
    numbers = pd.to_numeric(text, errors="coerce")
    return None if numbers.isna().any() else numbers


def page(df: pd.DataFrame, number: int, size: int) -> pd.DataFrame:
    """Rows of page ``number`` (0-based) of ``size`` rows."""
    start = max(number, 0) * size
    return df.iloc[start : start + size]


#: Filter operators and whether they need a value.
FILTER_OPERATORS: dict[str, bool] = {
    "equals": True,
    "does not equal": True,
    "contains": True,
    "does not contain": True,
    "starts with": True,
    "ends with": True,
    "greater than": True,
    "at least": True,
    "less than": True,
    "at most": True,
    "is exactly": True,
    "is not exactly": True,
    "is missing": False,
    "is not missing": False,
}
_ORDERED = {"greater than": "gt", "at least": "ge", "less than": "lt", "at most": "le"}


@dataclass(frozen=True)
class RowFilter:
    """One condition on a column, e.g. ``RowFilter("age", "at least", "18")``.

    Comparisons follow the column: numbers as numbers (also when they are stored as text),
    dates as dates, anything else as text as it is shown. A date without a time means the
    whole day, except for ``is exactly``. Rows with a missing value match only
    ``is missing`` (and the negated operators).
    """

    column: str
    operator: str
    value: str = ""

    def describe(self) -> str:
        shown = f" {self.value}" if FILTER_OPERATORS.get(self.operator) else ""
        return f"{self.column} {self.operator}{shown}"

    def mask(self, df: pd.DataFrame) -> pd.Series:
        if self.column not in df.columns:
            raise ColumnNotFoundError([self.column])
        if self.operator not in FILTER_OPERATORS:
            raise BABAError(f"Unknown filter {self.operator!r}.")
        series = df[self.column]
        if self.operator == "is missing":
            return series.isna()
        if self.operator == "is not missing":
            return series.notna()
        positive = {
            "does not equal": "equals",
            "does not contain": "contains",
            "is not exactly": "is exactly",
        }
        negated = self.operator in positive
        operator = positive.get(self.operator, self.operator)
        found = self._positive(series, operator)
        return ~found if negated else found

    def _positive(self, series: pd.Series, operator: str) -> pd.Series:
        text = str(self.value)
        if operator in ("equals", "is exactly", *_ORDERED):
            method = _ORDERED.get(operator, "eq")
            if ptypes.is_numeric_dtype(series.dtype) and not ptypes.is_bool_dtype(series.dtype):
                limit = _typed_number(text)
                if limit is None:
                    raise BABAError(f"{self.column!r} is numeric: enter a number.")
                hit = getattr(series, method)(limit)
            elif ptypes.is_datetime64_any_dtype(series.dtype):
                try:
                    first, after = typed_date(text)
                except (TypeError, ValueError):
                    raise BABAError(
                        f"{self.column!r} holds dates: enter one such as 2024-01-31."
                    ) from None
                dates = series.dt.tz_localize(None) if series.dt.tz is not None else series
                if operator == "equals" and after > first:
                    hit = (dates >= first) & (dates < after)
                elif operator == "greater than" and after > first:
                    hit = dates >= after
                elif operator == "at most" and after > first:
                    hit = dates < after
                else:
                    hit = getattr(dates, method)(first)
            elif operator == "equals":  # "is exactly" also compares upper and lower case
                hit = _shown(series.dropna()).str.casefold() == text.casefold()
            elif operator == "is exactly":
                hit = series.dropna().astype(str) == text
            else:
                hit = self._ordered_text(series.dropna(), text, method)
        else:
            present = _shown(series.dropna()).str.casefold()
            needle = text.casefold()
            if operator == "contains":
                hit = present.str.contains(needle, regex=False)
            else:
                hit = (
                    present.str.startswith(needle)
                    if operator == "starts with"
                    else present.str.endswith(needle)
                )
        return hit.reindex(series.index, fill_value=False).fillna(False).astype(bool)

    def _ordered_text(self, present: pd.Series, text: str, method: str) -> pd.Series:
        """Larger or smaller in a column stored as text. As text "9" comes after "1000", so
        numbers are compared as numbers, or not at all."""
        limit = _typed_number(text)
        if limit is not None:
            numbers = _numbers_in_text(present)
            if numbers is None:
                raise BABAError(
                    f"{self.column!r} holds text that is not only numbers, so it cannot be "
                    f"compared with {text.strip()}. Convert it on the Cleaning page first."
                )
            return getattr(numbers, method)(limit)
        if re.fullmatch(r"\s*\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\s*", text):
            raise BABAError(
                f"{self.column!r} holds text, so dates cannot be compared in it. Convert it to "
                "dates on the Cleaning page first."
            )
        return getattr(present.astype(str), method)(text)


def filter_rows(df: pd.DataFrame, filters: Iterable[RowFilter]) -> pd.DataFrame:
    """Rows that satisfy every filter."""
    mask = None
    for item in filters:
        mask = item.mask(df) if mask is None else mask & item.mask(df)
    return df if mask is None else df[mask]


def sort_rows(df: pd.DataFrame, column: str, *, ascending: bool = True) -> pd.DataFrame:
    """Rows ordered by a column (stable; missing values last). Labels are kept."""
    if column not in df.columns:
        raise ColumnNotFoundError([column])
    try:
        return df.sort_values(column, ascending=ascending, kind="stable")
    except TypeError:  # mixed value types cannot be compared: order them as text
        return df.sort_values(
            column,
            ascending=ascending,
            kind="stable",
            key=lambda s: s.map(lambda v: v if pd.isna(v) else str(v)),
        )
