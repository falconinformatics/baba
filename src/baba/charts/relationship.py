"""Charts of two or more columns together."""

from __future__ import annotations

import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from baba.charts._base import (
    GROUP_COLORS,
    bar_size,
    figure,
    finish,
    format_statistic,
    group_color,
    group_marker,
    groups,
    legend,
    lighter,
    main_points,
    main_range,
    message,
    numbers,
    round_bars,
    sample,
    shorten,
    tag,
    tag_bars,
    unplottable,
)
from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda import visualization as viz

MAX_PAIR_COLUMNS = 5
MAX_PARALLEL_COLUMNS = 10


def bubble(
    df: pd.DataFrame,
    x: str,
    y: str,
    *,
    size: str | None = None,
    color: str | None = None,
    config: BABAConfig = DEFAULT_CONFIG,
) -> Figure:
    """Scatter plot with a third column as point size and a category as colour and shape."""
    frame = pd.DataFrame({"x": numbers(df, x), "y": numbers(df, y)}, index=df.index)
    if size is not None:
        frame["size"] = numbers(df, size)
    names: list[str] = []
    if color is not None:
        frame["group"], names = groups(df[color])
    fig = figure()
    needed = ["x", "y"] + (["size"] if size else [])
    frame = frame.dropna(subset=needed)
    if frame.empty:
        return message(fig, f"No rows where {x}, {y}{f' and {size}' if size else ''} are present")
    for name, column in ((x, "x"), (y, "y")):
        problem = unplottable(frame[column].to_numpy(), name)
        if problem:
            return message(fig, problem)
    frame, extreme = main_points(frame, {"x": x, "y": y})
    frame, note = sample(frame, config.scatter_sample_size, config)
    area = np.full(len(frame), 24.0)
    if size is not None:
        spread = frame["size"].max() - frame["size"].min()
        scaled = (frame["size"] - frame["size"].min()) / spread if spread else 0.5
        area = np.broadcast_to(np.asarray(16 + 240 * scaled, dtype=float), len(frame)).copy()
    texts = _point_texts(frame, x, y, size, color)
    ax = fig.add_subplot()
    parts = [(n, (frame["group"] == n).to_numpy()) for n in names] if names else []
    if names:
        parts.append(("(missing)", frame["group"].isna().to_numpy()))
    for name, rows in parts or [("", np.ones(len(frame), dtype=bool))]:
        if not rows.any():
            continue
        known = name in names
        points = ax.scatter(
            frame["x"][rows],
            frame["y"][rows],
            s=area[rows],
            color=group_color(names, name) if known else viz.MUTED if names else viz.PRIMARY,
            marker=group_marker(names, name) if known else "o",
            alpha=0.6 if size is None else 0.4,
            edgecolors="white" if not known or group_marker(names, name) != "x" else None,
            linewidths=0.4 if not known or group_marker(names, name) != "x" else 1.0,
            label=f"{shorten(name, 22)} ({int(rows.sum()):,})" if names else None,
        )
        tag(points, [t for t, keep in zip(texts, rows, strict=True) if keep])
    size_note = f"Point size: {size}" if size else ""
    ax.set_xlabel("\n".join(t for t in (x, size_note, extreme) if t))
    ax.set_ylabel(y)
    ax.set_title(f"{y} vs {x}{note}")
    if names:
        drawn = legend(ax, "right", title=color)
        for handle in drawn.legend_handles:  # one size, whatever the points show
            handle.set_sizes([34])
            handle.set_alpha(0.9)
    return finish(fig, grid="both")


def _point_texts(
    frame: pd.DataFrame, x: str, y: str, size: str | None, color: str | None
) -> list[str]:
    lines = [
        [f"Row {label}" for label in frame.index],
        [f"{x}: {format_statistic(v)}" for v in frame["x"]],
        [f"{y}: {format_statistic(v)}" for v in frame["y"]],
    ]
    if size is not None:
        lines.append([f"{size}: {format_statistic(v)}" for v in frame["size"]])
    if color is not None:
        lines.append([f"{color}: {'(missing)' if pd.isna(v) else v}" for v in frame["group"]])
    return ["\n".join(parts) for parts in zip(*lines, strict=True)]


