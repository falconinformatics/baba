"""The parts a page of the guide is built from: headings, numbered steps, tables, notes, cards.

Real widgets instead of one block of rich text, because Qt's rich text knows no rounded boxes,
no numbers in circles and no cards.
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
from importlib import resources

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPaintEvent, QPen, QPixmap, QResizeEvent
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from baba.theme import TOKENS

#: Diameter of a step number and the width of the column it stands in.
BADGE, BADGE_COLUMN = 26, 40
#: From this width on, cards stand side by side.
TWO_CARDS = 480
_TOP_LEFT = Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft


@lru_cache(maxsize=256)
def icon_image(name: str, size: int, token: str, scale: float) -> QImage:
    """A packaged outline icon in one colour of the theme."""
    svg = resources.files("baba.gui.resources").joinpath(name).read_text("utf-8")
    side = round(size * scale)
    image = QImage(side, side, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    data = QByteArray(svg.replace("currentColor", TOKENS[token]).encode("utf-8"))
    QSvgRenderer(data).render(painter, QRectF(0, 0, side, side))
    painter.end()
    return image


@lru_cache(maxsize=64)
def icon_uri(name: str, size: int, token: str) -> str:
    """The same icon for an ``<img>`` within a text."""
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    icon_image(name, size, token, 3.0).save(buffer, "PNG")  # type: ignore[call-overload]
    return "data:image/png;base64," + bytes(data.toBase64().data()).decode("ascii")


class Text(QLabel):
    """Wrapped rich text; ``link`` receives the address of a clicked link."""

    def __init__(self, html: str, name: str = "guideText", height: int = 135) -> None:
        super().__init__(f'<p style="margin:0; line-height:{height}%">{html}</p>')
        self.setObjectName(name)
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setWordWrap(True)
        self.setAlignment(_TOP_LEFT)
        flags = Qt.TextInteractionFlag.TextSelectableByMouse
        if "href=" in html:
            flags |= Qt.TextInteractionFlag.LinksAccessibleByMouse
            flags |= Qt.TextInteractionFlag.LinksAccessibleByKeyboard
        self.setTextInteractionFlags(flags)


class IconTile(QWidget):
    """An icon on a small rounded square."""

    def __init__(
        self, icon: str, side: int = 40, back: str = "accent_bg", fore: str = "primary"
    ) -> None:
        super().__init__()
        self._icon, self._back, self._fore = icon, back, fore
        self.setFixedSize(side, side)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, _event: QPaintEvent) -> None:
        side = self.width()
        glyph = round(side * 0.52)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(TOKENS[self._back]))
        painter.drawRoundedRect(QRectF(0, 0, side, side), side * 0.24, side * 0.24)
        place = (side - glyph) / 2
        image = icon_image(self._icon, glyph, self._fore, self.devicePixelRatioF())
        painter.drawImage(QRectF(place, place, glyph, glyph), image)
        painter.end()


class _Marker(QWidget):
    """The number of a step in a circle, and the line down to the next one."""

    def __init__(self, number: int, last: bool) -> None:
        super().__init__()
        self._number, self._last = number, last
        self.setFixedWidth(BADGE_COLUMN)
        self.setMinimumHeight(BADGE)
        self.setAccessibleName(f"Step {number}")

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        circle = QRectF(0.5, 0.5, BADGE - 1, BADGE - 1)
        if not self._last:
            painter.setPen(QPen(QColor(TOKENS["selected"]), 1.5))
            x = circle.center().x()
            painter.drawLine(round(x), BADGE + 4, round(x), self.height() - 4)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(TOKENS["primary"]))
        painter.drawEllipse(circle)
        font = self.font()
        font.setPointSizeF(9.5)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(TOKENS["text_on_primary"]))
        painter.drawText(circle, int(Qt.AlignmentFlag.AlignCenter), str(self._number))
        painter.end()


def _row(marker: QWidget, text: Text, below: int) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(0)
    row.addWidget(marker)
    text.setContentsMargins(0, 2, 0, below)
    row.addWidget(text, 1)
    return row


def steps(lines: Sequence[str]) -> QWidget:
    """What to do, in order: numbers in circles, joined by a line."""
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 4, 0, 0)
    layout.setSpacing(0)
    for number, line in enumerate(lines, 1):
        last = number == len(lines)
        layout.addLayout(_row(_Marker(number, last), Text(line), 0 if last else 16))
    return box


class _Dot(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setFixedWidth(22)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(TOKENS["primary"]))
        painter.drawEllipse(QRectF(4, 10, 6, 6))
        painter.end()


def bullets(lines: Sequence[str]) -> QWidget:
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 2, 0, 0)
    layout.setSpacing(0)
    for line in lines:
        layout.addLayout(_row(_Dot(), Text(line), 7))
    return box


def terms(rows: Sequence[tuple[str, str]]) -> QFrame:
    """Names and what they mean, side by side in a framed table."""
    frame = QFrame()
    frame.setObjectName("guideTable")
    grid = QGridLayout(frame)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setSpacing(0)
    grid.setColumnStretch(0, 34)
    grid.setColumnStretch(1, 66)
    for i, (name, meaning) in enumerate(rows):
        where = "last" if i == len(rows) - 1 else "row"
        for col, (html, look) in enumerate(((name, "guideTerm"), (meaning, "guideMeaning"))):
            cell = Text(html, look, 125)
            cell.setProperty("place", where)
            # equal shares of the width whatever the texts, so that all tables line up
            cell.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            grid.addWidget(cell, i, col)
    return frame


def note(html: str) -> QFrame:
    """What is good to know, in a tinted box."""
    frame = QFrame()
    frame.setObjectName("guideNote")
    layout = QHBoxLayout(frame)
    layout.setContentsMargins(16, 13, 18, 14)
    layout.setSpacing(14)
    layout.addWidget(IconTile("nav-about.svg", 30, "bg_surface"), 0, Qt.AlignmentFlag.AlignTop)
    text = QVBoxLayout()
    text.setSpacing(2)
    heading = QLabel("Good to know")
    heading.setObjectName("guideNoteTitle")
    text.addWidget(heading)
    text.addWidget(Text(html))
    layout.addLayout(text, 1)
    return frame


def tile(icon: str, title: str, html: str, links: Sequence[str] = ()) -> QFrame:
    """One part of a whole: an icon, a name, a sentence and links on it."""
    frame = QFrame()
    frame.setObjectName("guideTile")
    layout = QHBoxLayout(frame)
    layout.setContentsMargins(16, 16, 16, 16)
    layout.setSpacing(14)
    layout.addWidget(IconTile(icon), 0, Qt.AlignmentFlag.AlignTop)
    text = QVBoxLayout()
    text.setSpacing(3)
    heading = QLabel(title)
    heading.setObjectName("guideTileTitle")
    text.addWidget(heading)
    text.addWidget(Text(html, "guideTileText", 125))
    if links:
        text.addSpacing(6)
    for link in links:
        text.addWidget(Text(link, height=125))
    text.addStretch(1)
    layout.addLayout(text, 1)
    return frame


class CardGrid(QWidget):
    """Cards of equal width: two side by side, or one below the other where that is too tight."""

    def __init__(self, cards: Sequence[QWidget]) -> None:
        super().__init__()
        self._cards, self._columns = list(cards), 0
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 6, 0, 0)
        self._grid.setSpacing(12)
        for card in self._cards:
            policy = card.sizePolicy()
            policy.setHorizontalPolicy(QSizePolicy.Policy.Ignored)
            card.setSizePolicy(policy)
        self._arrange(2)

    def _arrange(self, columns: int) -> None:
        if columns == self._columns:
            return
        self._columns = columns
        for i, card in enumerate(self._cards):
            self._grid.addWidget(card, i // columns, i % columns)
        self._grid.setColumnStretch(0, 1)
        self._grid.setColumnStretch(1, columns - 1)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._arrange(2 if event.size().width() >= TWO_CARDS else 1)


class _TextButton(QPushButton):
    """A button that holds a layout of texts and is as high as they need at its width."""

    def __init__(self) -> None:
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def _inside(self) -> QLayout:
        layout = self.layout()
        assert layout is not None
        return layout

    def sizeHint(self) -> QSize:
        return self._inside().totalSizeHint()

    def minimumSizeHint(self) -> QSize:
        return QSize(80, self._inside().totalMinimumSize().height())

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._inside().totalHeightForWidth(width)


class CardButton(_TextButton):
    """A button as a card: a small line above a title, with an arrow on the side it leads to."""

    def __init__(self, forward: bool = True) -> None:
        super().__init__()
        self.setObjectName("guideCard")
        side = Qt.AlignmentFlag.AlignRight if forward else Qt.AlignmentFlag.AlignLeft
        self.above, self.title = QLabel(), QLabel()
        self.above.setObjectName("guideCardAbove")
        self.title.setObjectName("guideCardTitle")
        arrow = QLabel("\u203a" if forward else "\u2039")
        arrow.setObjectName("guideCardArrow")
        self.title.setWordWrap(True)
        words = QVBoxLayout()
        words.setSpacing(1)
        for label in (self.above, self.title, arrow):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        for label in (self.above, self.title):
            label.setAlignment(side | Qt.AlignmentFlag.AlignVCenter)
            label.setTextFormat(Qt.TextFormat.PlainText)
            words.addWidget(label)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 9, 16, 10)
        layout.setSpacing(12)
        if forward:
            layout.addLayout(words, 1)
            layout.addWidget(arrow)
        else:
            layout.addWidget(arrow)
            layout.addLayout(words, 1)

    def set_text(self, above: str, title: str) -> None:
        self.above.setText(above)
        self.above.setVisible(bool(above))
        self.title.setText(title)
        self.setAccessibleName(f"{above}: {title}" if above else title)
        self.updateGeometry()


class Jump(_TextButton):
    """An entry of the outline beside a topic; a long heading takes several lines."""

    def __init__(self, title: str) -> None:
        super().__init__()
        self.setObjectName("guideJump")
        self.setCheckable(True)
        self.setAccessibleName(title)
        self.label = QLabel(title)
        self.label.setObjectName("guideJumpText")
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setWordWrap(True)
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 5, 8, 6)
        layout.addWidget(self.label)
        self.toggled.connect(self._mark)

    def _mark(self, reading: bool) -> None:
        self.label.setProperty("reading", reading)
        self.label.style().unpolish(self.label)
        self.label.style().polish(self.label)


def icon_pixmap(name: str, size: int, token: str, scale: float) -> QPixmap:
    pixmap = QPixmap.fromImage(icon_image(name, size, token, scale))
    pixmap.setDevicePixelRatio(scale)
    return pixmap
