"""Pearson, Spearman and Kendall correlation between numeric columns.

Correlation measures association only; it never implies causation. Columns
that are constant or have too few finite values are excluded and listed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np
import pandas as pd

from baba._series import is_finite
from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda.inference import NUMERIC, ColumnTypeInfo, infer_types
from baba.eda.statistics import arithmetic_overflows

CorrelationMethod = Literal["pearson", "spearman", "kendall"]
CORRELATION_METHODS: tuple[str, ...] = ("pearson", "spearman", "kendall")
CAUSATION_NOTE = (
    "Correlation describes association between two columns. It does not show that "
    "one causes the other."
)
METHOD_NOTES = {
    "pearson": "Pearson measures linear association and is sensitive to outliers.",
    "spearman": "Spearman measures monotonic association using ranks.",
    "kendall": "Kendall's tau-b measures how often two columns order pairs of rows the same way; "
    "it copes well with ties and small samples and is usually smaller than Spearman's.",
}
PAIRWISE_NOTE = "Computed on pairwise-complete observations (missing values skipped)."
#: Notes that explain a method; every other note is about the data at hand.
EXPLANATIONS = frozenset({CAUSATION_NOTE, PAIRWISE_NOTE, *METHOD_NOTES.values()})


@dataclass
class CorrelationResult:
    method: str
    matrix: pd.DataFrame
    strong_pairs: list[tuple[str, str, float]]
    excluded: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    #: Number of rows where both columns of each pair have a finite value.
    pair_counts: pd.DataFrame | None = None

    def pairs_frame(self) -> pd.DataFrame:
        """Every column pair once, strongest first, with direction and observations."""
        columns = ["column_a", "column_b", "r", "direction", "observations"]
        rows = []
        names = list(self.matrix.columns)
        values = self.matrix.to_numpy(dtype=float)
        counts = None if self.pair_counts is None else self.pair_counts.to_numpy()
        for i, a in enumerate(names):
            for j in range(i + 1, len(names)):
                r = values[i, j]
                if np.isfinite(r):
                    direction = "positive" if r > 0 else "negative" if r < 0 else "none"
                    n = None if counts is None else int(counts[i, j])
                    rows.append((a, names[j], float(r), direction, n))
        rows.sort(key=lambda row: -abs(row[2]))
        return pd.DataFrame(rows, columns=columns)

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
        values = values.where(is_finite(values))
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
    if method not in CORRELATION_METHODS:
        raise ValueError("method must be 'pearson', 'spearman' or 'kendall'")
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
    present = numeric.notna().to_numpy(dtype=np.int64)
    counts = pd.DataFrame(present.T @ present, index=numeric.columns, columns=numeric.columns)
    if method == "kendall":
        sampled = len(numeric) > config.kendall_max_rows
        used = (
            numeric.sample(config.kendall_max_rows, random_state=config.random_seed)
            if sampled
            else numeric
        )
        matrix = kendall_matrix(used, config.min_obs_correlation)
        if sampled:
            notes.append(
                f"Estimated on a random sample of {config.kendall_max_rows:,} rows, because "
                "Kendall's tau compares every pair of rows."
            )
    else:
        matrix = numeric.corr(method=method, min_periods=config.min_obs_correlation)
    notes.append(METHOD_NOTES[method])
    if numeric.isna().any().any():
        notes.append(PAIRWISE_NOTE)
    cols = list(matrix.columns)
    values = matrix.to_numpy(dtype=float)
    strong = np.triu(np.abs(np.nan_to_num(values)) >= config.strong_correlation, k=1)
    pairs = [(cols[i], cols[j], float(values[i, j])) for i, j in np.argwhere(strong)]
    pairs.sort(key=lambda t: abs(t[2]), reverse=True)
    return CorrelationResult(method, matrix, pairs, excluded, notes, counts)


def kendall_matrix(frame: pd.DataFrame, min_periods: int = 3) -> pd.DataFrame:
    """Kendall's tau-b for every pair of columns, on pairwise-complete rows.

    Same definition as ``scipy.stats.kendalltau`` (which Baba does not depend on):
    ``(concordant - discordant) / sqrt(pairs not tied in x * pairs not tied in y)``.
    """
    values = frame.to_numpy(dtype=float)
    n, k = values.shape
    score = np.zeros((k, k))
    untied = np.zeros((k, k))
    present = np.isfinite(values)
    firsts, seconds = np.triu_indices(n, 1)
    step = max(1, 4_000_000 // max(k, 1))
    for start in range(0, firsts.size, step):
        i, j = firsts[start : start + step], seconds[start : start + step]
        # sign of every row difference; pairs with a missing value count as nothing
        both = (present[i] & present[j]).astype(np.float32)
        sign = np.where(both > 0, np.sign(values[i] - values[j]), 0.0).astype(np.float32)
        score += sign.T @ sign
        untied += np.abs(sign).T @ both
    with np.errstate(divide="ignore", invalid="ignore"):
        tau = score / np.sqrt(untied * untied.T)
    enough = present.astype(np.int64).T @ present.astype(np.int64) >= min_periods
    tau = np.where(enough, np.clip(tau, -1.0, 1.0), np.nan)
    return pd.DataFrame(tau, index=frame.columns, columns=frame.columns)
