"""Table model, chart canvas and summary cards."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHeaderView,
    QLabel,
    QSizePolicy,
    QTableView,
    QVBoxLayout,
    QWidget,
)

_Index = QModelIndex | QPersistentModelIndex


def _format(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        if math.isnan(value):
            return ""
        return f"{value:.6g}"
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value)


class DataFrameModel(QAbstractTableModel):
    """Read-only model over a DataFrame. Qt only requests visible cells,
    and callers pass a bounded page, so large datasets are never fully rendered."""

    def __init__(self, frame: pd.DataFrame | None = None, show_index: bool = False) -> None:
        super().__init__()
        self._frame = frame if frame is not None else pd.DataFrame()
        self._show_index = show_index
        self._missing_color = QColor("#fdeef0")

    def set_frame(self, frame: pd.DataFrame) -> None:
        self.beginResetModel()
        self._frame = frame
        self.endResetModel()

    @property
    def frame(self) -> pd.DataFrame:
        return self._frame

    def rowCount(self, parent: _Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._frame)

    def columnCount(self, parent: _Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else self._frame.shape[1]

    def data(self, index: _Index, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        value = self._frame.iat[index.row(), index.column()]
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            text = _format(value)
            return text if role == Qt.ItemDataRole.DisplayRole else (text[:500] or None)
        if role == Qt.ItemDataRole.BackgroundRole:
            try:
                if value is None or (not isinstance(value, (list, dict)) and pd.isna(value)):
                    return self._missing_color
            except (TypeError, ValueError):
                return None
        return None

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            return str(self._frame.columns[section])
        return str(self._frame.index[section]) if self._show_index else str(section + 1)


def make_table_view(model: QAbstractTableModel | None = None, stretch: bool = False) -> QTableView:
    view = QTableView()
    view.setAlternatingRowColors(True)
    view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    view.verticalHeader().setDefaultSectionSize(32)
    view.horizontalHeader().setHighlightSections(False)
    if stretch:
        view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    else:
        view.horizontalHeader().setStretchLastSection(True)
    view.setWordWrap(False)
    if model is not None:
        view.setModel(model)
    return view


def set_frame(view: QTableView, frame: pd.DataFrame, show_index: bool = False) -> None:
    """Show ``frame`` in ``view`` (creating a model if needed) and size the columns."""
    model = view.model()
    if not isinstance(model, DataFrameModel):
        model = DataFrameModel(frame, show_index)
        view.setModel(model)
    else:
        model.set_frame(frame)
    view.resizeColumnsToContents()
    header = view.horizontalHeader()
    for col in range(model.columnCount()):
        if header.sectionSize(col) > 360:
            header.resizeSection(col, 360)


class FigureWidget(QWidget):
    """Hosts one matplotlib Figure and can swap it."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("chartCard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(10, 10, 10, 10)
        self._canvas: FigureCanvasQTAgg | None = None
        self.setMinimumHeight(260)

    def set_figure(self, figure: Figure) -> None:
        if self._canvas is not None:
            self._layout.removeWidget(self._canvas)
            self._canvas.deleteLater()
        self._canvas = FigureCanvasQTAgg(figure)
        self._canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._layout.addWidget(self._canvas)
        self._canvas.draw_idle()

    def clear(self) -> None:
        if self._canvas is not None:
            self._layout.removeWidget(self._canvas)
            self._canvas.deleteLater()
            self._canvas = None


class SummaryCard(QFrame):
    def __init__(self, title: str, value: str = "-", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(2)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 3)
        shadow.setColor(QColor(16, 70, 110, 28))
        self.setGraphicsEffect(shadow)
        self.value_label = QLabel(value)
        self.value_label.setObjectName("cardValue")
        self.title_label = QLabel(title)
        self.title_label.setObjectName("cardTitle")
        layout.addWidget(self.value_label)
        layout.addWidget(self.title_label)

    def set_value(self, value: str) -> None:
        self.value_label.setText(value)


class CardGrid(QWidget):
    """A grid of :class:`SummaryCard` keyed by title."""

    def __init__(self, titles: list[str], columns: int = 4, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(14)
        self.cards: dict[str, SummaryCard] = {}
        for i, title in enumerate(titles):
            card = SummaryCard(title)
            card.setProperty("tone", str(i % 4))
            self.cards[title] = card
            grid.addWidget(card, i // columns, i % columns)

    def set_values(self, values: dict[str, Any]) -> None:
        for title, value in values.items():
            if title in self.cards:
                self.cards[title].set_value(str(value))


def section_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("sectionLabel")
    return label
