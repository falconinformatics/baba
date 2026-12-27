"""Charts of data quality findings and scores."""

from __future__ import annotations

import numpy as np
from matplotlib.figure import Figure
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator

from baba import theme
from baba.charts._base import (
    QUALITY,
    bar_size,
    figure,
    finish,
    legend,
    lighter,
    message,
    round_bars,
    shorten,
    tag,
    tag_bars,
)
from baba.eda import visualization as viz
from baba.quality.checks import SEVERITY_ORDER, QualityReport
from baba.quality.score import QualityScore

SEVERITY_FILL = {
    "high": theme.mix(theme.TOKENS["error"], theme.WHITE, 0.2),
    "medium": viz.ACCENT_SOFT,
    "low": viz.PRIMARY,
    "info": viz.SECONDARY,
}


def score_breakdown(score: QualityScore) -> Figure:
    """Score per dimension; dimensions that were not assessed say so."""
    fig = figure((6.0, 3.4))
    rows = score.dimensions[::-1]
    ax = fig.add_subplot()
    round_bars(ax.barh(range(len(rows)), 100, height=0.34, color=viz.TRACK), "all")
    for position, d in enumerate(rows):
        if d.score is None:
            ax.text(103, position, "–", va="center", fontsize=9, color=viz.SUBTLE)
            continue
        bar = ax.barh(position, d.score, height=0.34, color=viz.PRIMARY)
        round_bars(bar, "all", base=viz.SECONDARY)
        tag_bars(
            bar,
            [
                f"{d.name}: {d.score:.2f} of 100\n{d.affected:,} of {d.total:,} {d.unit} affected"
                f"\nWeight {100 * d.weight:.1f}%"
            ],
            [d.name],
        )
        ax.text(103, position, f"{d.score:.1f}", va="center", fontsize=9, color=viz.INK)
    ax.set_yticks(
        range(len(rows)),
        [d.name if d.score is not None else f"{d.name}\nnot assessed" for d in rows],
    )
    ax.set_xlim(0, 114)
    ax.set_xticks([])
    total = "not assessed" if score.overall is None else f"{score.overall:.1f} of 100"
    ax.set_title(f"Quality score: {total}")
    finish(fig, grid=None)
    ax.spines["bottom"].set_visible(False)
    return fig


def issues_by_severity(report: QualityReport) -> Figure:
    """Number of findings per severity."""
    counts = report.severity_counts()
    fig = figure((5.2, 3.0))
    if not len(report):
        return message(fig, "No findings")
    names = list(SEVERITY_ORDER)
    ax = fig.add_subplot()
    bars = ax.bar(
        range(4), [counts[s] for s in names], width=0.4, color=[SEVERITY_FILL[s] for s in names]
    )
    tag_bars(bars, [f"{s.title()}: {counts[s]} finding(s)" for s in names], names)
    for bar in bars:
        round_bars([bar], "top", base=lighter(viz.matplotlib.colors.to_hex(bar.get_facecolor())))
    ax.bar_label(bars, fontsize=9.5, color=viz.INK, padding=4)
    ax.set_xticks(range(4), [s.title() for s in names])
    ax.set_yticks([])
    ax.margins(y=0.15)
    ax.set_title("Findings by severity")
    return finish(fig, grid=None)


def issues_by_dimension(report: QualityReport) -> Figure:
    """Findings per quality dimension, stacked by severity."""
    grouped = report.by_dimension()
    fig = figure((6.0, 3.4))
    if not grouped:
        return message(fig, "No findings")
    names = sorted(grouped, key=lambda n: len(grouped[n]))
    ax = fig.add_subplot()
    left = np.zeros(len(names))
    for severity in SEVERITY_ORDER:
        counts = np.array([sum(i.severity == severity for i in grouped[n]) for n in names])
        if not counts.any():
            continue
        bars = ax.barh(
            range(len(names)),
            counts,
            left=left,
            height=bar_size(len(names), 0.42),
            color=SEVERITY_FILL[severity],
            edgecolor="white",
            linewidth=1.5,
            label=severity.title(),
        )
        tag_bars(
            bars,
            [f"{n}\n{c} {severity} finding(s)" for n, c in zip(names, counts, strict=True)],
            names,
        )
        left += counts
    for position, total in enumerate(left):  # the totals replace an axis of whole numbers
        ax.annotate(
            f"{total:.0f}",
            (total, position),
            xytext=(6, 0),
            textcoords="offset points",
            va="center",
            fontsize=9,
            color=viz.INK,
        )
    ax.set_yticks(range(len(names)), names)
    ax.set_xticks([])
    ax.set_xlim(0, max(left) * 1.08)
    ax.set_title("Findings by dimension")
    legend(ax)
    finish(fig, grid=None)
    ax.spines["bottom"].set_visible(False)
    return fig


