"""Matplotlib charts for EDA.

Every function returns a :class:`matplotlib.figure.Figure` built with the
object-oriented API (no ``pyplot`` global state), so figures can be created
from worker threads, embedded in the Qt GUI, or encoded into the HTML report.
"""

from __future__ import annotations

import base64
import io
import itertools
import warnings
from typing import Any, Literal

import matplotlib
import matplotlib.colors
import matplotlib.font_manager
import matplotlib.lines
import matplotlib.patches
import matplotlib.text
import matplotlib.ticker
import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.path import Path
from matplotlib.patheffects import AbstractPathEffect
from matplotlib.ticker import MaxNLocator
from matplotlib.transforms import IdentityTransform, TransformedPath

from baba import theme
from baba._numbers import category_label, format_statistic, significant
from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda._hover import tag, tag_bars
from baba.eda.statistics import arithmetic_overflows, finite_values, safe_value_counts

# Theme: every colour comes from the Baba design tokens (baba.theme), so the
# charts match the desktop GUI and the HTML report. Blue and cyan carry the data; coral
# and amber are kept for outliers and warning thresholds.
CATEGORICAL = theme.CHART_CATEGORICAL
#: Each column type keeps one colour wherever it appears.
TYPE_COLORS = dict(theme.TYPE_COLORS)
PRIMARY = theme.CHART["primary"]  # single-series default
SECONDARY = theme.CHART["secondary"]  # its companion: original data, gradients
ACCENT = theme.CHART["accent"]  # attention (outliers, high missingness)
FILL = theme.CHART["fill"]  # light fill for box bodies
EDGE = theme.CHART["edge"]
ACCENT_SOFT = theme.CHART["accent_soft"]
MUTED = theme.CHART["muted"]
TRACK = theme.CHART["track"]
INK = theme.CHART["ink"]  # titles
SUBTLE = theme.CHART["subtle"]  # axis labels and ticks
GRID = theme.CHART["grid"]
SPINE = theme.CHART["spine"]


def _pick_font() -> str:
    """First installed UI font (matches the GUI on Windows); matplotlib ships DejaVu."""
    installed = {f.name for f in matplotlib.font_manager.fontManager.ttflist}
    for name in ("Segoe UI", "Helvetica Neue", "Arial"):
        if name in installed:
            return name
    return "DejaVu Sans"


FONT_FAMILY = _pick_font()


def _font_room() -> float:
    """How many characters of the chart font take the room of one in Segoe UI (at most 1).

    DejaVu Sans, the usual font on Linux, is about a fifth wider."""
    sample = "a_very_long_column_name another long name 0123456789"
    path = matplotlib.font_manager.findfont(FONT_FAMILY)
    font = matplotlib.font_manager.get_font(path)
    font.set_size(10, 72)
    font.set_text(sample)
    return min(1.0, 4.98 * len(sample) / (font.get_width_height()[0] / 64))


FONT_ROOM = _font_room()


#: Titles are set in the regular weight: size and colour are enough of a hierarchy.
TITLE_WEIGHT = "normal"
#: Diverging map: blue (negative) through neutral grey to coral (positive).
DIVERGING = matplotlib.colors.LinearSegmentedColormap.from_list("baba_diverging", theme.DIVERGING)
#: Shade ramp (pale cyan -> blue -> indigo) for colouring bars and points by value.
SHADES = matplotlib.colors.LinearSegmentedColormap.from_list("baba_shades", theme.CHART_SHADES)


def shade_colors(
    values: object, low: float = 0.15, high: float = 1.0
) -> list[tuple[float, float, float, float]]:
    """One brand shade per value: larger values get deeper blues.

    ``low`` and ``high`` are the part of the ramp to use (0 to 1); ``low`` keeps the smallest
    value visible on white.
    """
    arr = np.asarray(values, dtype=float)
    if arr.size == 0:
        return []
    lo, hi = float(np.nanmin(arr)), float(np.nanmax(arr))
    scaled = np.full(arr.shape, 0.6) if hi == lo else (arr - lo) / (hi - lo)
    return [SHADES(low + (high - low) * float(t)) for t in scaled]


