"""Synthetic messy dataset for the audit (built independently of the project's fixtures)."""

from __future__ import annotations

import numpy as np
import pandas as pd


def messy(n: int = 120, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    age = rng.integers(18, 90, n).astype(float)
    age[rng.choice(n, 8, replace=False)] = np.nan
    age[3] = 410.0
    income = rng.lognormal(10, 0.6, n).round(2)
    income[[5, 6]] = np.nan
    city = rng.choice(["London", "Paris", "Berlin", "New York"], n).astype(object)
    city[[0, 1, 2, 9]] = ["london", " Paris", "New-York", None]
    status = rng.choice(["yes", "no", "Y", "N"], n).astype(object)
    df = pd.DataFrame(
        {
            "customer_id": np.arange(1000, 1000 + n),
            "age": age,
            "income": income,
            "city": city,
            "joined": [f"{(i % 28) + 1:02d}/{(i % 12) + 1:02d}/2023" for i in range(n)],
            "score_text": [f"{v:.2f}" for v in rng.uniform(0, 10, n)],
            "status": status,
            "code": rng.choice(["A1", "?", "B2", "unknown"], n),
            "empty": [np.nan] * n,
            "const": ["k"] * n,
            "note": rng.choice(["ok", "   ", "fine", "check\u00a0this"], n),
            "sentinel": np.where(rng.random(n) < 0.05, -999, rng.normal(50, 5, n)),
        }
    )
    df = pd.concat([df, df.iloc[[10, 11]], pd.DataFrame([{c: np.nan for c in df.columns}])])
    return df.reset_index(drop=True)
