"""Distribution shapes: density, empirical distribution and comparison with a normal.

Everything is computed with NumPy and the standard library. Large columns are sampled
with a fixed seed, so a chart of a million rows stays fast and reproducible.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import NormalDist

import numpy as np

from baba.eda.statistics import sample_excess_kurtosis, sample_skewness

#: Values used for a density estimate or a Q-Q plot; more are sampled.
MAX_SHAPE_VALUES = 5000


def sample_values(
    values: np.ndarray, limit: int = MAX_SHAPE_VALUES, seed: int = 0
) -> tuple[np.ndarray, bool]:
    """``values`` or a reproducible random sample of ``limit`` of them, and which it is."""
    if values.size <= limit:
        return values, False
    return np.random.default_rng(seed).choice(values, limit, replace=False), True


def bandwidth(values: np.ndarray) -> float:
    """Silverman's rule of thumb: ``0.9 * min(std, IQR / 1.34) * n ** -0.2``."""
    std = float(values.std(ddof=1)) if values.size > 1 else 0.0
    q1, q3 = np.percentile(values, [25, 75])
    spreads = [s for s in (std, float(q3 - q1) / 1.34) if s > 0]
    return 0.9 * min(spreads) * values.size**-0.2 if spreads else 0.0


def kernel_density(
    values: np.ndarray, points: int = 256, seed: int = 0
) -> tuple[np.ndarray, np.ndarray] | None:
    """Gaussian kernel density estimate as ``(grid, density)``; ``None`` when undefined
    (fewer than two distinct values)."""
    sample, _ = sample_values(values, seed=seed)
    if sample.size < 2 or float(sample.min()) == float(sample.max()):
        return None
    width = bandwidth(sample)
    if width <= 0 or not math.isfinite(width):
        return None
    grid = np.linspace(sample.min() - 3 * width, sample.max() + 3 * width, points)
    density = np.zeros(points)
    for start in range(0, sample.size, 1000):
        z = (grid[:, None] - sample[None, start : start + 1000]) / width
        density += np.exp(-0.5 * z**2).sum(axis=1)
    return grid, density / (sample.size * width * math.sqrt(2 * math.pi))


def empirical_cdf(values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Sorted distinct values and the share of observations at or below each."""
    unique, counts = np.unique(values, return_counts=True)
    return unique, np.cumsum(counts) / values.size


@dataclass
class NormalityCheck:
    """Jarque-Bera test: are skewness and kurtosis compatible with a normal distribution?"""

    statistic: float
    p_value: float
    observations: int

    @property
    def plausible(self) -> bool:
        """``False`` when normality is rejected at the 5% level."""
        return self.p_value >= 0.05

    def describe(self) -> str:
        verdict = "is compatible with" if self.plausible else "differs from"
        p = "< 0.001" if self.p_value < 0.001 else f"= {self.p_value:.3f}"
        return f"The shape {verdict} a normal distribution (Jarque-Bera, p {p})."


def normality(values: np.ndarray) -> NormalityCheck | None:
    """Jarque-Bera normality check; ``None`` below 20 values or for a constant column.

    The statistic is ``n / 6 * (S**2 + K**2 / 4)`` with the sample skewness and excess
    kurtosis; its p-value uses the chi-squared distribution with 2 degrees of freedom,
    ``exp(-statistic / 2)``. With many rows even harmless deviations are significant.
    """
    n = values.size
    if n < 20:
        return None
    skew, kurt = sample_skewness(values), sample_excess_kurtosis(values)
    if not (math.isfinite(skew) and math.isfinite(kurt)):
        return None
    statistic = n / 6 * (skew**2 + kurt**2 / 4)
    return NormalityCheck(statistic, math.exp(-statistic / 2), n)


def normal_quantiles(values: np.ndarray, seed: int = 0) -> tuple[np.ndarray, np.ndarray, bool]:
    """Points of a normal Q-Q plot: theoretical quantiles, ordered values, sampled?"""
    sample, sampled = sample_values(values, limit=1000, seed=seed)
    ordered = np.sort(sample)
    n = ordered.size
    normal = NormalDist()
    theory = np.array([normal.inv_cdf((i + 0.5) / n) for i in range(n)])
    return theory, ordered, sampled
