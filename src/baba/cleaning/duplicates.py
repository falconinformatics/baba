"""Row and column removal: duplicates, empty rows/columns, selected columns."""

from __future__ import annotations

from typing import Any, Literal

import pandas as pd

from baba.cleaning.base import (
    APPROVAL,
    SAFE,
    OperationOutcome,
    check_columns,
    register,
    require,
    rows_removed_outcome,
)
from baba.eda.overview import duplicate_mask


def _verify_no_duplicates(df: pd.DataFrame, columns: list[str], _: dict[str, Any]) -> list[str]:
    subset = [c for c in columns if c in df.columns] or None
    count = int(duplicate_mask(df, subset).sum())
    return [f"{count} duplicate row(s) remain."] if count else []


@register(
    "drop_duplicates",
    category=SAFE,
    label="Remove exact duplicate rows",
    description="Remove rows identical to an earlier row, keeping the first occurrence.",
    requires_columns=False,
    verify=_verify_no_duplicates,
)
def drop_duplicates(df: pd.DataFrame, columns: list[str] | None = None) -> OperationOutcome:
    require(
        not columns,
        "drop_duplicates compares whole rows; use drop_duplicates_by_keys "
        "to compare selected columns.",
    )
    out = df[~duplicate_mask(df)]
    return rows_removed_outcome(df, out)


@register(
    "drop_duplicates_by_keys",
    category=APPROVAL,
    label="Remove duplicates by key columns",
    description="Remove rows that repeat the values of the selected key columns.",
    requires_columns=True,
    defaults={"keep": "first"},
    verify=_verify_no_duplicates,
    choices={"keep": ("first", "last")},
)
def drop_duplicates_by_keys(
    df: pd.DataFrame, columns: list[str], keep: str = "first"
) -> OperationOutcome:
    require(keep in ("first", "last"), "keep must be 'first' or 'last'.")
    cols = check_columns(df, columns)
    keep_mode: Literal["first", "last"] = "first" if keep == "first" else "last"
    try:
        mask = df.duplicated(subset=cols, keep=keep_mode)
    except TypeError:
        mask = df[cols].astype(str).duplicated(keep=keep_mode)
    out = df[~mask]
    outcome = rows_removed_outcome(df, out)
    if outcome.removed_rows:
        outcome.warnings.append(
            f"Rows sharing the same {', '.join(cols)} were removed even where other columns "
            "differed; the kept row is the "
            f"{keep} occurrence."
        )
    return outcome


def _verify_no_empty_rows(df: pd.DataFrame, _c: list[str], _p: dict[str, Any]) -> list[str]:
    count = int(df.isna().all(axis=1).sum())
    if count and count == len(df):
        return []  # every row is empty: kept on purpose, see drop_empty_rows
    return [f"{count} empty row(s) remain."] if count else []


EVERYTHING_EMPTY = (
    "Every {what} is empty, so none was removed: removing them all would leave a dataset "
    "with no {plural}. Check that the file was read correctly."
)


@register(
    "drop_empty_rows",
    category=SAFE,
    label="Remove empty rows",
    description="Remove rows in which every value is missing.",
    requires_columns=False,
    verify=_verify_no_empty_rows,
)
def drop_empty_rows(df: pd.DataFrame, columns: list[str] | None = None) -> OperationOutcome:
    empty = df.isna().all(axis=1)
    if len(df) and bool(empty.all()):
        return OperationOutcome(
            data=df, warnings=[EVERYTHING_EMPTY.format(what="row", plural="rows")]
        )
    out = df[~empty]
    return rows_removed_outcome(df, out)


def _verify_no_empty_cols(df: pd.DataFrame, _c: list[str], _p: dict[str, Any]) -> list[str]:
    cols = [str(c) for c in df.columns[df.isna().all(axis=0)]]
    if cols and len(cols) == df.shape[1]:
        return []  # every column is empty: kept on purpose, see drop_empty_columns
    return [f"Empty column(s) remain: {', '.join(cols)}"] if cols else []


def _drop(df: pd.DataFrame, cols: list[str]) -> OperationOutcome:
    out = df.drop(columns=cols)
    return OperationOutcome(
        data=out,
        affected_rows=0,
        affected_cells=int(df[cols].notna().sum().sum()),
        removed_columns=list(cols),
    )


@register(
    "drop_empty_columns",
    category=SAFE,
    label="Remove empty columns",
    description="Remove columns in which every value is missing.",
    requires_columns=False,
    verify=_verify_no_empty_cols,
)
def drop_empty_columns(df: pd.DataFrame, columns: list[str] | None = None) -> OperationOutcome:
    empty = [str(c) for c in df.columns[df.isna().all(axis=0)]]
    if columns:
        empty = [c for c in check_columns(df, columns) if c in empty]
    if empty and len(empty) == df.shape[1]:
        return OperationOutcome(
            data=df, warnings=[EVERYTHING_EMPTY.format(what="column", plural="columns")]
        )
    return _drop(df, empty)


def _verify_dropped(df: pd.DataFrame, columns: list[str], _: dict[str, Any]) -> list[str]:
    remaining = [c for c in columns if c in df.columns]
    return [f"Column(s) still present: {', '.join(remaining)}"] if remaining else []


@register(
    "drop_columns",
    category=APPROVAL,
    label="Remove columns",
    description="Remove the selected columns (e.g. constant or mostly-missing columns).",
    requires_columns=True,
    verify=_verify_dropped,
)
def drop_columns(df: pd.DataFrame, columns: list[str]) -> OperationOutcome:
    cols = check_columns(df, columns)
    require(len(cols) < df.shape[1], "Refusing to remove every column of the dataset.")
    outcome = _drop(df, cols)
    if outcome.affected_cells:
        outcome.warnings.append(
            f"{outcome.affected_cells} non-missing value(s) were removed with the column(s)."
        )
    return outcome
