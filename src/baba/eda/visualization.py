"""Matplotlib charts for EDA.

Every function returns a :class:`matplotlib.figure.Figure` built with the
object-oriented API (no ``pyplot`` global state), so figures can be created
from worker threads, embedded in the Qt GUI, or encoded into the HTML report.
"""

from __future__ import annotations

import base64
import io
import warnings
from typing import Literal

import matplotlib
import matplotlib.colors
import matplotlib.font_manager
import matplotlib.patches
import matplotlib.text
import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda.statistics import finite_values, safe_value_counts

# Theme: a muted, cyan-led categorical palette, validated for colour-vision
# deficiency (adjacent pairs) in this fixed order. Never cycle it by rank.
CYAN = "#0e9fbf"
AMBER = "#e3862f"
INDIGO = "#5468d6"
JADE = "#1a9e78"
VIOLET = "#8b62cf"
ROSE = "#d9668f"
CATEGORICAL = (CYAN, AMBER, INDIGO, JADE, VIOLET, ROSE)
#: Each column type keeps one colour wherever it appears.
TYPE_COLORS = {
    "numeric": CYAN,
    "categorical": INDIGO,
    "boolean": JADE,
    "datetime": VIOLET,
    "mixed": AMBER,
    "other": ROSE,
    "empty": "#a9b6c2",
}
PRIMARY = CYAN  # single-series default
PASTEL = "#d3eef4"  # light fill for box bodies
ACCENT = ROSE  # attention (high missingness, outliers)
MUTED = "#a9b6c2"
INK = "#1d3b53"  # titles
SUBTLE = "#5f7a8f"  # axis labels and ticks
GRID = "#e4eef4"


def _pick_font() -> str:
    """First installed UI font (matches the GUI on Windows); matplotlib ships DejaVu."""
    installed = {f.name for f in matplotlib.font_manager.fontManager.ttflist}
    for name in ("Segoe UI", "Helvetica Neue", "Arial"):
        if name in installed:
            return name
    return "DejaVu Sans"


FONT_FAMILY = _pick_font()
#: Diverging map: teal-blue (negative) through neutral grey to rose (positive).
DIVERGING = matplotlib.colors.LinearSegmentedColormap.from_list(
    "baba_diverging", ["#0b6f8a", "#6cc0d4", "#eeeeee", "#e9a3bd", "#b4436f"]
)
#: Sequential cyan ramp for the missing-value matrix (darker = missing).
NULLITY = matplotlib.colors.LinearSegmentedColormap.from_list(
    "baba_nullity", ["#f5fafc", "#0b7f99"]
)
_FIGSIZE = (6.4, 3.8)
_MPL_VERSION = tuple(int(p) for p in matplotlib.__version__.split(".")[:2] if p.isdigit())
# ``orientation`` replaced ``vert`` in Matplotlib 3.10.
_HORIZONTAL: dict[str, object] = (
    {"orientation": "horizontal"} if _MPL_VERSION >= (3, 10) else {"vert": False}
)


def _figure(figsize: tuple[float, float] = _FIGSIZE) -> Figure:
    fig = Figure(figsize=figsize, dpi=100, layout="constrained")
    fig.patch.set_facecolor("white")
    return fig


def apply_theme(fig: Figure, grid: Literal["x", "y", "both"] | None = "y") -> Figure:
    """Give every axes of ``fig`` the BABA look: light spines, soft grid, calm text.

    Works on finished figures, so no global ``rcParams`` are touched (safe for
    library users and worker threads).
    """
    for text in fig.findobj(matplotlib.text.Text):
        text.set_fontfamily(FONT_FAMILY)
    for ax in fig.axes:
        if not ax.axison:
            continue
        is_image = bool(ax.images)
        for side, spine in ax.spines.items():
            spine.set_visible(is_image or side in ("left", "bottom"))
            spine.set_color("#c9d8e3")
        ax.tick_params(colors=SUBTLE, labelsize=8.5, length=3)
        ax.xaxis.label.set_color(SUBTLE)
        ax.yaxis.label.set_color(SUBTLE)
        ax.title.set_color(INK)
        ax.title.set_fontsize(11)
        ax.title.set_fontweight("semibold")
        if grid and not is_image and ax.get_label() != "<colorbar>":
            ax.set_axisbelow(True)
            ax.grid(True, axis=grid, color=GRID, linewidth=0.9)
        ax.set_facecolor("white")
    return fig


def _message(fig: Figure, text: str) -> Figure:
    ax = fig.add_subplot()
    ax.axis("off")
    ax.text(0.5, 0.5, text, ha="center", va="center", wrap=True, color=SUBTLE)
    return fig


