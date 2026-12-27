"""Charts of one numeric column, optionally split by a category."""

from __future__ import annotations

import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from baba import theme
from baba.charts._base import (
    GROUP_COLORS,
    fade_area,
    figure,
    finish,
    format_statistic,
    group_color,
    groups,
    legend,
    main_range,
    message,
    numbers,
    round_bars,
    shorten,
    tag,
    tag_bars,
    unplottable,
)
from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda import visualization as viz
from baba.eda.distributions import (
    empirical_cdf,
    kernel_density,
    normal_quantiles,
    normality,
    sample_values,
)

MAX_GROUPS = 12


def _values(series: pd.Series) -> np.ndarray:
    values = pd.to_numeric(series, errors="coerce").astype("float64").to_numpy()
    return values[np.isfinite(values)]


def _brief(value: float) -> float:
    """Two decimals are enough next to a line for numbers from 100 (hover texts stay exact)."""
    return round(value, 2) if abs(value) >= 100 else value


def density(series: pd.Series, config: BABAConfig = DEFAULT_CONFIG) -> Figure:
    """Histogram as density with a kernel density estimate on top."""
    name, values, fig = str(series.name), _values(series), figure()
    problem = unplottable(values, name)
    every = values
    values, extreme = main_range(values) if not problem else (values, "")
    curve = None if problem else kernel_density(values, seed=config.random_seed)
    if problem or curve is None:
        return message(fig, problem or f"{name}: a density needs at least two different values")
    ax = fig.add_subplot()
    bins = min(len(np.histogram_bin_edges(values, bins="auto")) - 1, config.histogram_max_bins)
    _, edges, bars = ax.hist(
        values,
        bins=bins,
        density=True,
        color=theme.mix(viz.SECONDARY, theme.WHITE, 0.5),
        edgecolor="white",
        linewidth=1,
    )
    round_bars(bars, "top", 2, np.inf, base=theme.mix(viz.SECONDARY, theme.WHITE, 0.86))
    counts = np.histogram(values, bins=edges)[0]
    tag_bars(
        bars,
        [
            f"{format_statistic(a)} to {format_statistic(b)}\n{int(c):,} values"
            for a, b, c in zip(edges[:-1], edges[1:], counts, strict=True)
        ],
    )
    ax.plot(*curve, color=viz.PRIMARY, linewidth=2, label="Density estimate")
    view = ax.get_xlim()
    for value, label, style, color in (
        (float(every.mean()), "Mean", "--", viz.ACCENT),
        (float(np.median(every)), "Median", ":", viz.CATEGORICAL[3]),
    ):
        ax.axvline(
            value,
            color=color,
            linestyle=style,
            linewidth=1.4,
            label=f"{label} {format_statistic(_brief(value))}",
        )
    if extreme:  # the mean may lie outside; its value is in the legend
        ax.set_xlim(view)
    ax.set_title(f"Density of {name}")
    ax.set_xlabel("\n".join(t for t in (name, extreme) if t))
    ax.set_ylabel("Density")
    ax.set_yticklabels([])  # the shape matters; the heights are tiny decimals
    legend(ax)
    return finish(fig)


def violin(
    df: pd.DataFrame, column: str, by: str | None = None, config: BABAConfig = DEFAULT_CONFIG
) -> Figure:
    """Violin plot with the quartiles inside, one per category of ``by``."""
    return _by_group(df, column, by, config, kind="violin")


def grouped_box(
    df: pd.DataFrame, column: str, by: str | None = None, config: BABAConfig = DEFAULT_CONFIG
) -> Figure:
    """One box per category of ``by`` (most frequent categories first)."""
    return _by_group(df, column, by, config, kind="box")


