"""The sidebar list: the highlight glides from the old page to the new one."""

from __future__ import annotations

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPaintEvent, QRegion
from PySide6.QtWidgets import (
    QListWidget,
    QListWidgetItem,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from baba.gui.widgets.motion import SLIDE, Run, animate, enabled
from baba.theme import TOKENS

#: Margins and rounding of a row, as in style.qss (QListWidget#nav::item).
MARGIN_X, MARGIN_Y, RADIUS = 4, 2, 6


class _Row(QStyledItemDelegate):
    """While the highlight moves, a row is drawn in its selected look where the highlight is
    and in its ordinary look elsewhere, so every label stays readable on the way."""

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        nav = self.parent()
        assert isinstance(nav, NavList)
        pill = nav.pill()
        if pill is None:
            super().paint(painter, option, index)
            return
        selected = QStyle.StateFlag.State_Selected
        shape = QPainterPath()
        shape.addRoundedRect(pill, RADIUS, RADIUS)
        inside = QRegion(shape.toFillPolygon().toPolygon())
        plain, marked = QStyleOptionViewItem(option), QStyleOptionViewItem(option)
        plain.state &= ~selected
        marked.state |= selected
        rect = option.rect
        for look, region in (
            (plain, QRegion(rect).subtracted(inside)),
            (marked, inside.intersected(rect)),
        ):
            if not region.isEmpty():
                painter.save()
                painter.setClipRegion(region)
                super().paint(painter, look, index)
                painter.restore()


class NavList(QListWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pill: QRectF | None = None
        self._run: Run | None = None
        self.setItemDelegate(_Row(self))
        self.currentItemChanged.connect(self._glide)

    def pill(self) -> QRectF | None:
        """Where the highlight is while it moves; ``None`` when it rests on the current row."""
        return self._pill

    def _place(self, item: QListWidgetItem) -> QRectF:
        rect = QRectF(self.visualItemRect(item))
        return rect.adjusted(MARGIN_X, MARGIN_Y, -MARGIN_X, -MARGIN_Y)

    def _glide(self, item: QListWidgetItem | None, old: QListWidgetItem | None) -> None:
        if self._run is not None:
            self._run.stop()  # deletes itself
        if item is None or old is None or not enabled() or not self.isVisible():
            self._rest()
            return
        start, end = self._pill or self._place(old), self._place(item)

        def step(share: float) -> None:
            top = start.top() + (end.top() - start.top()) * share
            self._pill = QRectF(end.left(), top, end.width(), end.height())
            self.viewport().update()

        step(0.0)
        self._run = animate(self, (0.0, 1.0), SLIDE, step, self._rest)

    def _rest(self) -> None:
        self._pill = self._run = None
        self.viewport().update()

    def paintEvent(self, event: QPaintEvent) -> None:
        if self._pill is not None:
            painter = QPainter(self.viewport())
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(TOKENS["sidebar_active"]))
            painter.drawRoundedRect(self._pill, RADIUS, RADIUS)
            painter.end()
        super().paintEvent(event)
