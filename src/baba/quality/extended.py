"""Further quality checks: sparse rows, identifiers, units, date formats and statistics.

Every finding here is for review only (``operation is None``): none of them can be fixed
without knowing what the data means, so no correction is proposed automatically. The
statistical checks need :attr:`~baba.config.BABAConfig.min_obs_quality` values, because the
shape of a handful of values means nothing.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from baba._numbers import significant
from baba.eda.inference import (
    BOOLEAN,
    CATEGORICAL,
    DATE_FORMATS,
    NUMERIC,
    is_text_like,
)
from baba.eda.outliers import detect_column_outliers
from baba.eda.overview import duplicate_mask

if TYPE_CHECKING:
    from baba.quality.checks import CheckContext, QualityIssue

LOW, MEDIUM, INFO = "low", "medium", "info"
#: Correlation from which two numeric columns are reported as carrying the same information.
REDUNDANT_CORRELATION = 0.95
MAX_CORRELATED_COLUMNS = 150
MAX_PAIRS_REPORTED = 20
EARLIEST_PLAUSIBLE_DATE = pd.Timestamp("1900-01-01")

_UNIT_RE = re.compile(r"^\s*[+-]?\d[\d.,]*\s*([A-Za-zµ°%€$£₹¥]+(?:[/²³^]\w*)*)\s*$")
_ID_NAME_RE = re.compile(r"(^id$|[_ ]id$|^id[_ ]|uuid|guid|(^|[_ ])key$)", re.I)


def _issue(**values: object) -> QualityIssue:
    from baba.quality.checks import QualityIssue as Issue  # noqa: PLC0415 (import cycle)

    return Issue(**values)  # type: ignore[arg-type]


def _names(columns: list[str]) -> str:
    return ", ".join(columns[:10]) + (", …" if len(columns) > 10 else "")


def sparse_row_mask(df: pd.DataFrame, threshold: float) -> pd.Series:
    """Rows (not fully empty) with at least ``threshold`` percent of their cells missing."""
    null = df.isna()
    share = null.sum(axis=1) * 100.0 / max(df.shape[1], 1)
    return (share >= threshold) & ~null.all(axis=1)


def check_sparse_rows(ctx: CheckContext) -> list[QualityIssue]:
    df, config = ctx.df, ctx.config
    if df.shape[1] < 4 or not len(df):
        return []  # with a few columns one missing cell would make a row "sparse"
    count = int(sparse_row_mask(df, config.sparse_row_threshold).sum())
    if not count:
        return []
    return [
        _issue(
            check="sparse_rows",
            title="Sparsely populated rows",
            description=f"{count:,} row(s) are missing at least "
            f"{significant(config.sparse_row_threshold)}% of their values.",
            columns=[],
            affected_count=count,
            severity=MEDIUM if count >= 0.1 * len(df) else LOW,
            recommendation="Check whether these records were entered or merged incompletely. "
            "They can be removed on the Cleaning page (Drop sparse rows) if they are unusable.",
        )
    ]


def unit_series(texts: pd.Series) -> pd.Series:
    """The unit written after the number in each text value (missing when there is none)."""
    return texts.str.extract(_UNIT_RE, expand=False)


def check_mixed_units(ctx: CheckContext) -> list[QualityIssue]:
    issues = []
    for name, info in ctx.types.items():
        if (
            info.semantic_type != CATEGORICAL
            or info.numeric_as_text
            or not is_text_like(ctx.df[name])
        ):
            continue
        texts = ctx.texts(name)
        if len(texts) < 5:
            continue
        units = unit_series(texts)
        # Identifiers such as "12A" also look like number + letters: ask for repeated units.
        counts = units.str.strip().value_counts()
        if units.notna().mean() < 0.8 or len(counts) < 2 or len(counts) > 10:
            continue
        if counts.iloc[1] < 2:
            continue
        listed = ", ".join(f"{u} ({c:,})" for u, c in counts.head(6).items())
        issues.append(
            _issue(
                check="mixed_units",
                title="Values with different units",
                description=f"Column '{name}' holds numbers with {len(counts)} different units: "
                f"{listed}.",
                columns=[name],
                affected_count=int(counts.iloc[1:].sum()),
                severity=MEDIUM,
                recommendation="Bring every value to one unit before comparing or summing them "
                "(Cleaning page, Standardise units, with your own conversion factors).",
            )
        )
    return issues


def date_format_counts(texts: pd.Series) -> dict[str, int]:
    """How many values each explicit date format reads, best format first, each value once."""
    remaining = texts.str.strip()
    found: dict[str, int] = {}
    while len(remaining) and len(found) < 6:
        best, best_mask = "", None
        for fmt in DATE_FORMATS:
            mask = pd.to_datetime(remaining, format=fmt, errors="coerce").notna()
            if best_mask is None or mask.sum() > best_mask.sum():
                best, best_mask = fmt, mask
        if best_mask is None or not best_mask.any():
            break
        found[best] = int(best_mask.sum())
        remaining = remaining[~best_mask]
    return found


def check_mixed_date_formats(ctx: CheckContext) -> list[QualityIssue]:
    issues = []
    for name, info in ctx.types.items():
        if (
            info.semantic_type != CATEGORICAL
            or info.numeric_as_text
            or not is_text_like(ctx.df[name])
        ):
            continue
        if info.date_info is not None and not info.date_info.invalid_count:
            continue
        texts = ctx.texts(name)
        if len(texts) < 5:
            continue
        sample = texts if len(texts) <= 2000 else texts.sample(2000, random_state=0)
        if sample.str.contains(r"\d", regex=True).mean() < 0.9:
            continue
        if sample.str.contains(r"\d[/.\-: ]|[A-Za-z]{3,9} \d", regex=True).mean() < 0.9:
            continue
        formats = date_format_counts(sample)
        read = sum(formats.values())
        if len(formats) < 2 or read < ctx.config.date_text_threshold * len(sample):
            continue
        minority = (read - max(formats.values())) / len(sample)
        issues.append(
            _issue(
                check="mixed_date_formats",
                title="Dates written in different formats",
                description=f"Column '{name}' holds dates in {len(formats)} formats "
                f"({', '.join(formats)}).",
                columns=[name],
                params={"formats": list(formats)},
                affected_count=max(1, round(minority * len(texts))),
                severity=MEDIUM,
                recommendation="Parse them with an explicit list of formats, in order of "
                "priority (Cleaning page, Parse dates in several formats). 03/04 can be March "
                "or April: decide which one it is.",
            )
        )
    return issues


def looks_like_key(name: str) -> bool:
    return _ID_NAME_RE.search(name) is not None


def key_columns(ctx: CheckContext) -> list[str]:
    """Columns that identify records: unique identifiers, or an identifier name whose values
    are almost all distinct (a repeated customer id in an order list is not a key)."""
    found = []
    for p in ctx.profile:
        if p.is_potential_identifier or (
            looks_like_key(p.name)
            and p.non_null >= ctx.config.identifier_min_rows
            and p.distinct_percent >= 90
        ):
            found.append(p.name)
    return found


def repeated_key_mask(df: pd.DataFrame, column: str) -> pd.Series:
    """Rows whose identifier is used by a different, earlier record (exact copies of a whole
    row are duplicates, not identifier conflicts)."""
    present = df[column].notna() & ~duplicate_mask(df)
    mask = pd.Series(False, index=df.index)
    mask[present] = df.loc[present, column].duplicated(keep="first").to_numpy()
    return mask


def check_identifier_integrity(ctx: CheckContext) -> list[QualityIssue]:
    issues = []
    occupied = ctx.df.notna().any(axis=1)
    for name in key_columns(ctx):
        repeated = int(repeated_key_mask(ctx.df, name).sum())
        if repeated:
            issues.append(
                _issue(
                    check="repeated_identifiers",
                    title="Identifier used by several records",
                    description=f"Column '{name}' looks like an identifier, but {repeated:,} "
                    "record(s) use a value that already belongs to a different record.",
                    columns=[name],
                    affected_count=repeated,
                    severity=MEDIUM,
                    recommendation="Find out which record is right. Removing one of them "
                    "(Remove duplicates by key columns) loses its other values.",
                )
            )
        absent = int((ctx.df[name].isna() & occupied).sum())
        if absent:
            issues.append(
                _issue(
                    check="missing_identifiers",
                    title="Records without an identifier",
                    description=f"{absent:,} non-empty record(s) have no value in the "
                    f"identifier column '{name}'.",
                    columns=[name],
                    affected_count=absent,
                    severity=MEDIUM,
                    recommendation="Recover the identifiers from the source. They must never be "
                    "invented or filled with a statistic.",
                )
            )
    return issues


def unusual_date_mask(dates: pd.Series) -> pd.Series:
    today = pd.Timestamp.now().normalize() + pd.Timedelta(days=1)
    return dates.notna() & ((dates < EARLIEST_PLAUSIBLE_DATE) | (dates >= today))


def check_unusual_dates(ctx: CheckContext) -> list[QualityIssue]:
    from baba.eda.temporal import as_dates, is_date_column  # noqa: PLC0415

    issues = []
    for name, info in ctx.types.items():
        if not is_date_column(info):
            continue
        dates = as_dates(ctx.df[name], info)
        count = int(unusual_date_mask(dates).sum())
        if count:
            issues.append(
                _issue(
                    check="unusual_dates",
                    title="Dates before 1900 or in the future",
                    description=f"Column '{name}' has {count:,} date(s) before 1900 or later "
                    "than today.",
                    columns=[name],
                    affected_count=count,
                    severity=LOW,
                    recommendation="Planned dates may lie in the future; birth dates and past "
                    "events may not. Add a date range rule if a limit applies.",
                )
            )
    return issues


def check_dominant_values(ctx: CheckContext) -> list[QualityIssue]:
    config = ctx.config
    near: dict[str, int] = {}
    issues = []
    for p in ctx.profile:
        if p.is_constant or p.non_null < config.min_obs_quality or not p.mode_frequency:
            continue
        share = p.mode_frequency / p.non_null
        if share >= config.near_constant_ratio:
            near[p.name] = p.non_null - p.mode_frequency
        elif share >= config.imbalance_ratio and p.semantic_type in (CATEGORICAL, BOOLEAN):
            issues.append(
                _issue(
                    check="imbalanced_categories",
                    title="One category dominates",
                    description=f"In column '{p.name}' one of {p.distinct:,} categories covers "
                    f"{100 * share:.1f}% of the present values.",
                    columns=[p.name],
                    affected_count=p.mode_frequency,
                    severity=INFO,
                    recommendation="Comparisons with the small groups rest on few records. If "
                    "this column is a prediction target, accuracy alone would be misleading.",
                )
            )
    if near:
        issues.append(
            _issue(
                check="near_constant_columns",
                title="Almost constant columns",
                description=f"{len(near)} column(s) hold one value in at least "
                f"{100 * config.near_constant_ratio:.0f}% of the present "
                f"cells: {_names(list(near))}.",
                columns=list(near),
                affected_count=sum(near.values()),
                column_counts=near,
                severity=INFO,
                recommendation="They add little to an analysis, but the rare values may be the "
                "interesting ones. Look at them before leaving the column out.",
            )
        )
    return issues


def check_distributions(ctx: CheckContext) -> list[QualityIssue]:
    config = ctx.config
    issues = []
    for p in ctx.profile:
        if (
            p.numeric is None
            or p.is_potential_identifier
            or p.is_constant
            or p.non_null < config.min_obs_quality
        ):
            continue
        skew = p.numeric.skewness
        # a 0/1 indicator has no shape to speak of
        if skew is not None and p.distinct > 2 and abs(skew) >= config.strong_skewness:
            tail = "right (large values)" if skew > 0 else "left (small values)"
            issues.append(
                _issue(
                    check="skewed_distribution",
                    title="Strongly skewed distribution",
                    description=f"Column '{p.name}' has a skewness of {skew:.2f}: a long tail to "
                    f"the {tail}.",
                    columns=[p.name],
                    affected_count=p.non_null,
                    severity=INFO,
                    recommendation="Prefer the median to the mean, and Spearman to Pearson. A "
                    "log transformation (Feature Engineering) can help models that need "
                    "symmetry.",
                )
            )
        found = detect_column_outliers(ctx.df[p.name], "iqr", config, name=p.name)
        if found.applicable and found.count:
            issues.append(
                _issue(
                    check="outliers",
                    title="Statistical outliers",
                    description=f"Column '{p.name}' has {found.count:,} value(s) "
                    f"({found.percent:.1f}%) outside {significant(found.lower)} to "
                    f"{significant(found.upper)} (IQR method).",
                    columns=[p.name],
                    affected_count=found.count,
                    severity=INFO,
                    recommendation="Outliers are unusual, not necessarily wrong. Inspect them "
                    "on the Analyze page before treating any.",
                )
            )
    return issues


def _same_content(a: pd.Series, b: pd.Series) -> bool:
    if a.isna().all() or not (a.isna().to_numpy() == b.isna().to_numpy()).all():
        return False
    if a.dtype == b.dtype:
        return bool(a.equals(b))
    try:
        return bool((a.dropna().to_numpy() == b.dropna().to_numpy()).all())
    except (TypeError, ValueError):
        return False


def _fingerprint(series: pd.Series) -> object:
    """A cheap value that is equal for columns of equal content, so only a few pairs of a
    wide table need the full comparison (1 and 1.0 have the same hash in Python)."""
    present = series.dropna().to_numpy()
    sample = present[np.linspace(0, len(present) - 1, 16).astype(int)].tolist()
    try:
        first_change = int(np.argmax(present != present[0]))
        return hash((first_change, *sample))
    except (TypeError, ValueError):  # values such as lists cannot be hashed or compared
        return None


def duplicate_columns(ctx: CheckContext) -> list[list[str]]:
    """Groups of columns with the same content (same missing cells, same values)."""
    alike: dict[tuple[object, ...], list[str]] = {}
    for p in ctx.profile:
        if not p.is_constant and p.non_null >= ctx.config.min_obs_quality:
            key = (p.semantic_type, p.non_null, p.distinct, p.mode, p.mode_frequency)
            alike.setdefault(key, []).append(p.name)
    buckets: dict[tuple[object, ...], list[str]] = {}
    for profile_key, names in alike.items():
        for name in names if len(names) > 1 else ():
            buckets.setdefault((*profile_key, _fingerprint(ctx.df[name])), []).append(name)
    groups: list[list[str]] = []
    for bucket in buckets.values():
        names = bucket
        while len(names) > 1:
            first, rest = names[0], names[1:]
            same = [n for n in rest if _same_content(ctx.df[first], ctx.df[n])]
            if same:
                groups.append([first, *same])
            names = [n for n in rest if n not in same]
    return groups


def check_redundant_columns(ctx: CheckContext) -> list[QualityIssue]:
    issues = []
    copies: set[str] = set()
    for group in duplicate_columns(ctx):
        copies.update(group[1:])
        issues.append(
            _issue(
                check="duplicate_columns",
                title="Columns with identical content",
                description=f"These columns hold the same value in every row: {_names(group)}.",
                columns=group,
                affected_count=len(group) - 1,
                severity=LOW,
                recommendation="Keep one of them, unless they mean different things that "
                "happen to agree in this dataset.",
            )
        )
    names = [
        p.name
        for p in ctx.profile
        if p.semantic_type == NUMERIC
        and not p.is_constant
        and not p.is_potential_identifier
        and p.name not in copies
        and p.non_null >= ctx.config.min_obs_quality
    ][:MAX_CORRELATED_COLUMNS]
    if len(names) < 2:
        return issues
    frame = ctx.df[names].apply(lambda s: pd.to_numeric(s, errors="coerce")).astype("float64")
    frame = frame.mask(~np.isfinite(frame))
    with np.errstate(all="ignore"):
        matrix = frame.corr(min_periods=ctx.config.min_obs_quality).to_numpy()
    rows, columns = np.where(np.triu(np.abs(np.nan_to_num(matrix)), 1) >= REDUNDANT_CORRELATION)
    pairs = sorted(zip(rows, columns, strict=True), key=lambda p: -abs(matrix[p[0], p[1]]))
    if pairs:
        listed = "; ".join(f"{names[i]} and {names[j]} ({matrix[i, j]:+.3f})" for i, j in pairs[:5])
        involved: dict[str, int] = {}
        for pair in pairs[:MAX_PAIRS_REPORTED]:
            for k in pair:
                involved[names[k]] = involved.get(names[k], 0) + 1
        issues.append(
            _issue(
                check="highly_correlated",
                title="Highly correlated columns",
                description=f"{len(pairs)} pair(s) of columns are almost linearly dependent "
                f"(|r| ≥ {REDUNDANT_CORRELATION}): {listed}{'; …' if len(pairs) > 5 else ''}.",
                columns=list(involved),
                affected_count=len(pairs),
                column_counts=involved,
                severity=INFO,
                recommendation="They carry nearly the same information, which can make linear "
                "models unstable. Correlation alone does not show that one causes the other.",
            )
        )
    return issues


EXTENDED_CHECKS = (
    check_sparse_rows,
    check_identifier_integrity,
    check_mixed_units,
    check_mixed_date_formats,
    check_unusual_dates,
    check_redundant_columns,
    check_dominant_values,
    check_distributions,
)

__all__ = ["EXTENDED_CHECKS", "key_columns", "looks_like_key"]