def text_on(color: Any) -> str:
    """Navy or white, whichever reads better on ``color``."""
    background = matplotlib.colors.to_hex(color).upper()
    dark, light = (
        theme.contrast_ratio(INK, background),
        theme.contrast_ratio(theme.WHITE, background),
    )
    return INK if dark >= light else "white"


class _RoundedBar(AbstractPathEffect):
    """Draws a bar with softly rounded corners at its value end, at most ``thickest`` points
    thick (in a large window a few bars would otherwise become blocks).

    ``base`` is the colour at the start of the bar, which runs softly into its own colour.
    Only the drawing changes: the artist stays a rectangle with exact data coordinates and
    one colour."""

    def __init__(
        self,
        end: Literal["top", "right", "all"],
        radius: float,
        thickest: float,
        base: str | None = None,
    ) -> None:
        super().__init__()
        self._end, self._radius, self._thickest, self._base = end, radius, thickest, base
        self._clip: Path | None = None

    def draw_path(
        self, renderer: Any, gc: Any, tpath: Any, affine: Any, rgbFace: Any = None
    ) -> None:
        box = tpath.transformed(affine).get_extents()
        x0, y0, x1, y1 = box.extents
        limit = renderer.points_to_pixels(self._thickest)
        if self._end == "top" and x1 - x0 > limit:
            x0, x1 = (x0 + x1 - limit) / 2, (x0 + x1 + limit) / 2
        elif self._end != "top" and y1 - y0 > limit:
            y0, y1 = (y0 + y1 - limit) / 2, (y0 + y1 + limit) / 2
        across = (x1 - x0) if self._end == "top" else (y1 - y0)
        along = (y1 - y0) if self._end == "top" else (x1 - x0)
        r = min(renderer.points_to_pixels(self._radius), across / 2, along)
        if r < 0.75:
            renderer.draw_path(gc, tpath, affine, rgbFace)
            return
        r = min(r, along / 2) if self._end == "all" else r
        # corners in drawing order: bottom left, bottom right, top right, top left
        rounded = {
            "top": (False, False, True, True),
            "right": (False, True, True, False),
            "all": (True, True, True, True),
        }[self._end]
        corners = [(x0, y0, 0, 1), (x1, y0, -1, 0), (x1, y1, 0, -1), (x0, y1, 1, 0)]
        vertices: list[tuple[float, float]] = []
        codes: list[Any] = []
        for (x, y, dx, dy), is_round in zip(corners, rounded, strict=True):
            # (dx, dy) points back along the edge that arrives at the corner
            first = (x + dx * r, y + dy * r) if is_round else (x, y)
            vertices.append(first)
            codes.append(Path.LINETO if codes else Path.MOVETO)
            if is_round:
                vertices += [(x, y), (x + dy * r, y - dx * r)]
                codes += [Path.CURVE3, Path.CURVE3]
        vertices.append(vertices[0])
        codes.append(Path.CLOSEPOLY)
        outline = Path(vertices, codes)
        renderer.draw_path(gc, outline, IdentityTransform(), rgbFace)
        if self._base is None or rgbFace is None or along < 2 or gc.get_clip_path()[0] is not None:
            return
        start = (*matplotlib.colors.to_rgb(self._base), 1.0)
        full = (*matplotlib.colors.to_rgb(rgbFace), 1.0)
        corner = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        shade = [start, start, full, full] if self._end == "top" else [start, full, full, start]
        inside = renderer.new_gc()
        inside.copy_properties(gc)
        inside.set_clip_path(TransformedPath(outline, IdentityTransform()))
        renderer.draw_gouraud_triangles(
            inside,
            np.array([[corner[i] for i in t] for t in ((0, 1, 2), (0, 2, 3))], dtype=float),
            np.array([[shade[i] for i in t] for t in ((0, 1, 2), (0, 2, 3))], dtype=float),
            IdentityTransform(),
        )
        inside.restore()
        # The renderer recognises the last clip shape by its address, so this one must stay
        # alive until the next bar is drawn: a new shape at its address would be ignored.
        self._clip = outline
        if gc.get_linewidth():  # the gap between neighbouring bars, again on top
            renderer.draw_path(gc, outline, IdentityTransform(), None)


