"""Three-dimensional charts.

They are only used where a third axis carries a third variable: three columns, three
principal components, or the density over two columns. In the desktop application they can
be rotated, zoomed and inspected; as an image they show the default view.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from baba.charts._base import (
    figure,
    format_statistic,
    group_color,
    group_marker,
    groups,
    legend,
    main_points,
    message,
    numbers,
    sample,
    shorten,
    tag,
    unplottable,
)
from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda import visualization as viz
from baba.eda.projection import ProjectionResult

DEFAULT_VIEW = (22.0, -58.0)
MAX_POINTS = 3000


def _axes(fig: Figure) -> Any:
    ax = fig.add_subplot(projection="3d")
    ax.view_init(*DEFAULT_VIEW)
    return ax


def _finish(fig: Figure, ax: Any, labels: tuple[str, str, str], title: str) -> Figure:
    ax.set_title(title)
    viz.apply_theme(fig, grid=None)
    ax.title.set(
        color=viz.INK, fontsize=11, fontweight=viz.TITLE_WEIGHT, fontfamily=viz.FONT_FAMILY
    )
    for axis, label in zip((ax.xaxis, ax.yaxis, ax.zaxis), labels, strict=True):
        axis.set_label_text(shorten(label, 28))
        axis.label.set_color(viz.SUBTLE)
        axis.label.set_fontfamily(viz.FONT_FAMILY)
        axis.label.set_parse_math(False)
        axis.set_pane_color("white")
        axis.line.set_color(viz.SPINE)
        axis._axinfo["grid"].update(color=viz.GRID, linewidth=0.7)
        axis._axinfo["tick"].update(inward_factor=0, outward_factor=0)
    viz._plain_tick_labels(ax)
    ax.tick_params(colors=viz.SUBTLE, labelsize=7.5)
    ax.locator_params(nbins=5)
    return fig


def _points(ax: Any, xyz: np.ndarray, texts: list[str], **options: Any) -> None:
    points = ax.scatter(*xyz.T, depthshade=False, **options)
    points._baba_xyz = xyz
    tag(points, texts)


def _cloud(ax: Any, frame: pd.DataFrame, texts: list[str], names: list[str], color: str) -> None:
    """Points of a frame with columns x, y, z and optionally ``group``."""
    xyz = frame[["x", "y", "z"]].to_numpy(dtype=float)
    if not names:
        _points(
            ax, xyz, texts, s=20, color=viz.PRIMARY, alpha=0.55, edgecolors="white", linewidths=0.3
        )
        return
    for name in [*names, None]:
        rows = (frame["group"].isna() if name is None else frame["group"] == name).to_numpy()
        if not rows.any():
            continue
        marker = "o" if name is None else group_marker(names, name)
        _points(
            ax,
            xyz[rows],
            [t for t, keep in zip(texts, rows, strict=True) if keep],
            s=22,
            color=viz.MUTED if name is None else group_color(names, name),
            marker=marker,
            alpha=0.6,
            linewidths=0.3 if marker != "x" else 1.0,
            label=f"{shorten(name or '(missing)', 20)} ({int(rows.sum()):,})",
        )
    legend(ax, "right", title=color, markerscale=1.3)


def scatter_3d(
    df: pd.DataFrame,
    x: str,
    y: str,
    z: str,
    color: str | None = None,
    *,
    config: BABAConfig = DEFAULT_CONFIG,
) -> Figure:
    """Three numeric columns as a point cloud, coloured by a category if given."""
    frame = pd.DataFrame({k: numbers(df, c) for k, c in (("x", x), ("y", y), ("z", z))})
    names: list[str] = []
    if color is not None:
        frame["group"], names = groups(df[color])
    fig = figure((7.0, 5.2))
    frame = frame.dropna(subset=["x", "y", "z"])
    if frame.empty:
        return message(fig, f"No rows where {x}, {y} and {z} are all present")
    for key, name in (("x", x), ("y", y), ("z", z)):
        problem = unplottable(frame[key].to_numpy(), name)
        if problem:
            return message(fig, problem)
    frame, extreme = main_points(frame, {"x": x, "y": y, "z": z})
    frame, note = sample(frame, MAX_POINTS, config)
    texts = [
        f"Row {label}\n{x}: {format_statistic(a)}\n{y}: {format_statistic(b)}\n"
        f"{z}: {format_statistic(c)}"
        for label, a, b, c in zip(frame.index, frame["x"], frame["y"], frame["z"], strict=True)
    ]
    ax = _axes(fig)
    _cloud(ax, frame, texts, names, color or "")
    return _finish(
        fig, ax, (x, y, z), "\n".join(t for t in (f"{x}, {y} and {z}{note}", extreme) if t)
    )


def projection_3d(
    result: ProjectionResult,
    colors: pd.Series | None = None,
    config: BABAConfig = DEFAULT_CONFIG,
) -> Figure:
    """Rows in the space of the first three principal components."""
    fig = figure((7.0, 5.2))
    if result.scores.shape[1] < 3:
        return message(
            fig,
            "A 3-D projection needs at least three numeric columns that are not constant.",
        )
    frame = result.scores.iloc[:, :3].set_axis(["x", "y", "z"], axis=1)
    names: list[str] = []
    if colors is not None:
        frame["group"], names = groups(colors.reindex(frame.index))
    frame, note = sample(frame, MAX_POINTS, config)
    texts = [
        f"Row {label}\nPC1 {a:.3f}, PC2 {b:.3f}, PC3 {c:.3f}"
        for label, a, b, c in zip(frame.index, frame["x"], frame["y"], frame["z"], strict=True)
    ]
    ax = _axes(fig)
    _cloud(ax, frame, texts, names, "" if colors is None else str(colors.name))
    share = [f"PC{i + 1} ({100 * e:.1f}%)" for i, e in enumerate(result.explained[:3])]
    title = f"Principal components of {len(result.columns)} columns{note}"
    return _finish(fig, ax, (share[0], share[1], share[2]), title)


def density_3d(
    df: pd.DataFrame, x: str, y: str, bins: int = 14, config: BABAConfig = DEFAULT_CONFIG
) -> Figure:
    """How often combinations of two columns occur: the height is the number of rows."""
    pair = pd.DataFrame({"x": numbers(df, x), "y": numbers(df, y)}).dropna()
    fig = figure((7.0, 5.2))
    if pair.empty:
        return message(fig, f"No rows where both {x} and {y} are present")
    for key, name in (("x", x), ("y", y)):
        problem = unplottable(pair[key].to_numpy(), name)
        if problem:
            return message(fig, problem)
    pair, extreme = main_points(pair, {"x": x, "y": y})
    counts, xe, ye = np.histogram2d(pair["x"], pair["y"], bins=bins)
    i, j = np.nonzero(counts)
    heights = counts[i, j]
    width, depth = float(xe[1] - xe[0]), float(ye[1] - ye[0])
    ax = _axes(fig)
    ax.bar3d(
        xe[i] + width * 0.05,
        ye[j] + depth * 0.05,
        0,
        width * 0.9,
        depth * 0.9,
        heights,
        color=viz.shade_colors(heights, low=0.2, high=0.6),
        edgecolor="white",
        linewidth=0.5,
        shade=False,
    )
    # invisible points on top of the columns carry the hover text
    tops = np.column_stack([xe[i] + width / 2, ye[j] + depth / 2, heights])
    _points(
        ax,
        tops,
        [
            f"{x}: {format_statistic(float(xe[a]))} to {format_statistic(float(xe[a + 1]))}\n"
            f"{y}: {format_statistic(float(ye[b]))} to {format_statistic(float(ye[b + 1]))}\n"
            f"{int(n):,} rows"
            for a, b, n in zip(i, j, heights, strict=True)
        ],
        s=20,
        alpha=0.0,
    )
    title = "\n".join(t for t in (f"Joint distribution of {x} and {y}", extreme) if t)
    return _finish(fig, ax, (x, y, "Rows"), title)
