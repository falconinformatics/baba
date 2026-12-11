"""Shared fixtures: small synthetic datasets with known problems."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")


def make_messy_frame(n: int = 60, seed: int = 42) -> pd.DataFrame:
    """A dataset with every kind of issue Baba looks for, in known quantities."""
    rng = np.random.default_rng(seed)
    age = rng.integers(18, 80, n).astype(float)
    age[[3, 10, 20]] = np.nan
    age[5] = 300.0  # outlier
    income = rng.normal(50_000, 8_000, n).round(2)
    income[[1, 2]] = np.nan
    cities = np.array(["London", "Paris", "Berlin", "New York"], dtype=object)
    city = cities[rng.integers(0, 4, n)].astype(object)
    city[0] = "london"  # casing variant
    city[1] = " Paris"  # padded
    city[2] = "New-York"  # representation variant
    city[7] = None
    notes = np.array(["ok"] * n, dtype=object)
    notes[[4, 8]] = "   "  # whitespace only
    df = pd.DataFrame(
        {
            "customer_id": np.arange(1, n + 1),
            "age": age,
            "income": income,
            "city": city,
            "signup_date": [f"2023-{(i % 12) + 1:02d}-{(i % 27) + 1:02d}" for i in range(n)],
            "score_text": [f"{v:.1f}" for v in rng.uniform(0, 100, n)],
            "constant": ["X"] * n,
            "empty": [np.nan] * n,
            "notes": notes,
        }
    )
    dupes = df.iloc[[11, 12]].copy()
    blank = pd.DataFrame([{c: np.nan for c in df.columns}])
    # the blank row sits mid-file: Excel cannot represent a trailing empty row
    return pd.concat([df.iloc[:30], blank, df.iloc[30:], dupes], ignore_index=True)


@pytest.fixture
def messy_df() -> pd.DataFrame:
    return make_messy_frame()


@pytest.fixture
def messy_csv(tmp_path: Path, messy_df: pd.DataFrame) -> Path:
    path = tmp_path / "messy.csv"
    messy_df.to_csv(path, index=False)
    return path


@pytest.fixture
def messy_xlsx(tmp_path: Path, messy_df: pd.DataFrame) -> Path:
    path = tmp_path / "messy.xlsx"
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        messy_df.to_excel(writer, sheet_name="customers", index=False)
        pd.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "z"]}).to_excel(
            writer, sheet_name="small", index=False
        )
    return path


@pytest.fixture
def numeric_df() -> pd.DataFrame:
    rng = np.random.default_rng(0)
    x = rng.normal(0, 1, 200)
    return pd.DataFrame(
        {
            "x": x,
            "y": 2 * x + rng.normal(0, 0.1, 200),
            "z": rng.normal(0, 1, 200),
            "const": np.ones(200),
        }
    )
