"""Operation registry shared by every cleaning module."""

from __future__ import annotations

import inspect
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

from baba.eda.inference import is_text_like
from baba.exceptions import CleaningError, ColumnNotFoundError

SAFE = "safe"
APPROVAL = "approval"


@dataclass
class OperationOutcome:
    """What an operation produced and how much it changed."""

    data: pd.DataFrame
    affected_rows: int = 0
    affected_cells: int = 0
    modified_columns: list[str] = field(default_factory=list)
    removed_columns: list[str] = field(default_factory=list)
    removed_rows: int = 0
    warnings: list[str] = field(default_factory=list)


OperationFunc = Callable[..., OperationOutcome]
VerifyFunc = Callable[[pd.DataFrame, list[str], dict[str, Any]], list[str]]


@dataclass(frozen=True)
class OperationSpec:
    name: str
    func: OperationFunc
    category: str  # SAFE or APPROVAL
    label: str
    description: str
    requires_columns: bool
    defaults: dict[str, Any]
    required_params: tuple[str, ...] = ()
    verify: VerifyFunc | None = None
    #: Allowed values of parameters that accept only a fixed set of values.
    choices: Mapping[str, tuple[Any, ...]] = field(default_factory=dict)

    @property
    def parameter_names(self) -> tuple[str, ...]:
        """Names of the parameters the operation accepts (besides data and columns)."""
        names = inspect.signature(self.func).parameters
        return tuple(n for n in list(names)[1:] if n not in ("columns", "config"))

    @property
    def uses_config(self) -> bool:
        """Whether the operation reads thresholds from the engine's ``BABAConfig``."""
        return "config" in inspect.signature(self.func).parameters

    @property
    def is_safe(self) -> bool:
        return self.category == SAFE


OPERATIONS: dict[str, OperationSpec] = {}


def register(
    name: str,
    *,
    category: str,
    label: str,
    description: str,
    requires_columns: bool,
    defaults: dict[str, Any] | None = None,
    required_params: Sequence[str] = (),
    verify: VerifyFunc | None = None,
    choices: Mapping[str, Sequence[Any]] | None = None,
) -> Callable[[OperationFunc], OperationFunc]:
    """Register a cleaning operation under ``name``."""

    def decorator(func: OperationFunc) -> OperationFunc:
        if name in OPERATIONS:
            raise ValueError(f"Duplicate operation name: {name}")
        OPERATIONS[name] = OperationSpec(
            name=name,
            func=func,
            category=category,
            label=label,
            description=description,
            requires_columns=requires_columns,
            defaults=dict(defaults or {}),
            required_params=tuple(required_params),
            verify=verify,
            choices={k: tuple(v) for k, v in (choices or {}).items()},
        )
        return func

    return decorator


def get_operation(name: str) -> OperationSpec:
    try:
        return OPERATIONS[name]
    except KeyError:
        raise CleaningError(
            f"Unknown cleaning operation {name!r}. Available: {', '.join(sorted(OPERATIONS))}"
        ) from None


# ---------------------------------------------------------------------------
# Helpers used by operations
# ---------------------------------------------------------------------------


def check_columns(df: pd.DataFrame, columns: Sequence[str]) -> list[str]:
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ColumnNotFoundError(missing)
    return list(columns)


def changed_mask(before: pd.Series, after: pd.Series) -> pd.Series:
    """Cells whose value changed (missing -> missing is not a change)."""
    b_na = before.isna().to_numpy()
    a_na = after.isna().to_numpy()
    if before.dtype == after.dtype and before.dtype != object:
        try:
            neq = (before != after).to_numpy(dtype=bool, na_value=True)
        except (TypeError, ValueError):
            pass
        else:
            fast = np.where(b_na & a_na, False, np.where(b_na != a_na, True, neq))
            return pd.Series(fast, index=before.index)
    b = before.astype(object).to_numpy()
    a = after.astype(object).to_numpy()
    differs = np.fromiter(
        (not _same(x, y) for x, y in zip(b, a, strict=True)), dtype=bool, count=len(b)
    )
    result = np.where(b_na & a_na, False, np.where(b_na != a_na, True, differs))
    return pd.Series(result, index=before.index)


def _same(x: Any, y: Any) -> bool:
    if type(x) is not type(y) and isinstance(x, str) != isinstance(y, str):
        return False
    try:
        return bool(x == y)
    except (TypeError, ValueError):
        return False


def column_outcome(
    before: pd.DataFrame, after: pd.DataFrame, columns: Sequence[str]
) -> OperationOutcome:
    """Outcome for operations that edit cells in place (no row/column removal)."""
    any_changed = pd.Series(False, index=before.index)
    cells = 0
    modified: list[str] = []
    for col in columns:
        mask = changed_mask(before[col], after[col])
        count = int(mask.sum())
        if count or str(before[col].dtype) != str(after[col].dtype):
            modified.append(col)
        cells += count
        any_changed |= mask
    return OperationOutcome(
        data=after,
        affected_rows=int(any_changed.sum()),
        affected_cells=cells,
        modified_columns=modified,
    )


def rows_removed_outcome(before: pd.DataFrame, after: pd.DataFrame) -> OperationOutcome:
    removed = len(before) - len(after)
    return OperationOutcome(
        data=after,
        affected_rows=removed,
        affected_cells=removed * before.shape[1],
        removed_rows=removed,
    )


def is_string_dtype_series(series: pd.Series) -> bool:
    return isinstance(series.dtype, pd.StringDtype) or (
        pd.api.types.is_string_dtype(series.dtype) and series.dtype != object
    )


def transform_strings(series: pd.Series, func: Callable[[str], Any]) -> pd.Series:
    """Apply ``func`` to the string values only, preserving other values and dtype."""
    if isinstance(series.dtype, pd.CategoricalDtype):
        return transform_strings(series.astype(object), func).astype("category")
    if is_string_dtype_series(series) or (
        series.dtype == object and ptypes.infer_dtype(series, skipna=True) == "string"
    ):
        mask = series.notna().to_numpy(dtype=bool)  # every present value is a str
    else:
        mask = series.map(lambda v: isinstance(v, str)).to_numpy(dtype=bool)
    if not mask.any():
        return series.copy()
    result = series.astype(object).copy()
    # ``func`` is a pure string function: apply it once per distinct value. The distinct
    # values are found with a Python dict, not pd.factorize: pandas' string hash table
    # compares text only up to the first NUL character, so "" and "\x00abc" would be
    # merged and one value silently replaced by another.
    present = series[mask].astype(object).tolist()
    mapping = {value: func(value) for value in dict.fromkeys(present)}
    mapped = np.empty(len(present), dtype=object)
    mapped[:] = [mapping[value] for value in present]
    result[mask] = mapped
    if is_string_dtype_series(series):
        return result.astype(series.dtype)
    return result


def text_columns(df: pd.DataFrame, columns: Sequence[str] | None) -> list[str]:
    """Requested columns, or every text-like column when ``columns`` is None."""
    if columns:
        return check_columns(df, columns)
    return [str(c) for c in df.columns if is_text_like(df[c])]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise CleaningError(message)
