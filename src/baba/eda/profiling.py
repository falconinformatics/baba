"""Column-level profiling."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from baba._numbers import plain_float
from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda.inference import (
    BOOLEAN,
    CATEGORICAL,
    DATETIME,
    MIXED,
    NUMERIC,
    ColumnTypeInfo,
    infer_types,
    string_values,
)
from baba.eda.statistics import (
    CategoricalStats,
    DatetimeStats,
    NumericStats,
    categorical_statistics,
    datetime_statistics,
    numeric_statistics,
    safe_value_counts,
)

_ID_NAME_RE = re.compile(r"(^id$|_id$|^id_|uuid|guid|(^|_)key$|(^|_)code$|(^|_)(no|number)$)", re.I)
_MAX_REPR_LEN = 50


def _short(value: Any) -> str:
    # floats as plain decimals (0.0000001, not 1e-07), exactly as stored
    text = plain_float(value) if isinstance(value, (float, np.floating)) else str(value)
    return text if len(text) <= _MAX_REPR_LEN else text[: _MAX_REPR_LEN - 1] + "…"


@dataclass
class ColumnProfile:
    """Profile of one column. Type-specific sections are ``None`` when not applicable."""

    name: str
    semantic_type: str
    storage_dtype: str
    count: int
    non_null: int
    missing: int
    missing_percent: float
    distinct: int
    unique: int
    mode: str | None
    mode_frequency: int | None
    representative_values: list[str]
    is_constant: bool
    is_potential_identifier: bool
    numeric: NumericStats | None = None
    categorical: CategoricalStats | None = None
    datetime: DatetimeStats | None = None
    boolean: dict[str, int] | None = None
    numeric_as_text: bool = False
    date_candidate: bool = False
    date_format: str | None = None
    date_ambiguous: bool = False
    value_types: dict[str, int] = field(default_factory=dict)
    flags: list[str] = field(default_factory=list)

    @property
    def distinct_percent(self) -> float:
        return 100.0 * self.distinct / self.non_null if self.non_null else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "semantic_type": self.semantic_type,
            "storage_dtype": self.storage_dtype,
            "count": self.count,
            "non_null": self.non_null,
            "missing": self.missing,
            "missing_percent": self.missing_percent,
            "distinct": self.distinct,
            "distinct_percent": self.distinct_percent,
            "unique": self.unique,
            "mode": self.mode,
            "mode_frequency": self.mode_frequency,
            "representative_values": list(self.representative_values),
            "is_constant": self.is_constant,
            "is_potential_identifier": self.is_potential_identifier,
            "numeric": self.numeric.to_dict() if self.numeric else None,
            "categorical": self.categorical.to_dict() if self.categorical else None,
            "datetime": self.datetime.to_dict() if self.datetime else None,
            "boolean": dict(self.boolean) if self.boolean else None,
            "numeric_as_text": self.numeric_as_text,
            "date_candidate": self.date_candidate,
            "date_format": self.date_format,
            "date_ambiguous": self.date_ambiguous,
            "value_types": dict(self.value_types),
            "flags": list(self.flags),
        }


@dataclass
class DatasetProfile:
    """Profiles for every column, in dataset order."""

    columns: dict[str, ColumnProfile]

    def __getitem__(self, name: str) -> ColumnProfile:
        return self.columns[name]

    def __iter__(self) -> Iterator[ColumnProfile]:
        return iter(self.columns.values())

    def __len__(self) -> int:
        return len(self.columns)

    def by_type(self, semantic_type: str) -> list[ColumnProfile]:
        return [p for p in self.columns.values() if p.semantic_type == semantic_type]

    def to_dict(self) -> dict[str, Any]:
        return {name: profile.to_dict() for name, profile in self.columns.items()}

    def to_frame(self) -> pd.DataFrame:
        """One row per column with the most important profile metrics."""
        records = []
        for p in self.columns.values():
            n = p.numeric
            records.append(
                {
                    "column": p.name,
                    "type": p.semantic_type,
                    "dtype": p.storage_dtype,
                    "non_null": p.non_null,
                    "missing": p.missing,
                    "missing_%": round(p.missing_percent, 2),
                    "distinct": p.distinct,
                    "unique": p.unique,
                    "mode": p.mode,
                    "mean": n.mean if n else None,
                    "std": n.std if n else None,
                    "min": n.min if n else None,
                    "median": n.median if n else None,
                    "max": n.max if n else None,
                    "skewness": n.skewness if n else None,
                    "flags": ", ".join(p.flags),
                }
            )
        return pd.DataFrame.from_records(records)


def profile_column(
    series: pd.Series,
    type_info: ColumnTypeInfo,
    config: BABAConfig = DEFAULT_CONFIG,
) -> ColumnProfile:
    """Profile one column according to its semantic type."""
    count = len(series)
    counts = safe_value_counts(series)
    non_null = int(counts.sum())
    missing = count - non_null
    distinct = len(counts)
    unique = int((counts == 1).sum())
    top_count = int(counts.iloc[0]) if distinct else None
    mode = _short(counts.index[0]) if distinct and top_count and top_count > 1 else None
    if distinct == 1:
        mode = _short(counts.index[0])
    profile = ColumnProfile(
        name=type_info.name,
        semantic_type=type_info.semantic_type,
        storage_dtype=type_info.storage_dtype,
        count=count,
        non_null=non_null,
        missing=missing,
        missing_percent=100.0 * missing / count if count else 0.0,
        distinct=distinct,
        unique=unique,
        mode=mode,
        mode_frequency=top_count if mode is not None else None,
        representative_values=[_short(v) for v in counts.index[:5]],
        is_constant=distinct == 1,
        is_potential_identifier=False,
        numeric_as_text=type_info.numeric_as_text,
        value_types=dict(type_info.value_types),
    )
    if type_info.date_info is not None:
        profile.date_candidate = True
        profile.date_format = type_info.date_info.format
        profile.date_ambiguous = type_info.date_info.ambiguous

    semantic = type_info.semantic_type
    if semantic == NUMERIC:
        numeric_series = (
            series if series.dtype != object else pd.to_numeric(series, errors="coerce")
        )
        profile.numeric = numeric_statistics(numeric_series, config)
    elif semantic == BOOLEAN:
        truthy = series.dropna().astype(bool)
        profile.boolean = {"true": int(truthy.sum()), "false": int((~truthy).sum())}
    elif semantic == DATETIME:
        profile.datetime = datetime_statistics(series)
    if semantic in (CATEGORICAL, MIXED, BOOLEAN):
        profile.categorical = categorical_statistics(series, config, value_counts=counts)
    if profile.date_candidate:
        profile.datetime = datetime_statistics(
            series, fmt=profile.date_format, ambiguous=profile.date_ambiguous
        )

    profile.is_potential_identifier = _looks_like_identifier(series, profile, config)
    profile.flags = _flags(profile, config)
    return profile


def _looks_like_identifier(series: pd.Series, p: ColumnProfile, config: BABAConfig) -> bool:
    if p.non_null < config.identifier_min_rows or p.semantic_type not in (NUMERIC, CATEGORICAL):
        return False
    if p.semantic_type == NUMERIC:
        values = pd.to_numeric(series.dropna(), errors="coerce").to_numpy(dtype=float)
        if not np.all(np.isfinite(values)) or not np.all(np.mod(values, 1) == 0):
            return False  # continuous measurements are naturally unique
    else:
        texts = string_values(series)
        if not texts.empty and texts.str.len().mean() > 40:
            return False  # free text, not a key
    all_unique = p.distinct == p.non_null
    name_hint = bool(_ID_NAME_RE.search(p.name))
    if all_unique and p.missing_percent < 5.0:
        return True
    return name_hint and p.distinct_percent >= 95.0


def _flags(p: ColumnProfile, config: BABAConfig) -> list[str]:
    flags: list[str] = []
    if p.semantic_type == "empty":
        flags.append("empty")
    if p.is_constant:
        flags.append("constant")
    if p.is_potential_identifier:
        flags.append("potential identifier")
    if p.missing_percent >= config.high_missing_threshold:
        flags.append("high missingness")
    if p.numeric_as_text:
        flags.append("numeric stored as text")
    if p.date_candidate:
        flags.append("ambiguous dates" if p.date_ambiguous else "dates stored as text")
    if p.semantic_type == MIXED:
        flags.append("mixed types")
    if p.categorical and p.categorical.high_cardinality and not p.is_potential_identifier:
        flags.append("high cardinality")
    if p.numeric and p.numeric.infinite_count:
        flags.append("infinite values")
    return flags


def profile_dataset(
    df: pd.DataFrame,
    config: BABAConfig = DEFAULT_CONFIG,
    types: dict[str, ColumnTypeInfo] | None = None,
) -> DatasetProfile:
    """Profile every column of ``df``."""
    types = types if types is not None else infer_types(df, config)
    return DatasetProfile(
        columns={str(col): profile_column(df[col], types[str(col)], config) for col in df.columns}
    )
