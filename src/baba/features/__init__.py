"""Feature engineering: new columns computed from existing ones, reproducibly.

Importing this package registers every built-in operation.
"""

from __future__ import annotations

import json

from baba.features import operations  # noqa: F401  (registers the operations)
from baba.features.base import (
    FEATURES,
    GROUPS,
    FeatureError,
    FeatureOutcome,
    FeatureRecord,
    FeatureSpec,
    FeatureStep,
    Param,
    get_feature,
    run_step,
)


def available_features() -> dict[str, FeatureSpec]:
    """All registered feature operations keyed by name."""
    return dict(FEATURES)


def pipeline_from_json(text: str) -> list[FeatureStep]:
    """Steps saved with :meth:`baba.BABA.feature_pipeline`, with their learned parameters."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError) as exc:
        raise FeatureError(f"The pipeline is not valid JSON: {exc}") from exc
    steps = data.get("steps") if isinstance(data, dict) else data
    if not isinstance(steps, list):
        raise FeatureError("A feature pipeline must contain a list of steps.")
    return [FeatureStep.from_dict(step) for step in steps]


__all__ = [
    "GROUPS",
    "FeatureError",
    "FeatureOutcome",
    "FeatureRecord",
    "FeatureSpec",
    "FeatureStep",
    "Param",
    "available_features",
    "get_feature",
    "pipeline_from_json",
    "run_step",
]
