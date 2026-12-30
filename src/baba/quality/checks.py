"""Automated data quality checks.

Each finding is a :class:`QualityIssue` describing what was found, where, how
many values are affected, how serious it is and what could be done. Findings
are observations: a statistical anomaly is reported as *possible* problem,
never as a confirmed error.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from baba._series import is_finite
from baba._unicode import ANY_INVISIBLE_RE, has_invisible
from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda.inference import (
    CATEGORICAL,
    MIXED,
    NUMERIC,
    ColumnTypeInfo,
    infer_types,
    is_text_like,
    numeric_text_mask,
    string_values,
)
from baba.eda.overview import duplicate_mask
from baba.eda.profiling import DatasetProfile, profile_dataset
from baba.quality.dimensions import dimension_of
from baba.quality.extended import EXTENDED_CHECKS

HIGH, MEDIUM, LOW, INFO = "high", "medium", "low", "info"
SEVERITY_ORDER = {HIGH: 0, MEDIUM: 1, LOW: 2, INFO: 3}

PLACEHOLDER_TOKENS = frozenset(
    {
        "?",
        "-",
        "--",
        "---",
        ".",
        "none",
        "null",
        "nil",
        "n/a",
        "na",
        "nan",
        "unknown",
        "missing",
        "not available",
        "undefined",
        "#n/a",
        "#value!",
        "#ref!",
        "#div/0!",
        "#name?",
        "#null!",
        "#num!",
    }
)
NUMERIC_SENTINELS = (-999999, -99999, -9999, -999, 999, 9999, 99999, 999999)
#: Findings about whole columns: they count columns, not values or records.
COLUMN_FINDINGS = frozenset(
    {
        "empty_columns",
        "constant_columns",
        "single_value_with_missing",
        "potential_identifiers",
        "high_cardinality",
        "duplicate_columns",
    }
)
#: What a finding counts, when that is not a value or a record.
UNITS = {check: ("column", "columns") for check in COLUMN_FINDINGS} | {
    "highly_correlated": ("pair", "pairs")
}
_INVISIBLE_RE = ANY_INVISIBLE_RE
_NON_WORD_RE = re.compile(r"[\W_]+")


@dataclass
class QualityIssue:
    """One data quality finding."""

    check: str
    title: str
    description: str
    columns: list[str]
    affected_count: int
    severity: str
    recommendation: str
    operation: str | None = None
    params: dict[str, Any] = field(default_factory=dict)
    safe_to_automate: bool = False
    issue_id: str = ""
    #: Affected values per column, for a finding that covers several columns.
    column_counts: dict[str, int] = field(default_factory=dict)

    @property
    def requires_approval(self) -> bool:
        return self.operation is not None and not self.safe_to_automate

    @property
    def dimension(self) -> str:
        """The quality dimension the finding belongs to, such as ``Completeness``."""
        return dimension_of(self.check)

    @property
    def affected_text(self) -> str:
        """The affected count with its unit where that is not a value or a record."""
        one, many = UNITS.get(self.check, ("", ""))
        unit = one if self.affected_count == 1 else many
        return f"{self.affected_count:,} {unit}".rstrip()

    def count_for(self, column: str) -> int:
        """How much of the finding is in ``column`` (all of it, unless it was split up)."""
        if self.check in COLUMN_FINDINGS:
            return 1
        return self.column_counts.get(column, self.affected_count)

    def to_dict(self) -> dict[str, Any]:
        return {
            "issue_id": self.issue_id,
            "check": self.check,
            "title": self.title,
            "description": self.description,
            "columns": list(self.columns),
            "affected_count": self.affected_count,
            "severity": self.severity,
            "recommendation": self.recommendation,
            "operation": self.operation,
            "params": dict(self.params),
            "safe_to_automate": self.safe_to_automate,
            "requires_approval": self.requires_approval,
            "dimension": self.dimension,
        }


@dataclass
class QualityReport:
    issues: list[QualityIssue]

    def __len__(self) -> int:
        return len(self.issues)

    def __iter__(self) -> Any:
        return iter(self.issues)

    def by_check(self, check: str) -> list[QualityIssue]:
        return [i for i in self.issues if i.check == check]

    def by_severity(self, severity: str) -> list[QualityIssue]:
        return [i for i in self.issues if i.severity == severity]

    def severity_counts(self) -> dict[str, int]:
        return {s: len(self.by_severity(s)) for s in SEVERITY_ORDER}

    def by_dimension(self) -> dict[str, list[QualityIssue]]:
        """Findings grouped by quality dimension."""
        groups: dict[str, list[QualityIssue]] = {}
        for issue in self.issues:
            groups.setdefault(issue.dimension, []).append(issue)
        return groups

    def to_frame(self) -> pd.DataFrame:
        columns = [
            "issue_id",
            "check",
            "title",
            "columns",
            "affected_count",
            "severity",
            "recommendation",
            "operation",
            "safe_to_automate",
            "requires_approval",
            "dimension",
        ]
        records = []
        for issue in self.issues:
            row = issue.to_dict()
            row["columns"] = ", ".join(issue.columns)
            records.append({k: row[k] for k in columns})
        return pd.DataFrame.from_records(records, columns=columns)

    def to_dict(self) -> dict[str, Any]:
        return {"issues": [i.to_dict() for i in self.issues], "counts": self.severity_counts()}


# ---------------------------------------------------------------------------
# Individual checks
# ---------------------------------------------------------------------------


@dataclass
class CheckContext:
    """Inputs shared by every check of one quality run.

    It unpacks like the tuple it replaces (``df, profile, types, config = ctx``) and
    remembers each column's string values, which several checks need, so they are
    extracted once per run instead of once per check.
    """

    df: pd.DataFrame
    profile: DatasetProfile
    types: dict[str, ColumnTypeInfo]
    config: BABAConfig
    _texts: dict[str, pd.Series] = field(default_factory=dict, repr=False)

    def __iter__(self) -> Iterator[Any]:
        return iter((self.df, self.profile, self.types, self.config))

    def texts(self, name: str) -> pd.Series:
        """:func:`~baba.eda.inference.string_values` of column ``name`` (cached; read-only)."""
        if name not in self._texts:
            self._texts[name] = string_values(self.df[name])
        return self._texts[name]


def duplicates_after_safe_steps(df: pd.DataFrame) -> int:
    """How many rows the safe clean's duplicate step removes.

    The safe clean removes invisible characters, trims spaces, turns blank text into
    missing values and removes empty rows *before* it removes duplicates, so rows that
    differed only in those ways become duplicates (and empty rows are gone). The same
    operations are run here on a copy, so the preview and the clean always agree.
    """
    from baba.cleaning.duplicates import drop_empty_rows  # noqa: PLC0415 (import cycle)
    from baba.cleaning.text import (  # noqa: PLC0415
        normalize_unicode_spaces,
        trim_whitespace,
        whitespace_to_missing,
    )

    current = df
    for step in (normalize_unicode_spaces, trim_whitespace, whitespace_to_missing):
        current = step(current).data
    current = drop_empty_rows(current).data
    return int(duplicate_mask(current).sum())


def check_duplicate_rows(ctx: CheckContext) -> list[QualityIssue]:
    df, _, _, _ = ctx
    count = int(duplicate_mask(df).sum())
    if not count:
        return []  # duplicate removal is only proposed when rows repeat exactly
    removed = duplicates_after_safe_steps(df)
    pct = 100.0 * count / len(df)
    description = f"{count} row(s) ({pct:.1f}%) exactly repeat an earlier row."
    if removed != count:
        description += (
            f" After the safe text clean-up (invisible characters, surrounding spaces, "
            f"blank text) and the removal of empty rows, {removed} row(s) repeat an earlier "
            f"row; the safe clean removes {removed}."
        )
    return [
        QualityIssue(
            check="duplicate_rows",
            title="Exact duplicate rows",
            description=description,
            columns=[],
            affected_count=removed,
            severity=HIGH if 100.0 * max(count, removed) / len(df) >= 10 else MEDIUM,
            recommendation="Remove exact duplicates, keeping the first occurrence. If repeated "
            "rows can be legitimate (e.g. repeated transactions), review first.",
            operation="drop_duplicates" if removed else None,
            safe_to_automate=bool(removed),
        )
    ]


def check_empty_rows(ctx: CheckContext) -> list[QualityIssue]:
    df, _, _, _ = ctx
    count = int(df.isna().all(axis=1).sum())
    if not count:
        return []
    return [
        QualityIssue(
            check="empty_rows",
            title="Fully empty rows",
            description=f"{count} row(s) contain no values at all.",
            columns=[],
            affected_count=count,
            severity=LOW,
            recommendation="Remove fully empty rows; they carry no information.",
            operation="drop_empty_rows",
            safe_to_automate=True,
        )
    ]


def check_empty_columns(ctx: CheckContext) -> list[QualityIssue]:
    df, _, _, _ = ctx
    cols = [str(c) for c in df.columns[df.isna().all(axis=0)]]
    if not cols:
        return []
    return [
        QualityIssue(
            check="empty_columns",
            title="Fully empty columns",
            description=f"{len(cols)} column(s) contain no values: {', '.join(cols[:10])}.",
            columns=cols,
            affected_count=len(cols),
            severity=LOW,
            recommendation="Remove fully empty columns; they carry no information.",
            operation="drop_empty_columns",
            safe_to_automate=True,
        )
    ]


def _text_columns(ctx: CheckContext) -> list[tuple[str, pd.Series]]:
    df, _, types, _ = ctx
    return [
        (name, ctx.texts(name))
        for name, info in types.items()
        if info.semantic_type in (CATEGORICAL, MIXED) and is_text_like(df[name])
    ]


def check_whitespace(ctx: CheckContext) -> list[QualityIssue]:
    issues: list[QualityIssue] = []
    only: dict[str, int] = {}
    pad: dict[str, int] = {}
    for name, texts in _text_columns(ctx):
        if texts.empty:
            continue
        stripped = texts.str.strip()
        blank = stripped == ""
        if blank.any():
            only[name] = int(blank.sum())
        padded = (~blank) & (stripped != texts)
        if padded.any():
            pad[name] = int(padded.sum())
    only_count, pad_count = sum(only.values()), sum(pad.values())
    if only:
        issues.append(
            QualityIssue(
                check="whitespace_only",
                title="Whitespace-only values",
                description=f"{only_count} value(s) consist only of spaces/tabs; they are "
                "effectively missing but are not counted as missing.",
                columns=list(only),
                affected_count=only_count,
                column_counts=only,
                severity=MEDIUM,
                recommendation="Convert whitespace-only strings to missing values.",
                operation="whitespace_to_missing",
                safe_to_automate=True,
            )
        )
    if pad:
        issues.append(
            QualityIssue(
                check="leading_trailing_whitespace",
                title="Leading or trailing whitespace",
                description=f"{pad_count} value(s) have leading or trailing whitespace, which "
                "makes equal values look different.",
                columns=list(pad),
                affected_count=pad_count,
                column_counts=pad,
                severity=LOW,
                recommendation="Trim leading and trailing whitespace.",
                operation="trim_whitespace",
                safe_to_automate=True,
            )
        )
    return issues


def check_invisible_characters(ctx: CheckContext) -> list[QualityIssue]:
    counts: dict[str, int] = {}
    for name, texts in _text_columns(ctx):
        hits = texts.str.contains(_INVISIBLE_RE, regex=True)
        if hits.any():
            # Confirm each candidate: joiners and flag tags inside emoji are kept, so
            # they are not findings (the check and the cleaning step must agree).
            mask = hits.to_numpy(dtype=bool, copy=True)
            mask[mask] = texts[mask].map(has_invisible).to_numpy(dtype=bool)
            hits = pd.Series(mask, index=texts.index)
        if hits.any():
            counts[name] = int(hits.sum())
    if not counts:
        return []
    count = sum(counts.values())
    return [
        QualityIssue(
            check="invisible_characters",
            title="Invisible or non-breaking space characters",
            description=f"{count} value(s) contain zero-width or other invisible characters, "
            "control characters or special spaces (such as non-breaking spaces), which look "
            "identical to normal text but compare differently.",
            columns=list(counts),
            affected_count=count,
            column_counts=counts,
            severity=LOW,
            recommendation="Remove invisible and control characters and replace special "
            "spaces with normal spaces.",
            operation="normalize_unicode_spaces",
            safe_to_automate=True,
        )
    ]


def _dominant_mapping(
    counts: pd.Series, key_func: Callable[[str], str]
) -> tuple[dict[str, str], int, int]:
    """Map every raw value to the most frequent raw form sharing its key.

    Returns (mapping, number of groups with variants, number of values that
    would change).
    """
    groups: dict[str, list[tuple[str, int]]] = {}
    for value, count in counts.items():
        key = key_func(str(value))
        if key:
            groups.setdefault(key, []).append((str(value), int(count)))
    mapping: dict[str, str] = {}
    variant_groups = 0
    changed = 0
    for members in groups.values():
        forms = {m.strip() for m, _ in members}
        if len(forms) < 2:
            continue
        variant_groups += 1
        totals: dict[str, int] = {}
        for raw, count in members:
            totals[raw.strip()] = totals.get(raw.strip(), 0) + count
        dominant = max(sorted(totals), key=lambda f: totals[f])
        for raw, count in members:
            if raw.strip() != dominant:
                mapping[raw] = dominant
                # the safe clean trims the spaces first; the trimmed form needs mapping too
                mapping.setdefault(raw.strip(), dominant)
                changed += count
    return mapping, variant_groups, changed


def check_inconsistent_categories(ctx: CheckContext) -> list[QualityIssue]:
    _, profile, types, config = ctx
    issues: list[QualityIssue] = []
    for name, info in types.items():
        p = profile[name]
        if info.semantic_type != CATEGORICAL or p.is_potential_identifier:
            continue
        if info.numeric_as_text or info.date_info is not None:
            continue
        if not 1 < p.distinct <= config.max_frequency_table:
            continue
        counts = ctx.texts(name).value_counts()
        if info.boolean_like_text:
            forms = {str(v).strip().casefold() for v in counts.index}
            if len(forms) > 2:
                issues.append(
                    QualityIssue(
                        check="inconsistent_boolean",
                        title="Inconsistent yes/no representation",
                        description=f"Column '{name}' encodes two states with {len(forms)} "
                        f"different spellings ({', '.join(sorted(forms)[:6])}).",
                        columns=[name],
                        affected_count=int(counts.sum()),
                        severity=MEDIUM,
                        recommendation="Convert to a boolean column (true/false). Review the "
                        "mapping of each spelling first.",
                        operation="convert_type",
                        params={"target": "boolean"},
                    )
                )
                continue
        case_map, case_groups, case_changed = _dominant_mapping(
            counts, lambda v: v.strip().casefold()
        )
        if case_groups:
            issues.append(
                QualityIssue(
                    check="inconsistent_casing",
                    title="Inconsistent text casing",
                    description=f"Column '{name}' has {case_groups} value(s) written with "
                    f"different capitalisation ({case_changed} cells differ from the most "
                    "common form).",
                    columns=[name],
                    affected_count=case_changed,
                    severity=MEDIUM,
                    recommendation="Standardise each value to its most frequent spelling. "
                    "Check that differently-cased values really mean the same thing.",
                    operation="map_categories",
                    params={"mapping": case_map},
                )
            )
        repr_map, _, _ = _dominant_mapping(counts, lambda v: _NON_WORD_RE.sub("", v.casefold()))
        extra = {k: v for k, v in repr_map.items() if k.strip().casefold() != v.casefold()}
        if extra:
            changed = int(sum(counts.get(k, 0) for k in extra))
            issues.append(
                QualityIssue(
                    check="inconsistent_representation",
                    title="Inconsistent category representations",
                    description=f"Column '{name}' has values that differ only in punctuation "
                    f"or spacing (e.g. {_example_pairs(extra)}).",
                    columns=[name],
                    affected_count=changed,
                    severity=MEDIUM,
                    recommendation="Map variants to a single representation after confirming "
                    "they mean the same thing.",
                    operation="map_categories",
                    params={"mapping": {**extra}},
                )
            )
    return issues


def _example_pairs(mapping: dict[str, str], limit: int = 3) -> str:
    items = list(mapping.items())[:limit]
    return ", ".join(f"'{_clip(k)}' vs '{_clip(v)}'" for k, v in items)


def _clip(value: str, limit: int = 25) -> str:
    return value if len(value) <= limit else value[: limit - 1] + "…"


def check_mixed_types(ctx: CheckContext) -> list[QualityIssue]:
    _, _, types, config = ctx
    issues: list[QualityIssue] = []
    for name, info in types.items():
        if info.semantic_type == MIXED:
            kinds = ", ".join(f"{k}: {v}" for k, v in info.value_types.items())
            issues.append(
                QualityIssue(
                    check="mixed_types",
                    title="Mixed data types",
                    description=f"Column '{name}' mixes Python value types ({kinds}).",
                    columns=[name],
                    affected_count=int(
                        sum(info.value_types.values()) - max(info.value_types.values())
                    ),
                    severity=MEDIUM,
                    recommendation="Decide on one type for the column. Converting to text "
                    "keeps every value; converting to numbers turns non-numbers into missing.",
                    operation="convert_type",
                    params={"target": "string"},
                )
            )
        elif (
            info.semantic_type == CATEGORICAL
            and 0.5 <= info.numeric_text_ratio < config.numeric_text_threshold
        ):
            texts = ctx.texts(name)
            non_numeric = int((~numeric_text_mask(texts)).sum())
            issues.append(
                QualityIssue(
                    check="mixed_types",
                    title="Mostly numeric text with non-numeric values",
                    description=f"Column '{name}' is {info.numeric_text_ratio:.0%} numeric "
                    f"text but {non_numeric} value(s) are not numbers.",
                    columns=[name],
                    affected_count=non_numeric,
                    severity=MEDIUM,
                    recommendation="Inspect the non-numeric values; they may be codes, "
                    "placeholders or entry errors.",
                )
            )
    return issues


def check_numeric_as_text(ctx: CheckContext) -> list[QualityIssue]:
    _, _, types, _ = ctx
    issues: list[QualityIssue] = []
    for name, info in types.items():
        if not info.numeric_as_text:
            continue
        texts = ctx.texts(name)
        failing = int((~numeric_text_mask(texts, decimal_comma=info.decimal_comma)).sum())
        if info.decimal_comma:
            separators: dict[str, Any] = {
                "decimal_separator": ",",
                "thousands_separator": "."
                if texts.str.contains(r"\d\.\d{3},", regex=True).any()
                else None,
            }
            style = ", written with a decimal comma (e.g. 1,5)"
        else:
            thousands = bool(texts.str.contains(",", regex=False).any())
            separators = {"thousands_separator": "," if thousands else None}
            style = ", some with thousands separators" if thousands else ""
        leading_zero = int(texts.str.strip().str.match(r"^[+-]?0\d").sum())
        if leading_zero:
            style += f"; {leading_zero} value(s) have leading zeros and may be codes"
            # Converting would silently drop the zeros (e.g. ZIP codes, account
            # numbers), so no conversion is proposed: a person must decide.
            issues.append(
                QualityIssue(
                    check="numeric_as_text",
                    title="Numbers stored as text",
                    description=f"Column '{name}' holds numbers as text "
                    f"({info.numeric_text_ratio:.0%} of values parse as numbers" + style + ").",
                    columns=[name],
                    affected_count=len(texts),
                    severity=LOW,
                    recommendation="Leading zeros suggest codes or identifiers, which should "
                    "stay text. Convert to numbers only if the zeros carry no meaning "
                    "(add a convert_type operation yourself).",
                )
            )
            continue
        issues.append(
            QualityIssue(
                check="numeric_as_text",
                title="Numbers stored as text",
                description=f"Column '{name}' holds numbers as text "
                f"({info.numeric_text_ratio:.0%} of values parse as numbers" + style + ").",
                columns=[name],
                affected_count=len(texts),
                severity=MEDIUM,
                recommendation="Convert to a numeric type. "
                + (
                    f"The conversion stops at the {failing} value(s) that are not numbers, "
                    "unless you let them become missing (errors: coerce). "
                    if failing
                    else ""
                )
                + "Codes with leading zeros (e.g. ZIP codes) should stay text.",
                operation="convert_type",
                params={"target": "numeric", **separators},
            )
        )
    return issues


def check_dates(ctx: CheckContext) -> list[QualityIssue]:
    _, profile, types, _ = ctx
    issues: list[QualityIssue] = []
    for name, info in types.items():
        date = info.date_info
        if date is None:
            continue
        p = profile[name]
        if date.ambiguous:
            issues.append(
                QualityIssue(
                    check="ambiguous_dates",
                    title="Ambiguous date format",
                    description=f"Column '{name}' contains dates that can be read as "
                    "day/month or month/day. No interpretation has been assumed.",
                    columns=[name],
                    affected_count=p.non_null,
                    severity=MEDIUM,
                    recommendation="Choose the correct format explicitly (e.g. '%d/%m/%Y' or "
                    f"'{date.alternative_format}') before converting.",
                    operation="parse_dates",
                    params={"format": None},
                )
            )
            continue
        if date.invalid_count:
            issues.append(
                QualityIssue(
                    check="invalid_dates",
                    title="Potentially invalid dates",
                    description=f"Column '{name}' looks like dates in format {date.format!r}, "
                    f"but {date.invalid_count} value(s) do not match it.",
                    columns=[name],
                    affected_count=date.invalid_count,
                    severity=MEDIUM,
                    recommendation="Review the non-matching values. Parsing stops at them, "
                    "unless you let them become missing (errors: coerce).",
                    operation="parse_dates",
                    params={"format": date.format},
                )
            )
        else:
            issues.append(
                QualityIssue(
                    check="dates_as_text",
                    title="Dates stored as text",
                    description=f"Column '{name}' holds dates as text in format {date.format!r}.",
                    columns=[name],
                    affected_count=date.valid_count,
                    severity=LOW,
                    recommendation="Convert to a datetime type to enable date analysis.",
                    operation="parse_dates",
                    params={"format": date.format},
                )
            )
    return issues


def check_constant_columns(ctx: CheckContext) -> list[QualityIssue]:
    df, profile, _, _ = ctx
    issues: list[QualityIssue] = []
    # Missing cells in fully empty rows are reported (and removed) separately,
    # so they should not turn a constant column into a "flag".
    occupied = df.notna().any(axis=1)

    def gaps(name: str) -> int:
        return int(df.loc[occupied, name].isna().sum())

    constant = [p.name for p in profile if p.is_constant]
    # Truly constant: the same value in every row. Safe to propose removal.
    cols = [name for name in constant if gaps(name) == 0]
    if cols:
        issues.append(
            QualityIssue(
                check="constant_columns",
                title="Constant columns",
                description=f"{len(cols)} column(s) hold the same value in every row: "
                f"{', '.join(cols[:10])}.",
                columns=cols,
                affected_count=len(cols),
                severity=LOW,
                recommendation="Constant columns add no analytical information; consider "
                "removing them unless they are needed for context.",
                operation="drop_columns",
            )
        )
    # One value plus missing: usually a flag ("coupon used" vs blank), so the
    # missingness itself carries information. Never propose dropping these.
    flags = [name for name in constant if gaps(name) > 0]
    if flags:
        issues.append(
            QualityIssue(
                check="single_value_with_missing",
                title="Single value plus missing",
                description=f"{len(flags)} column(s) contain one distinct value and otherwise "
                f"missing cells: {', '.join(flags[:10])}. These often act as yes/blank flags.",
                columns=flags,
                affected_count=len(flags),
                severity=INFO,
                recommendation="Do not drop these automatically: whether a value is present may "
                "be the information. Consider recoding them as an explicit indicator, e.g. "
                "filling missing with a 'None' category, after checking the meaning.",
            )
        )
    return issues


def check_identifiers(ctx: CheckContext) -> list[QualityIssue]:
    _, profile, _, _ = ctx
    cols = [p.name for p in profile if p.is_potential_identifier]
    if not cols:
        return []
    return [
        QualityIssue(
            check="potential_identifiers",
            title="Potential identifier columns",
            description=f"{len(cols)} column(s) look like identifiers (unique per row): "
            f"{', '.join(cols[:10])}.",
            columns=cols,
            affected_count=len(cols),
            severity=INFO,
            recommendation="Exclude identifiers from statistical analysis and never impute "
            "them. Use them as keys for duplicate checks.",
        )
    ]


def check_missingness(ctx: CheckContext) -> list[QualityIssue]:
    _, profile, _, config = ctx
    issues: list[QualityIssue] = []
    for p in profile:
        if p.semantic_type == "empty" or p.missing == 0:
            continue
        if p.missing_percent >= config.high_missing_threshold:
            flag_like = p.is_constant  # one value + blanks: presence is the information
            issues.append(
                QualityIssue(
                    check="high_missingness",
                    title="High share of missing values",
                    description=f"Column '{p.name}' is {p.missing_percent:.1f}% missing."
                    + (
                        " Its only value is present/absent, so it may be a flag."
                        if flag_like
                        else ""
                    ),
                    columns=[p.name],
                    affected_count=p.missing,
                    severity=HIGH,
                    recommendation=(
                        "Keep it: recode it as an explicit indicator rather than dropping it."
                        if flag_like
                        else "Review whether the column is still useful. Removing it loses the "
                        "remaining values; imputing would mostly invent data."
                    ),
                    operation=None if flag_like else "drop_columns",
                )
            )
        elif p.missing_percent >= config.moderate_missing_threshold:
            issues.append(
                QualityIssue(
                    check="moderate_missingness",
                    title="Notable share of missing values",
                    description=f"Column '{p.name}' is {p.missing_percent:.1f}% missing.",
                    columns=[p.name],
                    affected_count=p.missing,
                    severity=MEDIUM,
                    recommendation="Check whether values are missing for a systematic reason "
                    "before choosing a treatment.",
                )
            )
    return issues


def check_suspicious_values(ctx: CheckContext) -> list[QualityIssue]:
    df, _, types, _ = ctx
    issues: list[QualityIssue] = []
    for name, info in types.items():
        series = df[name]
        if info.semantic_type in (CATEGORICAL, MIXED) and is_text_like(series):
            texts = ctx.texts(name)
            normalized = texts.str.strip().str.casefold()
            hits = normalized.isin(PLACEHOLDER_TOKENS)
            if hits.any():
                found = sorted(set(texts[hits].str.strip()))
                issues.append(
                    QualityIssue(
                        check="placeholder_values",
                        title="Possible placeholder values",
                        description=f"Column '{name}' contains {int(hits.sum())} value(s) that "
                        f"often stand for 'missing' ({', '.join(map(repr, found[:6]))}).",
                        columns=[name],
                        affected_count=int(hits.sum()),
                        severity=MEDIUM,
                        recommendation="If these mean 'no value', convert them to missing. "
                        "Keep them if they are meaningful categories.",
                        operation="replace_with_missing",
                        params={"values": found},
                    )
                )
        elif info.semantic_type == NUMERIC:
            values = pd.to_numeric(series, errors="coerce").astype("float64")
            inf_count = int(np.isinf(values).sum())
            if inf_count:
                issues.append(
                    QualityIssue(
                        check="infinite_values",
                        title="Infinite values",
                        description=f"Column '{name}' contains {inf_count} infinite value(s), "
                        "usually the result of a division by zero.",
                        columns=[name],
                        affected_count=inf_count,
                        severity=MEDIUM,
                        recommendation="Convert infinite values to missing.",
                        operation="replace_with_missing",
                        params={"values": ["inf", "-inf"]},
                    )
                )
            sentinels = _numeric_sentinels(values)
            if sentinels:
                count = int(values.isin(sentinels).sum())
                issues.append(
                    QualityIssue(
                        check="sentinel_values",
                        title="Possible numeric placeholder codes",
                        description=f"Column '{name}' contains extreme code-like values "
                        f"({', '.join(str(int(s)) for s in sentinels)}) in {count} row(s).",
                        columns=[name],
                        affected_count=count,
                        severity=MEDIUM,
                        recommendation="Codes such as -999 often mean 'unknown'. If so, "
                        "convert them to missing so they do not distort statistics.",
                        operation="replace_with_missing",
                        params={"values": [float(s) for s in sentinels]},
                    )
                )
    return issues


def _numeric_sentinels(values: pd.Series) -> list[float]:
    finite = values[is_finite(values)]
    if len(finite) < 10:
        return []
    present = [s for s in NUMERIC_SENTINELS if (finite == s).any()]
    if not present:
        return []
    rest = finite[~finite.isin(present)]
    if len(rest) < 5:
        return []
    q1, q3 = np.percentile(rest, [25, 75])
    iqr = q3 - q1
    if iqr == 0:
        return []
    return [float(s) for s in present if s < q1 - 3 * iqr or s > q3 + 3 * iqr]


def check_high_cardinality(ctx: CheckContext) -> list[QualityIssue]:
    _, profile, types, _ = ctx
    cols = [
        p.name
        for p in profile
        if p.categorical
        and p.categorical.high_cardinality
        and not p.is_potential_identifier
        # dates and numbers written as text are reported as such, not as free text
        and types[p.name].date_info is None
        and not types[p.name].numeric_as_text
    ]
    if not cols:
        return []
    return [
        QualityIssue(
            check="high_cardinality",
            title="High-cardinality text columns",
            description=f"{len(cols)} text column(s) have almost as many distinct values as "
            f"rows: {', '.join(cols[:10])}.",
            columns=cols,
            affected_count=len(cols),
            severity=INFO,
            recommendation="These are likely free text or keys rather than categories; "
            "frequency analysis is of limited use.",
        )
    ]


ALL_CHECKS: tuple[Callable[[CheckContext], list[QualityIssue]], ...] = (
    check_duplicate_rows,
    check_empty_rows,
    check_empty_columns,
    check_whitespace,
    check_invisible_characters,
    check_inconsistent_categories,
    check_mixed_types,
    check_numeric_as_text,
    check_dates,
    check_constant_columns,
    check_identifiers,
    check_missingness,
    check_suspicious_values,
    check_high_cardinality,
    *EXTENDED_CHECKS,
)


def run_quality_checks(
    df: pd.DataFrame,
    config: BABAConfig = DEFAULT_CONFIG,
    profile: DatasetProfile | None = None,
    types: dict[str, ColumnTypeInfo] | None = None,
) -> QualityReport:
    """Run every quality check and return the findings sorted by severity."""
    types = types if types is not None else infer_types(df, config)
    profile = profile if profile is not None else profile_dataset(df, config, types)
    ctx = CheckContext(df, profile, types, config)
    issues: list[QualityIssue] = []
    for check in ALL_CHECKS:
        issues.extend(check(ctx))
    issues.sort(key=lambda i: SEVERITY_ORDER[i.severity])
    for number, issue in enumerate(issues, start=1):
        issue.issue_id = f"Q{number:03d}"
    return QualityReport(issues)


__all__ = ["QualityIssue", "QualityReport", "run_quality_checks"]
