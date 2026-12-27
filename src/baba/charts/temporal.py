"""Charts over time."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from baba.charts._base import (
    fade_area,
    figure,
    finish,
    format_statistic,
    lighter,
    message,
    round_bars,
    tag,
    tag_bars,
    whole_numbers,
)
from baba.eda import visualization as viz
from baba.eda.temporal import MAX_PERIODS, WEEKDAYS


def _period_labels(index: pd.Index) -> list[str]:
    return [str(p).split("/", maxsplit=1)[0] for p in index]


def _span(index: pd.Index) -> int:
    """Periods between the first and the last one, also those without a record: a very long
    range leaves them out of the table, and a line over them would be wrong."""
    if isinstance(index, pd.PeriodIndex):
        return int(index[-1].ordinal - index[0].ordinal) + 1
    return len(index)


def _set_period_ticks(ax: Any, labels: list[str]) -> None:
    keep = np.arange(0, len(labels), max(1, -(-len(labels) // 6)))  # evenly spaced
    ax.set_xticks(keep, [labels[i] for i in keep])


def period_area(counts: pd.Series, name: str, period: str) -> Figure:
    """Records per calendar period as an area; empty periods count as zero."""
    fig = figure()
    if counts.empty:
        return message(fig, f"{name}: no valid dates to plot")
    if _span(counts.index) > MAX_PERIODS:
        return message(
            fig, f"{_span(counts.index):,} periods are too many to read; choose a longer period"
        )
    labels = _period_labels(counts.index)
    ax = fig.add_subplot()
    x = np.arange(len(counts))
    values = counts.to_numpy(dtype=float)
    fade_area(ax, x, values, viz.SECONDARY, 0.55)
    (line,) = ax.plot(
        x,
        values,
        color=viz.PRIMARY,
        linewidth=1.6,
        marker="o" if len(x) <= 40 else None,
        markersize=4,
        markeredgecolor="white",
        markeredgewidth=0.6,
    )
    tag(line, [f"{a}\n{int(b):,} records" for a, b in zip(labels, values, strict=True)])
    _set_period_ticks(ax, labels)
    ax.set_ylim(bottom=0)
    whole_numbers(ax.yaxis)
    ax.set_ylabel("Records")
    ax.set_xlabel(period.title())
    ax.set_title(f"Records per {period} of {name}")
    return finish(fig)


def trend_line(table: pd.DataFrame, value: str, period: str, aggregation: str) -> Figure:
    """Aggregated value per period; periods without data are gaps, never bridged."""
    fig = figure()
    if table.empty:
        return message(fig, "No rows have both a valid date and a number")
    if _span(table.index) > MAX_PERIODS:
        return message(
            fig, f"{_span(table.index):,} periods are too many to read; choose a longer period"
        )
    labels = _period_labels(table.index)
    x, y = np.arange(len(table)), table["value"].to_numpy(dtype=float)
    ax = fig.add_subplot()
    gaps = np.isnan(y)
    lonely = len(x) <= 60 or gaps.any()  # a point between two gaps has no line
    (line,) = ax.plot(
        x,
        y,
        color=viz.PRIMARY,
        linewidth=1.6,
        marker="o" if lonely else None,
        markersize=4,
        markeredgecolor="white",
        markeredgewidth=0.6,
    )
    tag(
        line,
        [
            f"{a}\n{aggregation} {format_statistic(b)}\n{int(n):,} values"
            for a, b, n in zip(labels, y, table["observations"], strict=True)
        ],
    )
    _set_period_ticks(ax, labels)
    empty = f"\n{int(gaps.sum())} period(s) without data" if gaps.any() else ""
    ax.set_xlabel(period.title() + empty)
    ax.set_ylabel(f"{aggregation} of {value}")
    ax.set_title(f"{value} per {period}")
    return finish(fig)


def calendar_bars(counts: pd.Series, name: str, part: str) -> Figure:
    """Records per month of the year, weekday, day of the month or hour."""
    fig = figure()
    if counts.empty or not counts.sum():
        return message(fig, f"{name}: no valid dates to plot")
    ax = fig.add_subplot()
    weekend = part == "day of week"
    colors = [
        viz.SECONDARY if weekend and label in WEEKDAYS[5:] else viz.PRIMARY
        for label in counts.index
    ]
    bars = ax.bar(range(len(counts)), counts.to_numpy(), width=0.46, color=colors)
    for bar, color in zip(bars, colors, strict=True):
        round_bars([bar], "top", base=lighter(color))
    total = int(counts.sum())
    tag_bars(
        bars,
        [f"{label}\n{int(n):,} records ({100 * n / total:.1f}%)" for label, n in counts.items()],
    )
    ax.set_xticks(range(len(counts)), [str(i) for i in counts.index])
    if len(counts) > 14:
        ax.tick_params(axis="x", labelsize=7)
    ax.set_ylabel("Records")
    ax.set_xlabel(part.capitalize())
    ax.set_title(f"{name} by {part}")
    return finish(fig)
