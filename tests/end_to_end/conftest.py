"""Shared sample files for the documentation tests."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest


@pytest.fixture
def workdir(tmp_path: Path) -> Path:
    customers = pd.DataFrame(
        {
            "customer_id": range(1, 41),
            "name": [f" Customer {i} " if i % 7 == 0 else f"Customer {i}" for i in range(40)],
            "age": [None if i % 9 == 0 else 20 + i for i in range(40)],
            "joined": [f"{(i % 28) + 1:02d}/{(i % 12) + 1:02d}/2023" for i in range(40)],
            "city": ["London", "london", "Paris", "?"] * 10,
        }
    )
    customers.to_csv(tmp_path / "customers.csv", index=False)
    with pd.ExcelWriter(tmp_path / "sales.xlsx") as writer:
        for year in ("2023", "2024"):
            pd.DataFrame({"month": range(1, 13), "sales": range(12)}).to_excel(
                writer, sheet_name=year, index=False
            )
    return tmp_path
