"""Hover text and click targets for chart marks.

Chart functions *tag* their artists with the text to show for each mark and, where it makes
sense, a key saying what was clicked (a column name, a severity). The desktop GUI asks
:func:`hit` what lies under the mouse; in a report or a saved image the tags do nothing.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

_TEXTS, _KEYS = "_baba_texts", "_baba_keys"


@dataclass(frozen=True)
class Hit:
    text: str
    key: str | None
    #: Pixel position of the mark (centre of a point, the mouse for areas).
    x: float
    y: float


def tag(artist: Any, texts: Sequence[str] | Callable[..., str], keys: Any = None) -> None:
    """Attach hover texts to ``artist``: one per point of a scatter or line, a single one for
    a bar, or ``callable(row, column)`` for an image."""
    setattr(artist, _TEXTS, texts)
    setattr(artist, _KEYS, keys)


def tag_bars(bars: Any, texts: Sequence[str], keys: Sequence[str] | None = None) -> None:
    for i, bar in enumerate(bars):
        tag(bar, [texts[i]], [keys[i]] if keys is not None else None)


def tagged(fig: Any) -> list[Any]:
    """Every tagged artist of a figure, topmost first."""
    found = []
    for ax in fig.axes:
        for artist in [*ax.collections, *ax.lines, *ax.patches, *ax.images]:
            if getattr(artist, _TEXTS, None) is not None:
                found.append(artist)
    return found[::-1]


def is_clickable(fig: Any) -> bool:
    return any(getattr(a, _KEYS, None) is not None for a in tagged(fig))


def _nearest(points: np.ndarray, x: float, y: float, radius: float) -> int | None:
    if not len(points):
        return None
    distance = np.hypot(points[:, 0] - x, points[:, 1] - y)
    if np.isnan(distance).all():
        return None
    index = int(np.nanargmin(distance))
    return index if distance[index] <= radius else None


def _screen_points(artist: Any) -> np.ndarray:
    """Pixel positions of the points of a line, a 2-D scatter or a 3-D scatter."""
    ax = artist.axes
    if hasattr(artist, "_offsets3d"):
        from mpl_toolkits.mplot3d import proj3d  # noqa: PLC0415

        data = getattr(artist, "_baba_xyz")  # noqa: B009  (set by the 3-D chart functions)
        flat = proj3d.proj_transform(*data.T, ax.get_proj())
        return np.asarray(ax.transData.transform(np.column_stack(flat[:2])))
    if hasattr(artist, "get_offsets"):
        offsets = np.ma.filled(np.ma.asarray(artist.get_offsets(), dtype=float), np.nan)
        return np.asarray(artist.get_offset_transform().transform(offsets))
    xy = np.column_stack([artist.get_xdata(orig=False), artist.get_ydata(orig=False)])
    return np.asarray(artist.get_transform().transform(xy.astype(float)))


def hit(fig: Any, event: Any, radius: float = 14.0) -> Hit | None:
    """The tagged mark under a Matplotlib mouse event, or ``None``."""
    if event.inaxes is None:
        return None
    x, y = float(event.x), float(event.y)
    for artist in tagged(fig):
        if artist.axes is not event.inaxes or not artist.get_visible():
            continue
        texts, keys = getattr(artist, _TEXTS), getattr(artist, _KEYS)
        if hasattr(artist, "get_extent") and callable(texts):
            row, column = round(event.ydata), round(event.xdata)
            rows, columns = artist.get_array().shape[:2]
            if 0 <= row < rows and 0 <= column < columns and texts(row, column):
                key = keys(row, column) if callable(keys) else None
                return Hit(texts(row, column), key, x, y)
            continue
        if len(texts) == 1 and not hasattr(artist, "get_offsets"):
            if artist.contains(event)[0]:
                return Hit(texts[0], keys[0] if keys else None, x, y)
            continue
        points = _screen_points(artist)
        index = _nearest(points, x, y, radius)
        if index is not None and index < len(texts):
            px, py = points[index]
            return Hit(texts[index], keys[index] if keys else None, float(px), float(py))
    return None
