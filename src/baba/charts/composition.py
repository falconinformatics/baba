"""Charts of what a dataset or a column consists of."""

from __future__ import annotations

import pandas as pd
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

from baba.charts._base import (
    bar_size,
    category_label,
    figure,
    finish,
    legend,
    message,
    round_bars,
    shorten,
    tag,
    tag_bars,
)
from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda import visualization as viz
from baba.eda.overview import DatasetOverview


def type_composition(overview: DatasetOverview) -> Figure:
    """Donut of the column types, with the counts in the legend."""
    counts = {t: n for t, n in overview.type_counts.items() if n}
    fig = figure((5.6, 3.2))
    if not counts:
        return message(fig, "No columns")
    ax = fig.add_subplot()
    total = sum(counts.values())
    wedges = ax.pie(
        list(counts.values()),
        colors=[viz.TYPE_COLORS[t] for t in counts],
        startangle=90,
        counterclock=False,
        wedgeprops={"width": 0.26, "edgecolor": "white", "linewidth": 3},
    )[0]
    names = {t: [c for c, kind in overview.column_types.items() if kind == t] for t in counts}
    for wedge, (kind, count) in zip(wedges, counts.items(), strict=True):
        listed = ", ".join(shorten(c, 20) for c in names[kind][:6])
        more = f", +{count - 6}" if count > 6 else ""
        tag(wedge, [f"{kind.title()}: {count} of {total} columns\n{listed}{more}"], [kind])
        wedge.set_label(f"{kind.title()} ({count})")
    ax.text(0, 0.06, f"{total}", ha="center", va="center", color=viz.INK, fontsize=20)
    ax.text(0, -0.2, "columns", ha="center", va="center", color=viz.SUBTLE, fontsize=9)
    ax.set_title("Column types")
    legend(ax, handles=wedges)
    finish(fig, grid=None)
    ax.title.set_horizontalalignment("center")  # above the ring, not above its left edge
    ax.title.set_x(0.5)
    return fig


def data_shares(overview: DatasetOverview) -> Figure:
    """Available and missing cells, complete rows, and unique and duplicate rows as
    segmented bars."""
    o = overview
    rows = [
        ("Cells", "filled", o.total_cells - o.missing_cells, "missing", o.missing_cells),
        ("Rows", "complete", o.complete_rows, "with gaps", o.rows - o.complete_rows),
        ("Rows", "unique", o.rows - o.duplicate_rows, "repeated", o.duplicate_rows),
    ]
    fig = figure((5.6, 3.2))
    if not o.total_cells:
        return message(fig, "No data")
    ax = fig.add_subplot()
    for position, (what, good, n_good, bad, n_bad) in enumerate(rows[::-1]):
        total = n_good + n_bad
        for start, count, color, word in (
            (0.0, n_good, viz.PRIMARY, good),
            (100.0 * n_good / total, n_bad, viz.ACCENT, bad),
        ):
            bar = ax.barh(
                position,
                100.0 * count / total,
                left=start,
                height=0.24,
                color=color,
                edgecolor="white",
                linewidth=1.5 if count and n_bad else 0,
            )
            tag_bars(
                bar,
                [f"{what} {word}: {count:,} of {total:,} ({100 * count / total:.2f}%)"],
                [word],
            )
            round_bars(bar, "all", 2, base=viz.SECONDARY if word == good else None)
        ax.text(
            0,
            position + 0.2,
            f"{what} {good} {100 * n_good / total:.1f}%   ·   {bad} {100 * n_bad / total:.1f}%",
            fontsize=9,
            color=viz.INK,
            va="bottom",
        )
    ax.set_yticks([])
    ax.set_ylim(-0.5, len(rows) - 0.25)
    ax.set_xlim(0, 100)
    ax.set_xticks([])
    ax.set_title("Available, complete and unique data")
    finish(fig, grid=None)
    ax.spines["bottom"].set_visible(False)
    return fig