def round_bars(
    bars: Any,
    end: Literal["top", "right", "all"] = "right",
    radius: float = 3.0,
    thickest: float | None = None,
    base: str | None = None,
) -> None:
    """Round the value end of bars (``end``) without touching their coordinates.

    ``base`` lets the bar start in another colour and run into its own (decoration only).

    ``thickest`` limits the drawn thickness in points; bars that must touch (a histogram)
    pass infinity."""
    limit = thickest if thickest is not None else (32.0 if end == "top" else 17.0)
    for bar in bars:
        bar.set_path_effects([_RoundedBar(end, radius, limit, base)])


def fade_area(ax: Any, x: Any, y: Any, color: str, strength: float = 0.45) -> None:
    """Fill below a line (down to zero) that fades out towards the axis."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    top = float(np.nanmax(y)) if y.size else 0.0
    if x.size < 2 or not top > 0:
        return
    area = Path([(x[0], 0.0), *zip(x, y, strict=True), (x[-1], 0.0), (x[0], 0.0)])
    ends = [matplotlib.colors.to_rgba(color, 0.04), matplotlib.colors.to_rgba(color, strength)]
    fade = matplotlib.colors.LinearSegmentedColormap.from_list("baba_fade", ends)
    steps = np.linspace(0.0, top, 65)
    mesh = ax.pcolormesh(
        [x[0], x[-1]], steps, steps[1:, None], cmap=fade, antialiased=False, zorder=0.9
    )
    mesh.sticky_edges.x[:], mesh.sticky_edges.y[:] = [], [0.0]
    mesh.set_clip_path(matplotlib.patches.PathPatch(area, transform=ax.transData))


def bar_size(count: int, full: float = 0.6) -> float:
    """Thickness of ``count`` bars in one chart: a few bars stay slim instead of filling the
    canvas."""
    return min(full, 0.2 + 0.07 * count)


def cell_gaps(ax: Any, rows: int, columns: int) -> None:
    """White lines between the cells of an image."""
    ax.set_xticks(np.arange(1, columns) - 0.5, minor=True)
    ax.set_yticks(np.arange(1, rows) - 0.5, minor=True)
    ax.grid(which="minor", color="white", linewidth=2 if max(rows, columns) <= 15 else 0.8)
    ax.tick_params(which="minor", length=0)


def legend(
    ax: Any, side: Literal["below", "right"] = "below", title: str | None = None, **options: Any
) -> Any:
    """A quiet legend outside the plot, so it never covers the data."""
    handles = options.pop("handles", None)
    if handles is None:
        handles = ax.get_legend_handles_labels()[0]
    lines = any(isinstance(h, matplotlib.lines.Line2D) for h in handles)
    drawn = ax.figure.legend(
        handles=handles,
        loc="outside lower center" if side == "below" else "outside right center",
        title=title if side == "right" else None,
        **{
            "ncols": min(len(handles), 4) if side == "below" else 1,
            "fontsize": 8.5,
            "frameon": False,
            "labelcolor": SUBTLE,
            "handlelength": 1.4 if lines else 0.8,
            "handleheight": 0.8,
            "handletextpad": 0.6,
            "columnspacing": 1.8,
            "labelspacing": 0.6,
            "alignment": "left",
            **options,
        },
    )
    for text in (drawn.get_title(), *drawn.get_texts()):
        text.set_text(_fit_lines(text.get_text(), LEGEND_LENGTH))
    drawn.get_title().set_fontsize(8.5)
    drawn.get_title().set_color(INK)
    return drawn


class _PlainFormatter(matplotlib.ticker.ScalarFormatter):
    """Plain decimals with thousands separators from 10,000 (years stay as they are)."""

    def __init__(self) -> None:
        super().__init__(useOffset=False)
        self.set_scientific(False)

    def __call__(self, x: float, pos: int | None = None) -> str:
        text = super().__call__(x, pos)
        whole, dot, rest = text.partition(".")
        digits = whole.lstrip("-\N{MINUS SIGN}")
        if len(digits) < 5 or not digits.isdigit():
            return text
        return f"{whole[: len(whole) - len(digits)]}{int(digits):,}{dot}{rest}"


#: Sequential ramp for the missing-value matrix (blue = missing).
NULLITY = matplotlib.colors.LinearSegmentedColormap.from_list("baba_nullity", theme.SEQUENTIAL)
_FIGSIZE = (6.4, 3.8)
_MPL_VERSION = tuple(int(p) for p in matplotlib.__version__.split(".")[:2] if p.isdigit())
# ``orientation`` replaced ``vert`` in Matplotlib 3.10.
_HORIZONTAL: dict[str, object] = (
    {"orientation": "horizontal"} if _MPL_VERSION >= (3, 10) else {"vert": False}
)


def _figure(figsize: tuple[float, float] = _FIGSIZE) -> Figure:
    fig = Figure(figsize=figsize, dpi=100, layout="constrained")
    fig.set_layout_engine("constrained", h_pad=0.08, w_pad=0.08)  # room around the plot
    fig.patch.set_facecolor("white")
    FigureCanvasAgg(fig)  # a plain Figure cannot draw: fig.canvas.draw() would not lay it out
    return fig


#: Longest line of a title and of an axis name. A longer one would leave the figure, and a
#: long title even takes the room of the plot.
TITLE_LENGTH, X_NAME_LENGTH, Y_NAME_LENGTH = 60, 80, 45
#: Longest line of a legend, which stands beside or below the plot.
LEGEND_LENGTH = 28


def _fit_lines(text: str, length: int) -> str:
    """``text`` with the middle of every overlong line replaced by an ellipsis: names often
    differ at their end, and notes such as "(sampled)" stand there. ``length`` is for Segoe
    UI; a wider font gets fewer characters, so the text takes the same room."""
    length = round(length * FONT_ROOM)
    half = (length - 1) // 2
    return "\n".join(
        line if len(line) <= length else f"{line[:half]}…{line[-half:]}"
        for line in text.split("\n")
    )


def apply_theme(fig: Figure, grid: Literal["x", "y", "both"] | None = "y") -> Figure:
    """Give every axes of ``fig`` the Baba look: hairline grid, no ticks, calm text.

    Works on finished figures, so no global ``rcParams`` are touched (safe for
    library users and worker threads).
    """
    for text in fig.findobj(matplotlib.text.Text):
        text.set_fontfamily(FONT_FAMILY)
        # Column names and category values are data, not Matplotlib math markup: a name
        # such as "$x$" is shown as written, and "$\frac{1}$" no longer raises when drawn.
        text.set_parse_math(False)
    for ax in fig.axes:
        if ax.get_title():
            ax.title.set_text(_fit_lines(ax.get_title(), TITLE_LENGTH))
        if not ax.axison:
            continue
        is_image = bool(ax.images)
        if ax.get_title():
            ax.set_title(ax.get_title(), pad=10)
        ax.set_xlabel(_fit_lines(ax.get_xlabel(), X_NAME_LENGTH))
        ax.set_ylabel(_fit_lines(ax.get_ylabel(), Y_NAME_LENGTH))
        for side, spine in ax.spines.items():
            # one line only: the base from which the marks are read
            spine.set_visible(not is_image and side == ("left" if grid == "x" else "bottom"))
            spine.set_color(SPINE)
            spine.set_linewidth(0.8)
        ax.tick_params(colors=SUBTLE, labelsize=8.5, length=0, pad=6)
        for label in (ax.xaxis.label, ax.yaxis.label):
            label.set_color(SUBTLE)
            label.set_fontsize(9)
        ax.title.set_color(INK)
        ax.title.set_fontsize(11)
        ax.title.set_fontweight(TITLE_WEIGHT)
        if not is_image and ax.name == "rectilinear":  # titles start where the plot starts
            ax.title.set_horizontalalignment("left")
            ax.title.set_x(0)
        if grid and not is_image and ax.get_label() != "<colorbar>":
            ax.set_axisbelow(True)
            ax.grid(True, axis=grid, color=GRID, linewidth=0.7)
        ax.set_facecolor("white")
        _plain_tick_labels(ax)
    return fig


def _plain_tick_labels(ax: Any) -> None:
    """Axis numbers as plain decimals: no ``1e6`` multiplier and no offset."""
    for axis in (ax.xaxis, ax.yaxis, getattr(ax, "zaxis", None)):
        if (
            axis is not None
            and type(axis.get_major_formatter()) is matplotlib.ticker.ScalarFormatter
        ):
            axis.set_major_formatter(_PlainFormatter())


def _message(fig: Figure, text: str) -> Figure:
    ax = fig.add_subplot()
    ax.axis("off")
    ax.text(0.5, 0.5, text, ha="center", va="center", wrap=True, color=SUBTLE, parse_math=False)
    return fig


def main_range(values: np.ndarray, name: str = "") -> tuple[np.ndarray, str]:
    """The values worth an axis, and a sentence about the few extreme ones left out.

    One mistyped 999 would squeeze every other value into a single bar. Values further than
    six interquartile ranges from the quartiles are therefore not drawn, but only when they
    are at most 1% of the data, and the chart always says how many there are and how far they
    reach. The box plot and the outlier table show them all."""
    if values.size < 100:
        return values, ""
    q1, q3 = np.percentile(values, [25, 75])
    reach = 6 * (q3 - q1)
    inside = (values >= q1 - reach) & (values <= q3 + reach)
    extreme = values[~inside]
    if not extreme.size or not reach > 0 or extreme.size > values.size * 0.01:
        return values, ""
    low, high = format_statistic(float(extreme.min())), format_statistic(float(extreme.max()))
    many = extreme.size > 1
    where = f"{low} to {high}" if low != high else low
    subject = f"{extreme.size:,} extreme {name + ' ' if name else ''}value{'s' if many else ''}"
    return values[inside], f"{subject} not drawn ({where})"


def main_points(frame: pd.DataFrame, names: dict[str, str]) -> tuple[pd.DataFrame, str]:
    """The points worth an axis and a sentence about the rest; see :func:`main_range`.
    ``names`` maps the columns of ``frame`` to what the user calls them."""
    keep, notes = pd.Series(True, index=frame.index), []
    for key, name in names.items():
        shown, extreme = main_range(frame[key].dropna().to_numpy(dtype=float), name)
        if extreme:
            keep &= frame[key].between(shown.min(), shown.max())
            notes.append(extreme)
    return (frame[keep], "; ".join(notes)) if notes and keep.any() else (frame, "")


#: Where at least this many rows share a dot of a scatter chart on average, the dots show it.
HIDDEN_ROWS = 4


def _bars_wanted(values: np.ndarray) -> int:
    """The number of bars of NumPy's "auto" rule, without creating them."""
    shares = (values - values.min()) / np.ptp(values)
    upper, lower = np.percentile(shares, [75, 25])
    sturges = np.log2(shares.size) + 1.0
    spread = 2.0 * (upper - lower) * shares.size ** (-1.0 / 3.0)
    return int(np.ceil(max(sturges, 1.0 / spread) if spread > 0 else sturges))


