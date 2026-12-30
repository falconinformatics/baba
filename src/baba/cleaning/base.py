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

    @property
    def group(self) -> str:
        """The kind of operation, for grouping them in lists (see :data:`GROUPS`)."""
        return next((g for g, names in GROUPS.items() if self.name in names), "Other")


OPERATIONS: dict[str, OperationSpec] = {}

#: Operation groups, in the order they are listed.
GROUPS: dict[str, tuple[str, ...]] = {
    "Text": (
        "trim_whitespace",
        "whitespace_to_missing",
        "normalize_unicode_spaces",
        "standardize_case",
        "find_replace_text",
        "clean_identifier",
    ),
    "Values and categories": (
        "replace_values",
        "map_categories",
        "replace_with_missing",
        "invalid_to_missing",
        "round_numbers",
        "standardize_units",
    ),
    "Missing values": (
        "impute_mean",
        "impute_median",
        "impute_mode",
        "impute_by_group",
        "fill_value",
        "fill_missing_category",
        "drop_missing_rows",
        "drop_sparse_rows",
    ),
    "Data types and dates": ("convert_type", "parse_dates", "parse_dates_mixed"),
    "Duplicates and structure": (
        "drop_duplicates",
        "drop_duplicates_by_keys",
        "drop_empty_rows",
        "drop_empty_columns",
        "drop_columns",
    ),
    "Outliers": ("treat_outliers",),
}

#: The order in which the steps of a recommended plan run. Each stage needs the result of
#: the ones before it: a placeholder such as "N/A" must be gone before a column can become
#: numeric, spellings and types must agree before rows can be recognised as duplicates, and
#: outlier limits must be learned from observed values, before imputation adds artificial ones.
RUN_ORDER: tuple[tuple[str, ...], ...] = (
    ("normalize_unicode_spaces",),
    ("trim_whitespace",),
    ("whitespace_to_missing",),
    ("drop_empty_columns",),
    ("drop_empty_rows",),
    ("replace_with_missing",),
    (
        "find_replace_text",
        "clean_identifier",
        "standardize_case",
        "map_categories",
        "replace_values",
        "standardize_units",
    ),
    ("convert_type", "parse_dates", "parse_dates_mixed"),
    ("invalid_to_missing",),
    ("drop_duplicates", "drop_duplicates_by_keys"),
    ("drop_columns", "drop_sparse_rows"),
    ("treat_outliers",),
    (
        "impute_mean",
        "impute_median",
        "impute_mode",
        "impute_by_group",
        "fill_value",
        "fill_missing_category",
        "drop_missing_rows",
    ),
    ("round_numbers",),
)


def run_stage(operation: str) -> int:
    """Position of an operation in :data:`RUN_ORDER`; an unknown one comes last."""
    return next(
        (i for i, names in enumerate(RUN_ORDER) if operation in names),
        len(RUN_ORDER),
    )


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


#: Whole numbers beyond this magnitude cannot all be told apart as floats.
MAX_EXACT_FLOAT_INT = 2**53


def has_large_integers(series: pd.Series) -> bool:
    """Whether an integer column holds numbers that a float column would round."""
    values = series.dropna()
    return bool(
        len(values) and ((values >= MAX_EXACT_FLOAT_INT) | (values <= -MAX_EXACT_FLOAT_INT)).any()
    )


def as_numeric(series: pd.Series, column: str) -> pd.Series:
    """The column as numbers. An object column that holds nothing but numbers counts as
    numeric everywhere in Baba, so the numeric operations take it as well."""
    kind = series.dtype
    if ptypes.is_object_dtype(kind) and ptypes.infer_dtype(series, skipna=True) in (
        "integer",
        "floating",
        "mixed-integer-float",
        "decimal",
    ):
        numbers = [None if pd.isna(v) else v for v in series.tolist()]
        whole = all(v is None or isinstance(v, (int, np.integer)) for v in numbers)
        try:
            data: Any = (
                pd.array(numbers, dtype="Int64")
                if whole
                else pd.to_numeric(pd.Series(numbers, dtype=object)).to_numpy()
            )
            return pd.Series(data, index=series.index, name=series.name)
        except (OverflowError, TypeError, ValueError):  # whole numbers beyond 64 bits
            pass
    elif ptypes.is_numeric_dtype(kind) and not ptypes.is_bool_dtype(kind):
        return series
    raise CleaningError(f"Column {column!r} is not numeric (dtype {kind}); convert it first.")


def blank_where(series: pd.Series, mask: pd.Series) -> pd.Series:
    """``series`` with missing values where ``mask`` is true and every other value kept.

    pandas turns an integer column with gaps into floats, which would round very large
    whole numbers; those columns become ``Int64`` instead.
    """
    if mask.any() and ptypes.is_integer_dtype(series.dtype) and has_large_integers(series):
        try:
            series = series.astype("Int64")
        except (TypeError, ValueError, OverflowError):
            series = series.astype("UInt64")
    return series.where(~mask)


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
