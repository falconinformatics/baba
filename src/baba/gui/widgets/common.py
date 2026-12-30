"""Table model, status labels and summary cards."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd
from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QPersistentModelIndex,
    QPoint,
    QRect,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPaintEvent, QResizeEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QBoxLayout,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHeaderView,
    QLabel,
    QLayout,
    QLayoutItem,
    QMessageBox,
    QStackedWidget,
    QTableView,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from baba._numbers import format_cell, format_statistic
from baba.gui.widgets import motion
from baba.theme import TOKENS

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


def confirm(parent: QWidget | None, title: str, text: str, action: str) -> bool:
    """Ask before a step that cannot simply be repeated; Cancel is the default.

    Shown as plain text, because ``text`` can contain column or file names.
    """
    box = QMessageBox(
        QMessageBox.Icon.Question, title, text, QMessageBox.StandardButton.Cancel, parent
    )
    box.setTextFormat(Qt.TextFormat.PlainText)
    accept = box.addButton(action, QMessageBox.ButtonRole.AcceptRole)
    box.setDefaultButton(QMessageBox.StandardButton.Cancel)
    box.exec()
    return box.clickedButton() is accept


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


class _Message(QLabel):
    """A line of text that takes no room while it has nothing to say."""

    def __init__(self, text: str = "") -> None:
        super().__init__(text)
        if not text:
            self.hide()

    def setText(self, text: str) -> None:
        super().setText(text)
        self.setVisible(bool(text) and self.parentWidget() is not None)


def status_label(text: str = "") -> QLabel:
    """A status message line; colour it with :func:`set_tone`."""
    label = _Message(text)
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


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool)


#: Headings of Baba's own tables that are abbreviations.
_ABBREVIATIONS = {"iqr": "IQR", "id": "ID", "r": "r", "n": "n", "vif": "VIF"}


#: Headings that say more than the column name of the Python API.
_HEADINGS = {
    "dtype": "Stored as",
    "non_null": "Present",
    "missing_percent": "Missing %",
    "semantic_type": "Type",
    "column_a": "First column",
    "column_b": "Second column",
}


def heading(name: str) -> str:
    """A column name of one of Baba's own tables as a heading: ``rows_before`` becomes
    ``Rows before``. Never used for the columns of the user's data."""
    if name in _HEADINGS:
        return _HEADINGS[name]
    words = name.replace("_", " ").split()
    if not words:
        return name
    first = words[0]
    words[0] = _ABBREVIATIONS.get(first, first[:1].upper() + first[1:])
    return " ".join(words)


#: What the short names in Baba's own tables mean (shown when the mouse rests on a heading).
HEADING_HELP = {
    "std": "Standard deviation: the usual distance from the mean",
    "cv": "Coefficient of variation: standard deviation divided by the mean",
    "q1": "Lower quartile: a quarter of the values are smaller",
    "q3": "Upper quartile: a quarter of the values are larger",
    "iqr": "Interquartile range: the width of the middle half (Q3 - Q1)",
    "skewness": "0 is symmetrical; above 0 the long tail is on the right",
    "kurtosis": "0 is like a normal distribution; above 0 there are more extreme values",
    "distinct": "How many different values occur",
    "unique values": "How many different values occur",
    "unique": "Values that occur exactly once",
    "mode": "The most frequent value",
    "imbalance (max/min)": "Records in the largest category for one in the smallest",
    "evenness (0-1)": "1: all categories are equally frequent",
    "cardinality_%": "Different values per 100 values",
    "r": "Strength of the relation, from -1 to 1",
    "variance": "The squared standard deviation",
    **{
        f"p{n}": f"{n}% of the values are at most this large"
        for n in (1, 5, 10, 25, 75, 90, 95, 99)
    },
}


