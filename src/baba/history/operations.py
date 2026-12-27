"""Audit trail of executed cleaning operations.

Records hold operation metadata, counts and parameters only; cell contents of
the dataset are never copied into the history.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

import pandas as pd

from baba import _json

#: The operation ran and changed the data.
SUCCESS = "success"
#: The operation raised an error; the data is exactly as it was before it.
FAILED = "failed"
#: The operation ran without error but found nothing to change (a no-op). It is
#: not reported as a success: nothing was cleaned.
SKIPPED = "skipped"


@dataclass
class OperationRecord:
    operation_id: str
    operation: str
    method: str
    columns: list[str]
    params: dict[str, Any]
    category: str
    status: str
    rows_before: int
    rows_after: int
    columns_before: int
    columns_after: int
    affected_rows: int = 0
    affected_cells: int = 0
    modified_columns: list[str] = field(default_factory=list)
    removed_columns: list[str] = field(default_factory=list)
    removed_rows: int = 0
    verified: bool | None = None
    warnings: list[str] = field(default_factory=list)
    error: str | None = None
    duration_ms: float = 0.0
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["params"] = _json.to_jsonable(self.params)
        return data

    def to_row(self) -> dict[str, Any]:
        """Flat representation used for ``cleaning_log.csv``."""
        return {
            "operation_id": self.operation_id,
            "timestamp": self.timestamp,
            "operation": self.operation,
            "method": self.method,
            "category": self.category,
            "status": self.status,
            "columns": "; ".join(self.columns),
            "parameters": _json.dumps(_summarise_params(self.params)),
            "rows_before": self.rows_before,
            "rows_after": self.rows_after,
            "columns_before": self.columns_before,
            "columns_after": self.columns_after,
            "affected_rows": self.affected_rows,
            "affected_cells": self.affected_cells,
            "modified_columns": "; ".join(self.modified_columns),
            "removed_columns": "; ".join(self.removed_columns),
            "removed_rows": self.removed_rows,
            "verified": "" if self.verified is None else self.verified,
            "warnings": " | ".join(self.warnings),
            "error": self.error or "",
            "duration_ms": round(self.duration_ms, 2),
        }


def _summarise_params(params: dict[str, Any]) -> dict[str, Any]:
    """Keep parameters reproducible but avoid dumping large value lists."""
    summary: dict[str, Any] = {}
    for key, value in params.items():
        if isinstance(value, dict) and len(value) > 20:
            summary[key] = f"<{len(value)} entries>"
        elif isinstance(value, (list, tuple)) and len(value) > 20:
            summary[key] = f"<{len(value)} values>"
        else:
            summary[key] = value
    return summary


LOG_COLUMNS = list(OperationRecord("", "", "", [], {}, "", "", 0, 0, 0, 0).to_row().keys())


class CleaningHistory:
    """Ordered list of operation records."""

    def __init__(self) -> None:
        self._records: list[OperationRecord] = []

    def add(self, record: OperationRecord) -> None:
        self._records.append(record)

    def clear(self) -> None:
        self._records.clear()

    def truncate(self, length: int) -> None:
        """Forget every record after the first ``length`` (used by undo)."""
        del self._records[length:]

    @property
    def records(self) -> list[OperationRecord]:
        return list(self._records)

    def successful(self) -> list[OperationRecord]:
        return [r for r in self._records if r.status == SUCCESS]

    def __iter__(self) -> Iterator[OperationRecord]:
        return iter(list(self._records))

    def __len__(self) -> int:
        return len(self._records)

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame.from_records([r.to_row() for r in self._records], columns=LOG_COLUMNS)

    def to_dict(self) -> list[dict[str, Any]]:
        return [r.to_dict() for r in self._records]