def pair_plot(df: pd.DataFrame, columns: list[str], config: BABAConfig = DEFAULT_CONFIG) -> Figure:
    """Every pair of up to five numeric columns; histograms on the diagonal."""
    columns = list(columns)[:MAX_PAIR_COLUMNS]
    if len(columns) < 2:
        return message(figure(), "A pair plot needs at least two numeric columns")
    frame = pd.DataFrame({c: numbers(df, c) for c in columns}).dropna(how="all")
    for c in columns:
        problem = unplottable(frame[c].dropna().to_numpy(), c)
        if problem:
            return message(figure(), problem)
    limited = []
    for c in columns:  # one mistyped value would squeeze a whole row and column of panels
        shown, extreme = main_range(frame[c].dropna().to_numpy())
        if extreme:
            frame[c] = frame[c].where(frame[c].between(shown.min(), shown.max()))
            limited.append(f"{shorten(c, 18)}: {extreme}")
    frame, note = sample(frame, 1000, config)
    n = len(columns)
    fig = figure((1.9 * n + 0.6, 1.7 * n + 0.6))
    axes = fig.subplots(n, n, squeeze=False)
    for i, row in enumerate(columns):
        for j, column in enumerate(columns):
            ax = axes[i][j]
            if i == j:
                present = frame[column].dropna().to_numpy()
                ax.hist(
                    present,
                    bins=viz.equal_edges(present, 18).tolist() if present.size else 18,
                    color=viz.SECONDARY,
                    edgecolor="white",
                    linewidth=0.8,
                )
                round_bars(ax.patches, "top", 1.5, np.inf, base=lighter(viz.SECONDARY))
            else:
                both = frame[[column, row]].dropna()
                points = ax.scatter(
                    both[column], both[row], s=8, color=viz.PRIMARY, alpha=0.4, linewidths=0
                )
                tag(
                    points,
                    [
                        f"Row {label}\n{column}: {format_statistic(a)}\n{row}: "
                        f"{format_statistic(b)}"
                        for label, a, b in zip(both.index, both[column], both[row], strict=True)
                    ],
                )
            ax.locator_params(nbins=4)
            if i == n - 1:
                ax.set_xlabel(shorten(column, 18))
            else:
                ax.set_xticklabels([])
            if j == 0:
                ax.set_ylabel("Count" if i == 0 else shorten(row, 18))
            elif i != j:
                ax.set_yticklabels([])
    fig.suptitle(
        "\n".join([f"Pair plot{note}", *limited]),
        fontsize=11,
        color=viz.INK,
        fontweight=viz.TITLE_WEIGHT,
        x=0.01,
        ha="left",
    )
    finish(fig, grid="both")
    for row_axes in axes:
        for ax in row_axes:
            ax.tick_params(labelsize=7.5)
    return fig


def parallel_coordinates(
    df: pd.DataFrame,
    columns: list[str],
    color: str | None = None,
    config: BABAConfig = DEFAULT_CONFIG,
) -> Figure:
    """One line per row across several columns, each scaled from its smallest to its
    largest value."""
    columns = list(columns)[:MAX_PARALLEL_COLUMNS]
    fig = figure((max(6.4, 1.1 * len(columns)), 4.0))
    if len(columns) < 3:
        return message(fig, "Parallel coordinates need at least three numeric columns")
    frame = pd.DataFrame({c: numbers(df, c) for c in columns})
    names: list[str] = []
    if color is not None:
        frame["\0group"], names = groups(df[color])
    frame = frame.dropna(subset=columns)
    if len(frame) < 2:
        return message(fig, "Not enough rows with a value in all of these columns")
    low, high = frame[columns].min(), frame[columns].max()
    frame, note = sample(frame, 400, config)
    span = (high - low).where(high > low)
    scaled = ((frame[columns] - low) / span).fillna(0.5)
    ax = fig.add_subplot()
    seen: set[str] = set()
    members = frame["\0group"].tolist() if names else [None] * len(frame)
    rows = zip(
        frame.index, scaled.to_numpy(), frame[columns].to_numpy(dtype=float), members, strict=True
    )
    for label, values, actual, member in rows:
        name = member if isinstance(member, str) else None  # None: the category is missing
        (line,) = ax.plot(
            range(len(columns)),
            values,
            color=group_color(names, name) if name else viz.MUTED if names else viz.PRIMARY,
            alpha=0.25 if len(frame) <= 200 else 0.17,
            linewidth=1,
            label=shorten(name, 22) if name and name not in seen else None,
        )
        if name:
            seen.add(name)
        row = "\n".join(
            f"{c}: {format_statistic(float(v))}" for c, v in zip(columns, actual, strict=True)
        )
        tag(line, [f"Row {label}\n{row}"] * len(columns))
    ticks = [
        f"{shorten(c, 14)}\n{format_statistic(float(low[c]))} –\n{format_statistic(float(high[c]))}"
        for c in columns
    ]
    crowded = len(columns) > 6
    ax.set_xticks(range(len(columns)), ticks, rotation=35 if crowded else 0)
    ax.set_yticks([0, 1], ["smallest", "largest"])
    ax.set_title(f"Parallel coordinates{note}")
    if names:
        drawn = legend(ax, "right", title=color)
        for handle in drawn.legend_handles:
            handle.set_alpha(1)
            handle.set_linewidth(2)
    return finish(fig, grid="x")


