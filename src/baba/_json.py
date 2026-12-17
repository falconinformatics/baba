"""JSON helpers that understand NumPy and pandas values.

``json.dumps`` rejects ``numpy.int64`` and friends, and ``default=str`` would
silently turn them into strings. :func:`to_jsonable` converts them to the
closest native JSON value instead: numbers stay numbers, missing values
(``NaN``, ``NaT``, ``pd.NA``) become ``null`` and dates become ISO 8601 text.
Only Baba's own metadata (parameters, plans, history) goes through here; cell
contents of a dataset are never serialised.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import PurePath
from typing import Any

import numpy as np
import pandas as pd

from baba._numbers import plain_json_numbers


def to_jsonable(value: Any) -> Any:
    """Convert ``value`` (recursively) to something :func:`json.dumps` accepts."""
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        number = float(value)
        return number if math.isfinite(number) else None
    if value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, Decimal):
        return float(value) if value.is_finite() else None
    if isinstance(value, (pd.Timestamp, datetime, date, time)):
        return value.isoformat()
    if isinstance(value, (pd.Timedelta, timedelta, np.timedelta64)):
        return str(pd.Timedelta(value))
    if isinstance(value, np.datetime64):
        return None if np.isnat(value) else pd.Timestamp(value).isoformat()
    if isinstance(value, Mapping):
        return {str(to_jsonable_key(k)): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, pd.DataFrame):
        return {
            "columns": [str(c) for c in value.columns],
            "data": to_jsonable(value.to_numpy(dtype=object).tolist()),
        }
    if isinstance(value, (pd.Series, pd.Index)):
        return to_jsonable(value.to_numpy(dtype=object).tolist())
    if isinstance(value, np.ndarray):
        return to_jsonable(value.tolist())
    if isinstance(value, (list, tuple, set, frozenset)):
        items = sorted(value, key=str) if isinstance(value, (set, frozenset)) else value
        return [to_jsonable(v) for v in items]
    if isinstance(value, PurePath):
        return str(value)
    return str(value)


def to_jsonable_key(key: Any) -> str:
    """Dictionary keys must be strings in JSON."""
    return key if isinstance(key, str) else str(to_jsonable(key))


def dumps(value: Any, **kwargs: Any) -> str:
    """``json.dumps`` for Baba metadata containing NumPy or pandas values.

    Numbers are written as plain decimals (``0.00001``), never with an exponent.
    """
    return plain_json_numbers(json.dumps(to_jsonable(value), **kwargs))
