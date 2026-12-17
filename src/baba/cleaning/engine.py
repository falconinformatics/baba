"""Executes cleaning plans on a working copy, one atomic operation at a time."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from baba.cleaning.base import OperationOutcome, get_operation
from baba.cleaning.plan import CleaningOperation, CleaningPlan
from baba.config import BABAConfig
from baba.exceptions import ApprovalRequiredError, safe_error_text
from baba.history.operations import FAILED, SKIPPED, SUCCESS, CleaningHistory, OperationRecord


@dataclass
class CleaningResult:
    """Outcome of executing a cleaning plan."""

    data: pd.DataFrame
    records: list[OperationRecord]
    skipped: list[CleaningOperation] = field(default_factory=list)
    rows_before: int = 0
    rows_after: int = 0
    columns_before: int = 0
    columns_after: int = 0

    @property
    def succeeded(self) -> list[OperationRecord]:
        return [r for r in self.records if r.status == SUCCESS]

    @property
    def failed(self) -> list[OperationRecord]:
        return [r for r in self.records if r.status == FAILED]

    @property
    def no_change(self) -> list[OperationRecord]:
        """Operations that ran but found nothing to change (status ``skipped``)."""
        return [r for r in self.records if r.status == SKIPPED]

    @property
    def ok(self) -> bool:
        return not self.failed

    def summary(self) -> dict[str, Any]:
        return {
            "operations_run": len(self.records),
            "succeeded": len(self.succeeded),
            "failed": len(self.failed),
            "no_change": len(self.no_change),
            "skipped_unapproved": len(self.skipped),
            "rows_before": self.rows_before,
            "rows_after": self.rows_after,
            "columns_before": self.columns_before,
            "columns_after": self.columns_after,
        }

    def to_frame(self) -> pd.DataFrame:
        history = CleaningHistory()
        for record in self.records:
            history.add(record)
        return history.to_frame()


def run_operation(
    df: pd.DataFrame, op: CleaningOperation, *, config: BABAConfig | None = None
) -> OperationOutcome:
    """Run one operation on ``df`` (which is not modified) and return its outcome.

    ``config`` supplies thresholds to the operations that use them (outlier bounds, the
    date-detection threshold); ``None`` means the defaults.
    """
    spec = get_operation(op.operation)
    if not spec.is_safe and not op.approved:
        raise ApprovalRequiredError(
            f"{op.operation} ({op.op_id}) requires explicit approval before it can run."
        )
    op.validate()
    kwargs: dict[str, Any] = dict(op.params)
    if spec.requires_columns or op.columns:
        kwargs["columns"] = list(op.columns)
    if spec.uses_config:
        kwargs["config"] = config
    return spec.func(df, **kwargs)


def _empties_dataset(before: pd.DataFrame, after: pd.DataFrame) -> str:
    """``"row"``/``"column"`` when ``after`` lost every row/column ``before`` had."""
    if len(before) and not len(after):
        return "row"
    if before.shape[1] and not after.shape[1]:
        return "column"
    return ""


def execute_plan(
    df: pd.DataFrame,
    plan: CleaningPlan,
    history: CleaningHistory | None = None,
    *,
    stop_on_error: bool = False,
    config: BABAConfig | None = None,
) -> CleaningResult:
    """Execute the approved operations of ``plan`` in order.

    Each operation works on the output of the previous successful one. A
    failing operation (any :class:`Exception`) leaves the data exactly as it
    was before that operation and is recorded with status ``failed``. An
    operation that runs but changes nothing is recorded as ``skipped`` (no-op),
    never as a success.
    Unapproved operations are skipped and listed in
    :attr:`CleaningResult.skipped`. ``config`` (default: the defaults) sets the thresholds
    used by outlier treatment and date detection. The records are added to ``history`` only
    once the whole plan has been processed, so the history never describes
    changes that were not returned to the caller.
    """
    current = df
    records: list[OperationRecord] = []
    skipped: list[CleaningOperation] = []
    for op in plan.operations:
        if not op.approved:
            skipped.append(op)
            continue
        spec = get_operation(op.operation)
        record = OperationRecord(
            operation_id=op.op_id,
            operation=op.operation,
            method=spec.label,
            columns=list(op.columns),
            params=dict(op.params),
            category=spec.category,
            status=SUCCESS,
            rows_before=len(current),
            rows_after=len(current),
            columns_before=current.shape[1],
            columns_after=current.shape[1],
        )
        start = time.perf_counter()
        outcome: OperationOutcome | None = None
        try:
            outcome = run_operation(current, op, config=config)
        except Exception as exc:  # any failure is recorded; the data is left unchanged
            record.status = FAILED
            record.error = safe_error_text(exc)
        else:
            emptied = _empties_dataset(current, outcome.data)
            if emptied:
                # Never let a cleaning step wipe out the dataset: refuse it and keep the
                # data exactly as it was before this step.
                record.status = FAILED
                record.error = (
                    f"Refused: this step would remove every {emptied} of the dataset. "
                    "The data was left unchanged. Review the step's settings."
                )
                outcome = None
        if outcome is not None and record.status != FAILED:
            current = outcome.data
            record.rows_after = len(current)
            record.columns_after = current.shape[1]
            record.affected_rows = outcome.affected_rows
            record.affected_cells = outcome.affected_cells
            record.modified_columns = list(outcome.modified_columns)
            record.removed_columns = list(outcome.removed_columns)
            record.removed_rows = outcome.removed_rows
            record.warnings = list(outcome.warnings)
            if not (
                outcome.affected_rows
                or outcome.affected_cells
                or outcome.modified_columns
                or outcome.removed_columns
                or outcome.removed_rows
            ):
                # Ran cleanly but nothing needed changing (or the target was skipped):
                # recorded as such instead of being reported as a success.
                record.status = SKIPPED
            if spec.verify is not None:
                targets = list(op.columns) or list(outcome.modified_columns)
                try:
                    problems = spec.verify(current, targets, op.params)
                except Exception as exc:  # the change stands; only the check failed
                    # safe_error_text: a third-party message can quote a cell value.
                    problems = [f"Post-condition check could not run: {safe_error_text(exc)}"]
                record.verified = not problems
                record.warnings.extend(problems)
        record.duration_ms = (time.perf_counter() - start) * 1000
        records.append(record)
        if record.status == FAILED and stop_on_error:
            break
    if history is not None:
        for record in records:
            history.add(record)
    return CleaningResult(
        data=current,
        records=records,
        skipped=skipped,
        rows_before=len(df),
        rows_after=len(current),
        columns_before=df.shape[1],
        columns_after=current.shape[1],
    )
