"""Analysis thresholds and limits.

Every heuristic used by Baba reads its threshold from :class:`BABAConfig`
so that behaviour is explicit and adjustable.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from numbers import Integral, Real
from typing import Any

from baba._numbers import significant
from baba.exceptions import ConfigurationError

#: Field -> (lowest allowed value, highest allowed value, whether the lowest is allowed).
#: Fields not listed here are unrestricted apart from their type.
_FRACTIONS = {
    "numeric_text_threshold": (0.0, 1.0, False),
    "date_text_threshold": (0.0, 1.0, False),
    "high_cardinality_ratio": (0.0, 1.0, False),
    "strong_correlation": (0.0, 1.0, False),
    "near_constant_ratio": (0.0, 1.0, False),
    "imbalance_ratio": (0.0, 1.0, False),
    "rare_category_ratio": (0.0, 1.0, False),
}
_PERCENTS = {
    "high_missing_threshold": (0.0, 100.0, False),
    "moderate_missing_threshold": (0.0, 100.0, False),
    "sparse_row_threshold": (0.0, 100.0, False),
}
_POSITIVE_FLOATS = ("iqr_multiplier", "zscore_threshold", "strong_skewness")
#: Field -> smallest allowed value of an integer setting.
_MINIMUM_INTS = {
    "categorical_max_distinct": 1,
    "min_obs_mean": 1,
    "min_obs_std": 2,
    "min_obs_skew": 3,
    "min_obs_kurtosis": 4,
    "min_obs_correlation": 2,
    "min_obs_outliers": 1,
    "max_outlier_indexes": 0,
    "identifier_min_rows": 1,
    "missing_pattern_min_columns": 2,
    "top_categories": 1,
    "max_frequency_table": 1,
    "max_plot_columns": 1,
    "max_heatmap_columns": 1,
    "scatter_sample_size": 1,
    "histogram_max_bins": 1,
    "random_seed": 0,
    "min_obs_quality": 1,
    "kendall_max_rows": 10,
}


@dataclass(frozen=True)
class BABAConfig:
    """Configuration for analysis, quality checks and reporting."""

    # --- Type inference -------------------------------------------------
    #: Share of non-null text values that must parse as numbers before a
    #: column is flagged as "numeric stored as text".
    numeric_text_threshold: float = 0.95
    #: Share of non-null text values that must parse as dates before a
    #: column is flagged as a date candidate.
    date_text_threshold: float = 0.9
    #: Maximum distinct values for a text column to be called categorical
    #: regardless of the distinct ratio.
    categorical_max_distinct: int = 50

    # --- Statistics -----------------------------------------------------
    min_obs_mean: int = 1
    min_obs_std: int = 2
    min_obs_skew: int = 3
    min_obs_kurtosis: int = 4
    min_obs_correlation: int = 3
    min_obs_outliers: int = 10

    # --- Outliers -------------------------------------------------------
    iqr_multiplier: float = 1.5
    zscore_threshold: float = 3.0
    max_outlier_indexes: int = 100

    # --- Missing values & quality ---------------------------------------
    high_missing_threshold: float = 50.0  # percent
    moderate_missing_threshold: float = 30.0  # percent
    identifier_min_rows: int = 10
    high_cardinality_ratio: float = 0.9
    missing_pattern_min_columns: int = 2

    # --- Display & performance limits -----------------------------------
    top_categories: int = 20
    max_frequency_table: int = 1000
    max_plot_columns: int = 30
    max_heatmap_columns: int = 40
    scatter_sample_size: int = 5000
    histogram_max_bins: int = 50
    random_seed: int = 0
    strong_correlation: float = 0.7

    extra: dict[str, Any] = field(default_factory=dict)

    # --- Quality inspection (statistical findings) ----------------------
    #: Share of the present values one value must reach for a column to be reported as
    #: near-constant.
    near_constant_ratio: float = 0.95
    #: The same share for "one category dominates" (below near-constant).
    imbalance_ratio: float = 0.8
    #: A category holding a smaller share of the present values than this is rare.
    rare_category_ratio: float = 0.01
    #: Absolute skewness from which a distribution is reported as strongly skewed.
    strong_skewness: float = 2.0
    #: Percentage of missing cells from which a row is reported as sparsely populated.
    sparse_row_threshold: float = 50.0
    #: Fewest present values for the statistical quality findings (near-constant,
    #: imbalance, skewness, outliers, near-duplicate columns).
    min_obs_quality: int = 20
    #: Kendall's tau compares every pair of rows, so larger data is sampled to this many.
    kendall_max_rows: int = 2000

    def __post_init__(self) -> None:
        """Reject values that would make the analysis wrong or crash later."""
        problems: list[str] = []
        for name, (low, high, low_ok) in {**_FRACTIONS, **_PERCENTS}.items():
            value = getattr(self, name)
            if not _is_real(value):
                problems.append(f"{name} must be a number, got {type(value).__name__}")
            elif not (low < value <= high or (low_ok and value == low)):
                problems.append(
                    f"{name} must be greater than {significant(low, 6)} "
                    f"and at most {significant(high, 6)}"
                )
        for name in _POSITIVE_FLOATS:
            value = getattr(self, name)
            if not _is_real(value) or value <= 0:
                problems.append(f"{name} must be a number greater than 0")
        for name, minimum in _MINIMUM_INTS.items():
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, Integral):
                problems.append(f"{name} must be a whole number, got {type(value).__name__}")
            elif value < minimum:
                problems.append(f"{name} must be at least {minimum}")
        if not problems and self.moderate_missing_threshold > self.high_missing_threshold:
            problems.append("moderate_missing_threshold must not exceed high_missing_threshold")
        if not isinstance(self.extra, dict):
            problems.append(f"extra must be a dict, got {type(self.extra).__name__}")
        if problems:
            raise ConfigurationError("Invalid BABAConfig: " + "; ".join(problems) + ".")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _is_real(value: object) -> bool:
    """A finite real number (booleans are not accepted)."""
    return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(float(value))


def check_config(config: object) -> BABAConfig:
    """Return ``config`` (or the defaults for ``None``); reject any other type."""
    if config is None:
        return DEFAULT_CONFIG
    if not isinstance(config, BABAConfig):
        raise ConfigurationError(
            f"config must be a BABAConfig instance, got {type(config).__name__}. "
            "Create one with BABAConfig(...), e.g. BABAConfig(high_missing_threshold=40)."
        )
    return config


DEFAULT_CONFIG = BABAConfig()
