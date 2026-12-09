"""Dataset state: protected original, working copy, metadata and helpers."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

import pandas as pd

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


def search_rows(df: pd.DataFrame, query: str, column: str | None = None) -> pd.DataFrame:
    """Rows where ``query`` occurs (case-insensitive substring) in a column or any column."""
    if not query:
        return df
    columns = [column] if column else list(df.columns)
    mask = pd.Series(False, index=df.index)
    needle = query.casefold()
    for col in columns:
        mask |= (
            df[col].astype(str).str.casefold().str.contains(needle, regex=False, na=False)
            & df[col].notna()
        )
    return df[mask]


def page(df: pd.DataFrame, number: int, size: int) -> pd.DataFrame:
    """Rows of page ``number`` (0-based) of ``size`` rows."""
    start = max(number, 0) * size
    return df.iloc[start : start + size]
