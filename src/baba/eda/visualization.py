"""Matplotlib charts for EDA.

Every function returns a :class:`matplotlib.figure.Figure` built with the
object-oriented API (no ``pyplot`` global state), so figures can be created
from worker threads, embedded in the Qt GUI, or encoded into the HTML report.
"""

from __future__ import annotations

import base64
import io
import warnings

import matplotlib
import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda.statistics import finite_values, safe_value_counts

PRIMARY = "#2f6690"
ACCENT = "#d1495b"
MUTED = "#9aa5b1"
_FIGSIZE = (6.4, 3.8)
_MPL_VERSION = tuple(int(p) for p in matplotlib.__version__.split(".")[:2] if p.isdigit())
# ``orientation`` replaced ``vert`` in Matplotlib 3.10.
_HORIZONTAL: dict[str, object] = (
    {"orientation": "horizontal"} if _MPL_VERSION >= (3, 10) else {"vert": False}
)


def _figure(figsize: tuple[float, float] = _FIGSIZE) -> Figure:
    fig = Figure(figsize=figsize, dpi=100, layout="constrained")
    return fig


def _message(fig: Figure, text: str) -> Figure:
    ax = fig.add_subplot()
    ax.axis("off")
    ax.text(0.5, 0.5, text, ha="center", va="center", wrap=True, color="#444")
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
        ax.bar([str(values[0])], [values.size], color=PRIMARY)
        ax.set_title(f"{name} (constant column)")
    else:
        edges = np.histogram_bin_edges(values, bins="auto")
        bins = min(len(edges) - 1, config.histogram_max_bins)
        ax.hist(values, bins=bins, color=PRIMARY, edgecolor="white")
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
            color="#666",
        )
    return fig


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
        boxprops={"facecolor": "#cfe0ee", "edgecolor": PRIMARY},
        medianprops={"color": ACCENT},
        flierprops={"marker": "o", "markersize": 3, "markerfacecolor": ACCENT, "alpha": 0.6},
    )
    ax.set_title(f"Box plot of {name}")
    ax.set_xlabel(name)
    ax.set_yticks([])
    return fig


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
    ax.barh(labels, top.to_numpy()[::-1], color=PRIMARY)
    title = f"Most frequent values of {name}"
    if len(counts) > len(top):
        title += f" (top {len(top)} of {len(counts)})"
    ax.set_title(title)
    ax.set_xlabel("Count")
    return fig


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
    image = ax.imshow(np.ma.masked_invalid(data), cmap="RdBu_r", vmin=-1, vmax=1)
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
                        color="white" if abs(data[i, j]) > 0.6 else "black",
                    )
    fig.colorbar(image, ax=ax, shrink=0.8)
    ax.set_title(title + note)
    return fig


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
    ax.scatter(pair["x"], pair["y"], s=8, alpha=0.5, color=PRIMARY, edgecolors="none")
    ax.set_xlabel(x)
    ax.set_ylabel(y)
    title = f"{y} vs {x}"
    if sampled:
        title += f" (random sample of {config.scatter_sample_size})"
    ax.set_title(title)
    return fig


def missing_values_chart(df: pd.DataFrame, config: BABAConfig = DEFAULT_CONFIG) -> Figure:
    """Bar chart of the missing percentage per column (columns with gaps only)."""
    pct = df.isna().mean().mul(100)
    pct = pct[pct > 0].sort_values(ascending=False)
    fig = _figure()
    if pct.empty:
        return _message(fig, "No missing values")
    limited = pct.head(config.max_plot_columns)
    ax = fig.add_subplot()
    colors = [ACCENT if v >= config.high_missing_threshold else PRIMARY for v in limited]
    ax.barh(
        [_truncate(str(c)) for c in limited.index][::-1],
        limited.to_numpy()[::-1],
        color=colors[::-1],
    )
    ax.set_xlim(0, 100)
    ax.set_xlabel("Missing (%)")
    title = "Missing values by column"
    if len(pct) > len(limited):
        title += f" (top {len(limited)} of {len(pct)})"
    ax.set_title(title)
    return fig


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
    ax.imshow(mask, aspect="auto", cmap="Greys", vmin=0, vmax=1, interpolation="nearest")
    ax.set_xticks(
        range(frame.shape[1]),
        [_truncate(str(c), 14) for c in frame.columns],
        rotation=60,
        ha="right",
        fontsize=7,
    )
    ax.set_ylabel("Row (sampled)" if len(df) > max_rows else "Row")
    ax.set_title("Missing-value matrix (dark = missing)")
    return fig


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
