"""Table model, chart canvas and summary cards."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QResizeEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QBoxLayout,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QSizePolicy,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from baba._numbers import format_cell, format_statistic
from baba.theme import NAVY, TOKENS

_Index = QModelIndex | QPersistentModelIndex


def set_tone(widget: QWidget, tone: str | None) -> None:
    """Set the ``tone`` style property (success, warning, error) and re-apply the style."""
    widget.setProperty("tone", tone or "")
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)


def show_message(parent: QWidget | None, icon: QMessageBox.Icon, title: str, text: str) -> None:
    """A message box that shows ``text`` literally.

    ``QMessageBox`` renders anything that looks like HTML as HTML; messages here can contain
    column names from the user's data, so they are shown as plain text.
    """
    box = QMessageBox(icon, title, text, QMessageBox.StandardButton.Ok, parent)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.exec()


def force_plain_text(root: QWidget) -> None:
    """Show every automatic-format label under ``root`` as plain text.

    A ``QLabel`` renders text that looks like HTML as HTML. Labels here display column
    names, file names and messages derived from the user's data, so none of them should be
    interpreted as markup. Labels that explicitly ask for rich text (the About page links,
    built only from fixed addresses) are left alone.
    """
    for label in root.findChildren(QLabel):
        if label.textFormat() == Qt.TextFormat.AutoText:
            label.setTextFormat(Qt.TextFormat.PlainText)


def status_label(text: str = "") -> QLabel:
    """A status message line; colour it with :func:`set_tone`."""
    label = QLabel(text)
    label.setObjectName("statusText")
    label.setWordWrap(True)
    return label


def _format(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (float, np.floating)):
        return format_cell(value)
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value)


def _is_missing(value: Any) -> bool:
    try:
        return value is None or (not isinstance(value, (list, dict)) and bool(pd.isna(value)))
    except (TypeError, ValueError):
        return False


class DataFrameModel(QAbstractTableModel):
    """Read-only model over a DataFrame. Qt only requests visible cells,
    and callers pass a bounded page, so large datasets are never fully rendered."""

    def __init__(
        self,
        frame: pd.DataFrame | None = None,
        show_index: bool = False,
        highlight_missing: bool = False,
        statistics: bool = False,
    ) -> None:
        super().__init__()
        self._frame = frame if frame is not None else pd.DataFrame()
        self._show_index = show_index
        #: Numbers use :func:`format_statistic` (no scientific notation) instead of the
        #: compact data format.
        self.statistics = statistics
        #: Shade missing cells. On for raw data; off for derived tables, where an
        #: empty cell (e.g. "mean" of a text column) is not a missing value.
        self.highlight_missing = highlight_missing
        self._missing_color = QColor(TOKENS["missing_cell"])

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
            text = (
                format_statistic(value)
                if self.statistics and not _is_missing(value)
                else _format(value)
            )
            if role == Qt.ItemDataRole.ToolTipRole and not text and _is_missing(value):
                return "Missing value"
            return text if role == Qt.ItemDataRole.DisplayRole else (text[:500] or None)
        if role == Qt.ItemDataRole.BackgroundRole and self.highlight_missing and _is_missing(value):
            return self._missing_color
        if role == Qt.ItemDataRole.TextAlignmentRole and isinstance(
            value, (int, float, np.integer, np.floating)
        ):
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return None

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if role not in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return None
        if role == Qt.ItemDataRole.ToolTipRole and orientation != Qt.Orientation.Horizontal:
            return None
        if orientation == Qt.Orientation.Horizontal:
            name = str(self._frame.columns[section])
            if role == Qt.ItemDataRole.ToolTipRole:
                return f"{name} ({self._frame.dtypes.iloc[section]})"
            return name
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


def set_frame(
    view: QTableView,
    frame: pd.DataFrame,
    show_index: bool = False,
    highlight_missing: bool = False,
    statistics: bool = False,
) -> None:
    """Show ``frame`` in ``view`` (creating a model if needed) and size the columns.

    ``statistics=True`` shows numbers with :func:`format_statistic`.
    """
    model = view.model()
    if not isinstance(model, DataFrameModel):
        model = DataFrameModel(frame, show_index, highlight_missing, statistics)
        view.setModel(model)
    else:
        model.highlight_missing = highlight_missing
        model.statistics = statistics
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

    def _drop_canvas(self) -> None:
        if self._canvas is not None:
            self._layout.removeWidget(self._canvas)
            # hidden at once: deleteLater alone leaves the old chart painted until the
            # event loop gets to it, so two charts could show on top of each other
            self._canvas.hide()
            self._canvas.deleteLater()
            self._canvas = None

    def set_figure(self, figure: Figure) -> None:
        self._drop_canvas()
        self._canvas = FigureCanvasQTAgg(figure)
        self._canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._layout.addWidget(self._canvas)
        self._canvas.draw_idle()

    def clear(self) -> None:
        self._drop_canvas()


class SummaryCard(QFrame):
    """A compact tile: the name on the left and the value on the right, on one line.

    When the tile is too narrow for both on one line (a small window), the name goes above
    the value instead, so neither is cut off.
    """

    def __init__(self, title: str, value: str = "-", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self._layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        layout = self._layout
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 3)
        shadow_color = QColor(NAVY)
        shadow_color.setAlpha(22)
        shadow.setColor(shadow_color)
        self.setGraphicsEffect(shadow)
        self.value_label = QLabel(value)
        self.value_label.setObjectName("cardValue")
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("cardTitle")
        self.title_label.setWordWrap(True)  # wraps rather than clips in a narrow window
        layout.addWidget(self.title_label, 1, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.value_label, 0, Qt.AlignmentFlag.AlignVCenter)
        self._one_line_value_font = QFont(self.value_label.font())

    @property
    def one_line(self) -> bool:
        """Whether the name and value are side by side (``False``: name above value)."""
        return self._layout.direction() == QBoxLayout.Direction.LeftToRight

    def _one_line_width(self) -> int:
        """Width needed to show the name and the value side by side without clipping.

        Always measured with the one-line value font (stacked tiles use a smaller one),
        so the tile does not flip back and forth between the two arrangements.
        """
        for label in (self.title_label, self.value_label):
            label.ensurePolished()  # stylesheet fonts apply only after polishing
        if self.one_line:
            self._one_line_value_font = QFont(self.value_label.font())
        title = self.title_label.fontMetrics().horizontalAdvance(self.title_label.text())
        value = QFontMetrics(self._one_line_value_font).horizontalAdvance(self.value_label.text())
        # margins and spacing of the one-line arrangement (see _arrange)
        return title + value + 16 + 16 + 12 + 4

    def _arrange(self) -> None:
        one_line = self.width() >= self._one_line_width()
        if one_line == self.one_line:
            return
        self._layout.setDirection(
            QBoxLayout.Direction.LeftToRight if one_line else QBoxLayout.Direction.TopToBottom
        )
        # Stacked tiles use tighter margins and a smaller value (style.qss), so they stay
        # about as short as one-line tiles.
        if one_line:
            self._layout.setContentsMargins(16, 12, 16, 12)
            self._layout.setSpacing(12)
        else:
            self._layout.setContentsMargins(14, 5, 14, 5)
            self._layout.setSpacing(0)
        side = Qt.AlignmentFlag.AlignRight if one_line else Qt.AlignmentFlag.AlignLeft
        self.value_label.setAlignment(side | Qt.AlignmentFlag.AlignVCenter)
        set_tone(self.value_label, None if one_line else "stacked")

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._arrange()

    def set_value(self, value: str) -> None:
        self.value_label.setText(value)
        self._arrange()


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
            self.cards[title] = card
            grid.addWidget(card, i // columns, i % columns)

    def set_values(self, values: dict[str, Any]) -> None:
        for title, value in values.items():
            if title in self.cards:
                self.cards[title].set_value(str(value))

    def set_warning(self, title: str, warning: bool) -> None:
        """Mark a card for attention (burnt-orange top edge)."""
        if title in self.cards:
            set_tone(self.cards[title], "warning" if warning else None)


def section_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("sectionLabel")
    return label