def histogram(series: pd.Series, config: BABAConfig = DEFAULT_CONFIG) -> Figure:
    """Histogram of the finite values of a numeric column."""
    name = str(series.name)
    values, inf_count = finite_values(pd.to_numeric(series, errors="coerce"))
    fig = _figure()
    if values.size == 0:
        return _message(fig, f"{name}: no finite values to plot")
    ax = fig.add_subplot()
    if np.unique(values).size == 1:
        ax.bar([str(values[0])], [values.size], color=CYAN)
        ax.set_title(f"{name} (constant column)")
    else:
        edges = np.histogram_bin_edges(values, bins="auto")
        bins = min(len(edges) - 1, config.histogram_max_bins)
        ax.hist(values, bins=bins, color=CYAN, edgecolor="white", linewidth=0.8)
        ax.set_title(f"Distribution of {name}")
    ax.set_xlabel(name)
    ax.set_ylabel("Count")
    excluded = series.isna().sum() + inf_count
    if excluded:
        ax.annotate(
            f"{excluded} missing/infinite excluded",
            xy=(1, 1),
            xycoords="axes fraction",
            ha="right",
            va="bottom",
            fontsize=8,
            color=SUBTLE,
        )
    return apply_theme(fig, grid="y")


def boxplot(series: pd.Series, config: BABAConfig = DEFAULT_CONFIG) -> Figure:
    """Horizontal box plot (whiskers at the IQR fences) of a numeric column."""
    name = str(series.name)
    values, _ = finite_values(pd.to_numeric(series, errors="coerce"))
    fig = _figure((6.4, 2.6))
    if values.size == 0:
        return _message(fig, f"{name}: no finite values to plot")
    ax = fig.add_subplot()
    q1, med, q3 = np.percentile(values, [25, 50, 75])
    iqr = q3 - q1
    lo_fence, hi_fence = q1 - config.iqr_multiplier * iqr, q3 + config.iqr_multiplier * iqr
    inside = values[(values >= lo_fence) & (values <= hi_fence)]
    fliers = values[(values < lo_fence) | (values > hi_fence)]
    if fliers.size > 1000:
        fliers = np.random.default_rng(config.random_seed).choice(fliers, 1000, replace=False)
    stats = [
        {
            "med": med,
            "q1": q1,
            "q3": q3,
            "whislo": float(inside.min()) if inside.size else q1,
            "whishi": float(inside.max()) if inside.size else q3,
            "fliers": fliers,
            "label": name,
        }
    ]
    ax.bxp(
        stats,
        **_HORIZONTAL,  # type: ignore[arg-type]
        showfliers=True,
        patch_artist=True,
        boxprops={"facecolor": "#cdebe2", "edgecolor": JADE},
        whiskerprops={"color": JADE},
        capprops={"color": JADE},
        medianprops={"color": INK, "linewidth": 2},
        flierprops={
            "marker": "o",
            "markersize": 4,
            "markerfacecolor": ROSE,
            "markeredgecolor": "white",
            "alpha": 0.8,
        },
    )
    ax.set_title(f"Box plot of {name}")
    ax.set_xlabel(name)
    ax.set_yticks([])
    return apply_theme(fig, grid="x")


def bar_chart(series: pd.Series, config: BABAConfig = DEFAULT_CONFIG) -> Figure:
    """Frequency bar chart of the most common categories (bounded)."""
    name = str(series.name)
    counts = safe_value_counts(series)
    fig = _figure()
    if counts.empty:
        return _message(fig, f"{name}: no values to plot")
    top = counts.head(config.top_categories)
    labels = [_truncate(str(v)) for v in top.index][::-1]
    ax = fig.add_subplot()
    ax.barh(labels, top.to_numpy()[::-1], color=INDIGO, height=0.7)
    title = f"Most frequent values of {name}"
    if len(counts) > len(top):
        title += f" (top {len(top)} of {len(counts)})"
    ax.set_title(title)
    ax.set_xlabel("Count")
    return apply_theme(fig, grid="x")


def correlation_heatmap(
    matrix: pd.DataFrame, title: str = "Correlation", config: BABAConfig = DEFAULT_CONFIG
) -> Figure:
    """Annotated heatmap of a correlation matrix (bounded number of columns)."""
    if matrix.empty:
        return _message(_figure(), "Not enough numeric columns for a correlation heatmap")
    note = ""
    if matrix.shape[0] > config.max_heatmap_columns:
        keep = matrix.columns[: config.max_heatmap_columns]
        matrix = matrix.loc[keep, keep]
        note = f" (first {config.max_heatmap_columns} columns)"
    n = matrix.shape[0]
    size = min(max(4.0, 0.45 * n + 2.5), 14.0)
    fig = _figure((size + 1.0, size))
    ax = fig.add_subplot()
    data = matrix.to_numpy(dtype=float)
    image = ax.imshow(np.ma.masked_invalid(data), cmap=DIVERGING, vmin=-1, vmax=1)
    ax.set_xticks(range(n), [_truncate(c, 18) for c in matrix.columns], rotation=60, ha="right")
    ax.set_yticks(range(n), [_truncate(c, 18) for c in matrix.index])
    if n <= 15:
        for i in range(n):
            for j in range(n):
                if np.isfinite(data[i, j]):
                    ax.text(
                        j,
                        i,
                        f"{data[i, j]:.2f}",
                        ha="center",
                        va="center",
                        fontsize=7,
                        color="white" if abs(data[i, j]) > 0.6 else INK,
                    )
    fig.colorbar(image, ax=ax, shrink=0.8)
    ax.set_title(title + note)
    return apply_theme(fig, grid=None)


