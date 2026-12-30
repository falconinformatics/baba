"""Which columns could identify a record: checked on the actual values, never assumed."""

from __future__ import annotations

from itertools import combinations

import pandas as pd

from baba.eda.profiling import DatasetProfile

KEY_COLUMNS = ["columns", "distinct", "missing", "repeated records", "verdict"]
UNIQUE = "Unique and complete: can identify a record"
WITH_GAPS = "Unique, but some values are missing"
WITHOUT_DUPLICATES = "Identifies every record once exact duplicate rows are removed"
NEARLY = "Nearly unique: a few values repeat"
#: At most this many columns take part in the search for two-column keys.
MAX_PAIR_COLUMNS = 12


def _is_measurement(values: pd.Series) -> bool:
    """Numbers with decimals are measured amounts: that they rarely repeat identifies nothing."""
    if not pd.api.types.is_float_dtype(values.dtype):
        return False
    present = values.dropna()
    return bool((present % 1 != 0).any())


def candidate_keys(df: pd.DataFrame, profile: DatasetProfile) -> pd.DataFrame:
    """Columns that are unique or nearly unique. If no single column identifies a record,
    pairs of columns are tried as well. Measured amounts (numbers with decimals) are left out."""
    rows = []
    complete = False
    measured = {p.name for p in profile if _is_measurement(df[p.name])}
    distinct_rows: pd.DataFrame | None = None
    for p in profile:
        if p.non_null < 2 or p.name in measured:
            continue
        repeated = p.non_null - p.distinct
        if repeated == 0:
            verdict = WITH_GAPS if p.missing else UNIQUE
            complete = complete or not p.missing
        elif p.distinct >= 0.95 * p.non_null:
            verdict = NEARLY
            if not p.missing:
                if distinct_rows is None:
                    distinct_rows = df[~df.duplicated()]
                if len(distinct_rows) == p.distinct:
                    verdict, complete = WITHOUT_DUPLICATES, True
        else:
            continue
        rows.append([p.name, p.distinct, p.missing, repeated, verdict])
    if not complete and len(df) > 1:
        usable = sorted(
            (
                p
                for p in profile
                if p.missing == 0 and 1 < p.distinct < len(df) and p.name not in measured
            ),
            key=lambda p: -p.distinct,
        )[:MAX_PAIR_COLUMNS]
        for a, b in combinations(usable, 2):
            if a.distinct * b.distinct < len(df):
                continue
            if not df.duplicated([a.name, b.name]).any():
                rows.append([f"{a.name} + {b.name}", len(df), 0, 0, UNIQUE])
    order = {UNIQUE: 0, WITHOUT_DUPLICATES: 1, WITH_GAPS: 2, NEARLY: 3}
    rows.sort(key=lambda r: order[str(r[4])])
    return pd.DataFrame(rows, columns=KEY_COLUMNS)
