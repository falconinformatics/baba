"""Which columns could identify a record: checked on the actual values, never assumed."""

from __future__ import annotations

from itertools import combinations

import pandas as pd

from baba.eda.profiling import DatasetProfile

KEY_COLUMNS = ["columns", "distinct", "missing", "repeated records", "verdict"]
UNIQUE = "Unique and complete: can identify a record"
WITH_GAPS = "Unique, but some values are missing"
NEARLY = "Nearly unique: a few values repeat"
#: At most this many columns take part in the search for two-column keys.
MAX_PAIR_COLUMNS = 12


def candidate_keys(df: pd.DataFrame, profile: DatasetProfile) -> pd.DataFrame:
    """Columns that are unique or nearly unique. If no single column identifies a record,
    pairs of columns are tried as well."""
    rows = []
    complete = False
    for p in profile:
        if p.non_null < 2:
            continue
        repeated = p.non_null - p.distinct
        if repeated == 0:
            verdict = WITH_GAPS if p.missing else UNIQUE
            complete = complete or not p.missing
        elif p.distinct >= 0.95 * p.non_null:
            verdict = NEARLY
        else:
            continue
        rows.append([p.name, p.distinct, p.missing, repeated, verdict])
    if not complete and len(df) > 1:
        usable = sorted(
            (p for p in profile if p.missing == 0 and 1 < p.distinct < len(df)),
            key=lambda p: -p.distinct,
        )[:MAX_PAIR_COLUMNS]
        for a, b in combinations(usable, 2):
            if a.distinct * b.distinct < len(df):
                continue
            if not df.duplicated([a.name, b.name]).any():
                rows.append([f"{a.name} + {b.name}", len(df), 0, 0, UNIQUE])
    order = {UNIQUE: 0, WITH_GAPS: 1, NEARLY: 2}
    rows.sort(key=lambda r: order[str(r[4])])
    return pd.DataFrame(rows, columns=KEY_COLUMNS)