def _by_group(
    df: pd.DataFrame, column: str, by: str | None, config: BABAConfig, *, kind: str
) -> Figure:
    values = numbers(df, column)
    problem = unplottable(values.dropna().to_numpy(), column)
    if problem:
        return message(figure(), problem)
    note = ""
    names: list[str] = []
    if by is None:
        parts = [("", values.dropna().to_numpy())]
    else:
        folded, names = groups(df[by], MAX_GROUPS)
        parts = [(n, values[folded == n].dropna().to_numpy()) for n in names]
        if folded.isna().any():
            note = f"\nRows without a {by} are left out"
    coloured = by is not None and len(names) <= len(GROUP_COLORS)
    parts = [(n, v) for n, v in parts if v.size]
    if not parts:
        return message(figure(), f"No rows have both {column} and {by}")
    if kind == "violin":  # a box plot is about the extremes and keeps them
        common, left_out = main_range(values.dropna().to_numpy())
        note += f"\n{left_out}" if left_out else ""
    fig = figure((6.4, max(2.8, 0.42 * len(parts) + 1.6)))
    ax = fig.add_subplot()
    for position, (name, data) in enumerate(parts[::-1]):
        q1, median, q3 = np.percentile(data, [25, 50, 75])
        # the same category has the same colour in every chart
        line = group_color(names, name) if coloured else viz.EDGE
        body_color = theme.mix(line, theme.WHITE, 0.66) if coloured else viz.FILL
        text = (
            f"{f'{by} = {name}' if name else column}\n{data.size:,} values\n"
            f"Median {format_statistic(float(median))}\n"
            f"Middle half {format_statistic(float(q1))} to {format_statistic(float(q3))}"
        )
        if kind == "violin":
            drawn = data[(data >= common.min()) & (data <= common.max())]
            shape = kernel_density(drawn, seed=config.random_seed) if drawn.size else None
        else:
            shape = None
        if shape is not None:
            grid, curve = shape
            keep = (grid >= drawn.min()) & (grid <= drawn.max())
            half = 0.42 * curve[keep] / curve.max()
            body = ax.fill_between(
                grid[keep],
                position - half,
                position + half,
                facecolor=body_color,
                edgecolor=theme.mix(line, theme.WHITE, 0.3),
                linewidth=0.9,
            )
            tag(body, [])
            box = ax.barh(position, q3 - q1, left=q1, height=0.05, color=line)
            round_bars(box, "all", 3, 5)
        else:
            iqr = q3 - q1
            low, high = q1 - config.iqr_multiplier * iqr, q3 + config.iqr_multiplier * iqr
            inside = data[(data >= low) & (data <= high)]
            for end, quartile in ((inside.min(), q1), (inside.max(), q3)):
                ax.plot([end, quartile], [position] * 2, color=line, linewidth=1.1)
            extreme, _ = sample_values(data[(data < low) | (data > high)], 500)
            ax.plot(
                extreme,
                np.full(extreme.size, position),
                "o",
                color=viz.ACCENT,
                markersize=4,
                alpha=0.75,
                markeredgecolor="white",
                markeredgewidth=0.4,
            )
            box = ax.barh(
                position,
                q3 - q1,
                left=q1,
                height=0.34,
                facecolor=body_color,
                edgecolor=line,
                linewidth=1.1,
            )
            round_bars(box, "all", 2, np.inf)
        tag_bars(box, [text])
        dot = ax.plot(
            [median],
            [position],
            "o",
            color="white",
            markeredgecolor=viz.INK,
            markeredgewidth=1.1,
            markersize=5,
            zorder=5,
        )
        tag(dot[0], [text])
    ax.set_yticks(range(len(parts)), [shorten(n, 24) for n, _ in parts[::-1]])
    ax.set_ylim(-0.7, len(parts) - 0.3)
    word = "Violin plot" if kind == "violin" else "Box plot"
    ax.set_title(f"{word} of {column}" + (f" by {by}" if by else ""))
    ax.set_xlabel(column + note)
    return finish(fig, grid="x")


