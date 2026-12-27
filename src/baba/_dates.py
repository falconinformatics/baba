"""Dates typed by a person: a date without a time means the whole day."""

from __future__ import annotations

import pandas as pd


def typed_date(value: object) -> tuple[pd.Timestamp, pd.Timestamp]:
    """First moment of a typed date and the first moment after it.

    ``2024-01-31`` covers that whole day, so "at most 2024-01-31" includes a record of 14:30
    on that day. A value with a time of day is one moment: both results are the same.
    Raises ``ValueError`` for anything that is not a date.
    """
    text = str(value).strip()
    stamp = pd.Timestamp(value if isinstance(value, pd.Timestamp) else text)
    if stamp is pd.NaT or pd.isna(stamp):
        raise ValueError(f"{text!r} is not a date.")
    whole_day = ":" not in text and "T" not in text and stamp == stamp.normalize()
    return stamp, stamp + pd.Timedelta(days=1) if whole_day else stamp
