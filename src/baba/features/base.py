"""Feature operations: specification, registry, steps and records.

A feature operation always *adds* columns; it never changes or removes an existing one.
It has two halves: ``fit`` learns parameters from rows (a mean, category order, bin edges)
and ``apply`` computes the new columns from those parameters only. The parameters are kept
with the step, so the same transformation can be repeated on other data, and they can be
learned from the training rows alone.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

from baba import _json
from baba._numbers import shown_value
from baba._series import is_finite
from baba.exceptions import BABAError, ColumnNotFoundError

#: Groups in the order they are listed.
GROUPS: tuple[str, ...] = (
    "Numerical",
    "Categorical",
    "Date and time",
    "Text",
    "Derived",
    "Missing values",
)
NUMERIC, TEXT, DATE, ANY = "numeric", "text", "date", "any"
MAX_NEW_COLUMNS = 500
_ids = itertools.count(1)


class FeatureError(BABAError):
    """A feature operation is misconfigured or cannot be applied."""


@dataclass(frozen=True)
class Param:
    """One parameter of a feature operation, described well enough to build a form."""

    name: str
    label: str
    default: Any = None
    choices: tuple[Any, ...] = ()
    required: bool = False
    help: str = ""


NewColumns = dict[str, pd.Series]
FitFunc = Callable[[pd.DataFrame, list[str], dict[str, Any]], dict[str, Any]]
ApplyFunc = Callable[[pd.DataFrame, list[str], dict[str, Any], dict[str, Any]], NewColumns]


@dataclass(frozen=True)
class FeatureSpec:
    name: str
    group: str
    label: str
    description: str
    #: What the user should know before using it.
    implication: str
    apply: ApplyFunc
    fit: FitFunc | None = None
    accepts: str = NUMERIC
    columns: tuple[int, int | None] = (1, None)
    params: tuple[Param, ...] = ()

    @property
    def learns(self) -> bool:
        """Whether the operation learns something from the rows (leakage matters)."""
        return self.fit is not None


FEATURES: dict[str, FeatureSpec] = {}


def feature(
    name: str, group: str, label: str, description: str, implication: str, **options: Any
) -> Callable[[ApplyFunc], ApplyFunc]:
    def decorator(func: ApplyFunc) -> ApplyFunc:
        FEATURES[name] = FeatureSpec(name, group, label, description, implication, func, **options)
        return func

    return decorator


def get_feature(name: str) -> FeatureSpec:
    try:
        return FEATURES[name]
    except (KeyError, TypeError):  # TypeError: a file may hold a list instead of a name
        raise FeatureError(
            f"Unknown feature operation {name!r}. Available: {', '.join(FEATURES)}."
        ) from None


@dataclass
class FeatureStep:
    """One configured feature operation."""

    feature: str
    columns: list[str] = field(default_factory=list)
    params: dict[str, Any] = field(default_factory=dict)
    #: Learned parameters; filled when the step is first applied.
    fitted: dict[str, Any] | None = None
    step_id: str = field(default_factory=lambda: f"F{next(_ids):03d}")

    def __post_init__(self) -> None:
        spec = get_feature(self.feature)
        self.columns = [self.columns] if isinstance(self.columns, str) else self.columns
        if not isinstance(self.columns, (list, tuple)):
            raise FeatureError(f"{spec.label}: columns must be a list of column names.")
        self.columns = list(self.columns)
        if not all(isinstance(c, str) for c in self.columns):
            raise FeatureError(f"{spec.label}: columns must be a list of column names.")
        known = {p.name: p for p in spec.params}
        unknown = sorted(set(self.params) - set(known))
        if unknown:
            raise FeatureError(
                f"{spec.label} has no parameter(s) {', '.join(unknown)}. "
                f"Allowed: {', '.join(known) or 'none'}."
            )
        self.params = {**{n: p.default for n, p in known.items()}, **self.params}
        for name, param in known.items():
            value = self.params[name]
            if param.required and value in (None, "", [], {}):
                raise FeatureError(f"{spec.label}: {param.label} is needed.")
            if param.choices and value not in param.choices:
                raise FeatureError(
                    f"{spec.label}: {param.label} must be one of "
                    f"{', '.join(map(str, param.choices))}."
                )
        low, high = spec.columns
        if len(self.columns) < low or (high is not None and len(self.columns) > high):
            wanted = f"exactly {low}" if low == high else f"at least {low}"
            raise FeatureError(f"{spec.label} needs {wanted} column(s).")

    @property
    def spec(self) -> FeatureSpec:
        return get_feature(self.feature)

    def describe(self) -> str:
        shown = {k: v for k, v in self.params.items() if v not in (None, "", [], {})}
        details = ", ".join(f"{k}={v}" for k, v in shown.items())
        target = ", ".join(self.columns)
        return (
            self.spec.label
            + (f" on {target}" if target else "")
            + (f" ({details})" if details else "")
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_id": self.step_id,
            "feature": self.feature,
            "columns": list(self.columns),
            "params": _json.to_jsonable(self.params),
            "fitted": None if self.fitted is None else _json.to_jsonable(self.fitted),
        }

    @classmethod
    def from_dict(cls, data: Any) -> FeatureStep:
        if not isinstance(data, dict) or "feature" not in data:
            raise FeatureError("A feature step must be a dict with a 'feature' name.")
        unknown = sorted(set(data) - {"feature", "columns", "params", "fitted", "step_id"})
        if unknown:
            raise FeatureError(f"Unknown step field(s): {', '.join(unknown)}.")
        if not isinstance(data.get("params", {}), dict):
            raise FeatureError("A step's 'params' must be a dict.")
        if not isinstance(data.get("fitted"), (dict, type(None))):
            raise FeatureError("A step's 'fitted' parameters must be a dict.")
        return cls(**data)


@dataclass
class FeatureOutcome:
    """The new columns of one step (not yet added to the data)."""

    step: FeatureStep
    data: pd.DataFrame
    warnings: list[str] = field(default_factory=list)

    def summary(self) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {
                    "new column": name,
                    "type": str(series.dtype),
                    "missing": int(series.isna().sum()),
                    "distinct": int(series.nunique()),
                }
                for name, series in self.data.items()
            ],
            columns=["new column", "type", "missing", "distinct"],
        )


@dataclass
class FeatureRecord:
    """History entry of an applied feature step (metadata only, no cell values)."""

    step: FeatureStep
    outputs: list[str]
    dtypes: list[str]
    rows: int
    warnings: list[str] = field(default_factory=list)
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_row(self) -> dict[str, Any]:
        return {
            "step_id": self.step.step_id,
            "timestamp": self.timestamp,
            "group": self.step.spec.group,
            "operation": self.step.spec.label,
            "source_columns": "; ".join(self.step.columns),
            "parameters": _json.dumps(self.step.params),
            "new_columns": "; ".join(self.outputs),
            "new_types": "; ".join(self.dtypes),
            "learned_parameters": _json.dumps(self.step.fitted) if self.step.fitted else "",
            "rows": self.rows,
            "warnings": " | ".join(self.warnings),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step.to_dict(),
            "outputs": list(self.outputs),
            "dtypes": list(self.dtypes),
            "rows": self.rows,
            "warnings": list(self.warnings),
            "timestamp": self.timestamp,
        }


FEATURE_LOG_COLUMNS = [
    "step_id",
    "timestamp",
    "group",
    "operation",
    "source_columns",
    "parameters",
    "new_columns",
    "new_types",
    "learned_parameters",
    "rows",
    "warnings",
]


# ---------------------------------------------------------------------------
# Helpers for the operations
# ---------------------------------------------------------------------------
def numbers(df: pd.DataFrame, column: str) -> pd.Series:
    """A numeric column as float64 with infinite values as missing."""
    series = df[column]
    if ptypes.is_bool_dtype(series.dtype):
        return series.astype("float64")
    if not ptypes.is_numeric_dtype(series.dtype):
        raise FeatureError(
            f"Column {column!r} is not numeric (stored as {series.dtype}). Convert it on the "
            "Cleaning page first."
        )
    values = series.astype("float64")
    return values.where(is_finite(values))


def number(value: Any, label: str, *, whole: bool = False) -> float:
    try:
        if isinstance(value, bool):
            raise ValueError
        result = float(value)
        if not np.isfinite(result) or (whole and result != int(result)):
            raise ValueError
    except (TypeError, ValueError):
        raise FeatureError(f"{label} must be a {'whole ' if whole else ''}number.") from None
    return result


def labels(df: pd.DataFrame, column: str) -> pd.Series:
    """A column as category labels (text), missing values kept missing."""
    series = df[column]
    if ptypes.is_float_dtype(series.dtype):
        # every digit counts: a rounded label would merge different values
        return series.astype(object).map(lambda v: v if pd.isna(v) else shown_value(v))
    return series.astype(object).map(lambda v: v if pd.isna(v) else str(v))


def add_column(outputs: NewColumns, name: str, series: pd.Series) -> None:
    """Add a new column; a name two sources would share gets a number, so none is lost."""
    candidate, suffix = name, 2
    while candidate in outputs:
        candidate, suffix = f"{name}_{suffix}", suffix + 1
    outputs[candidate] = series


def _unique_names(outputs: NewColumns, existing: list[str], custom: Any) -> NewColumns:
    """Final column names: a custom name when given, never an existing one."""
    if custom not in (None, ""):
        name = str(custom).strip()
        if len(outputs) == 1:
            outputs = {name: next(iter(outputs.values()))}
        else:
            outputs = {f"{name}_{key}": value for key, value in outputs.items()}
        clash = [n for n in outputs if n in existing]
        if clash:
            raise FeatureError(
                f"A column named {clash[0]!r} already exists. Existing columns are never "
                "replaced; choose another name."
            )
        return outputs
    taken = set(existing)
    result: NewColumns = {}
    for name, series in outputs.items():
        candidate, suffix = name, 2
        while candidate in taken:
            candidate, suffix = f"{name}_{suffix}", suffix + 1
        taken.add(candidate)
        result[candidate] = series
    return result


def run_step(
    df: pd.DataFrame,
    step: FeatureStep,
    train: pd.Series | None = None,
    reserved: Iterable[str] = (),
) -> FeatureOutcome:
    """Compute the new columns of ``step`` without changing ``df`` or ``step``.

    ``train`` marks the rows parameters may be learned from (all rows by default). A step
    that already has fitted parameters uses them and learns nothing. New columns never get
    the name of an existing column or one of the ``reserved`` names.
    """
    spec = step.spec
    absent = [c for c in step.columns if c not in df.columns]
    if absent:
        raise ColumnNotFoundError(absent)
    params = {k: v for k, v in step.params.items() if k != "name"}
    warnings: list[str] = []
    fitted = step.fitted
    if spec.fit is not None and fitted is None:
        learn = df if train is None else df[train]
        if not len(learn):
            raise FeatureError("There are no training rows to learn the parameters from.")
        fitted = spec.fit(learn, step.columns, params)
    try:
        outputs = spec.apply(df, step.columns, params, fitted or {})
    except (KeyError, TypeError) as exc:
        if step.fitted is None:
            raise
        raise FeatureError(
            f"{spec.label}: the parameters saved with this step do not fit it. Remove them to "
            "learn new ones."
        ) from exc
    notes = outputs.pop("__warnings__", None)
    if notes is not None:
        warnings.extend(notes.tolist())
    if not outputs:
        raise FeatureError(f"{spec.label} produced no new column.")
    if len(outputs) > MAX_NEW_COLUMNS:
        raise FeatureError(
            f"{spec.label} would add {len(outputs):,} columns; the limit is {MAX_NEW_COLUMNS}."
        )
    outputs = _unique_names(outputs, [*map(str, df.columns), *reserved], step.params.get("name"))
    data = pd.DataFrame({k: v.reindex(df.index) for k, v in outputs.items()}, index=df.index)
    before = df[step.columns].isna().any(axis=1) if step.columns else None
    for name, series in data.items():
        extra = series.isna() if before is None else series.isna() & ~before
        if extra.any():
            warnings.append(
                f"{name}: {int(extra.sum()):,} row(s) have no result (undefined, unknown or "
                "unreadable for this operation)."
            )
    applied = FeatureStep(step.feature, step.columns, dict(step.params), fitted, step.step_id)
    return FeatureOutcome(applied, data, warnings)


NAME = Param("name", "New column name", help="Leave empty for an automatic name.")