def equal_edges(values: np.ndarray, count: int) -> np.ndarray:
    """Limits of ``count`` bars of equal width; fewer where the numbers are so close to each
    other for their size that the limits would coincide (NumPy refuses to draw those)."""
    low, high = float(values.min()), float(values.max())
    if low == high:
        half = max(0.5, float(np.spacing(abs(low))))  # 0.5 is lost in a very large number
        low, high = low - half, high + half
    return np.unique(np.linspace(low, high, count + 1))


def histogram_edges(values: np.ndarray, max_bins: int) -> np.ndarray:
    """Where the bars of a histogram begin and end.

    Whole numbers get bars that each cover the same count of them (1, 2, 3, … or 10-14, 15-19),
    centred on the numbers: limits that fall between them at random would draw gaps and peaks
    that are not in the data."""
    low, high = float(values.min()), float(values.max())
    if low == high:
        return equal_edges(values, 1)
    # NumPy fails, or asks for more memory than there is, when the values are so close to each
    # other for their size (or so far apart) that it wants a very large number of bars.
    wanted = _bars_wanted(values)
    if wanted > max_bins or (high - low) / wanted < 4 * np.spacing(max(abs(low), abs(high))):
        edges = equal_edges(values, min(wanted, max_bins))
    else:
        edges = np.histogram_bin_edges(values, bins="auto")
    count = min(len(edges) - 1, max_bins)
    if are_whole(values):
        width = max(1.0, np.ceil((high - low + 1) / count))
        return np.arange(low - 0.5, high + width, width)
    return edges if len(edges) - 1 == count else np.linspace(low, high, count + 1)