def completeness_by_column(
    df: pd.DataFrame, config: BABAConfig = DEFAULT_CONFIG, limit: int = 15
) -> Figure:
    """Share of present values per column, least complete first."""
    share = df.notna().mean().mul(100)
    counts = df.isna().sum()
    order = sorted(share.index, key=lambda c: (share[c], str(c)))[:limit]
    fig = figure((5.6, 3.2))
    if not len(df) or not order:
        return message(fig, "No data")
    order = order[::-1]
    ax = fig.add_subplot()
    colors = [
        viz.ACCENT if 100 - share[c] >= config.high_missing_threshold else viz.PRIMARY
        for c in order
    ]
    size = bar_size(len(order), 0.42)
    round_bars(ax.barh(range(len(order)), 100, height=size, color=viz.TRACK), "all")
    bars = ax.barh(range(len(order)), [share[c] for c in order], height=size, color=colors)
    for bar, color in zip(bars, colors, strict=True):
        round_bars([bar], "all", base=viz.SECONDARY if color == viz.PRIMARY else None)
    tag_bars(
        bars,
        [f"{c}\n{share[c]:.2f}% present, {int(counts[c]):,} missing" for c in order],
        [str(c) for c in order],
    )
    ax.set_yticks(range(len(order)), [shorten(c, 20) for c in order])
    ax.set_xlim(0, 100)
    ax.set_xlabel("Values present (%)")
    title = "Completeness by column"
    if len(share) > len(order):
        title += f" ({len(order)} least complete of {len(share)})"
    ax.set_title(title)
    finish(fig, grid=None)
    ax.spines["bottom"].set_visible(False)
    return fig


def _squarify(
    sizes: list[float], x: float, y: float, w: float, h: float
) -> list[tuple[float, ...]]:
    """Squarified treemap layout (Bruls, Huizing, van Wijk) of sizes given largest first."""
    boxes: list[tuple[float, ...]] = []
    rest = list(sizes)
    while rest:
        side = min(w, h)
        row: list[float] = []

        def worst(parts: list[float], length: float = side) -> float:
            area = sum(parts)
            return max(max(length**2 * p / area**2, area**2 / (length**2 * p)) for p in parts)

        while rest and (not row or worst([*row, rest[0]]) <= worst(row)):
            row.append(rest.pop(0))
        depth = sum(row) / side
        offset = 0.0
        for part in row:
            length = part / depth
            boxes.append(
                (x, y + offset, depth, length) if w >= h else (x + offset, y, length, depth)
            )
            offset += length
        if w >= h:
            x, w = x + depth, w - depth
        else:
            y, h = y + depth, h - depth
    return boxes


def treemap(series: pd.Series, config: BABAConfig = DEFAULT_CONFIG, limit: int = 24) -> Figure:
    """Area per category; everything beyond the most frequent categories is one box."""
    name = str(series.name)
    counts = series.astype(object).map(lambda v: v if pd.isna(v) else category_label(v))
    counts = counts.value_counts()
    fig = figure((6.4, 4.0))
    if counts.empty:
        return message(fig, f"{name}: no values to plot")
    top = counts.head(limit)
    parts = [(str(k), int(v)) for k, v in top.items()]
    if len(counts) > limit:
        parts.append((f"{len(counts) - limit:,} other categories", int(counts.iloc[limit:].sum())))
    total = sum(v for _, v in parts)
    ordered = sorted(parts, key=lambda p: -p[1])
    boxes = _squarify([160.0 * 100 * v / total for _, v in ordered], 0, 0, 160.0, 100.0)
    ax = fig.add_subplot()
    colors = viz.shade_colors([v for _, v in ordered], low=0.05, high=0.72)
    for (label, count), (x, y, w, h), color in zip(ordered, boxes, colors, strict=True):
        box = Rectangle((x, y), w, h, facecolor=color, edgecolor="white", linewidth=2.5)
        ax.add_patch(box)
        tag(box, [f"{label}\n{count:,} rows ({100 * count / total:.1f}%)"], [label])
        room = int(w / 2.6)
        if room >= 4 and h >= 9:
            ax.text(
                x + 2,
                y + h - 2,
                f"{shorten(label, room)}\n{100 * count / total:.1f}%"
                if h >= 16
                else shorten(label, room),
                va="top",
                fontsize=8.5,
                color=viz.text_on(color),
                clip_on=True,
            )
    ax.set_xlim(0, 160)
    ax.set_ylim(0, 100)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_title(f"Categories of {name} by number of rows")
    finish(fig, grid=None)
    for spine in ax.spines.values():
        spine.set_visible(False)
    return fig