def stacked_bars(
    df: pd.DataFrame,
    x: str,
    by: str,
    config: BABAConfig = DEFAULT_CONFIG,
    *,
    share: bool = False,
) -> Figure:
    """Counts (or shares) of the categories of ``by`` within each category of ``x``."""
    first, x_names = groups(df[x], 15)
    second, names = groups(df[by])
    table = pd.crosstab(first, second).reindex(index=x_names, columns=names, fill_value=0)
    fig = figure((6.4, max(2.8, 0.34 * len(x_names) + 1.6)))
    if table.empty or not table.to_numpy().sum():
        return message(fig, f"No rows have both {x} and {by}")
    totals = table.sum(axis=1)
    shown = table.div(totals.where(totals > 0), axis=0) * 100 if share else table
    ax = fig.add_subplot()
    left = np.zeros(len(table))
    for name in names:
        widths = shown[name].fillna(0).to_numpy(dtype=float)[::-1]
        bars = ax.barh(
            range(len(table)),
            widths,
            left=left,
            height=bar_size(len(table)),
            color=group_color(names, name),
            edgecolor="white",
            linewidth=1.5,
            label=shorten(name, 22),
        )
        tag_bars(
            bars,
            [
                f"{x}: {row}\n{by}: {name}\n{int(table.at[row, name]):,} rows "
                f"({100 * table.at[row, name] / max(totals[row], 1):.1f}%)"
                for row in table.index[::-1]
            ],
        )
        left += widths
    ax.set_yticks(range(len(table)), [shorten(n, 24) for n in table.index[::-1]])
    ax.set_xlabel(f"Share within {x} (%)" if share else "Rows")
    ax.set_title(f"{by} within {x}")
    legend(ax, "right", title=by)
    return finish(fig, grid="x")


def group_means(
    df: pd.DataFrame, value: str, by: str, config: BABAConfig = DEFAULT_CONFIG
) -> Figure:
    """Mean of a numeric column per category, with a 95% interval of the mean."""
    values = numbers(df, value)
    folded, names = groups(df[by], 15)
    rows = []
    for name in names:
        data = values[folded == name].dropna()
        if len(data):
            error = 1.96 * float(data.std(ddof=1)) / len(data) ** 0.5 if len(data) > 1 else 0.0
            rows.append((name, float(data.mean()), error, len(data)))
    fig = figure((6.4, max(2.8, 0.36 * len(rows) + 1.5)))
    if not rows:
        return message(fig, f"No rows have both {value} and {by}")
    rows = rows[::-1]
    ax = fig.add_subplot()
    for position, (name, mean, error, n) in enumerate(rows):
        line = group_color(names, name) if len(names) <= len(GROUP_COLORS) else viz.PRIMARY
        ax.plot(
            [mean - error, mean + error],
            [position] * 2,
            color=line,
            alpha=0.35,
            linewidth=5,
            solid_capstyle="round",
        )
        (dot,) = ax.plot([mean], [position], "o", color=line, markersize=8, markeredgecolor="white")
        low, high = format_statistic(mean - error), format_statistic(mean + error)
        interval = f"\n95% interval {low} to {high}" if n > 1 else ""
        tag(dot, [f"{by}: {name}\nMean {format_statistic(mean)}{interval}\n{n:,} rows"])
    ax.set_yticks(range(len(rows)), [shorten(r[0], 24) for r in rows])
    ax.set_ylim(-0.6, len(rows) - 0.4)
    ax.set_xlabel(f"Mean of {value} (line: 95% interval)")
    ax.set_title(f"Mean of {value} by {by}")
    return finish(fig, grid="x")
