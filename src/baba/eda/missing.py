"""Missing-value analysis.

Missing values are described, not judged: recommendations are suggestions
with their reasoning, and a missing value is never assumed to be an error.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda.inference import BOOLEAN, CATEGORICAL, DATETIME, EMPTY, MIXED, NUMERIC
from baba.eda.profiling import ColumnProfile, DatasetProfile


@dataclass
class ColumnMissing:
    column: str
    semantic_type: str
    missing: int
    missing_percent: float
    non_null: int
    suggestion: str
    suggested_operation: str | None

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


@dataclass
class MissingPattern:
    """Columns whose values are missing in exactly the same rows."""

    columns: list[str]
    rows_affected: int

    def to_dict(self) -> dict[str, Any]:
        return {"columns": list(self.columns), "rows_affected": self.rows_affected}


@dataclass
class MissingValueReport:
    total_missing: int
    missing_percent: float
    affected_columns: int
    rows_with_missing: int
    complete_rows: int
    columns: list[ColumnMissing]
    patterns: list[MissingPattern] = field(default_factory=list)
    correlated_pairs: list[tuple[str, str, float]] = field(default_factory=list)
    distribution: dict[str, int] = field(default_factory=dict)

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame.from_records([c.to_dict() for c in self.columns])

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_missing": self.total_missing,
            "missing_percent": self.missing_percent,
            "affected_columns": self.affected_columns,
            "rows_with_missing": self.rows_with_missing,
            "complete_rows": self.complete_rows,
            "columns": [c.to_dict() for c in self.columns],
            "patterns": [p.to_dict() for p in self.patterns],
            "correlated_pairs": [
                {"column_a": a, "column_b": b, "correlation": r}
                for a, b, r in self.correlated_pairs
            ],
            "distribution": dict(self.distribution),
        }


#: Lower edge of the "moderate" band; below it a column has only a little missing.
LOW_MISSING_PERCENT = 5.0


def _pct_label(value: float) -> str:
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text or "0"


def missing_distribution(percents: list[float], config: BABAConfig) -> dict[str, int]:
    """Count columns per missing-value band, using the configured thresholds.

    Bands: none, under 5%, up to ``moderate_missing_threshold``, up to
    ``high_missing_threshold`` and at or above it. A column at exactly a threshold
    belongs to the higher band, matching the ``>=`` used by the suggestions and quality
    checks. The defaults give the labels ``0%``, ``0-5%``, ``5-30%``, ``30-50%`` and
    ``>=50%``.
    """
    moderate = config.moderate_missing_threshold
    high = config.high_missing_threshold
    low = min(LOW_MISSING_PERCENT, moderate)
    bands = [
        ("0%", None),
        (f"0-{_pct_label(low)}%", low),
        (f"{_pct_label(low)}-{_pct_label(moderate)}%", moderate),
        (f"{_pct_label(moderate)}-{_pct_label(high)}%", high),
    ]
    distribution = {label: 0 for label, _ in bands}
    top = f">={_pct_label(high)}%"
    distribution[top] = 0
    for pct in percents:
        if pct == 0:
            distribution["0%"] += 1
            continue
        for label, upper in bands[1:]:
            if upper is not None and pct < upper:
                distribution[label] += 1
                break
        else:
            distribution[top] += 1
    return distribution


def suggest_missing_treatment(
    profile: ColumnProfile, config: BABAConfig = DEFAULT_CONFIG
) -> tuple[str, str | None]:
    """Return a human-readable suggestion and an optional operation name."""
    pct = profile.missing_percent
    if profile.semantic_type == EMPTY:
        return "Column is entirely empty; it carries no information.", "drop_empty_columns"
    if profile.is_potential_identifier:
        return (
            "Looks like an identifier: do not impute. Investigate why keys are missing.",
            None,
        )
    if pct >= config.high_missing_threshold:
        return (
            f"{pct:.1f}% missing. Review whether the column is useful before removing it; "
            "imputing this much data would mostly create artificial values.",
            "drop_columns",
        )
    if profile.semantic_type == DATETIME or profile.date_candidate:
        return "Date column: do not impute automatically; review with domain knowledge.", None
    caution = (
        " Imputing this share of values can distort the distribution; consider whether "
        "missingness itself is informative."
        if pct >= config.moderate_missing_threshold
        else ""
    )
    if profile.semantic_type == NUMERIC:
        skew = profile.numeric.skewness if profile.numeric else None
        if skew is not None and abs(skew) > 1:
            return (
                f"Numeric and skewed (skewness {skew:.2f}): median imputation is more robust "
                "than the mean." + caution,
                "impute_median",
            )
        return "Numeric: mean or median imputation may be appropriate." + caution, "impute_median"
    if profile.semantic_type in (CATEGORICAL, BOOLEAN):
        if pct < 5.0:
            return "Categorical with few gaps: mode imputation may be appropriate.", "impute_mode"
        return (
            "Categorical: an explicit 'Missing' category keeps the information that the "
            "value was absent." + caution,
            "fill_missing_category",
        )
    if profile.semantic_type == MIXED:
        return "Mixed value types: resolve the column's type before treating missing values.", None
    return "Review missing values manually.", None


def missing_value_analysis(
    df: pd.DataFrame,
    profile: DatasetProfile,
    config: BABAConfig = DEFAULT_CONFIG,
) -> MissingValueReport:
    """Dataset- and column-level missing value analysis."""
    null_mask = df.isna()
    per_column = null_mask.sum(axis=0)
    total = int(per_column.sum())
    cells = df.shape[0] * df.shape[1]
    rows_with_missing = int(null_mask.any(axis=1).sum())
    columns: list[ColumnMissing] = []
    for col in df.columns:
        name = str(col)
        missing = int(per_column[col])
        if missing == 0:
            continue
        p = profile[name]
        suggestion, op = suggest_missing_treatment(p, config)
        columns.append(
            ColumnMissing(
                column=name,
                semantic_type=p.semantic_type,
                missing=missing,
                missing_percent=p.missing_percent,
                non_null=p.non_null,
                suggestion=suggestion,
                suggested_operation=op,
            )
        )
    columns.sort(key=lambda c: c.missing, reverse=True)

    distribution = missing_distribution([p.missing_percent for p in profile], config)

    affected = [c.column for c in columns]
    return MissingValueReport(
        total_missing=total,
        missing_percent=100.0 * total / cells if cells else 0.0,
        affected_columns=len(columns),
        rows_with_missing=rows_with_missing,
        complete_rows=df.shape[0] - rows_with_missing,
        columns=columns,
        patterns=_identical_patterns(null_mask, affected, config),
        correlated_pairs=_nullity_correlation(null_mask, affected),
        distribution=distribution,
    )


def _identical_patterns(
    null_mask: pd.DataFrame, affected: list[str], config: BABAConfig
) -> list[MissingPattern]:
    groups: dict[bytes, list[str]] = {}
    for col in affected:
        mask = null_mask[col].to_numpy()
        if mask.all():
            continue  # fully empty columns are reported separately
        groups.setdefault(np.packbits(mask).tobytes() + bytes([len(mask) % 8]), []).append(col)
    patterns = [
        MissingPattern(columns=cols, rows_affected=int(null_mask[cols[0]].sum()))
        for cols in groups.values()
        if len(cols) >= config.missing_pattern_min_columns
    ]
    return sorted(patterns, key=lambda p: p.rows_affected, reverse=True)


def _nullity_correlation(
    null_mask: pd.DataFrame, affected: list[str], threshold: float = 0.7
) -> list[tuple[str, str, float]]:
    """Pairs of columns whose missingness is strongly correlated (but not identical)."""
    candidates = [c for c in affected if 0 < null_mask[c].sum() < len(null_mask)]
    if len(candidates) < 2:
        return []
    corr = null_mask[candidates].astype(float).corr()
    pairs: list[tuple[str, str, float]] = []
    for i, a in enumerate(candidates):
        for b in candidates[i + 1 :]:
            value = corr.loc[a, b]
            if pd.notna(value) and abs(value) >= threshold and abs(value) < 0.999999:
                pairs.append((a, b, float(value)))
    return sorted(pairs, key=lambda t: abs(t[2]), reverse=True)[:50]
