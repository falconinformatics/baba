"""Feature selection *advice*: which columns look uninformative or redundant, and why.

Nothing is removed. Every column gets a verdict (``keep``, ``review`` or ``consider
removing``) with the reasons behind it, and the decision stays with the user.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from baba._numbers import significant
from baba._series import is_finite
from baba.eda.inference import BOOLEAN, CATEGORICAL, NUMERIC
from baba.exceptions import ColumnNotFoundError
from baba.features.base import FeatureError
from baba.quality.checks import CheckContext
from baba.quality.extended import MAX_CORRELATED_COLUMNS, duplicate_columns

KEEP, REVIEW, REMOVE = "keep", "review", "consider removing"
_ORDER = {KEEP: 0, REVIEW: 1, REMOVE: 2}
#: Rows used to estimate mutual information.
MAX_ROWS = 20_000
#: Normalised mutual information from which one column nearly gives the target away.
LEAK_RELEVANCE = 0.95


@dataclass
class FeatureAdvice:
    column: str
    semantic_type: str
    missing_percent: float
    distinct: int
    #: Variance after scaling to 0..1 (numeric columns only).
    variance: float | None
    #: Mutual information with the target divided by the target's entropy, 0 to 1.
    relevance: float | None
    verdict: str = KEEP
    reasons: list[str] = field(default_factory=list)

    def add(self, verdict: str, reason: str) -> None:
        self.reasons.append(reason)
        if _ORDER[verdict] > _ORDER[self.verdict]:
            self.verdict = verdict


@dataclass
class SelectionReport:
    advice: list[FeatureAdvice]
    target: str | None
    correlated_pairs: list[tuple[str, str, float]]
    threshold: float
    notes: list[str] = field(default_factory=list)

    def __getitem__(self, column: str) -> FeatureAdvice:
        for item in self.advice:
            if item.column == column:
                return item
        raise KeyError(column)

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {
                    "column": a.column,
                    "type": a.semantic_type,
                    "advice": a.verdict,
                    "reason": " ".join(a.reasons) or "No reason to leave it out was found.",
                    "relevance (0-1)": a.relevance,
                    "scaled variance": a.variance,
                    "missing_%": round(a.missing_percent, 2),
                    "distinct": a.distinct,
                }
                for a in self.advice
            ]
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "target": self.target,
            "threshold": self.threshold,
            "columns": [dict(a.__dict__) for a in self.advice],
            "correlated_pairs": [list(p) for p in self.correlated_pairs],
            "notes": list(self.notes),
        }


def _codes(series: pd.Series, *, continuous: bool, bins: int = 10) -> np.ndarray:
    """Discrete codes of a column: quantile bins for numbers, categories otherwise;
    ``-1`` marks missing values."""
    if continuous:
        values = pd.to_numeric(series, errors="coerce").astype("float64")
        values = values.where(is_finite(values))
        if values.nunique() > bins:
            edges = np.unique(np.nanquantile(values, np.linspace(0, 1, bins + 1)[1:-1]))
            codes = np.searchsorted(edges, values.to_numpy(), side="right")
            return np.where(values.isna(), -1, codes)
        series = values
    return pd.factorize(series)[0]


def mutual_information(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    """Mutual information of two code arrays and the entropy of ``b`` (natural units).

    The Miller-Madow correction removes the bias that makes unrelated columns with many
    categories look informative.
    """
    both = (a >= 0) & (b >= 0)
    n = int(both.sum())
    if n == 0:
        return 0.0, 0.0
    x, y = pd.factorize(a[both])[0], pd.factorize(b[both])[0]
    table = np.zeros((int(np.max(x)) + 1, int(np.max(y)) + 1))
    np.add.at(table, (x, y), 1)
    joint = table / n
    px, py = joint.sum(axis=1), joint.sum(axis=0)

    def entropy(p: np.ndarray) -> float:
        p = p[p > 0]
        return float(-(p * np.log(p)).sum()) + (p.size - 1) / (2 * n)

    return max(0.0, entropy(px) + entropy(py) - entropy(joint.ravel())), entropy(py)


def advise(
    ctx: CheckContext, target: str | None = None, correlation: float = 0.9
) -> SelectionReport:
    """Advice for every column, with relevance for ``target`` when one is given."""
    df, profile, types, config = ctx
    if target is not None and target not in df.columns:
        raise ColumnNotFoundError([target])
    if not 0 < correlation < 1:
        raise FeatureError("The correlation limit must be between 0 and 1.")
    sample = df if len(df) <= MAX_ROWS else df.sample(MAX_ROWS, random_state=config.random_seed)
    notes = []
    if len(sample) < len(df):
        notes.append(f"Relevance was estimated on {len(sample):,} randomly chosen rows.")
    goal = None
    if target is not None:
        goal = _codes(sample[target], continuous=types[target].semantic_type == NUMERIC)
        notes.append(
            "Relevance is the mutual information with the target, as a share of what there is "
            "to know about the target (numbers in ten equally filled bins). It judges each "
            "column alone: two weak columns can be strong together."
        )
    advice: dict[str, FeatureAdvice] = {}
    for p in profile:
        item = FeatureAdvice(
            p.name, p.semantic_type, p.missing_percent, p.distinct, _scaled_variance(df, p), None
        )
        advice[p.name] = item
        if p.name == target:
            item.reasons.append("This is the target.")
            continue
        _judge(item, p, config.near_constant_ratio, config.high_missing_threshold)
        usable = p.semantic_type in (NUMERIC, CATEGORICAL, BOOLEAN) and not p.is_constant
        if goal is not None and usable and not p.is_potential_identifier:
            codes = _codes(sample[p.name], continuous=p.semantic_type == NUMERIC)
            shared, total = mutual_information(codes, goal)
            item.relevance = min(1.0, shared / total) if total else None
            if item.relevance is not None and item.relevance >= LEAK_RELEVANCE:
                item.add(
                    REVIEW,
                    "It almost determines the target. Check that it is known before the outcome "
                    "(possible leakage).",
                )
            elif item.relevance is not None and item.relevance < 0.005:
                item.add(REVIEW, "On its own it tells almost nothing about the target.")
    for group in duplicate_columns(ctx):
        for name in group[1:]:
            if name != target:
                advice[name].add(REMOVE, f"Same content as {group[0]}.")
    pairs = _correlated(ctx, correlation, target)
    for a, b, r in pairs:
        weaker = _weaker(advice[a], advice[b])
        other = b if weaker == a else a
        advice[weaker].add(
            REVIEW, f"Correlates with {other} (r = {significant(r, 3)}); one may be enough."
        )
    return SelectionReport(list(advice.values()), target, pairs, correlation, notes)


def _scaled_variance(df: pd.DataFrame, p: Any) -> float | None:
    n = p.numeric
    if n is None or n.range is None or not n.range or n.std is None:
        return None
    return float((n.std / n.range) ** 2)


def _judge(item: FeatureAdvice, p: Any, near_constant: float, high_missing: float) -> None:
    if p.non_null == 0:
        item.add(REMOVE, "It is empty.")
    elif p.is_constant and p.missing == 0:
        item.add(REMOVE, "It has the same value in every row.")
    elif p.is_constant:
        item.add(REVIEW, "It has one value and gaps; an indicator column would say the same.")
    elif p.is_potential_identifier:
        item.add(REMOVE, "It identifies rows, so a model would memorise it instead of learning.")
    elif p.mode_frequency and p.mode_frequency / p.non_null >= near_constant:
        share = 100 * p.mode_frequency / p.non_null
        item.add(REVIEW, f"One value covers {share:.1f}% of its cells.")
    if p.missing_percent >= high_missing and p.non_null:
        item.add(REVIEW, f"{p.missing_percent:.1f}% of its values are missing.")
    if p.categorical is not None and p.categorical.high_cardinality:
        item.add(REVIEW, "Almost every row has its own category.")


def _correlated(ctx: CheckContext, limit: float, target: str | None) -> list[Any]:
    names = [
        p.name
        for p in ctx.profile
        if p.semantic_type == NUMERIC
        and p.name != target
        and not p.is_constant
        and not p.is_potential_identifier
    ][:MAX_CORRELATED_COLUMNS]
    if len(names) < 2:
        return []
    frame = ctx.df[names].apply(lambda s: pd.to_numeric(s, errors="coerce")).astype("float64")
    frame = frame.mask(~np.isfinite(frame))
    with np.errstate(all="ignore"):
        matrix = frame.corr(min_periods=ctx.config.min_obs_outliers).to_numpy()
    rows, columns = np.where(np.triu(np.abs(np.nan_to_num(matrix)), 1) >= limit)
    pairs = [(names[i], names[j], float(matrix[i, j])) for i, j in zip(rows, columns, strict=True)]
    return sorted(pairs, key=lambda p: -abs(p[2]))


def _weaker(a: FeatureAdvice, b: FeatureAdvice) -> str:
    """Which of two correlated columns to question: less relevant, then more missing."""
    if a.relevance is not None and b.relevance is not None and a.relevance != b.relevance:
        return a.column if a.relevance < b.relevance else b.column
    return a.column if a.missing_percent > b.missing_percent else b.column


__all__ = ["KEEP", "REMOVE", "REVIEW", "FeatureAdvice", "SelectionReport", "advise"]