def bin_texts(edges: np.ndarray, whole: bool) -> list[str]:
    """The values each bar covers, as text: ``3``, ``10 to 14`` or ``0.5 to 1.25``."""
    pairs = list(itertools.pairwise(edges))
    if whole:
        pairs = [(a + 0.5, b - 0.5) for a, b in pairs]
    texts = [(format_statistic(float(a)), format_statistic(float(b))) for a, b in pairs]
    return [a if a == b else f"{a} to {b}" for a, b in texts]


def are_whole(values: np.ndarray) -> bool:
    """Whether the values are whole numbers (small enough to tell them apart exactly)."""
    return bool((np.abs(values) < 1e12).all() and (values == np.round(values)).all())


def histogram(series: pd.Series, config: BABAConfig = DEFAULT_CONFIG) -> Figure:
    """Histogram of the finite values of a numeric column."""
    name = str(series.name)
    values, inf_count = finite_values(pd.to_numeric(series, errors="coerce"))
    fig = _figure()
    if values.size == 0:
        return _message(fig, f"{name}: no finite values to plot")
    if arithmetic_overflows(values):
        return _message(fig, f"{name}: values are too large in magnitude to plot")
    ax = fig.add_subplot()
    values, extreme = main_range(values)
    if np.unique(values).size == 1:
        bar = ax.bar([str(values[0])], [values.size], color=PRIMARY, width=0.3)
        round_bars(bar, "top", base=SECONDARY)
        ax.set_xlim(-1, 1)
        ax.set_title(f"{name} (constant column)")
    else:
        edges = histogram_edges(values, config.histogram_max_bins)
        whole = are_whole(values)
        counts = ax.hist(
            values, bins=edges.tolist(), color=PRIMARY, edgecolor="white", linewidth=1
        )[0]
        if whole:
            ax.xaxis.set_major_locator(MaxNLocator(nbins="auto", integer=True, min_n_ticks=1))
        bars = [p for p in ax.patches if isinstance(p, matplotlib.patches.Rectangle)]
        round_bars(bars, "top", 2, np.inf, base=SECONDARY)
        tag_bars(
            bars,
            [
                f"{text}\n{int(n):,} values"
                for text, n in zip(bin_texts(edges, whole), counts, strict=True)
            ],
        )
        ax.set_title(f"Distribution of {name}")
    excluded = int(series.isna().sum() + inf_count)
    left_out = f"{excluded:,} missing or infinite values left out" if excluded else ""
    ax.set_xlabel("\n".join(text for text in (name, left_out, extreme) if text))
    ax.set_ylabel("Count")
    return apply_theme(fig, grid="y")


