"""Cleaning plans: reviewable, approvable lists of operations."""

from __future__ import annotations

import itertools
import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from baba.cleaning.base import SAFE, get_operation
from baba.exceptions import CleaningError

_counter = itertools.count(1)


def _next_id() -> str:
    return f"op-{next(_counter):04d}"


@dataclass
class CleaningOperation:
    """One proposed or user-defined cleaning step.

    Safe operations are approved by default; every other operation starts
    unapproved and is only executed after :meth:`approve` (or
    :meth:`CleaningPlan.approve`).
    """

    operation: str
    columns: list[str] = field(default_factory=list)
    params: dict[str, Any] = field(default_factory=dict)
    issue: str = ""
    rationale: str = ""
    risks: str = ""
    source_issue: str | None = None
    approved: bool | None = None
    op_id: str = field(default_factory=_next_id)

    def __post_init__(self) -> None:
        spec = get_operation(self.operation)
        self.columns = list(self.columns or [])
        merged = dict(spec.defaults)
        merged.update(self.params or {})
        self.params = merged
        if self.approved is None:
            self.approved = spec.is_safe
        if not self.rationale:
            self.rationale = spec.description

    @property
    def category(self) -> str:
        return get_operation(self.operation).category

    @property
    def is_safe(self) -> bool:
        return self.category == SAFE

    @property
    def requires_approval(self) -> bool:
        return not self.is_safe

    @property
    def label(self) -> str:
        return get_operation(self.operation).label

    def approve(self) -> CleaningOperation:
        self.approved = True
        return self

    def reject(self) -> CleaningOperation:
        self.approved = False
        return self

    def validate(self) -> None:
        """Raise :class:`CleaningError` if the operation is incompletely configured."""
        spec = get_operation(self.operation)
        if spec.requires_columns and not self.columns:
            raise CleaningError(f"{self.operation} ({self.op_id}) needs at least one column.")
        missing = [p for p in spec.required_params if self.params.get(p) is None]
        if missing:
            raise CleaningError(
                f"{self.operation} ({self.op_id}) is missing parameter(s): {', '.join(missing)}"
            )

    def describe(self) -> str:
        target = f" on {', '.join(self.columns)}" if self.columns else ""
        shown = {k: v for k, v in self.params.items() if v is not None and k != "mapping"}
        if "mapping" in self.params:
            shown["mapping"] = f"{len(self.params['mapping'] or {})} value(s)"
        extra = f" ({', '.join(f'{k}={v}' for k, v in shown.items())})" if shown else ""
        return f"{self.label}{target}{extra}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "op_id": self.op_id,
            "operation": self.operation,
            "label": self.label,
            "category": self.category,
            "columns": list(self.columns),
            "params": dict(self.params),
            "approved": bool(self.approved),
            "issue": self.issue,
            "rationale": self.rationale,
            "risks": self.risks,
            "source_issue": self.source_issue,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CleaningOperation:
        allowed = {
            "operation",
            "columns",
            "params",
            "issue",
            "rationale",
            "risks",
            "source_issue",
            "approved",
            "op_id",
        }
        unknown = set(data) - allowed - {"label", "category"}
        if unknown:
            raise CleaningError(f"Unknown operation field(s): {', '.join(sorted(unknown))}")
        return cls(**{k: v for k, v in data.items() if k in allowed})


@dataclass
class CleaningPlan:
    """An ordered list of cleaning operations plus advisory notes."""

    operations: list[CleaningOperation] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def __iter__(self) -> Iterator[CleaningOperation]:
        return iter(self.operations)

    def __len__(self) -> int:
        return len(self.operations)

    def __getitem__(self, op_id: str) -> CleaningOperation:
        for op in self.operations:
            if op.op_id == op_id:
                return op
        raise KeyError(op_id)

    def add(
        self,
        operation: str,
        columns: list[str] | str | None = None,
        *,
        approved: bool | None = None,
        **params: Any,
    ) -> CleaningOperation:
        """Append an operation; ``approved`` defaults to True only for safe operations."""
        cols = [columns] if isinstance(columns, str) else list(columns or [])
        op = CleaningOperation(operation=operation, columns=cols, params=params, approved=approved)
        self.operations.append(op)
        return op

    def remove(self, op_id: str) -> None:
        self.operations = [op for op in self.operations if op.op_id != op_id]

    def approve(self, *op_ids: str) -> CleaningPlan:
        for op_id in op_ids:
            self[op_id].approve()
        return self

    def reject(self, *op_ids: str) -> CleaningPlan:
        for op_id in op_ids:
            self[op_id].reject()
        return self

    def approve_all(self) -> CleaningPlan:
        """Approve every operation, including ones that need explicit approval."""
        for op in self.operations:
            op.approve()
        return self

    @property
    def safe_operations(self) -> list[CleaningOperation]:
        return [op for op in self.operations if op.is_safe]

    @property
    def approval_operations(self) -> list[CleaningOperation]:
        return [op for op in self.operations if op.requires_approval]

    @property
    def approved_operations(self) -> list[CleaningOperation]:
        return [op for op in self.operations if op.approved]

    @property
    def pending_operations(self) -> list[CleaningOperation]:
        return [op for op in self.operations if not op.approved]

    def safe_only(self) -> CleaningPlan:
        """A plan containing only the safe operations (approved)."""
        return CleaningPlan(
            [
                CleaningOperation(
                    operation=op.operation,
                    columns=list(op.columns),
                    params=dict(op.params),
                    issue=op.issue,
                    rationale=op.rationale,
                    risks=op.risks,
                    source_issue=op.source_issue,
                    approved=True,
                )
                for op in self.safe_operations
            ],
            list(self.notes),
        )

    def to_frame(self) -> pd.DataFrame:
        columns = [
            "op_id",
            "operation",
            "category",
            "columns",
            "approved",
            "issue",
            "rationale",
            "risks",
        ]
        rows = []
        for op in self.operations:
            data = op.to_dict()
            data["columns"] = ", ".join(op.columns)
            rows.append({k: data[k] for k in columns})
        return pd.DataFrame.from_records(rows, columns=columns)

    def to_dict(self) -> dict[str, Any]:
        return {"operations": [op.to_dict() for op in self.operations], "notes": list(self.notes)}

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, default=str)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CleaningPlan:
        return cls(
            [CleaningOperation.from_dict(op) for op in data.get("operations", [])],
            list(data.get("notes", [])),
        )

    @classmethod
    def from_json(cls, text: str) -> CleaningPlan:
        return cls.from_dict(json.loads(text))