#: Cells looked at when the columns of a table are fitted to their content.
MAX_MEASURED_CELLS = 6000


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
        self._arrays: dict[int, Any] = {}
        self._dates: set[int] = set()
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
        self._arrays = {}
        self._dates = set()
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
        column = index.column()
        array = self._arrays.get(column)
        if array is None:  # asking the column's array is much faster than DataFrame.iat
            values = self._frame.iloc[:, column]
            array = self._arrays[column] = values.array
            if pd.api.types.is_datetime64_any_dtype(values.dtype):
                present = values.dropna()
                if bool((present == present.dt.normalize()).all()):
                    self._dates.add(column)  # dates without a time: "00:00:00" says nothing
        value = array[index.row()]
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            if self.statistics and not _is_missing(value):
                text = format_statistic(value)
            elif not self.highlight_missing and self._frame.columns[column] == "timestamp":
                text = _short_time(value)
            elif column in self._dates and not _is_missing(value):
                text = str(value.date())
            else:
                text = _format(value)
            if role == Qt.ItemDataRole.ToolTipRole and not text and _is_missing(value):
                return "Missing value"
            return text if role == Qt.ItemDataRole.DisplayRole else (text[:500] or None)
        if role == Qt.ItemDataRole.BackgroundRole and self.highlight_missing and _is_missing(value):
            return self._missing_color
        if role == Qt.ItemDataRole.TextAlignmentRole and _is_number(value):
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return None

    def is_numeric(self, column: int) -> bool:
        """Whether the cells of ``column`` are numbers, judged by its first values."""
        head = self._frame.iloc[:20, column]
        values = [value for value in head if not _is_missing(value)]
        if not values:
            return bool(pd.api.types.is_float_dtype(head.dtype))
        return all(_is_number(value) for value in values)

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ) -> Any:
        if role == Qt.ItemDataRole.TextAlignmentRole and orientation == Qt.Orientation.Horizontal:
            # a heading stands above its values: numbers right, text left
            side = (
                Qt.AlignmentFlag.AlignRight
                if self.is_numeric(section)
                else Qt.AlignmentFlag.AlignLeft
            )
            return int(side | Qt.AlignmentFlag.AlignVCenter)
        if role not in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return None
        if role == Qt.ItemDataRole.ToolTipRole and orientation != Qt.Orientation.Horizontal:
            return None
        if orientation == Qt.Orientation.Horizontal:
            name = str(self._frame.columns[section])
            if role == Qt.ItemDataRole.ToolTipRole:
                if not self.highlight_missing and name in HEADING_HELP:
                    return HEADING_HELP[name]
                return f"{name} ({self._frame.dtypes.iloc[section]})"
            return name if self.highlight_missing else heading(name)
        return str(self._frame.index[section]) if self._show_index else str(section + 1)


def _short_time(value: Any) -> str:
    """An ISO time stamp in local time, to the second."""
    try:
        return datetime.fromisoformat(str(value)).astimezone().strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return _format(value)


