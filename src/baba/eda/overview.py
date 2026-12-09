"""Dataset-level overview metrics."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Any

import pandas as pd

from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda.inference import (
    BOOLEAN,
    CATEGORICAL,
    DATETIME,
    EMPTY,
    MIXED,
    NUMERIC,
    OTHER,
    ColumnTypeInfo,
    infer_types,
)


def duplicate_mask(df: pd.DataFrame, subset: list[str] | None = None) -> pd.Series:
    """Rows that exactly repeat an earlier row (first occurrence is not marked)."""
    try:
        return df.duplicated(subset=subset, keep="first")
    except TypeError:  # unhashable cells such as lists
        frame = df if subset is None else df[subset]
        return frame.astype(str).where(frame.notna(), None).duplicated(keep="first")


def empty_row_mask(df: pd.DataFrame) -> pd.Series:
    return df.isna().all(axis=1)


def empty_columns(df: pd.DataFrame) -> list[str]:
    return [str(c) for c in df.columns[df.isna().all(axis=0)]]


@dataclass
class DatasetOverview:
    """Shape, composition and completeness of a dataset."""

    rows: int
    columns: int
    type_counts: dict[str, int]
    column_types: dict[str, str]
    storage_dtypes: dict[str, str]
    missing_cells: int
    missing_percent: float
    complete_rows: int
    duplicate_rows: int
    duplicate_percent: float
    empty_rows: int
    empty_columns: list[str]
    memory_bytes: int
    quality_indicators: list[str] = field(default_factory=list)

    @property
    def total_cells(self) -> int:
        return self.rows * self.columns

    @property
    def completeness_percent(self) -> float:
        return 100.0 - self.missing_percent

    @property
    def numeric_columns(self) -> int:
        return self.type_counts.get(NUMERIC, 0)

    @property
    def categorical_columns(self) -> int:
        return self.type_counts.get(CATEGORICAL, 0)

    @property
    def boolean_columns(self) -> int:
        return self.type_counts.get(BOOLEAN, 0)

    @property
    def datetime_columns(self) -> int:
        return self.type_counts.get(DATETIME, 0)

    @property
    def other_columns(self) -> int:
        return sum(self.type_counts.get(t, 0) for t in (MIXED, EMPTY, OTHER))

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["total_cells"] = self.total_cells
        data["completeness_percent"] = self.completeness_percent
        return data

    def summary_frame(self) -> pd.DataFrame:
        """Key metrics as a two-column table."""
        rows = [
            ("Rows", self.rows),
            ("Columns", self.columns),
            ("Numerical columns", self.numeric_columns),
            ("Categorical columns", self.categorical_columns),
            ("Boolean columns", self.boolean_columns),
            ("Date/time columns", self.datetime_columns),
            ("Other / mixed / empty columns", self.other_columns),
            ("Missing cells", self.missing_cells),
            ("Missing (%)", round(self.missing_percent, 2)),
            ("Completeness (%)", round(self.completeness_percent, 2)),
            ("Complete rows", self.complete_rows),
            ("Duplicate rows", self.duplicate_rows),
            ("Empty rows", self.empty_rows),
            ("Empty columns", len(self.empty_columns)),
            ("Memory usage", format_bytes(self.memory_bytes)),
        ]
        return pd.DataFrame(rows, columns=["metric", "value"])


def format_bytes(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def dataset_overview(
    df: pd.DataFrame,
    config: BABAConfig = DEFAULT_CONFIG,
    types: dict[str, ColumnTypeInfo] | None = None,
) -> DatasetOverview:
    """Compute the dataset overview in a single pass over the null mask."""
    types = types if types is not None else infer_types(df, config)
    rows, cols = df.shape
    null_mask = df.isna()
    missing_cells = int(null_mask.to_numpy().sum())
    total = rows * cols
    duplicates = int(duplicate_mask(df).sum()) if rows else 0
    empty_rows = int(null_mask.all(axis=1).sum()) if cols else 0
    empty_cols = [str(c) for c in df.columns[null_mask.all(axis=0)]] if rows else []
    complete_rows = int((~null_mask.any(axis=1)).sum()) if cols else rows
    counts = Counter(info.semantic_type for info in types.values())
    overview = DatasetOverview(
        rows=rows,
        columns=cols,
        type_counts={
            t: counts.get(t, 0)
            for t in (NUMERIC, CATEGORICAL, BOOLEAN, DATETIME, MIXED, EMPTY, OTHER)
        },
        column_types={name: info.semantic_type for name, info in types.items()},
        storage_dtypes={name: info.storage_dtype for name, info in types.items()},
        missing_cells=missing_cells,
        missing_percent=100.0 * missing_cells / total if total else 0.0,
        complete_rows=complete_rows,
        duplicate_rows=duplicates,
        duplicate_percent=100.0 * duplicates / rows if rows else 0.0,
        empty_rows=empty_rows,
        empty_columns=empty_cols,
        memory_bytes=int(df.memory_usage(deep=True).sum()),
    )
    overview.quality_indicators = _indicators(overview)
    return overview


def _indicators(o: DatasetOverview) -> list[str]:
    notes: list[str] = []
    if o.missing_cells == 0:
        notes.append("No missing values.")
    else:
        notes.append(f"{o.missing_percent:.1f}% of cells are missing.")
    if o.duplicate_rows:
        notes.append(f"{o.duplicate_rows} exact duplicate row(s).")
    if o.empty_rows:
        notes.append(f"{o.empty_rows} fully empty row(s).")
    if o.empty_columns:
        notes.append(f"{len(o.empty_columns)} fully empty column(s).")
    if o.type_counts.get(MIXED):
        notes.append(f"{o.type_counts[MIXED]} column(s) with mixed value types.")
    return notes
