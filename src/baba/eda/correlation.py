"""Pearson and Spearman correlation between numeric columns.

Correlation measures association only; it never implies causation. Columns
that are constant or have too few finite values are excluded and listed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np
import pandas as pd

from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda.inference import NUMERIC, ColumnTypeInfo, infer_types
from baba.eda.statistics import arithmetic_overflows

CorrelationMethod = Literal["pearson", "spearman"]
CAUSATION_NOTE = (
    "Correlation describes association between two columns. It does not show that "
    "one causes the other."
)


@dataclass
class CorrelationResult:
    method: str
    matrix: pd.DataFrame
    strong_pairs: list[tuple[str, str, float]]
    excluded: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "matrix": self.matrix.round(6)
            .astype(object)
            .where(self.matrix.notna(), None)
            .to_dict(),
            "strong_pairs": [
                {"column_a": a, "column_b": b, "correlation": r} for a, b, r in self.strong_pairs
            ],
            "excluded": dict(self.excluded),
            "notes": list(self.notes),
        }


def numeric_frame(
    df: pd.DataFrame, types: dict[str, ColumnTypeInfo]
) -> tuple[pd.DataFrame, dict[str, str]]:
    """Finite float view of the numeric columns, plus excluded columns and reasons."""
    excluded: dict[str, str] = {}
    data: dict[str, pd.Series] = {}
    for name, info in types.items():
        if info.semantic_type != NUMERIC:
            continue
        values = pd.to_numeric(df[name], errors="coerce").astype("float64")
        values = values.where(np.isfinite(values))
        if values.nunique(dropna=True) <= 1:
            excluded[name] = "constant or no finite values"
            continue
        if arithmetic_overflows(values.dropna().to_numpy(dtype=float)):
            excluded[name] = "values too large in magnitude for 64-bit arithmetic"
            continue
        data[name] = values
    return pd.DataFrame(data, index=df.index), excluded


def correlation_analysis(
    df: pd.DataFrame,
    method: CorrelationMethod = "pearson",
    config: BABAConfig = DEFAULT_CONFIG,
    types: dict[str, ColumnTypeInfo] | None = None,
) -> CorrelationResult:
    """Pairwise-complete correlation matrix of compatible numeric columns."""
    if method not in ("pearson", "spearman"):
        raise ValueError("method must be 'pearson' or 'spearman'")
    types = types if types is not None else infer_types(df, config)
    numeric, excluded = numeric_frame(df, types)
    notes = [CAUSATION_NOTE]
    for name in list(numeric.columns):
        if numeric[name].notna().sum() < config.min_obs_correlation:
            excluded[name] = f"fewer than {config.min_obs_correlation} finite values"
            numeric = numeric.drop(columns=name)
    if numeric.shape[1] < 2:
        notes.append("At least two usable numeric columns are needed for correlation.")
        return CorrelationResult(method, pd.DataFrame(), [], excluded, notes)
    matrix = numeric.corr(method=method, min_periods=config.min_obs_correlation)
    if method == "pearson":
        notes.append("Pearson measures linear association and is sensitive to outliers.")
    else:
        notes.append("Spearman measures monotonic association using ranks.")
    if numeric.isna().any().any():
        notes.append("Computed on pairwise-complete observations (missing values skipped).")
    pairs: list[tuple[str, str, float]] = []
    cols = list(matrix.columns)
    for i, a in enumerate(cols):
        for b in cols[i + 1 :]:
            value = matrix.loc[a, b]
            if pd.notna(value) and abs(value) >= config.strong_correlation:
                pairs.append((a, b, float(value)))
    pairs.sort(key=lambda t: abs(t[2]), reverse=True)
    return CorrelationResult(method, matrix, pairs, excluded, notes)
