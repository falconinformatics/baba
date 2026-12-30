"""Summary of a whole session: what was loaded, what changed and what is left.

Every number is taken from the analyses of the original and the current data; nothing here
estimates or assumes an improvement. A value that got worse is reported as such.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pandas as pd

from baba.quality.checks import SEVERITY_ORDER, QualityIssue, QualityReport
from baba.validation.rules import RuleReport

if TYPE_CHECKING:
    from baba.eda.overview import DatasetOverview
    from baba.features.base import FeatureRecord
    from baba.history.operations import OperationRecord
    from baba.quality.score import QualityScore
    from baba.validation.checks import ValidationReport

RESOLVED, REMAINING, NEW = "resolved", "remaining", "new"
#: Cleaning steps that turn values into missing ones on purpose.
MAKES_MISSING = ("whitespace_to_missing", "replace_with_missing", "invalid_to_missing")


@dataclass
class IssueChange:
    """One finding on one column (or the whole dataset), before and after."""

    check: str
    title: str
    column: str
    severity: str
    dimension: str
    status: str
    before: int
    after: int

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


@dataclass
class SessionResults:
    before: DatasetOverview
    after: DatasetOverview
    validation: ValidationReport
    rules: RuleReport
    score_before: QualityScore
    score_after: QualityScore
    issues: list[IssueChange]
    operations: list[OperationRecord]
    features: list[FeatureRecord]
    observations: list[str]
    #: Findings before and after as Quality Inspection counts them; ``issues`` has one entry
    #: per column, so a finding on three columns counts three times there.
    findings_before: int = 0
    findings_after: int = 0

    @property
    def status(self) -> str:
        """``PASS``, ``WARNING`` or ``FAIL`` from the validation checks and the rules."""
        if not self.validation.passed or self.rules.status == "FAIL":
            return "FAIL"
        failed = self.validation.failed_checks()
        return "WARNING" if failed or self.rules.status == "WARNING" else "PASS"

    def by_status(self, status: str) -> list[IssueChange]:
        return [i for i in self.issues if i.status == status]

    def issues_frame(self) -> pd.DataFrame:
        columns = ["status", "severity", "title", "column", "dimension", "before", "after"]
        return pd.DataFrame([i.to_dict() for i in self.issues], columns=columns)

    def scores_frame(self) -> pd.DataFrame:
        rows = [
            {"dimension": "Overall", "before": self.score_before.overall}
            | {"after": self.score_after.overall}
        ]
        rows += [
            {"dimension": b.name, "before": b.score, "after": a.score}
            for b, a in zip(self.score_before.dimensions, self.score_after.dimensions, strict=True)
        ]
        frame = pd.DataFrame(rows, columns=["dimension", "before", "after"])
        frame["change"] = frame["after"].astype(float) - frame["before"].astype(float)
        return frame

    def types_frame(self) -> pd.DataFrame:
        """Columns of the current data with their type then and now."""
        rows = []
        for name, now in self.after.column_types.items():
            then = self.before.column_types.get(name)
            rows.append(
                {
                    "column": name,
                    "original type": then or "(new column)",
                    "current type": now,
                    "stored as": self.after.storage_dtypes[name],
                }
            )
        return pd.DataFrame(rows, columns=["column", "original type", "current type", "stored as"])

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "before": self.before.to_dict(),
            "after": self.after.to_dict(),
            "score_before": self.score_before.to_dict(),
            "score_after": self.score_after.to_dict(),
            "validation": self.validation.to_dict(),
            "rules": self.rules.to_dict(),
            "issues": [i.to_dict() for i in self.issues],
            "operations": [r.to_dict() for r in self.operations],
            "features": [r.to_dict() for r in self.features],
            "observations": list(self.observations),
        }


def _by_column(report: QualityReport) -> dict[tuple[str, str], QualityIssue]:
    return {
        (issue.check, column): issue
        for issue in reversed(report.issues)
        for column in (issue.columns or [""])
    }


def compare_issues(before: QualityReport, after: QualityReport) -> list[IssueChange]:
    """Which findings are gone, still there or new, per check and column."""
    old, new = _by_column(before), _by_column(after)
    changes = []
    for key in {**old, **new}:
        then, now = old.get(key), new.get(key)
        issue = now or then
        assert issue is not None
        changes.append(
            IssueChange(
                check=issue.check,
                title=issue.title,
                column=key[1],
                severity=issue.severity,
                dimension=issue.dimension,
                status=RESOLVED if now is None else NEW if then is None else REMAINING,
                before=0 if then is None else then.count_for(key[1]),
                after=0 if now is None else now.count_for(key[1]),
            )
        )
    order = {NEW: 0, REMAINING: 1, RESOLVED: 2}
    changes.sort(key=lambda c: (order[c.status], SEVERITY_ORDER[c.severity], c.title, c.column))
    return changes


def observe(results: SessionResults) -> list[str]:
    """Plain sentences about the outcome, each derived from a computed value."""
    before, after = results.before, results.after
    notes: list[str] = []
    done = [r for r in results.operations if r.status == "success"]
    if not done and not results.features:
        notes.append("Nothing was changed: the current data is the data as loaded.")
    else:
        notes.append(
            f"{len(done)} cleaning operation(s) and {len(results.features)} feature step(s) were "
            f"applied: {before.rows:,} × {before.columns} became {after.rows:,} × {after.columns}."
        )
    if before.missing_cells != after.missing_cells:
        word = "fell" if after.missing_percent < before.missing_percent else "rose"
        notes.append(
            f"The share of missing cells {word} from {before.missing_percent:.2f}% to "
            f"{after.missing_percent:.2f}%."
        )
    marked = sum(r.affected_cells for r in done if r.operation in MAKES_MISSING)
    if marked:
        # otherwise more missing cells would look like damage done by the cleaning
        notes.append(
            f"{marked:,} cell(s) that held blank text, a placeholder or an invalid value are "
            "now counted as missing."
        )
    if before.duplicate_rows != after.duplicate_rows:
        notes.append(
            f"Exact duplicate rows: {before.duplicate_rows:,} before, {after.duplicate_rows:,} now."
        )
    old, new = results.score_before.overall, results.score_after.overall
    if old is not None and new is not None:
        change = new - old
        if abs(change) < 0.005:
            notes.append(f"The quality score is unchanged at {new:.2f} of 100.")
        else:
            word = "rose" if change > 0 else "fell"
            notes.append(f"The quality score {word} from {old:.2f} to {new:.2f} of 100.")
    counts = {s: len(results.by_status(s)) for s in (RESOLVED, REMAINING, NEW)}
    if any(counts.values()):
        notes.append(
            f"Findings, counted for every column: {counts[RESOLVED]} resolved, "
            f"{counts[REMAINING]} remaining, {counts[NEW]} new."
        )
    serious = [
        i for i in results.issues if i.status != RESOLVED and i.severity in ("high", "medium")
    ]
    if serious:
        listed = "; ".join(
            f"{i.title.lower()}{f' ({i.column})' if i.column else ''}" for i in serious[:4]
        )
        more = f"; and {len(serious) - 4} more" if len(serious) > 4 else ""
        notes.append(f"Still worth attention: {listed}{more}.")
    if len(results.rules):
        c = results.rules.counts()
        notes.append(
            f"Validation rules: {c['PASS']} passed, {c['WARNING']} with warnings, {c['FAIL']} "
            f"failed, {c['ERROR']} could not be checked."
        )
    else:
        notes.append("No validation rules are defined, so domain correctness was not assessed.")
    return notes
