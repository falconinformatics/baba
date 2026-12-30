"""Transparent data quality score.

Every dimension is a plain share: how many of the assessed cells or records are free of a
defect of that kind. A cell with several problems is counted once, in the first dimension
that applies (missing, then invalid, then inconsistent), so nothing is penalised twice. A
dimension that cannot be assessed (no identifier column, no validation rules) is left out
and the remaining weights are rescaled; it is never given a made-up score.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from baba._unicode import has_invisible
from baba.eda.inference import (
    CATEGORICAL,
    MIXED,
    NUMERIC,
    is_text_like,
    numeric_text_mask,
)
from baba.eda.overview import duplicate_mask
from baba.quality.checks import (
    PLACEHOLDER_TOKENS,
    CheckContext,
    QualityIssue,
    QualityReport,
    _numeric_sentinels,
)
from baba.quality.dimensions import (
    ACCURACY,
    COMPLETENESS,
    CONSISTENCY,
    DESCRIPTIONS,
    INTEGRITY,
    UNIQUENESS,
    VALIDITY,
    WEIGHTS,
)
from baba.quality.extended import (
    key_columns,
    repeated_key_mask,
    sparse_row_mask,
    unit_series,
    unusual_date_mask,
)
from baba.validation.rules import NOT_CHECKED, RuleReport

METHOD_NOTE = (
    "Each dimension is the share of cells or records without a defect of that kind; the "
    "overall score is their weighted mean over the assessed dimensions. A cell is counted in "
    "one dimension only: missing first, then invalid, then inconsistent. Statistical findings "
    "(outliers, skewness, dominant categories) describe the data and do not lower the score."
)


@dataclass
class DimensionScore:
    name: str
    #: 0 to 100, or ``None`` when the dimension could not be assessed.
    score: float | None
    weight: float
    affected: int
    total: int
    unit: str
    explanation: str
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


@dataclass
class QualityScore:
    overall: float | None
    dimensions: list[DimensionScore]
    #: One row per column, one column per cell-level dimension, values 0 to 100.
    columns: pd.DataFrame
    method: str = METHOD_NOTE

    def __getitem__(self, name: str) -> DimensionScore:
        for dimension in self.dimensions:
            if dimension.name == name:
                return dimension
        raise KeyError(name)

    def assessed(self) -> list[DimensionScore]:
        return [d for d in self.dimensions if d.score is not None]

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {
                    "dimension": d.name,
                    "score": None if d.score is None else round(d.score, 2),
                    "weight_%": round(100 * d.weight, 1),
                    "affected": d.affected if d.score is not None else None,
                    "assessed": d.total if d.score is not None else None,
                    "counted in": d.unit,
                    "meaning": d.note or d.explanation,
                }
                for d in self.dimensions
            ]
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "overall": self.overall,
            "dimensions": [d.to_dict() for d in self.dimensions],
            "columns": self.columns.to_dict(orient="index"),
            "method": self.method,
        }


@dataclass
class CellFlags:
    """Boolean arrays marking the defective cells of one column (each cell at most once)."""

    missing: np.ndarray
    invalid: np.ndarray
    inconsistent: np.ndarray


def _in_index(flags: pd.Series, index: pd.Index, mask: np.ndarray) -> np.ndarray:
    """Expand flags of the present text values to one entry per row."""
    out = np.zeros(len(index), dtype=bool)
    out[mask] = flags.to_numpy(dtype=bool)
    return out


def cell_flags(ctx: CheckContext, name: str, report: QualityReport) -> CellFlags:
    series = ctx.df[name]
    info = ctx.types[name]
    missing = series.isna().to_numpy(dtype=bool)
    n = len(series)
    invalid = np.zeros(n, dtype=bool)
    odd = np.zeros(n, dtype=bool)
    if info.semantic_type in (CATEGORICAL, MIXED) and is_text_like(series):
        texts = ctx.texts(name)  # fewer than the present values where some are no text
        is_text = (
            series.map(lambda v: isinstance(v, str)).to_numpy(dtype=bool)
            if info.semantic_type == MIXED or len(texts) != n - missing.sum()
            else ~missing
        )
        stripped = texts.str.strip()
        blank = stripped == ""
        missing = missing | _in_index(blank, series.index, is_text)
        bad = stripped.str.casefold().isin(PLACEHOLDER_TOKENS)
        if info.numeric_as_text or 0.5 <= info.numeric_text_ratio < 1:
            bad |= ~numeric_text_mask(texts, decimal_comma=info.decimal_comma)
        date = info.date_info
        if date is not None and date.format is not None and date.invalid_count:
            bad |= pd.to_datetime(stripped, format=date.format, errors="coerce").isna()
        invalid = _in_index(bad, series.index, is_text)
        strange = stripped != texts
        unusual = {v for v in texts.unique() if has_invisible(v)}
        strange |= texts.isin(unusual)
        for issue in report.issues:
            if issue.columns != [name]:
                continue
            if issue.check in ("inconsistent_casing", "inconsistent_representation"):
                strange |= texts.isin(set(issue.params["mapping"]))
            elif issue.check == "inconsistent_boolean":
                forms = stripped.str.casefold()
                strange |= ~forms.isin(set(forms.value_counts().index[:2]))
            elif issue.check == "mixed_units":
                units = unit_series(texts).str.strip()
                strange |= units.notna() & (units != units.value_counts().index[0])
            elif issue.check == "mixed_date_formats":
                strange |= _other_format(stripped, issue)
        odd = _in_index(strange, series.index, is_text)
        if info.semantic_type == MIXED:
            kinds = series.map(lambda v: type(v).__name__)
            odd |= (kinds != kinds[~missing].value_counts().index[0]).to_numpy()
    elif info.semantic_type == NUMERIC:
        values = pd.to_numeric(series, errors="coerce").astype("float64")
        infinite = np.isinf(values.to_numpy())
        invalid = infinite | values.isin(_numeric_sentinels(values)).to_numpy()
    invalid = invalid & ~missing
    return CellFlags(missing, invalid, odd & ~missing & ~invalid)


def _other_format(texts: pd.Series, issue: QualityIssue) -> pd.Series:
    """Values not written in the most frequent date format of the column."""
    main = issue.params["formats"][0]
    return pd.to_datetime(texts, format=main, errors="coerce").isna()


def _share(bad: int, total: int) -> float | None:
    return 100.0 * (total - bad) / total if total else None


def quality_score(
    ctx: CheckContext, report: QualityReport, rules: RuleReport | None = None
) -> QualityScore:
    """Score the dataset from the actual cells and records behind the findings."""
    df = ctx.df
    rows, columns = df.shape
    counts = np.zeros(3, dtype=int)
    present_total = valid_total = 0
    table = {}
    for name in ctx.types:
        flags = cell_flags(ctx, name, report)
        gone, bad, odd = (int(f.sum()) for f in (flags.missing, flags.invalid, flags.inconsistent))
        present = rows - gone
        counts += [gone, bad, odd]
        present_total += present
        valid_total += present - bad
        table[name] = {
            COMPLETENESS: _share(gone, rows),
            VALIDITY: _share(bad, present),
            CONSISTENCY: _share(odd, present - bad),
        }
    empty = int(df.isna().all(axis=1).sum()) if columns else 0
    repeats = int((duplicate_mask(df) & df.notna().any(axis=1)).sum()) if rows else 0
    found: dict[str, tuple[float | None, int, int, str, str]] = {
        COMPLETENESS: (_share(counts[0], rows * columns), counts[0], rows * columns, "cells", ""),
        VALIDITY: (_share(counts[1], present_total), counts[1], present_total, "values", ""),
        UNIQUENESS: (_share(repeats, rows - empty), repeats, rows - empty, "rows", ""),
        CONSISTENCY: (_share(counts[2], valid_total), counts[2], valid_total, "values", ""),
        INTEGRITY: _integrity(ctx),
        ACCURACY: _rule_share(rules),
    }
    active = sum(WEIGHTS[n] for n, f in found.items() if f[0] is not None)
    dimensions = [
        DimensionScore(
            name=name,
            score=score,
            weight=WEIGHTS[name] / active if score is not None else 0.0,
            affected=int(bad),
            total=int(total),
            unit=unit,
            explanation=DESCRIPTIONS[name],
            note=note,
        )
        for name, (score, bad, total, unit, note) in found.items()
    ]
    overall = (
        float(sum(d.weight * d.score for d in dimensions if d.score is not None))
        if active
        else None
    )
    frame = pd.DataFrame.from_dict(
        table, orient="index", columns=[COMPLETENESS, VALIDITY, CONSISTENCY], dtype=float
    )
    return QualityScore(overall, dimensions, frame)


def _integrity(ctx: CheckContext) -> tuple[float | None, int, int, str, str]:
    keys = key_columns(ctx)
    if not keys:
        return None, 0, 0, "records", "Not assessed: no identifier column was found."
    records = ~duplicate_mask(ctx.df) & ctx.df.notna().any(axis=1)
    bad = pd.Series(False, index=ctx.df.index)
    for name in keys:
        bad |= repeated_key_mask(ctx.df, name) | ctx.df[name].isna()
    total, affected = int(records.sum()), int((bad & records).sum())
    return _share(affected, total), affected, total, "records", ""


def _rule_share(rules: RuleReport | None) -> tuple[float | None, int, int, str, str]:
    done = [r for r in rules or [] if r.status != NOT_CHECKED and r.checked]
    if not done:
        return None, 0, 0, "rule checks", "Not assessed: no validation rules are defined."
    checked = sum(r.checked for r in done)
    broken = sum(min(r.violations, r.checked) for r in done)
    return _share(broken, checked), broken, checked, "rule checks", ""


#: Findings about single records, so that :func:`affected_rows` can list them. Any other
#: finding is about a column or the dataset as a whole.
ROW_CHECKS = frozenset(
    {
        "duplicate_rows",
        "empty_rows",
        "sparse_rows",
        "high_missingness",
        "moderate_missingness",
        "single_value_with_missing",
        "missing_identifiers",
        "repeated_identifiers",
        "outliers",
        "infinite_values",
        "sentinel_values",
        "unusual_dates",
        "near_constant_columns",
        "whitespace_only",
        "leading_trailing_whitespace",
        "invisible_characters",
        "placeholder_values",
        "inconsistent_casing",
        "inconsistent_representation",
        "invalid_dates",
        "mixed_types",
        "mixed_units",
        "mixed_date_formats",
    }
)


def affected_rows(ctx: CheckContext, issue: QualityIssue) -> pd.Series | None:
    """True for every row behind a finding, or ``None`` when it is about whole columns."""
    df = ctx.df
    simple = {
        "duplicate_rows": lambda: duplicate_mask(df),
        "empty_rows": lambda: df.isna().all(axis=1),
        "sparse_rows": lambda: sparse_row_mask(df, ctx.config.sparse_row_threshold),
    }
    if issue.check in simple:
        return simple[issue.check]()
    if not issue.columns or any(c not in df.columns for c in issue.columns):
        return None
    mask = pd.Series(False, index=df.index)
    for name in issue.columns:
        part = _column_rows(ctx, issue, name)
        if part is None:
            return None
        mask |= part
    return mask


def _column_rows(ctx: CheckContext, issue: QualityIssue, name: str) -> pd.Series | None:
    series, check = ctx.df[name], issue.check
    index = series.index
    if check in ("high_missingness", "moderate_missingness", "single_value_with_missing"):
        return series.isna()
    if check == "missing_identifiers":
        return series.isna() & ctx.df.notna().any(axis=1)
    if check == "repeated_identifiers":
        return repeated_key_mask(ctx.df, name)
    if check == "outliers":
        found = detect_bounds(series, ctx)
        return None if found is None else (series < found[0]) | (series > found[1])
    if check == "infinite_values":
        return pd.Series(np.isinf(series.astype("float64").to_numpy(na_value=np.nan)), index=index)
    if check == "sentinel_values":
        return series.isin(issue.params["values"])
    if check == "unusual_dates":
        from baba.eda.temporal import as_dates  # noqa: PLC0415

        return unusual_date_mask(as_dates(series, ctx.types[name]))
    if check == "near_constant_columns":
        return series.notna() & (series.astype(str) != str(series.mode().iloc[0]))
    if not is_text_like(series):
        return None
    texts = ctx.texts(name)
    stripped = texts.str.strip()
    info = ctx.types[name]
    if check == "whitespace_only":
        hits = stripped == ""
    elif check == "leading_trailing_whitespace":
        hits = (stripped != texts) & (stripped != "")
    elif check == "invisible_characters":
        hits = texts.map(has_invisible).astype(bool)
    elif check == "placeholder_values":
        hits = stripped.str.casefold().isin(PLACEHOLDER_TOKENS)
    elif check in ("inconsistent_casing", "inconsistent_representation"):
        hits = texts.isin(set(issue.params["mapping"]))
    elif check == "invalid_dates" and info.date_info is not None:
        hits = pd.to_datetime(stripped, format=info.date_info.format, errors="coerce").isna()
    elif check == "mixed_types" and info.semantic_type != MIXED:
        hits = ~numeric_text_mask(texts)
    elif check == "mixed_units":
        units = unit_series(texts).str.strip()
        hits = units.notna() & (units != units.value_counts().index[0])
    elif check == "mixed_date_formats":
        hits = _other_format(stripped, issue)
    else:
        return None
    return hits.reindex(index, fill_value=False).fillna(False).astype(bool)


def detect_bounds(series: pd.Series, ctx: CheckContext) -> tuple[float, float] | None:
    from baba.eda.outliers import outlier_bounds  # noqa: PLC0415

    bounds = outlier_bounds(series.astype("float64").dropna(), "iqr", ctx.config)
    return None if isinstance(bounds, str) else bounds


__all__ = [
    "METHOD_NOTE",
    "CellFlags",
    "DimensionScore",
    "QualityScore",
    "affected_rows",
    "cell_flags",
    "quality_score",
]
