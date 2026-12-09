"""Analysis thresholds and limits.

Every heuristic used by BABA reads its threshold from :class:`BABAConfig`
so that behaviour is explicit and adjustable.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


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
    #: Maximum distinct/non-null ratio for a text column to be categorical.
    categorical_max_ratio: float = 0.5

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

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


DEFAULT_CONFIG = BABAConfig()
