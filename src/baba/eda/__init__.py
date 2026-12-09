"""Exploratory data analysis: overview, profiling, statistics, missing values,
correlation, outliers and charts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from baba.eda.correlation import CorrelationResult, correlation_analysis
from baba.eda.inference import ColumnTypeInfo, infer_types
from baba.eda.missing import MissingValueReport, missing_value_analysis
from baba.eda.outliers import OutlierReport, detect_outliers
from baba.eda.overview import DatasetOverview, dataset_overview
from baba.eda.profiling import ColumnProfile, DatasetProfile, profile_dataset


@dataclass
class EDAResult:
    """Complete exploratory analysis of one dataset state."""

    overview: DatasetOverview
    profile: DatasetProfile
    missing: MissingValueReport
    correlations: dict[str, CorrelationResult]
    outliers: dict[str, OutlierReport]

    def to_dict(self) -> dict[str, Any]:
        return {
            "overview": self.overview.to_dict(),
            "profile": self.profile.to_dict(),
            "missing": self.missing.to_dict(),
            "correlations": {k: v.to_dict() for k, v in self.correlations.items()},
            "outliers": {k: v.to_dict() for k, v in self.outliers.items()},
        }


__all__ = [
    "ColumnProfile",
    "ColumnTypeInfo",
    "CorrelationResult",
    "DatasetOverview",
    "DatasetProfile",
    "EDAResult",
    "MissingValueReport",
    "OutlierReport",
    "correlation_analysis",
    "dataset_overview",
    "detect_outliers",
    "infer_types",
    "missing_value_analysis",
    "profile_dataset",
]
