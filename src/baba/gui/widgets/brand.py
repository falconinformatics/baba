"""Render packaged brand artwork (SVG/PNG) to crisp pixmaps at its own aspect ratio."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from baba._brand import asset_bytes, asset_text
from baba.theme import LOGO_INK


def svg_pixmap(name: str, width: int, scale: float = 1.0, color: str | None = None) -> QPixmap:
    """Render a packaged brand SVG ``width`` logical pixels wide.

    The height follows the SVG's own aspect ratio, so the artwork is never distorted.
    ``color`` repaints the single-colour artwork (for example white on the navy sidebar);
    the shapes themselves are unchanged.
    """
    svg = asset_text(name)
    if color is not None:
        svg = svg.replace(f'fill="{LOGO_INK.lower()}"', f'fill="{color}"')
        svg = svg.replace(f'fill="{LOGO_INK}"', f'fill="{color}"')
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    box = renderer.viewBoxF()
    height = round(width * box.height() / box.width()) if box.width() else width
    image = QImage(round(width * scale), round(height * scale), QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()
    pixmap = QPixmap.fromImage(image)
    pixmap.setDevicePixelRatio(scale)
    return pixmap


def png_pixmap(name: str, width: int, scale: float = 1.0) -> QPixmap:
    """A packaged PNG scaled smoothly to ``width`` logical pixels, keeping its proportions."""
    pixmap = QPixmap()
    pixmap.loadFromData(asset_bytes(name), "PNG")
    if pixmap.isNull():
        return pixmap
    scaled = pixmap.scaledToWidth(round(width * scale), Qt.TransformationMode.SmoothTransformation)
    scaled.setDevicePixelRatio(scale)
    return scaled
