"""Principal component analysis for exploring many numeric columns at once.

PCA needs complete, comparable numbers: every column is standardised (mean 0, standard
deviation 1) and rows with a missing or infinite value in the chosen columns are left out
and counted. Nothing is imputed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda.correlation import numeric_frame
from baba.eda.inference import ColumnTypeInfo, infer_types
from baba.exceptions import BABAError


@dataclass
class ProjectionResult:
    """Scores, explained variance and loadings of a PCA."""

    scores: pd.DataFrame  # rows used x PC1..PCk, original row labels
    explained: list[float]  # share of the total variance per component
    loadings: pd.DataFrame  # columns x PC1..PCk
    columns: list[str]
    rows_used: int
    rows_left_out: int
    excluded: dict[str, str] = field(default_factory=dict)

    @property
    def total_explained(self) -> float:
        return float(sum(self.explained))

    def describe(self) -> str:
        text = (
            f"{len(self.explained)} component(s) keep {100 * self.total_explained:.1f}% of the "
            f"variance of {len(self.columns)} standardised columns, computed on "
            f"{self.rows_used:,} complete row(s)."
        )
        if self.rows_left_out:
            text += f" {self.rows_left_out:,} row(s) with a missing value were left out."
        return text

    def to_dict(self) -> dict[str, Any]:
        return {
            "explained": list(self.explained),
            "loadings": self.loadings.to_dict(),
            "columns": list(self.columns),
            "rows_used": self.rows_used,
            "rows_left_out": self.rows_left_out,
            "excluded": dict(self.excluded),
        }


def principal_components(
    df: pd.DataFrame,
    columns: list[str] | None = None,
    components: int = 3,
    *,
    config: BABAConfig = DEFAULT_CONFIG,
    types: dict[str, ColumnTypeInfo] | None = None,
    skip: set[str] | None = None,
) -> ProjectionResult:
    """PCA of the numeric columns (or ``columns``) through a singular value decomposition.

    ``skip`` names columns to leave out by default, such as identifiers.
    """
    types = types if types is not None else infer_types(df, config)
    numeric, excluded = numeric_frame(df, types)
    if columns:
        unusable = [c for c in columns if c not in numeric.columns]
        if unusable:
            raise BABAError(f"Not usable numeric columns: {', '.join(unusable)}.")
        numeric = numeric[columns]
    else:
        for name in sorted((skip or set()) & set(numeric.columns)):
            excluded[name] = "looks like an identifier"
            numeric = numeric.drop(columns=name)
        for name in list(numeric.columns):
            # one mostly-missing column would remove most rows from the analysis
            if 100 * numeric[name].isna().mean() >= config.high_missing_threshold:
                excluded[name] = "too many missing values"
                numeric = numeric.drop(columns=name)
    if numeric.shape[1] < 2:
        raise BABAError("PCA needs at least two usable numeric columns.")
    complete = numeric.dropna()
    spread = complete.std(ddof=1)
    constant = [str(c) for c in complete.columns if not spread[c] > 0]
    for name in constant:
        excluded[name] = "constant in the complete rows"
    complete = complete.drop(columns=constant)
    if complete.shape[1] < 2 or len(complete) < 3:
        raise BABAError(
            "PCA needs at least three rows without missing values in two or more columns."
        )
    standard = ((complete - complete.mean()) / complete.std(ddof=1)).to_numpy(dtype=float)
    left, singular, right = np.linalg.svd(standard, full_matrices=False)
    keep = min(components, singular.size)
    # A component's sign is arbitrary; make its largest loading positive (reproducible).
    signs = np.sign(right[np.arange(right.shape[0]), np.abs(right).argmax(axis=1)])
    signs[signs == 0] = 1
    names = [f"PC{i + 1}" for i in range(keep)]
    variance = singular**2
    return ProjectionResult(
        scores=pd.DataFrame(
            (left * singular * signs)[:, :keep], index=complete.index, columns=names
        ),
        explained=[float(v) for v in variance[:keep] / variance.sum()],
        loadings=pd.DataFrame(
            (right * signs[:, None])[:keep].T, index=complete.columns, columns=names
        ),
        columns=[str(c) for c in complete.columns],
        rows_used=len(complete),
        rows_left_out=len(df) - len(complete),
        excluded=excluded,
    )
