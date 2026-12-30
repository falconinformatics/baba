"""Post-cleaning validation: compare the original and cleaned datasets."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import pandas as pd

from baba._numbers import significant
from baba._series import is_finite
from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda.inference import MIXED, NUMERIC, ColumnTypeInfo, infer_types
from baba.eda.outliers import detect_outliers
from baba.eda.overview import duplicate_mask
from baba.history.operations import FAILED, SUCCESS, OperationRecord

if TYPE_CHECKING:
    from baba.features.base import FeatureRecord

ERROR, WARNING, INFO = "error", "warning", "info"


@dataclass
class ValidationCheck:
    name: str
    passed: bool
    severity: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


@dataclass
class ValidationReport:
    comparison: pd.DataFrame
    dtype_changes: list[dict[str, str]]
    checks: list[ValidationCheck]
    warnings: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        """True when no error-level check failed (warnings do not fail validation)."""
        return all(c.passed for c in self.checks if c.severity == ERROR)

    def failed_checks(self) -> list[ValidationCheck]:
        return [c for c in self.checks if not c.passed]

    def checks_frame(self) -> pd.DataFrame:
        return pd.DataFrame.from_records(
            [c.to_dict() for c in self.checks], columns=["name", "passed", "severity", "message"]
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "comparison": self.comparison.to_dict(orient="records"),
            "dtype_changes": list(self.dtype_changes),
            "checks": [c.to_dict() for c in self.checks],
            "warnings": list(self.warnings),
        }


def dataset_metrics(
    df: pd.DataFrame, config: BABAConfig, types: dict[str, ColumnTypeInfo]
) -> dict[str, float]:
    """The before/after comparison metrics of one dataset (see :func:`validate_cleaning`)."""
    null = df.isna()
    cells = df.shape[0] * df.shape[1]
    missing = int(null.to_numpy().sum())
    outliers = detect_outliers(df, "iqr", config, types)
    return {
        "Rows": len(df),
        "Columns": df.shape[1],
        "Missing cells": missing,
        "Missing (%)": round(100.0 * missing / cells, 2) if cells else 0.0,
        "Duplicate rows": int(duplicate_mask(df).sum()) if len(df) else 0,
        "Empty rows": int(null.all(axis=1).sum()) if df.shape[1] else 0,
        "Empty columns": int(null.all(axis=0).sum()) if len(df) else 0,
        "IQR outliers (numeric columns)": outliers.total_flagged,
        "Numeric columns": sum(1 for t in types.values() if t.semantic_type == NUMERIC),
    }


def validate_cleaning(
    original: pd.DataFrame,
    cleaned: pd.DataFrame,
    records: list[OperationRecord],
    *,
    original_intact: bool = True,
    config: BABAConfig = DEFAULT_CONFIG,
    original_types: dict[str, ColumnTypeInfo] | None = None,
    cleaned_types: dict[str, ColumnTypeInfo] | None = None,
    original_metrics: dict[str, float] | None = None,
    features: Sequence[FeatureRecord] = (),
) -> ValidationReport:
    """Compare ``original`` and ``cleaned`` and check the cleaning history explains every change.

    ``original_types``/``cleaned_types`` may pass already inferred column types and
    ``original_metrics`` the :func:`dataset_metrics` of ``original`` (the engine caches
    both, because the original never changes) to avoid computing them again. ``features``
    are the applied feature engineering steps, whose new columns are expected.
    """
    done = [r for r in records if r.status == SUCCESS]
    before_types = original_types if original_types is not None else infer_types(original, config)
    after_types = cleaned_types if cleaned_types is not None else infer_types(cleaned, config)
    before = (
        original_metrics
        if original_metrics is not None
        else dataset_metrics(original, config, before_types)
    )
    after = dataset_metrics(cleaned, config, after_types)
    rows = [
        {"metric": k, "before": before[k], "after": after[k], "change": after[k] - before[k]}
        for k in before
    ]
    rows.append(
        {
            "metric": "Records affected by cleaning",
            "before": 0,
            "after": sum(r.affected_rows for r in done),
            "change": sum(r.affected_rows for r in done),
        }
    )
    rows.append(
        {
            "metric": "Cells affected by cleaning",
            "before": 0,
            "after": sum(r.affected_cells for r in done),
            "change": sum(r.affected_cells for r in done),
        }
    )
    comparison = pd.DataFrame(rows, columns=["metric", "before", "after", "change"])

    checks: list[ValidationCheck] = []
    warnings: list[str] = []

    checks.append(
        ValidationCheck(
            "original_unchanged",
            original_intact,
            ERROR,
            "The original dataset is unchanged."
            if original_intact
            else "The original dataset was modified after loading.",
        )
    )

    removed_rows = sum(r.removed_rows for r in done)
    actual_removed = len(original) - len(cleaned)
    checks.append(
        ValidationCheck(
            "no_unexpected_row_loss",
            bool(removed_rows == actual_removed and cleaned.index.isin(original.index).all()),
            ERROR,
            f"{actual_removed} row(s) removed; the cleaning history accounts for {removed_rows}.",
        )
    )

    removed_cols = {c for r in done for c in r.removed_columns}
    lost = set(map(str, original.columns)) - set(map(str, cleaned.columns))
    added = set(map(str, cleaned.columns)) - set(map(str, original.columns))
    created = {name for record in features for name in record.outputs}
    unexplained = added - created
    vanished = created - added - removed_cols
    checks.append(
        ValidationCheck(
            "no_unexpected_column_loss",
            lost == removed_cols - created and not unexplained and not vanished,
            ERROR,
            f"{len(lost)} column(s) removed ({', '.join(sorted(lost)) or 'none'}); history "
            f"accounts for {len(removed_cols & lost)}."
            + (
                f" {len(added & created)} column(s) added by feature engineering."
                if created
                else ""
            )
            + (
                f" Unexpected new column(s): {', '.join(sorted(unexplained))}."
                if unexplained
                else ""
            )
            + (f" Missing feature column(s): {', '.join(sorted(vanished))}." if vanished else ""),
        )
    )

    modified = {c for r in done for c in r.modified_columns}
    untouched = [c for c in cleaned.columns if c in original.columns and c not in modified]
    changed_untouched = []
    for col in untouched:
        reference = original.loc[cleaned.index, col]
        if not reference.equals(cleaned[col]):
            changed_untouched.append(str(col))
    checks.append(
        ValidationCheck(
            "untouched_columns_unchanged",
            not changed_untouched,
            ERROR,
            "Columns not targeted by any operation are identical to the original."
            if not changed_untouched
            else f"Columns changed without a recorded operation: {', '.join(changed_untouched)}",
        )
    )

    unverified = [r for r in done if r.verified is False]
    checks.append(
        ValidationCheck(
            "operations_verified",
            not unverified,
            WARNING,
            "Every operation passed its post-condition check."
            if not unverified
            else "Post-condition not met for: "
            + ", ".join(f"{r.operation} ({r.operation_id})" for r in unverified),
        )
    )
    failed = [r for r in records if r.status == FAILED]
    checks.append(
        ValidationCheck(
            "no_failed_operations",
            not failed,
            WARNING,
            "All executed operations succeeded."
            if not failed
            else f"{len(failed)} operation(s) failed and were not applied: "
            + ", ".join(f"{r.operation} ({r.operation_id})" for r in failed),
        )
    )

    new_mixed = [
        c
        for c, info in after_types.items()
        if info.semantic_type == MIXED
        and before_types.get(c) is not None
        and before_types[c].semantic_type != MIXED
    ]
    checks.append(
        ValidationCheck(
            "data_types_valid",
            not new_mixed,
            WARNING,
            "No column acquired mixed value types."
            if not new_mixed
            else f"Column(s) now hold mixed value types: {', '.join(new_mixed)}",
        )
    )

    dtype_changes = [
        {"column": str(c), "before": str(original[c].dtype), "after": str(cleaned[c].dtype)}
        for c in cleaned.columns
        if c in original.columns and str(original[c].dtype) != str(cleaned[c].dtype)
    ]
    for change in dtype_changes:
        warnings.append(
            f"Column {change['column']!r} changed type from {change['before']} to "
            f"{change['after']}; check that its values are still interpreted correctly."
        )

    for record in done:
        for col in record.modified_columns:
            if col not in cleaned.columns or col not in original.columns:
                continue
            if record.operation in ("impute_mean", "impute_median"):
                warnings.extend(_distribution_shift(original[col], cleaned[col], col))
            if record.operation in ("convert_type", "parse_dates", "replace_with_missing"):
                extra = int(cleaned[col].isna().sum()) - int(original[col].isna().sum())
                if extra > 0:
                    warnings.append(
                        f"Column {col!r} has {extra} more missing value(s) than originally "
                        f"(after {record.operation})."
                    )
            if record.operation == "treat_outliers":
                warnings.append(
                    f"Outliers in {col!r} were treated; extreme but valid values may have changed."
                )
        warnings.extend(f"{record.operation}: {w}" for w in record.warnings)
    return ValidationReport(comparison, dtype_changes, checks, list(dict.fromkeys(warnings)))


def _distribution_shift(before: pd.Series, after: pd.Series, col: str) -> list[str]:
    b = pd.to_numeric(before, errors="coerce").astype("float64")
    a = pd.to_numeric(after, errors="coerce").astype("float64")
    b, a = b[is_finite(b)], a[is_finite(a)]
    if len(b) < 2 or len(a) < 2:
        return []
    std_b, std_a = float(b.std()), float(a.std())
    if std_b > 0 and abs(std_a - std_b) / std_b > 0.1:
        return [
            f"Imputation changed the standard deviation of {col!r} by "
            f"{100 * (std_a - std_b) / std_b:+.1f}% "
            f"(from {significant(std_b)} to {significant(std_a)})."
        ]
    return []
