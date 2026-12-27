"""Preview of cleaning steps: what would change, without changing anything."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from baba.cleaning.base import changed_mask
from baba.cleaning.engine import execute_plan
from baba.cleaning.plan import CleaningOperation, CleaningPlan
from baba.config import BABAConfig
from baba.history.operations import OperationRecord


@dataclass
class CleaningPreview:
    """The effect of one or more steps, computed on a copy of the current data."""

    records: list[OperationRecord]
    #: Example cells: row label, column, value before and after.
    changes: pd.DataFrame
    #: Examples of rows that would be removed.
    removed: pd.DataFrame
    changed_cells: int
    removed_rows: int
    removed_columns: list[str] = field(default_factory=list)
    type_changes: list[dict[str, str]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(r.error is None for r in self.records)

    @property
    def errors(self) -> list[str]:
        return [r.error for r in self.records if r.error]

    @property
    def warnings(self) -> list[str]:
        return [w for r in self.records for w in r.warnings]

    def describe(self) -> str:
        if self.errors:
            return "This step cannot run: " + " ".join(self.errors)
        parts = [f"{self.changed_cells:,} cell(s) would change"]
        if self.removed_rows:
            parts.append(f"{self.removed_rows:,} row(s) would be removed")
        if self.removed_columns:
            parts.append(f"column(s) would be removed: {', '.join(self.removed_columns)}")
        parts.extend(
            f"{t['column']} would change from {t['before']} to {t['after']}"
            for t in self.type_changes
        )
        return "; ".join(parts) + "."


def preview_operations(
    df: pd.DataFrame,
    operations: list[CleaningOperation],
    config: BABAConfig | None = None,
    examples: int = 50,
) -> CleaningPreview:
    """Run ``operations`` on a copy and compare. The approval state of the given operations is
    neither needed nor changed, because nothing is kept."""
    trial = CleaningPlan(
        [
            CleaningOperation(
                operation=op.operation,
                columns=list(op.columns),
                params=dict(op.params),
                approved=True,
                op_id=op.op_id,
            )
            for op in operations
        ]
    )
    trial.validate(df.columns)
    after = execute_plan(df, trial, config=config)
    result = after.data
    kept = [c for c in df.columns if c in result.columns]
    before = df.loc[result.index, kept]
    rows: list[tuple[object, str, object, object]] = []
    cells = 0
    for column in kept:
        mask = changed_mask(before[column], result[column])
        cells += int(mask.sum())
        for label in mask.index[mask][: max(0, examples - len(rows))]:
            rows.append((label, str(column), before.at[label, column], result.at[label, column]))
    gone = df.index.difference(result.index, sort=False)
    return CleaningPreview(
        records=after.records,
        changes=pd.DataFrame(rows, columns=["row", "column", "before", "after"], dtype=object),
        removed=df.loc[gone[:examples]],
        changed_cells=cells,
        removed_rows=len(gone),
        removed_columns=[str(c) for c in df.columns if c not in result.columns],
        type_changes=[
            {"column": str(c), "before": str(df[c].dtype), "after": str(result[c].dtype)}
            for c in kept
            if str(df[c].dtype) != str(result[c].dtype)
        ],
    )
