"""Fixtures for the independent QA audit tests (kept apart from the project's own tests).

Run from the repository root:

    python -m pytest QA_REPORTS/audit_tests -p no:cacheprovider

Expected values in these tests are derived independently (by hand, from the Python
standard library, NumPy or SciPy) and are never copied from Baba's output.
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pytest  # noqa: E402


@pytest.fixture
def rng() -> np.random.Generator:
    return np.random.default_rng(20261217)


@pytest.fixture
def mixed_df() -> pd.DataFrame:
    """Small frame with hand-countable properties."""
    return pd.DataFrame(
        {
            "id": [1, 2, 3, 4, 5, 6],
            "x": [1.0, 2.0, 3.0, 4.0, np.nan, 100.0],
            "city": ["Paris", "paris", " Paris", None, "Rome", "Rome"],
            "flag": [True, False, True, True, False, True],
        }
    )
