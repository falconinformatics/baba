"""Before-and-after charts."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.patches import Patch
from pandas.api import types as ptypes

from baba import theme
from baba.charts._base import (
    bar_size,
    category_label,
    figure,
    finish,
    format_statistic,
    legend,
    lighter,
    main_range,
    message,
    round_bars,
    shorten,
    tag,
    tag_bars,
    unplottable,
    whole_numbers,
)
from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda import visualization as viz

BEFORE, AFTER = viz.SECONDARY, viz.PRIMARY


def score_change(frame: pd.DataFrame) -> Figure:
    """Quality score per dimension before (cyan) and after (blue), joined by a line."""
    shown = frame.dropna(subset=["before", "after"]).iloc[::-1]
    fig = figure((6.4, 3.4))
    if shown.empty:
        return message(fig, "No dimension was assessed both before and after")
    ax = fig.add_subplot()
    rows = range(len(shown))
    before, after = shown["before"].to_numpy(float), shown["after"].to_numpy(float)
    for y, a, b in zip(rows, before, after, strict=True):
        ax.plot(
            [a, b],
            [y, y],
            color=theme.mix(AFTER, theme.WHITE, 0.72) if b >= a else viz.ACCENT_SOFT,
            linewidth=5,
            solid_capstyle="round",
            zorder=1,
        )
    texts = [
        f"{name}\nOriginal {a:.2f}\nCurrent {b:.2f}\nChange {b - a:+.2f}"
        for name, a, b in zip(shown["dimension"], before, after, strict=True)
    ]
    for values, color, label, size in (
        (before, BEFORE, "Original", 60),
        (after, AFTER, "Current", 46),
    ):
        points = ax.scatter(
            values, rows, s=size, color=color, edgecolors="white", label=label, zorder=2
        )
        tag(points, texts)
    ax.set_yticks(rows, list(shown["dimension"]))
    ax.set_ylim(-0.6, len(shown) - 0.4)
    ax.set_title("Quality score by dimension")
    legend(ax)
    return finish(fig, grid="x")


def missing_change(
    before: pd.DataFrame, after: pd.DataFrame, config: BABAConfig = DEFAULT_CONFIG, limit: int = 15
) -> Figure:
    """Missing share per column, original and current."""
    old = before.isna().mean().mul(100)
    new = after.isna().mean().mul(100)
    names = [
        c for c in dict.fromkeys([*old.index, *new.index]) if old.get(c, 0) > 0 or new.get(c, 0) > 0
    ]
    names.sort(key=lambda c: -max(old.get(c, 0), new.get(c, 0)))
    fig = figure((6.4, max(2.8, 0.42 * min(len(names), limit) + 1.4)))
    if not names:
        return message(fig, "No missing values, before or after")
    shown = names[:limit][::-1]
    ax = fig.add_subplot()
    y = np.arange(len(shown))
    for source, offset, color, label in (
        (old, 0.14, BEFORE, "Original"),
        (new, -0.14, AFTER, "Current"),
    ):
        bars = ax.barh(
            y + offset, [source.get(c, 0.0) for c in shown], height=0.24, color=color, label=label
        )
        round_bars(bars, base=lighter(color))
        tag_bars(
            bars,
            [
                f"{c}\n{label}: "
                + (f"{source[c]:.2f}% missing" if c in source.index else "column does not exist")
                for c in shown
            ],
            [str(c) for c in shown],
        )
    ax.set_yticks(y, [shorten(c, 22) for c in shown])
    ax.set_xlabel("Missing (%)")
    ax.set_title(
        "Missing values by column"
        + (f" (top {len(shown)} of {len(names)})" if len(names) > len(shown) else "")
    )
    legend(ax)
    return finish(fig, grid="x")


def distribution_change(
    before: pd.Series, after: pd.Series, name: str, config: BABAConfig = DEFAULT_CONFIG
) -> Figure:
    """The same numeric column before and after, in shared bins, as shares of its values."""

    def clean(series: pd.Series) -> np.ndarray:
        values = pd.to_numeric(series, errors="coerce").astype("float64").to_numpy()
        return values[np.isfinite(values)]

    old, new = clean(before), clean(after)
    fig = figure()
    both = np.concatenate([old, new])
    problem = unplottable(both, name)
    if problem or not old.size or not new.size:
        return message(fig, problem or f"{name} has no numbers to compare")
    shown, extreme = main_range(both)
    if extreme:
        beyond = [int(((v < shown.min()) | (v > shown.max())).sum()) for v in (old, new)]
        extreme = f"Extreme values not drawn: {beyond[0]:,} original, {beyond[1]:,} current"
    edges = np.histogram_bin_edges(shown, bins="auto")
    if len(edges) - 1 > config.histogram_max_bins:
        edges = np.linspace(shown.min(), shown.max(), config.histogram_max_bins + 1)
    ax = fig.add_subplot()
    for values, color, label, filled in (
        (old, BEFORE, "Original", True),
        (new, AFTER, "Current", False),
    ):
        share = np.histogram(values, bins=edges)[0] / values.size * 100
        ax.stairs(
            share,
            edges,
            color=color,
            fill=filled,
            linewidth=0 if filled else 2,
            alpha=0.42 if filled else 1.0,
            label=f"{label} ({values.size:,}, mean {format_statistic(float(values.mean()))})",
        )
    ax.set_xlabel("\n".join(t for t in (name, extreme) if t))
    ax.set_ylabel("Share of values (%)")
    ax.set_title(f"{name}, original and current")
    legend(ax)
    return finish(fig)


def counts_change(rows: list[tuple[str, float, float]], title: str) -> Figure:
    """Small panels with one count each (rows, missing cells, …): every panel has its own
    scale, because the counts differ by orders of magnitude."""
    fig = figure((6.4, 2.9))
    if not rows:
        return message(fig, "Nothing to compare")
    axes = fig.subplots(1, len(rows), squeeze=False)[0]
    for ax, (name, old, new) in zip(axes, rows, strict=True):
        bars = ax.bar([0, 1], [old, new], width=0.42, color=[BEFORE, AFTER])
        for bar, color in zip(bars, (BEFORE, AFTER), strict=True):
            round_bars([bar], "top", base=lighter(color))
        tag_bars(bars, [f"{name}\nOriginal: {old:,.0f}", f"{name}\nCurrent: {new:,.0f}"])
        ax.bar_label(
            bars, labels=[f"{old:,.0f}", f"{new:,.0f}"], fontsize=8.5, color=viz.INK, padding=3
        )
        ax.set_xlim(-0.6, 1.6)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_ylim(0, max(old, new, 1) * 1.18)
        ax.set_title(name.replace(" ", "\n", 1))
    fig.suptitle(title, fontsize=11, color=viz.INK, fontweight=viz.TITLE_WEIGHT, x=0.012, ha="left")
    legend(
        axes[0],
        handles=[Patch(color=BEFORE, label="Original"), Patch(color=AFTER, label="Current")],
    )
    finish(fig, grid=None)
    for ax in axes:
        ax.title.set_fontsize(9)
        ax.title.set_color(viz.SUBTLE)
    return fig


def issue_change(resolved: int, remaining: int, new: int) -> Figure:
    """Findings that were resolved, remain or are new."""
    fig = figure((5.2, 2.9))
    if not resolved + remaining + new:
        return message(fig, "No findings, before or after")
    ax = fig.add_subplot()
    names = ["Resolved", "Remaining", "New"]
    colors = [AFTER, viz.ACCENT_SOFT, viz.ACCENT]
    bars = ax.bar(range(3), [resolved, remaining, new], width=0.36, color=colors)
    tag_bars(
        bars,
        [f"{n}: {int(b.get_height())}" for n, b in zip(names, bars, strict=True)],
        [n.lower() for n in names],
    )
    for bar, color in zip(bars, colors, strict=True):
        round_bars([bar], "top", base=lighter(color))
    ax.bar_label(bars, fontsize=9.5, color=viz.INK, padding=4)
    ax.set_xticks(range(3), names)
    ax.set_yticks([])
    ax.margins(y=0.15)
    ax.set_xlabel("Findings, counted per column")
    ax.set_title("What happened to the findings")
    return finish(fig, grid=None)


def feature_change(
    source: pd.Series | None, new: pd.Series, config: BABAConfig = DEFAULT_CONFIG
) -> Figure:
    """A source column next to a column derived from it. Each panel has its own scale: the
    point is how the shape changed, and the units differ."""
    shown = [(s, c) for s, c in ((source, BEFORE), (new, AFTER)) if s is not None]
    fig = figure((6.4, 3.0))
    axes = fig.subplots(1, len(shown), squeeze=False)[0]
    for ax, (series, color) in zip(axes, shown, strict=True):
        _shape(ax, series, color, config)
        ax.set_title(shorten(str(series.name), 26))
    finish(fig, grid="y")
    for ax in axes:
        ax.title.set_fontsize(9.5)
    return fig


def _shape(ax: Any, series: pd.Series, color: str, config: BABAConfig) -> None:
    """Histogram of a numeric column, bars of the most frequent values of any other."""
    numeric = ptypes.is_numeric_dtype(series.dtype) and not ptypes.is_bool_dtype(series.dtype)
    if numeric or ptypes.is_datetime64_any_dtype(series.dtype):
        values = series.dropna()
        if numeric:
            values = values.astype("float64")
            values = values[np.isfinite(values)]
        if values.nunique() > 12:
            data = values.to_numpy() if numeric else values.dt.tz_localize(None).to_numpy()
            if not numeric or not unplottable(data, str(series.name)):
                ax.hist(
                    data,
                    bins=min(24, config.histogram_max_bins),
                    color=color,
                    edgecolor="white",
                    linewidth=0.8,
                )
                round_bars(ax.patches, "top", 2, np.inf, base=lighter(color))
                ax.set_ylabel("Records")
                whole_numbers(ax.yaxis)
                if numeric:  # half a figure wide: few numbers, so that they do not touch
                    ax.locator_params(axis="x", nbins=2)
                else:
                    ax.tick_params(axis="x", labelrotation=30)
                return
    counts = series.astype(object).map(lambda v: "missing" if pd.isna(v) else category_label(v))
    top = counts.value_counts().head(8).iloc[::-1]
    bars = ax.barh(range(len(top)), top.to_numpy(), color=color, height=bar_size(len(top), 0.5))
    round_bars(bars, base=lighter(color))
    tag_bars(bars, [f"{label}\n{count:,} records" for label, count in top.items()])
    ax.set_yticks(range(len(top)), [shorten(str(v), 16) for v in top.index])
    ax.set_xlabel("Records")
    whole_numbers(ax.xaxis)
