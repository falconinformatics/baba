"""Cleaning engine: operations, plans, recommendations and execution.

Importing this package registers every built-in operation.
"""

from baba.cleaning import (  # noqa: F401  (registers)
    data_types,
    duplicates,
    missing_values,
    text,
    values,
)
from baba.cleaning.base import APPROVAL, GROUPS, OPERATIONS, SAFE, OperationSpec, get_operation
from baba.cleaning.engine import CleaningResult, execute_plan
from baba.cleaning.plan import CleaningOperation, CleaningPlan
from baba.cleaning.recommendations import recommend_cleaning


def available_operations() -> dict[str, OperationSpec]:
    """All registered operations keyed by name."""
    return dict(OPERATIONS)


__all__ = [
    "APPROVAL",
    "GROUPS",
    "SAFE",
    "CleaningOperation",
    "CleaningPlan",
    "CleaningResult",
    "OperationSpec",
    "available_operations",
    "execute_plan",
    "get_operation",
    "recommend_cleaning",
]
