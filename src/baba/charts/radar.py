"""Spider charts: several values on one shared scale, or a pattern that repeats in a circle.

A spider chart only says something when all its axes have the same unit. These use scores
(0 to 100), percentile ranks (0 to 100) and numbers of records; columns with different units
are never put on one web directly.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from baba.charts._base import (
    figure,
    finish,
    format_statistic,
    group_color,
    group_marker,
    groups,
    legend,
    message,
    numbers,
    shorten,
    tag,
    unplottable,
)
from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda import visualization as viz
from baba.quality.score import QualityScore

MAX_AXES = 10
MAX_WEB_GROUPS = 4


def _web(ax: Any, names: Sequence[str], rings: Sequence[float], labels: Sequence[str]) -> Any:
    """Prepare polar axes as a web with straight threads; returns the angle of every axis."""
    angles = np.linspace(0, 2 * np.pi, len(names), endpoint=False)
    around = [*angles, angles[0]]
    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)
    ax.fill(around, [rings[-1]] * len(around), color=viz.FILL, alpha=0.22, linewidth=0, zorder=0)
    for ring in rings[1:]:
        ax.plot(around, [ring] * len(around), color=viz.SPINE, linewidth=0.7, zorder=0.5)
    for angle in angles:
        ax.plot([angle, angle], [rings[0], rings[-1]], color=viz.SPINE, linewidth=0.7, zorder=0.5)
    ax.set_xticks(angles, list(names))
    ax.set_ylim(rings[0], rings[-1])
    ax.set_yticks(list(rings), list(labels))
    ax.set_rlabel_position(180 / len(names))  # between two axes
    return angles


def _shape(
    ax: Any, angles: Any, values: Sequence[float], texts: Sequence[str], fill: float, **style: Any
) -> None:
    """One closed outline with a point on every axis."""
    around, closed = [*angles, angles[0]], [*values, values[0]]
    options = {"linewidth": 1.8, "marker": "o", "markersize": 5, "markeredgecolor": "white"}
    (line,) = ax.plot(around, closed, **{**options, "markeredgewidth": 0.8, **style}, zorder=3)
    if fill:
        ax.fill(around, closed, color=style["color"], alpha=fill, linewidth=0, zorder=2)
    tag(line, [*texts, texts[0]])


def _finish(fig: Figure, ax: Any, angles: Any) -> Figure:
    finish(fig, grid=None)
    fig.set_layout_engine("constrained", w_pad=0.3, h_pad=0.1)  # room for the labels
    ax.grid(False)
    ax.spines["polar"].set_visible(False)
    ax.tick_params(axis="x", pad=3)
    for name, angle in zip(ax.get_xticklabels(), angles, strict=True):
        side = np.sin(angle)  # labels start outside the web instead of running into it
        name.set_horizontalalignment(
            "center" if abs(side) < 0.1 else "left" if side > 0 else "right"
        )
    ax.tick_params(axis="y", labelsize=7)
    return fig


def score_radar(score: QualityScore, before: QualityScore | None = None) -> Figure:
    """Spider chart of the assessed quality dimensions, optionally with the score of the
    original data. The centre is 0, 50 or 90 (the rings say which), so that differences
    between good scores can still be seen."""
    fig = figure((4.8, 4.0))
    dims = [d.name for d in score.assessed()]
    if before is not None:
        known = {d.name for d in before.assessed()}
        dims = [d for d in dims if d in known]
    if len(dims) < 3:
        return message(fig, "A radar needs at least three assessed dimensions")
    series = [("Current", score, viz.PRIMARY, "o")]
    if before is not None:
        series.insert(0, ("Original", before, viz.SECONDARY, "s"))
    values = {label: [float(s[d].score or 0.0) for d in dims] for label, s, _, _ in series}
    lowest = min(min(v) for v in values.values())
    start = 90 if lowest >= 91 else 50 if lowest >= 55 else 0
    rings = np.linspace(start, 100, 6)
    ax = fig.add_subplot(projection="polar")
    names = [d.replace(" (", "\n(") for d in dims]
    angles = _web(ax, names, [float(r) for r in rings], [f"{r:.0f}" for r in rings])
    for label, _, color, marker in series:
        texts = [f"{label}: {d}\n{v:.2f} of 100" for d, v in zip(dims, values[label], strict=True)]
        _shape(ax, angles, values[label], texts, 0.18, color=color, marker=marker, label=label)
    ax.set_title("Quality dimensions")
    if before is not None:
        legend(ax, handles=[line for line in ax.lines if line.get_label() in values])
    return _finish(fig, ax, angles)


def group_radar(
    df: pd.DataFrame, columns: list[str], by: str, config: BABAConfig = DEFAULT_CONFIG
) -> Figure:
    """Profile of the largest categories of ``by`` over several numeric columns.

    The columns have different units, so every value is first replaced by its percentile rank
    among all rows (0 to 100). A category in the middle of the data lies on the ring "50";
    further out means that its rows tend to have higher values in that column. Ranks are not
    affected by outliers or by the unit."""
    columns = list(dict.fromkeys(columns))[:MAX_AXES]
    fig = figure((6.0, 4.4))
    if len(columns) < 3:
        return message(fig, "A spider chart needs at least three numeric columns")
    frame = pd.DataFrame({c: numbers(df, c) for c in columns})
    for c in columns:
        problem = unplottable(frame[c].dropna().to_numpy(), c)
        if problem:
            return message(fig, problem)
    # (rank - 0.5) / n: the average over all rows is exactly 50 in every column
    ranks = (frame.rank() - 0.5) / frame.notna().sum() * 100
    folded, names = groups(df[by], MAX_WEB_GROUPS)
    kept = [n for n in names[:MAX_WEB_GROUPS] if frame[folded == n].notna().any().all()]
    if not kept:
        return message(fig, f"No category of {by} has values in all of these columns")
    means = {n: [float(ranks.loc[folded == n, c].mean()) for c in columns] for n in kept}
    distance = max(abs(v - 50) for row in means.values() for v in row)
    reach = next(r for r in (10, 20, 30, 40, 50) if distance <= r * 0.98 or r == 50)
    rings = [50 + reach * k / 2 for k in (-2, -1, 0, 1, 2)]
    ax = fig.add_subplot(projection="polar")
    angles = _web(ax, [shorten(c, 18) for c in columns], rings, [f"{r:g}" for r in rings])
    ax.plot([*angles, angles[0]], [50] * (len(columns) + 1), "--", color=viz.SUBTLE, linewidth=1)
    for n in kept:
        rows = folded == n
        texts = [
            f"{by}: {n}\n{c}: mean {format_statistic(float(frame.loc[rows, c].mean()))}"
            f"\n(all rows {format_statistic(float(frame[c].mean()))})\nAverage rank {v:.1f} of 100"
            for c, v in zip(columns, means[n], strict=True)
        ]
        _shape(
            ax,
            angles,
            means[n],
            texts,
            0.14 if len(kept) < 3 else 0.05,
            color=group_color(names, n),
            marker=group_marker(names, n),
            label=f"{shorten(n, 20)} ({int(rows.sum()):,})",
        )
    title = f"Profile of {by}"
    if len(kept) < int(df[by].nunique()):
        title += f" ({len(kept)} of {df[by].nunique():,} categories)"
    ax.set_title(title)
    ax.set_xlabel("Average percentile rank; dashed ring: middle of all rows", labelpad=8)
    shown = [line for line in ax.lines if not str(line.get_label()).startswith("_")]
    legend(ax, handles=shown, ncols=2 if len(shown) == 4 else len(shown))
    return _finish(fig, ax, angles)


def calendar_radar(counts: pd.Series, name: str, part: str) -> Figure:
    """Records per weekday, month or hour around a circle, because these start over again:
    December is next to January and Sunday next to Monday."""
    fig = figure((4.8, 4.0))
    if counts.empty or not counts.sum():
        return message(fig, f"{name}: no valid dates to plot")
    if len(counts) < 3:
        return message(fig, "A spider chart needs at least three periods")
    values = [float(v) for v in counts.to_numpy()]
    step = next(s * 10**p for p in range(16) for s in (1, 2, 5) if s * 10**p * 4 >= max(values))
    rings = [float(step * k) for k in range(int(np.ceil(max(values) / step)) + 1)]
    ax = fig.add_subplot(projection="polar")
    angles = _web(ax, [str(i) for i in counts.index], rings, [f"{r:,.0f}" for r in rings])
    total = sum(values)
    texts = [
        f"{label}\n{int(v):,} records ({100 * v / total:.1f}%)"
        for label, v in zip(counts.index, values, strict=True)
    ]
    _shape(ax, angles, values, texts, 0.2, color=viz.PRIMARY)
    ax.set_title(f"{shorten(name, 24)}\nby {part}")
    return _finish(fig, ax, angles)