def scatter_plot(df: pd.DataFrame, x: str, y: str, config: BABAConfig = DEFAULT_CONFIG) -> Figure:
    """Scatter plot of two numeric columns (sampled for large data)."""
    pair = pd.DataFrame(
        {
            "x": pd.to_numeric(df[x], errors="coerce").astype("float64"),
            "y": pd.to_numeric(df[y], errors="coerce").astype("float64"),
        }
    )
    pair = pair[np.isfinite(pair["x"]) & np.isfinite(pair["y"])]
    fig = _figure()
    if pair.empty:
        return _message(fig, f"No rows where both {x} and {y} are finite")
    sampled = len(pair) > config.scatter_sample_size
    if sampled:
        pair = pair.sample(config.scatter_sample_size, random_state=config.random_seed)
    ax = fig.add_subplot()
    ax.scatter(pair["x"], pair["y"], s=12, alpha=0.6, color=VIOLET, edgecolors="none")
    ax.set_xlabel(x)
    ax.set_ylabel(y)
    title = f"{y} vs {x}"
    if sampled:
        title += f" (random sample of {config.scatter_sample_size})"
    ax.set_title(title)
    return apply_theme(fig, grid="both")


def missing_values_chart(df: pd.DataFrame, config: BABAConfig = DEFAULT_CONFIG) -> Figure:
    """Bar chart of the missing percentage per column (columns with gaps only)."""
    pct = df.isna().mean().mul(100)
    pct = pct[pct > 0].sort_values(ascending=False)
    fig = _figure()
    if pct.empty:
        return _message(fig, "No missing values")
    limited = pct.head(config.max_plot_columns)
    high, moderate = config.high_missing_threshold, config.moderate_missing_threshold
    levels = {
        ROSE: f"High (≥ {high:g}%)",
        AMBER: f"Moderate ({moderate:g}–{high:g}%)",
        CYAN: f"Low (< {moderate:g}%)",
    }
    colors = [ROSE if v >= high else AMBER if v >= moderate else CYAN for v in limited]
    ax = fig.add_subplot()
    ax.barh(
        [_truncate(str(c)) for c in limited.index][::-1],
        limited.to_numpy()[::-1],
        color=colors[::-1],
        height=0.7,
    )
    present = [c for c in levels if c in colors]
    ax.legend(
        handles=[matplotlib.patches.Patch(color=c, label=levels[c]) for c in present],
        loc="lower right",
        fontsize=8,
        frameon=False,
    )
    ax.set_xlim(0, 100)
    ax.set_xlabel("Missing (%)")
    title = "Missing values by column"
    if len(pct) > len(limited):
        title += f" (top {len(limited)} of {len(pct)})"
    ax.set_title(title)
    return apply_theme(fig, grid="x")


def missing_matrix(df: pd.DataFrame, config: BABAConfig = DEFAULT_CONFIG) -> Figure:
    """Nullity matrix: dark cells are missing (rows sampled for large data)."""
    fig = _figure((7.0, 4.0))
    if df.empty:
        return _message(fig, "No data")
    frame = df.iloc[:, : config.max_plot_columns * 2]
    max_rows = 1000
    if len(frame) > max_rows:
        positions = np.linspace(0, len(frame) - 1, max_rows).astype(int)
        frame = frame.iloc[positions]
    mask = frame.isna().to_numpy(dtype=float)
    ax = fig.add_subplot()
    ax.imshow(mask, aspect="auto", cmap=NULLITY, vmin=0, vmax=1, interpolation="nearest")
    ax.set_xticks(
        range(frame.shape[1]),
        [_truncate(str(c), 14) for c in frame.columns],
        rotation=60,
        ha="right",
        fontsize=7,
    )
    ax.set_ylabel("Row (sampled)" if len(df) > max_rows else "Row")
    ax.set_title("Missing-value matrix (blue = missing)")
    return apply_theme(fig, grid=None)


def figure_to_base64(fig: Figure, dpi: int = 90) -> str:
    """PNG-encode a figure for embedding in HTML."""
    buffer = io.BytesIO()
    with warnings.catch_warnings():
        # Fonts lacking glyphs (e.g. CJK labels) render boxes; the values are still
        # shown correctly in the report's tables, so the warning is only noise.
        warnings.filterwarnings("ignore", message="Glyph .* missing from font")
        fig.savefig(buffer, format="png", dpi=dpi)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _truncate(text: object, limit: int = 30) -> str:
    value = str(text)
    return value if len(value) <= limit else value[: limit - 1] + "…"