def boxplot(series: pd.Series, config: BABAConfig = DEFAULT_CONFIG) -> Figure:
    """Horizontal box plot (whiskers at the IQR fences) of a numeric column."""
    name = str(series.name)
    values, _ = finite_values(pd.to_numeric(series, errors="coerce"))
    fig = _figure((6.4, 2.6))
    if values.size == 0:
        return _message(fig, f"{name}: no finite values to plot")
    if arithmetic_overflows(values):
        return _message(fig, f"{name}: values are too large in magnitude to plot")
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
        widths=0.32,
        boxprops={"facecolor": FILL, "edgecolor": EDGE, "linewidth": 1.1},
        whiskerprops={"color": EDGE, "linewidth": 1.1},
        capprops={"linewidth": 0},
        medianprops={"color": INK, "linewidth": 1.4},
        flierprops={
            "marker": "o",
            "markersize": 4,
            "markerfacecolor": ACCENT,
            "markeredgecolor": "white",
            "markeredgewidth": 0.4,
            "alpha": 0.75,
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
    labels = [_truncate(category_label(v)) for v in top.index][::-1]
    ax = fig.add_subplot()
    heights = top.to_numpy()[::-1]
    # numeric positions: two long values can share the same shortened label
    bars = ax.barh(range(len(labels)), heights, color=PRIMARY, height=bar_size(len(labels)))
    round_bars(bars, base=SECONDARY)
    ax.set_yticks(range(len(labels)), labels)
    total = int(counts.sum())
    names = [category_label(v) for v in top.index][::-1]
    tag_bars(
        bars,
        [
            f"{_truncate(n, 60)}\n{int(h):,} values ({100 * h / total:.1f}%)"
            for n, h in zip(names, heights, strict=True)
        ],
        names,
    )
    title = f"Most frequent values of {name}"
    if len(counts) > len(top):
        title += f" (top {len(top)} of {len(counts)})"
    ax.set_title(title)
    ax.set_xlabel("Count")
    ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True, min_n_ticks=1))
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
    # "compressed" keeps the square heatmap and its colorbar together and centres them,
    # so a wide canvas (the desktop panel) leaves equal space on both sides; "constrained"
    # anchors a colorbar's parent to the right, pushing the heatmap to one side.
    fig.set_layout_engine("compressed")
    ax = fig.add_subplot()
    data = matrix.to_numpy(dtype=float)
    image = ax.imshow(np.ma.masked_invalid(data), cmap=DIVERGING, vmin=-1, vmax=1)
    names = [str(c) for c in matrix.columns]
    tag(
        image,
        lambda i, j: (
            f"{names[i]}\n{names[j]}\n"
            + (f"r = {data[i, j]:.4f}" if np.isfinite(data[i, j]) else "not defined")
        ),
        lambda i, j: f"{names[i]}\n{names[j]}",
    )
    ax.set_xticks(range(n), [_truncate(c, 18) for c in matrix.columns], rotation=35, ha="right")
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
                        fontsize=8 if n <= 8 else 7,
                        color=SUBTLE if i == j else text_on(DIVERGING((data[i, j] + 1) / 2)),
                    )
    for i in range(n):  # every column correlates perfectly with itself: true, not a finding
        ax.add_patch(
            matplotlib.patches.Rectangle((i - 0.5, i - 0.5), 1, 1, facecolor=TRACK, linewidth=0)
        )
    cell_gaps(ax, n, n)
    bar = fig.colorbar(image, ax=ax, shrink=0.7, aspect=28, ticks=[-1, -0.5, 0, 0.5, 1])
    bar.outline.set_visible(False)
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
    for name, column in ((x, "x"), (y, "y")):
        if arithmetic_overflows(pair[column].to_numpy()):
            return _message(fig, f"{name}: values are too large in magnitude to plot")
    pair, extreme = main_points(pair, {"x": x, "y": y})
    sampled = len(pair) > config.scatter_sample_size
    if sampled:
        pair = pair.sample(config.scatter_sample_size, random_state=config.random_seed)
    ax = fig.add_subplot()
    spots = pair.groupby(["x", "y"]).size().rename("n").reset_index()
    stacked = len(spots) * HIDDEN_ROWS <= len(pair)
    if stacked:  # one dot per combination, as large as the number of rows it stands for
        most = int(spots["n"].max())
        points = ax.scatter(
            spots["x"],
            spots["y"],
            s=14 + 420 * spots["n"] / most,
            alpha=0.6,
            color=PRIMARY,
            edgecolors="white",
            linewidths=0.8,
        )
        tag(
            points,
            [
                f"{n:,} rows\n{x}: {format_statistic(a)}\n{y}: {format_statistic(b)}"
                for a, b, n in zip(spots["x"], spots["y"], spots["n"], strict=True)
            ],
        )
        ax.margins(0.09)
    else:
        points = ax.scatter(
            pair["x"],
            pair["y"],
            s=20,
            alpha=0.55,
            color=PRIMARY,
            edgecolors="white",
            linewidths=0.4,
        )
        tag(
            points,
            [
                f"Row {label}\n{x}: {format_statistic(a)}\n{y}: {format_statistic(b)}"
                for label, a, b in zip(pair.index, pair["x"], pair["y"], strict=True)
            ],
        )
    hint = "A larger dot stands for more rows" if stacked else ""
    ax.set_xlabel("\n".join(text for text in (x, hint, extreme) if text))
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
        ACCENT: f"High (≥ {significant(high, 6)}%)",
        ACCENT_SOFT: f"Moderate ({significant(moderate, 6)}–{significant(high, 6)}%)",
        PRIMARY: f"Low (< {significant(moderate, 6)}%)",
    }
    colors = [ACCENT if v >= high else ACCENT_SOFT if v >= moderate else PRIMARY for v in limited]
    ax = fig.add_subplot()
    bars = ax.barh(
        range(len(limited)),
        limited.to_numpy()[::-1],
        color=colors[::-1],
        height=bar_size(len(limited)),
    )
    round_bars(bars)
    ax.set_yticks(range(len(limited)), [_truncate(str(c)) for c in limited.index][::-1])
    names = [str(c) for c in limited.index][::-1]
    tag_bars(
        bars,
        [f"{n}\n{v:.2f}% missing" for n, v in zip(names, limited.to_numpy()[::-1], strict=True)],
        names,
    )
    present = [c for c in levels if c in colors]
    legend(ax, handles=[matplotlib.patches.Patch(color=c, label=levels[c]) for c in present])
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
        rotation=35,
        ha="right",
        fontsize=7.5,
    )
    ax.set_ylabel("Row (sampled)" if len(df) > max_rows else "Row")
    ax.set_title("Missing-value matrix (blue = missing)")
    return apply_theme(fig, grid=None)


def figure_to_base64(fig: Figure, dpi: int = 90) -> str:
    """PNG-encode a figure for embedding in HTML."""
    buffer = io.BytesIO()
    with warnings.catch_warnings():
        # Fonts lacking glyphs (e.g. CJK labels) render boxes; the values are still
        # shown correctly in the report's tables, so the warning is only noise. Only this
        # one message is silenced: every other warning and every error still surfaces.
        warnings.filterwarnings(
            "ignore", message=r"Glyph \d+ .*missing from font", category=UserWarning
        )
        warnings.filterwarnings("ignore", message=r"Matplotlib currently does not support .*")
        fig.savefig(buffer, format="png", dpi=dpi)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _truncate(text: object, limit: int = 30) -> str:
    value = str(text)
    return value if len(value) <= limit else value[: limit - 1] + "…"