def column_heatmap(score: QualityScore, limit: int = 30) -> Figure:
    """Score of every column in the cell-level dimensions, worst columns first."""
    table = score.columns
    if table.empty:
        return message(figure(), "No columns")
    worst = table.min(axis=1).sort_values(kind="stable").index[:limit]
    shown = table.loc[worst]
    fig = figure((6.0, max(2.8, 0.27 * len(shown) + 1.3)))
    ax = fig.add_subplot()
    data = shown.to_numpy(dtype=float)
    low = min(50.0, float(np.nanmin(data))) if np.isfinite(data).any() else 0.0
    image = ax.imshow(np.ma.masked_invalid(data), aspect="auto", cmap=QUALITY, vmin=low, vmax=100)
    tag(
        image,
        lambda r, c: (
            f"{shown.index[r]}\n{shown.columns[c]}: "
            + ("not applicable" if np.isnan(data[r, c]) else f"{data[r, c]:.2f}%")
        ),
        lambda r, c: str(shown.index[r]),
    )
    ax.set_xticks(range(shown.shape[1]), list(shown.columns))
    ax.set_yticks(range(len(shown)), [shorten(c, 24) for c in shown.index])
    for r in range(data.shape[0]):
        for c in range(data.shape[1]):
            if np.isfinite(data[r, c]):
                ax.text(
                    c,
                    r,
                    f"{data[r, c]:.1f}",
                    ha="center",
                    va="center",
                    fontsize=8.5,
                    color=viz.INK,
                )
    viz.cell_gaps(ax, *data.shape)
    title = "Quality by column (%)"
    if len(table) > len(shown):
        title += f" ({len(shown)} lowest of {len(table)})"
    ax.set_title(title)
    return finish(fig, grid=None)


def completeness_validity(score: QualityScore) -> Figure:
    """Every column by completeness and validity; problems lie to the left and below."""
    table = score.columns.dropna(subset=["Completeness", "Validity"])
    fig = figure((5.6, 3.6))
    if table.empty:
        return message(fig, "No columns with values")
    ax = fig.add_subplot()
    x, y = table["Completeness"].to_numpy(), table["Validity"].to_numpy()
    weak = np.minimum(x, y) < 95
    points = ax.scatter(
        x,
        y,
        s=48,
        c=[viz.ACCENT if w else viz.PRIMARY for w in weak],
        alpha=0.8,
        edgecolors="white",
        linewidths=0.8,
        clip_on=False,
        zorder=3,
    )
    tag(
        points,
        [
            f"{c}\nCompleteness {a:.2f}%\nValidity {b:.2f}%"
            for c, a, b in zip(table.index, x, y, strict=True)
        ],
        [str(c) for c in table.index],
    )
    for i in np.argsort(np.minimum(x, y), kind="stable")[:4]:
        if weak[i]:
            right = x[i] > (x.min() + 100) / 2
            ax.annotate(
                shorten(table.index[i], 18),
                (x[i], y[i]),
                xytext=(-7 if right else 7, -10),
                textcoords="offset points",
                ha="right" if right else "left",
                fontsize=8,
                color=viz.INK,
            )
    pad_x, pad_y = max(1.0, (100 - x.min()) * 0.06), max(1.0, (100 - y.min()) * 0.08)
    ax.set_xlim(max(0, x.min() - pad_x) if x.min() > 0 else -2, 100 + pad_x / 2)
    ax.set_ylim(max(0, y.min() - pad_y) if y.min() > 0 else -2, 100 + pad_y / 2)
    limits = ax.get_ylim()
    steps = MaxNLocator(5).tick_values(limits[0], 100)
    ax.set_yticks([t for t in steps if limits[0] <= t <= 100 + 1e-9])
    ax.set_xlabel("Completeness (%)")
    ax.set_ylabel("Validity (%)")
    ax.set_title("Completeness and validity")
    if weak.any():
        legend(
            ax,
            handles=[
                Patch(color=viz.PRIMARY, label="Both at least 95%"),
                Patch(color=viz.ACCENT, label="One below 95%"),
            ],
        )
    return finish(fig, grid="both")