def ecdf(series: pd.Series, config: BABAConfig = DEFAULT_CONFIG) -> Figure:
    """Empirical cumulative distribution: the share of values at or below each value."""
    name, values, fig = str(series.name), _values(series), figure()
    problem = unplottable(values, name)
    if problem:
        return message(fig, problem)
    x, y = empirical_cdf(values)
    if x.size > 2000:  # more steps than pixels
        keep = np.unique(np.linspace(0, x.size - 1, 2000).astype(int))
        x, y = x[keep], y[keep]
    ax = fig.add_subplot()
    (line,) = ax.plot(x, y * 100, drawstyle="steps-post", color=viz.PRIMARY, linewidth=1.6)
    fade_area(ax, np.repeat(x, 2)[1:], np.repeat(y * 100, 2)[:-1], viz.SECONDARY, 0.4)
    tag(
        line,
        [
            f"{b * 100:.1f}% of the values\nare at most {format_statistic(float(a))}"
            for a, b in zip(x, y, strict=True)
        ],
    )
    ax.axhline(50, color=viz.MUTED, linestyle=":", linewidth=1)
    ax.set_ylim(0, 101)
    ax.set_title(f"Cumulative distribution of {name}")
    ax.set_xlabel(name)
    ax.set_ylabel("Share of values at or below (%)")
    return finish(fig, grid="both")


def qq_plot(series: pd.Series, config: BABAConfig = DEFAULT_CONFIG) -> Figure:
    """Normal Q-Q plot: points on the line mean a normal distribution."""
    name, values, fig = str(series.name), _values(series), figure()
    problem = unplottable(values, name)
    if problem or np.unique(values).size < 3:
        return message(fig, problem or f"{name}: a Q-Q plot needs at least three different values")
    theory, ordered, sampled = normal_quantiles(values, config.random_seed)
    mean, std = float(values.mean()), float(values.std(ddof=1))
    ax = fig.add_subplot()
    ax.plot(
        theory, mean + std * theory, color=viz.ACCENT, linewidth=1.2, label="Normal distribution"
    )
    (points,) = ax.plot(
        theory,
        ordered,
        "o",
        color=viz.PRIMARY,
        markersize=4,
        alpha=0.5,
        markeredgewidth=0,
        label=name,
    )
    tag(
        points,
        [
            f"Observed {format_statistic(float(o))}\n"
            f"Expected if normal {format_statistic(mean + std * float(t))}"
            for t, o in zip(theory, ordered, strict=True)
        ],
    )
    ax.set_title(f"Normal Q-Q plot of {name}" + (" (sampled)" if sampled else ""))
    test = normality(values)
    ax.set_xlabel("Standard normal quantile" + (f"\n{test.describe()}" if test else ""))
    ax.set_ylabel(f"Value of {name}")
    legend(ax)
    return finish(fig, grid="both")


def density_by_group(
    df: pd.DataFrame, column: str, by: str, config: BABAConfig = DEFAULT_CONFIG
) -> Figure:
    """Overlaid density curves for the most frequent categories of ``by``."""
    values = numbers(df, column)
    fig = figure()
    problem = unplottable(values.dropna().to_numpy(), column)
    if problem:
        return message(fig, problem)
    shown, extreme = main_range(values.dropna().to_numpy())
    values = values.where(values.between(shown.min(), shown.max()))
    folded, names = groups(df[by])
    ax = None
    for name in names:
        data = values[folded == name].dropna().to_numpy()
        curve = kernel_density(data, seed=config.random_seed) if data.size > 1 else None
        if curve is None:
            continue
        ax = ax or fig.add_subplot()
        color = group_color(names, name)
        ax.plot(*curve, color=color, linewidth=1.8, label=f"{shorten(name, 22)} ({data.size:,})")
        if len(names) <= 3:  # more overlapping areas would mix into grey
            ax.fill_between(*curve, color=color, alpha=0.18, linewidth=0)
    if ax is None:
        return message(fig, f"No category of {by} has enough different values")
    ax.set_title(f"Density of {column} by {by}")
    ax.set_xlabel("\n".join(t for t in (column, extreme) if t))
    ax.set_ylabel("Density (each group has area 1)")
    ax.set_yticklabels([])
    legend(ax, "right", title=by)
    return finish(fig)
