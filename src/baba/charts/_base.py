"""Shared helpers of the chart modules (theme, sampling, labels)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from baba import theme
from baba._numbers import category_label, format_statistic, significant
from baba._series import is_finite
from baba.config import BABAConfig
from baba.eda import visualization as viz
from baba.eda._hover import tag, tag_bars
from baba.eda.statistics import arithmetic_overflows

figure = viz._figure
message = viz._message
finish = viz.apply_theme
shorten = viz._truncate
legend = viz.legend
round_bars = viz.round_bars
bar_size = viz.bar_size
fade_area = viz.fade_area
main_range = viz.main_range
main_points = viz.main_points


def lighter(color: str) -> str:
    """Where a bar starts when it runs softly into ``color`` (decoration only)."""
    return theme.mix(color, theme.WHITE, 0.38)


#: Colours that stay distinguishable with colour-vision deficiency. More groups than this
#: are folded into a grey "Other"; markers differ as well, so colour never stands alone.
GROUP_COLORS: tuple[str, ...] = viz.CATEGORICAL
MARKERS = ("o", "^", "s", "D", "v", "P")
OTHER = "Other"

#: Quality shares: coral (low) through amber to pale cyan (100).
QUALITY = viz.matplotlib.colors.LinearSegmentedColormap.from_list(
    "baba_quality",
    theme.CHART_QUALITY,
)


def numbers(df: pd.DataFrame, column: str) -> pd.Series:
    """A column as float64 with infinite values as missing."""
    values = pd.to_numeric(df[column], errors="coerce").astype("float64")
    return values.where(is_finite(values))


def unplottable(values: np.ndarray, name: str) -> str | None:
    """Why values cannot be drawn, or ``None``."""
    if values.size == 0:
        return f"{name}: no finite values to plot"
    if arithmetic_overflows(values):
        return f"{name}: values are too large in magnitude to plot"
    return None


def sample(frame: pd.DataFrame, limit: int, config: BABAConfig) -> tuple[pd.DataFrame, str]:
    """At most ``limit`` rows (reproducible) and a title suffix that says so."""
    if len(frame) <= limit:
        return frame, ""
    return (
        frame.sample(limit, random_state=config.random_seed),
        f" (random sample of {limit:,} of {len(frame):,} rows)",
    )


def groups(series: pd.Series, limit: int = len(GROUP_COLORS)) -> tuple[pd.Series, list[str]]:
    """Category labels with everything beyond the ``limit`` most frequent as "Other"."""
    text = series.astype(object).map(lambda v: v if pd.isna(v) else category_label(v))
    counts = text.value_counts()
    ordered = sorted(counts.index, key=lambda v: (-counts[v], v))
    kept = ordered[:limit]
    folded = text.where(text.isna() | text.isin(kept), OTHER)
    return folded, [*kept, OTHER] if len(ordered) > len(kept) else kept


def group_color(names: Sequence[str], name: str) -> str:
    index = list(names).index(name)
    return GROUP_COLORS[index] if index < len(GROUP_COLORS) else viz.MUTED


def group_marker(names: Sequence[str], name: str) -> str:
    index = list(names).index(name)
    return MARKERS[index] if index < len(MARKERS) else "x"


def whole_numbers(axis: Any) -> None:
    """Ticks at whole numbers only (for counts)."""
    axis.set_major_locator(MaxNLocator(nbins="auto", integer=True, min_n_ticks=1))


__all__ = [
    "GROUP_COLORS",
    "MARKERS",
    "OTHER",
    "QUALITY",
    "Figure",
    "bar_size",
    "category_label",
    "fade_area",
    "figure",
    "finish",
    "format_statistic",
    "group_color",
    "group_marker",
    "groups",
    "legend",
    "lighter",
    "main_points",
    "main_range",
    "message",
    "numbers",
    "round_bars",
    "sample",
    "shorten",
    "significant",
    "tag",
    "tag_bars",
    "unplottable",
    "whole_numbers",
]