class TableView(QTableView):
    """A table that says why it is empty instead of showing a blank area.

    Room to spare goes to the text column ``fill`` (``-1``: none), so a short table lines up
    with the rest of the page instead of ending in the middle of it.
    """

    #: Another row was chosen, with the mouse or the keyboard.
    row_changed = Signal(int)

    def __init__(self, empty: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.empty_text = empty
        self.fill = -1
        self.fill_width = 0

    def currentChanged(self, current: _Index, previous: _Index) -> None:
        super().currentChanged(current, previous)
        if current.isValid() and current.row() != previous.row():
            self.row_changed.emit(current.row())

    def fit_fill(self) -> None:
        """Widen the fill column by the room that the other columns leave."""
        if not 0 <= self.fill < self.horizontalHeader().count():
            return
        header = self.horizontalHeader()
        others = header.length() - header.sectionSize(self.fill)
        header.resizeSection(self.fill, max(self.fill_width, self.viewport().width() - others))

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.fit_fill()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        model = self.model()
        if not self.empty_text or (model is not None and model.rowCount()):
            return
        painter = QPainter(self.viewport())
        painter.setPen(QColor(TOKENS["text_secondary"]))
        area = self.viewport().rect().adjusted(24, 24, -24, -24)
        flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
        painter.drawText(area, int(flags), self.empty_text)
        painter.end()


def make_table_view(
    model: QAbstractTableModel | None = None, stretch: bool = False, empty: str = ""
) -> TableView:
    """A read-only table. ``empty`` is shown in the middle while there are no rows."""
    view = TableView(empty)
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


def readable_steps(history: pd.DataFrame) -> pd.DataFrame:
    """Cleaning steps for a table on screen: the operation by its readable name, without the
    technical name and number (the exported cleaning log has both)."""
    if "method" not in history.columns:
        return history
    shown = history.drop(columns=["operation", "operation_id"], errors="ignore")
    return shown.rename(columns={"method": "operation"})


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
    header = view.horizontalHeader()
    # Fitting measures cells: a very wide table is fitted to fewer rows, never fewer than 20
    cells = MAX_MEASURED_CELLS // max(1, model.columnCount())
    header.setResizeContentsPrecision(min(1000, max(20, cells)))
    stretch_last = header.stretchLastSection()
    if model.columnCount() and header.sectionResizeMode(0) != QHeaderView.ResizeMode.Stretch:
        # a stretched number would end up far away from its neighbours
        stretch_last = not model.is_numeric(model.columnCount() - 1)
    # Off while measuring: Qt keeps the measured width of a table that is already on screen
    header.setStretchLastSection(False)
    view.resizeColumnsToContents()
    for col in range(model.columnCount()):
        if header.sectionSize(col) > 360:
            header.resizeSection(col, 360)
    header.setStretchLastSection(stretch_last)
    if isinstance(view, TableView):
        text = [c for c in range(model.columnCount()) if not model.is_numeric(c)]
        spare = not highlight_missing and not header.stretchLastSection() and bool(text)
        view.fill = max(text, key=header.sectionSize) if spare else -1
        view.fill_width = header.sectionSize(view.fill) if spare else 0
        view.fit_fill()


def fit_rows(view: QTableView) -> None:
    """Make a short table exactly as high as its rows. In a low window it gets smaller and
    scrolls, down to its heading and two rows."""
    model = view.model()
    rows = model.rowCount() if model is not None else 0
    row = view.verticalHeader().defaultSectionSize()
    around = view.horizontalHeader().sizeHint().height() + 2 * view.frameWidth()
    view.setMinimumHeight(around + min(rows, 2) * row)
    view.setMaximumHeight(around + rows * row)


class WrappedLabel(QLabel):
    """Text over several lines that is never cut: it reserves the height it needs at its
    current width, which splitters and scroll areas do not ask a plain label for."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWordWrap(True)

    def _fit(self) -> None:
        self.setMinimumHeight(max(0, self.heightForWidth(self.width())))

    def setText(self, text: str) -> None:
        super().setText(text)
        self._fit()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit()


class BoxedCheckBox(QCheckBox):
    """A check box drawn as a coloured box ("accent"): a click anywhere in the box ticks it.

    Qt itself only accepts clicks on the tick and the label, not on the padding around them.
    """

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("accent")

    def hitButton(self, pos: QPoint) -> bool:
        return self.rect().contains(pos)


class SummaryCard(QFrame):
    """A compact tile: the name on the left and the value on the right, on one line.

    When the tile is too narrow for that, the value gets a smaller font; when that is not
    enough (a small window), the name goes above the value, so neither is cut off. The tiles
    of a :class:`CardGrid` always share one arrangement.
    """

    #: Point size of the value in the "compact" and "stacked" arrangements (style.qss).
    COMPACT_POINTS = 11.5

    def __init__(self, title: str, value: str = "-", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self._layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        layout = self._layout
        layout.setContentsMargins(14, 9, 14, 9)
        layout.setSpacing(12)
        self.value_label = QLabel(value)
        self.value_label.setObjectName("cardValue")
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("cardTitle")
        self.title_label.setWordWrap(True)  # wraps rather than clips in a narrow window
        layout.addWidget(self.title_label, 1, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.value_label, 0, Qt.AlignmentFlag.AlignVCenter)
        self._value_font = QFont(self.value_label.font())
        self.arrangement = "full"

    @property
    def one_line(self) -> bool:
        """Whether the name and value are side by side (``False``: name above value)."""
        return self._layout.direction() == QBoxLayout.Direction.LeftToRight

    def _line_width(self, compact: bool) -> int:
        """Width needed to show the name and the value side by side without clipping.

        Measured with the font of that arrangement, not the one on display, so the tile does
        not flip back and forth between two arrangements.
        """
        for label in (self.title_label, self.value_label):
            label.ensurePolished()  # stylesheet fonts apply only after polishing
        if self.arrangement == "full":
            self._value_font = QFont(self.value_label.font())
        font = QFont(self._value_font)
        if compact:
            font.setPointSizeF(min(self.COMPACT_POINTS, font.pointSizeF()))
        title = self.title_label.fontMetrics().horizontalAdvance(self.title_label.text())
        value = QFontMetrics(font).horizontalAdvance(self.value_label.text())
        # margins and spacing of the one-line arrangement (see arrange)
        return title + value + 14 + 14 + 12 + 4

    def _one_line_width(self) -> int:
        """The narrowest tile that still shows the name and the value on one line."""
        return self._line_width(compact=True)

    def fitting(self) -> str:
        """The roomiest arrangement for the current width: full, compact or stacked."""
        if self.width() >= self._line_width(compact=False):
            return "full"
        return "compact" if self.width() >= self._one_line_width() else "stacked"

    def arrange(self, arrangement: str) -> None:
        if arrangement == self.arrangement:
            return
        self.arrangement = arrangement
        one_line = arrangement != "stacked"
        self._layout.setDirection(
            QBoxLayout.Direction.LeftToRight if one_line else QBoxLayout.Direction.TopToBottom
        )
        # Stacked tiles use tighter margins and a smaller value (style.qss), so they stay
        # about as short as one-line tiles.
        if one_line:
            self._layout.setContentsMargins(14, 9, 14, 9)
            self._layout.setSpacing(12)
        else:
            self._layout.setContentsMargins(14, 5, 14, 5)
            self._layout.setSpacing(0)
        side = Qt.AlignmentFlag.AlignRight if one_line else Qt.AlignmentFlag.AlignLeft
        self.value_label.setAlignment(side | Qt.AlignmentFlag.AlignVCenter)
        set_tone(self.value_label, None if arrangement == "full" else arrangement)

    def _arrange(self) -> None:
        grid = self.parentWidget()
        if isinstance(grid, CardGrid):
            grid.arrange()
        else:
            self.arrange(self.fitting())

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
        grid.setSpacing(10)
        self.cards: dict[str, SummaryCard] = {}
        for i, title in enumerate(titles):
            card = SummaryCard(title, parent=self)
            self.cards[title] = card
            grid.addWidget(card, i // columns, i % columns)
            grid.setColumnStretch(i % columns, 1)

    def arrange(self) -> None:
        """Give every tile the same arrangement: the one that fits all of them."""
        order = ["full", "compact", "stacked"]
        cards = list(self.cards.values())
        shared = max((card.fitting() for card in cards), key=order.index)
        for card in cards:
            card.arrange(shared)

    def set_values(self, values: dict[str, Any]) -> None:
        for title, value in values.items():
            if title in self.cards:
                self.cards[title].set_value(str(value))

    def set_warning(self, title: str, warning: bool) -> None:
        """Mark a card for attention (burnt-orange top edge)."""
        if title in self.cards:
            set_tone(self.cards[title], "warning" if warning else None)


def hint_label(text: str = "") -> QLabel:
    """Secondary explanatory text (grey, wrapped, always plain)."""
    label = _Message(text)
    label.setObjectName("hint")
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


def panel(*widgets: QWidget, title: str = "") -> QWidget:
    """A white card holding ``widgets`` from top to bottom."""
    box = QWidget()
    box.setObjectName("panel")
    box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    layout = QVBoxLayout(box)
    layout.setContentsMargins(14, 10, 14, 12)
    layout.setSpacing(8)
    if title:
        layout.addWidget(section_label(title))
    for widget in widgets:
        layout.addWidget(widget)
    return box


def section_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("sectionLabel")
    label.setIndent(0)  # a styled label is indented by default and would not line up
    return label


class WrapLayout(QLayout):
    """Widgets side by side that go on in the next line when the width does not suffice, so a
    row of buttons never keeps a page from getting narrower."""

    def __init__(self, *widgets: QWidget) -> None:
        super().__init__()
        self._items: list[QLayoutItem] = []
        self.setSpacing(8)
        for widget in widgets:
            self.addWidget(widget)

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._place(QRect(0, 0, width, 0), move=False)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._place(rect, move=True)

    def sizeHint(self) -> QSize:
        """Everything in one line."""
        sizes = [item.sizeHint() for item in self._items]
        gaps = self.spacing() * max(0, len(sizes) - 1)
        return QSize(
            sum(s.width() for s in sizes) + gaps, max((s.height() for s in sizes), default=0)
        )

    def minimumSize(self) -> QSize:
        """The largest widget on its own."""
        size = QSize(0, 0)
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _place(self, rect: QRect, *, move: bool) -> int:
        """Arrange the widgets in ``rect`` and return the height they need."""
        x, y, line = rect.x(), rect.y(), 0
        for item in self._items:
            size = item.sizeHint()
            if line and x + size.width() > rect.x() + rect.width():
                x, y, line = rect.x(), y + line + self.spacing(), 0
            if move:
                item.setGeometry(QRect(x, y, size.width(), size.height()))
            x += size.width() + self.spacing()
            line = max(line, size.height())
        return y + line - rect.y()


class PageTabs(QTabWidget):
    """The views of a page. They start at the left edge of the page, like its title, with
    the same spacing everywhere; a view that is a single table needs no page around it."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("pageTabs")
        self.setDocumentMode(True)
        self.tabBar().setDrawBase(False)
        self.tabBar().setExpanding(False)
        self._shown = -1
        self.currentChanged.connect(self._fade)

    def _fade(self, index: int) -> None:
        """The view that was on display fades into the new one."""
        old, self._shown = self.widget(self._shown), index
        area = self.findChild(QStackedWidget)
        if old is not None and area is not None and self.isVisible() and motion.enabled():
            motion.fade_from(area, motion.on_background(old.grab()))

    def add_view(self, view: QWidget, title: str) -> int:
        if not isinstance(view, QAbstractItemView):
            view.setObjectName("tabPage")
            layout = view.layout()
            if layout is not None:
                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(10)
        return self.addTab(view, title)
