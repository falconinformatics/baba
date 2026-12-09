"""Create the synthetic sample datasets used by the examples.

Run directly to write ``customers.csv`` and ``customers.xlsx`` into the
output folder (``$BABA_EXAMPLE_OUTPUT`` or ``./output``).
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd


def output_dir() -> Path:
    path = Path(os.environ.get("BABA_EXAMPLE_OUTPUT", "output"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def customers(n: int = 500, seed: int = 7) -> pd.DataFrame:
    """Synthetic customer data with deliberate quality problems."""
    rng = np.random.default_rng(seed)
    age = rng.integers(18, 85, n).astype(float)
    age[rng.choice(n, 25, replace=False)] = np.nan
    age[[3, 17]] = [240.0, -999.0]
    city = rng.choice(["London", "Paris", "Berlin", "Madrid"], n).astype(object)
    city[rng.choice(n, 20, replace=False)] = "london"
    city[rng.choice(n, 10, replace=False)] = " Paris "
    df = pd.DataFrame(
        {
            "customer_id": np.arange(1000, 1000 + n),
            "age": age,
            "annual_income": rng.lognormal(10.8, 0.4, n).round(2),
            "city": city,
            "signup_date": pd.date_range("2022-01-01", periods=n, freq="D").strftime("%Y-%m-%d"),
            "loyalty_points": [f"{v}" for v in rng.integers(0, 5000, n)],
            "segment": rng.choice(["A", "B", "C", None], n, p=[0.4, 0.3, 0.2, 0.1]),
            "country": "UK",
            "comment": np.where(rng.random(n) < 0.05, "   ", "ok"),
        }
    )
    return pd.concat([df, df.iloc[:5]], ignore_index=True)  # 5 exact duplicates


def write_samples() -> tuple[Path, Path]:
    out = output_dir()
    df = customers()
    csv_path = out / "customers.csv"
    xlsx_path = out / "customers.xlsx"
    df.to_csv(csv_path, index=False)
    with pd.ExcelWriter(xlsx_path) as writer:
        df.to_excel(writer, sheet_name="customers", index=False)
        df.describe().to_excel(writer, sheet_name="summary")
    return csv_path, xlsx_path


if __name__ == "__main__":
    for path in write_samples():
        print(f"wrote {path}")
