"""Cleaning plans: reviewable, approvable lists of operations."""

from __future__ import annotations

import itertools
import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from baba import _json
from baba.cleaning.base import SAFE, get_operation, run_stage
from baba.exceptions import CleaningError, ColumnNotFoundError, OperationNotFoundError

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
        if isinstance(self.approved, np.bool_):
            self.approved = bool(self.approved)
        if self.approved is not None and not isinstance(self.approved, bool):
            # Approval is the safety switch of a plan: a value such as "false" or 0 read
            # from a file must never be taken as a yes (or a no) by truthiness.
            raise CleaningError(
                f"{self.operation}: 'approved' must be true, false or null, got {self.approved!r}."
            )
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

    def validate_parameters(self) -> None:
        """Raise :class:`CleaningError` for unknown parameter names, bad column lists or values
        outside an operation's allowed choices. Needs no data."""
        spec = get_operation(self.operation)
        if not all(isinstance(c, str) for c in self.columns):
            raise CleaningError(
                f"{self.operation} ({self.op_id}): columns must be a list of column names (text)."
            )
        unknown = sorted(set(self.params) - set(spec.parameter_names))
        if unknown:
            allowed = ", ".join(spec.parameter_names) or "none"
            raise CleaningError(
                f"{self.operation} ({self.op_id}) has no parameter(s) {', '.join(unknown)}. "
                f"Allowed parameters: {allowed}."
            )
        for name, allowed_values in spec.choices.items():
            if name in self.params and self.params[name] not in allowed_values:
                raise CleaningError(
                    f"{self.operation} ({self.op_id}): {name} must be one of "
                    f"{', '.join(map(repr, allowed_values))}."
                )

    def validate(self, available_columns: Iterable[str] | None = None) -> None:
        """Raise :class:`CleaningError` if the operation is incompletely or wrongly configured.

        With ``available_columns`` the operation's columns must also exist there
        (:class:`~baba.exceptions.ColumnNotFoundError` otherwise).
        """
        spec = get_operation(self.operation)
        self.validate_parameters()
        if spec.requires_columns and not self.columns:
            raise CleaningError(f"{self.operation} ({self.op_id}) needs at least one column.")
        missing = [p for p in spec.required_params if self.params.get(p) is None]
        if missing:
            raise CleaningError(
                f"{self.operation} ({self.op_id}) is missing parameter(s): {', '.join(missing)}"
            )
        if available_columns is not None:
            present = set(available_columns)
            absent = [c for c in self.columns if c not in present]
            if absent:
                raise ColumnNotFoundError(absent)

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
            "params": _json.to_jsonable(self.params),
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
        if not isinstance(data, dict):
            raise CleaningError(f"An operation must be a dict, got {type(data).__name__}.")
        unknown = set(data) - allowed - {"label", "category"}
        if unknown:
            raise CleaningError(f"Unknown operation field(s): {', '.join(sorted(unknown))}")
        if "operation" not in data:
            raise CleaningError("An operation needs an 'operation' name.")
        if not isinstance(data.get("columns", []) or [], (list, tuple)) or not isinstance(
            data.get("params", {}) or {}, dict
        ):
            raise CleaningError("An operation's 'columns' must be a list and 'params' a dict.")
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
        raise OperationNotFoundError(f"No operation with id {op_id!r} in this plan.")

    def add(
        self,
        operation: str,
        columns: list[str] | str | None = None,
        *,
        approved: bool | None = None,
        **params: Any,
    ) -> CleaningOperation:
        """Append an operation; ``approved`` defaults to True only for safe operations."""
        if columns is not None and not isinstance(columns, (str, list, tuple)):
            raise CleaningError(
                f"columns must be a column name or a list of names, got {type(columns).__name__}."
            )
        cols = [columns] if isinstance(columns, str) else list(columns or [])
        op = CleaningOperation(operation=operation, columns=cols, params=params, approved=approved)
        op.validate_parameters()
        self.operations.append(op)
        return op

    def validate(self, available_columns: Iterable[str] | None = None) -> None:
        """Check every *approved* operation before anything runs.

        Raises :class:`CleaningError` (or :class:`~baba.exceptions.ColumnNotFoundError`)
        for the first operation that is incompletely configured, has unknown or
        invalid parameters, or names a column that is not in ``available_columns``.
        Operations that are not approved are not run, so they are not checked.
        """
        columns = None if available_columns is None else [str(c) for c in available_columns]
        for op in self.operations:
            if op.approved:
                op.validate(columns)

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

    def in_run_order(self) -> CleaningPlan:
        """The same operations in the order of :data:`~baba.cleaning.base.RUN_ORDER`.

        Operations of the same stage keep their order. :meth:`baba.BABA.clean` never
        reorders a plan by itself: it runs the operations as listed.
        """
        ordered = sorted(self.operations, key=lambda op: run_stage(op.operation))
        return CleaningPlan(ordered, list(self.notes))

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
        return _json.dumps(self.to_dict(), indent=2)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CleaningPlan:
        if not isinstance(data, dict):
            raise CleaningError(f"A plan must be a dict, got {type(data).__name__}.")
        operations = data.get("operations", [])
        if not isinstance(operations, list):
            raise CleaningError("A plan's 'operations' must be a list.")
        return cls(
            [CleaningOperation.from_dict(op) for op in operations],
            list(data.get("notes", [])),
        )

    @classmethod
    def from_json(cls, text: str) -> CleaningPlan:
        try:
            data = json.loads(text)
        except (TypeError, ValueError) as exc:
            raise CleaningError(f"The plan is not valid JSON: {exc}") from exc
        return cls.from_dict(data)
