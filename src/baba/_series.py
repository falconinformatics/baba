"""NumPy tests on a pandas column.

pandas answers ``np.isfinite(series)`` with a column, but the type definitions of NumPy 2.6
describe it for arrays only. The two functions name the type that really comes back.
"""

from __future__ import annotations

from typing import Any, cast

import numpy as np
import pandas as pd


def is_finite(values: pd.Series) -> pd.Series[bool]:
    """``np.isfinite`` for a column: neither missing nor infinite."""
    return cast("pd.Series[bool]", np.isfinite(cast(Any, values)))


def is_infinite(values: pd.Series) -> pd.Series[bool]:
    """``np.isinf`` for a column."""
    return cast("pd.Series[bool]", np.isinf(cast(Any, values)))
