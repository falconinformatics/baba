"""Turn analysis findings into a reviewable :class:`CleaningPlan`.

Safe operations are pre-approved. Everything that can change the interpretation of
the data is proposed unapproved, with its rationale and risks, so a person decides.
The operations are listed in the order in which they have to run
(see :data:`baba.cleaning.base.RUN_ORDER`).
"""

from __future__ import annotations

from baba._numbers import significant
from baba.cleaning.plan import CleaningOperation, CleaningPlan
from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda.missing import MissingValueReport
from baba.eda.outliers import OutlierReport
from baba.eda.profiling import DatasetProfile
from baba.quality.checks import QualityIssue, QualityReport

RISKS: dict[str, str] = {
    "normalize_unicode_spaces": "Very low: invisible control characters are removed and "
    "special spaces become plain spaces. Joiners used in Persian, Arabic and Indic text and "
    "in emoji are kept.",
    "trim_whitespace": "Very low: values that intentionally start/end with spaces change.",
    "whitespace_to_missing": "Low: blank text becomes missing and is counted as missing.",
    "drop_empty_rows": "None: the rows contain no values.",
    "drop_empty_columns": "None: the columns contain no values.",
    "drop_duplicates": "Low: legitimately repeated records (e.g. identical transactions) "
    "would be merged.",
    "map_categories": "Values that look alike may mean different things; check the mapping.",
    "convert_type": "Changes how values are interpreted; codes with leading zeros lose them "
    "when converted to numbers.",
    "parse_dates": "A wrong format silently swaps day and month or produces missing dates.",
    "replace_with_missing": "The replaced values may be meaningful categories rather than "
    "placeholders.",
    "drop_columns": "All values in the column are permanently removed from the cleaned data.",
    "impute_mean": "Reduces variance and is pulled by outliers; imputed values are not real "
    "observations.",
    "impute_median": "Reduces variance; imputed values are not real observations.",
    "impute_mode": "Inflates the most frequent category.",
    "fill_missing_category": "Adds a new category value that downstream code must handle.",
    "replace_values": "Every occurrence changes, including ones that were right.",
    "find_replace_text": "Also changes the text inside longer words; check the preview.",
    "invalid_to_missing": "The values outside the limits are lost from the cleaned data.",
    "standardize_units": "A wrong factor changes every value; check the preview.",
    "clean_identifier": "Identifiers no longer match other files that keep the old form.",
    "parse_dates_mixed": "Formats are tried in order: 03/04 is read by the first that fits.",
    "round_numbers": "The removed digits are lost from the cleaned data.",
    "impute_by_group": "Imputed values are not real observations and make groups look alike.",
    "drop_missing_rows": "The other values of the removed rows are lost.",
    "drop_sparse_rows": "The remaining values of the removed rows are lost.",
    "drop_duplicates_by_keys": "Rows with the same key may differ in other columns.",
    "standardize_case": "Codes and names in which case matters would change.",
    "fill_value": "The filled values are not observations.",
    "treat_outliers": "Extreme values may be correct; clipping changes real observations.",
}

_SAFE_ORDER = (
    "normalize_unicode_spaces",
    "trim_whitespace",
    "whitespace_to_missing",
    "drop_empty_columns",
    "drop_empty_rows",
    "drop_duplicates",
)


def _from_issue(issue: QualityIssue, operation: str | None = None) -> CleaningOperation:
    op_name = operation or issue.operation
    assert op_name is not None
    columns = [] if op_name in ("drop_duplicates", "drop_empty_rows") else list(issue.columns)
    return CleaningOperation(
        operation=op_name,
        columns=columns,
        params=dict(issue.params),
        issue=issue.title,
        rationale=f"{issue.description} {issue.recommendation}",
        risks=RISKS.get(op_name, ""),
        source_issue=issue.issue_id,
    )


def recommend_cleaning(
    quality: QualityReport,
    missing: MissingValueReport,
    profile: DatasetProfile,
    outliers: OutlierReport | None = None,
    config: BABAConfig = DEFAULT_CONFIG,
) -> CleaningPlan:
    """Build a cleaning plan from quality findings and missing-value analysis."""
    plan = CleaningPlan()
    actionable = [i for i in quality.issues if i.operation is not None]

    # 1. Safe operations in a fixed, sensible order.
    for name in _SAFE_ORDER:
        for issue in actionable:
            if issue.operation == name and issue.safe_to_automate:
                plan.operations.append(_from_issue(issue))

    # 2. Approval-required operations derived from quality issues.
    dropped: set[str] = set()
    for issue in actionable:
        if issue.safe_to_automate:
            continue
        if issue.operation == "parse_dates" and issue.params.get("format") is None:
            plan.notes.append(
                f"{issue.columns[0]}: date format is ambiguous. Add a parse_dates operation "
                "with an explicit format once you know whether it is day- or month-first."
            )
            continue
        if issue.operation == "drop_columns":
            dropped.update(issue.columns)
        op = _from_issue(issue)
        if op.operation == "convert_type" and op.params.get("target") == "numeric":
            op.params.setdefault("errors", "raise")
        plan.operations.append(op)

    # 3. Missing-value treatments (never for identifiers, dates or columns being dropped).
    for col in missing.columns:
        op_name = col.suggested_operation
        if op_name is None or col.column in dropped:
            if op_name is None:
                plan.notes.append(f"{col.column}: {col.suggestion}")
            continue
        if op_name in ("drop_empty_columns", "drop_columns"):
            continue  # already covered by the quality findings
        if profile[col.column].numeric_as_text:
            plan.notes.append(f"{col.column}: convert to numeric before imputing missing values.")
            continue
        plan.operations.append(
            CleaningOperation(
                operation=op_name,
                columns=[col.column],
                issue="Missing values",
                rationale=f"{col.missing} missing value(s) ({col.missing_percent:.1f}%). "
                f"{col.suggestion}",
                risks=RISKS.get(op_name, ""),
            )
        )

    # 4. Outliers: proposed only, never applied without approval.
    if outliers is not None:
        for result in outliers.flagged_columns():
            if result.column in dropped or profile[result.column].is_potential_identifier:
                continue
            plan.operations.append(
                CleaningOperation(
                    operation="treat_outliers",
                    columns=[result.column],
                    params={"method": outliers.method, "action": "clip"},
                    issue="Statistical outliers",
                    rationale=f"{result.count} value(s) ({result.percent:.1f}%) fall outside "
                    f"[{significant(result.lower)}, {significant(result.upper)}] "
                    f"by the {outliers.method.upper()} "
                    "method. Review them before deciding; they may be valid.",
                    risks=RISKS["treat_outliers"],
                )
            )
    return plan.in_run_order()
