"""Data explorer: paged table with search, filters, sorting and column profiles."""

from __future__ import annotations

from typing import Any

import pandas as pd
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QAction, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from baba.dataset import FILTER_OPERATORS, RowFilter, page
from baba.gui.pages.base import Page
from baba.gui.pages.eda import column_detail_html
from baba.gui.state import AppState
from baba.gui.widgets import hint_label, make_table_view, set_frame
from baba.gui.widgets.common import DataFrameModel

ALL_COLUMNS = "All columns"
SHOWN_COLUMNS = "Ticked columns only"
#: Width range of the column checklist: wide enough for "name  [type, dtype]", and no
#: wider, so the data table gets the rest of the page.
COLUMN_LIST_MIN_WIDTH = 170
COLUMN_LIST_MAX_WIDTH = 300
#: Distinct values listed in a column profile.
MAX_VALUES = 1000


class ExplorerPage(Page):
    title = "Data explorer"
    nav_title = "Explorer"
    nav_icon = "nav-explorer.svg"
    subtitle = (
        "Browse, search, filter and sort the working data, one page at a time. The data is not "
        "changed. Missing values are shaded."
    )

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.view_frame = pd.DataFrame()
        self.page_number: int = 0
        self.filters: list[RowFilter] = []
        self.sort_by: str | None = None
        self.ascending = True
        self.profiled = ""
        self.layout_.addLayout(self._search_row())
        self.layout_.addLayout(self._filter_row())
        self.state_row = QHBoxLayout()
        self.view_state = hint_label()
        self.state_row.setSpacing(6)
        self.state_row.addWidget(self.view_state)
        self.filter_buttons: list[QPushButton] = []
        self.state_row.addStretch(1)
        self.layout_.addLayout(self.state_row)
        self.view_state.hide()

        self.splitter = splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(6)  # a narrow gutter between the checklist and the table
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        self.columns_heading = QLabel("Columns (uncheck to hide)")
        left_layout.addWidget(self.columns_heading)
        self.column_list = QListWidget()
        self.column_list.itemChanged.connect(self._toggle_column)
        self.column_list.currentItemChanged.connect(self._column_selected)
        self.column_list.itemDoubleClicked.connect(
            lambda item: self.show_profile(item.data(Qt.ItemDataRole.UserRole))
        )
        self.column_list.setToolTip("Double-click a column for its profile and values")
        left_layout.addWidget(self.column_list, 1)
        # Below the list: shows checked when every column is shown, partly checked when
        # only some are; clicking it shows every column (or hides all when all are shown).
        self.select_all = QCheckBox("Select all")
        self.select_all.setTristate(True)
        self.select_all.setToolTip("Show every column")
        self.select_all.clicked.connect(self._select_all_clicked)
        left_layout.addWidget(self.select_all)
        left.setMinimumWidth(COLUMN_LIST_MIN_WIDTH)
        splitter.addWidget(left)

        right = QSplitter(Qt.Orientation.Vertical)
        right.setChildrenCollapsible(False)
        self.table = make_table_view()
        # Single cells can be selected here, so they can be copied (whole rows: row header).
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._table_menu)
        header = self.table.horizontalHeader()
        header.setSectionsClickable(True)
        header.sectionClicked.connect(self._header_clicked)
        copy = QShortcut(QKeySequence(QKeySequence.StandardKey.Copy), self.table)
        copy.setContext(Qt.ShortcutContext.WidgetShortcut)
        copy.activated.connect(self.copy_cells)
        right.addWidget(self.table)
        right.addWidget(self._profile_panel())
        right.setStretchFactor(0, 3)
        right.setStretchFactor(1, 2)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setCollapsible(0, False)
        self.layout_.addWidget(splitter, 1)
        self.layout_.addLayout(self._pager_row())

    # -- construction ---------------------------------------------------------
    def _search_row(self) -> QHBoxLayout:
        controls = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search values (case-insensitive)…")
        self.search.returnPressed.connect(self.apply_search)
        self.search_column = QComboBox()
        self.search_column.setProperty("variant", "skySubtle")
        self.search_button = QPushButton("Search")
        self.search_button.clicked.connect(self.apply_search)
        self.clear_button = QPushButton("Clear")
        self.clear_button.setToolTip("Remove the search, the filters and the sorting")
        self.clear_button.clicked.connect(self.clear_search)
        controls.addWidget(self.search, 2)
        controls.addWidget(self.search_column, 1)
        controls.addWidget(self.search_button)
        controls.addWidget(self.clear_button)
        return controls

    def _filter_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        self.filter_column = QComboBox()
        self.filter_operator = QComboBox()
        self.filter_operator.addItems(list(FILTER_OPERATORS))
        self.filter_value = QLineEdit()
        self.filter_operator.currentTextChanged.connect(
            lambda name: self.filter_value.setEnabled(FILTER_OPERATORS.get(name, True))
        )
        for combo in (self.filter_column, self.filter_operator):
            combo.setProperty("variant", "skySubtle")
        self.filter_value.setPlaceholderText("Value")
        self.filter_value.returnPressed.connect(self.add_filter)
        self.filter_button = QPushButton("Add filter")
        self.filter_button.clicked.connect(self.add_filter)
        self.profile_button = QPushButton("Column profile")
        self.profile_button.setCheckable(True)
        self.profile_button.setToolTip("Statistics and distinct values of the selected column")
        self.profile_button.clicked.connect(self._profile_toggled)
        label = QLabel("Filter")
        label.setBuddy(self.filter_column)
        row.addWidget(label)
        row.addWidget(self.filter_column, 2)
        row.addWidget(self.filter_operator, 1)
        row.addWidget(self.filter_value, 2)
        row.addWidget(self.filter_button)
        row.addWidget(self.profile_button)
        return row

    def _profile_panel(self) -> QWidget:
        self.profile_panel = QSplitter()
        self.profile_panel.setChildrenCollapsible(False)
        self.profile_text = QTextEdit()
        self.profile_text.setReadOnly(True)
        self.profile_text.document().setDocumentMargin(10)
        self.values_table = make_table_view()
        self.values_table.setToolTip("Double-click a value to show only its rows")
        self.values_table.doubleClicked.connect(
            lambda index: self._filter_value_row(index.row(), exclude=False)
        )
        self.profile_panel.addWidget(self.profile_text)
        self.profile_panel.addWidget(self.values_table)
        self.profile_panel.setMinimumHeight(170)
        self.profile_panel.hide()
        return self.profile_panel

    def _pager_row(self) -> QHBoxLayout:
        pager = QHBoxLayout()
        self.prev_button = QPushButton("◀ Previous")
        self.next_button = QPushButton("Next ▶")
        self.prev_button.clicked.connect(lambda: self.go(self.page_number - 1))
        self.next_button.clicked.connect(lambda: self.go(self.page_number + 1))
        self.page_size = QSpinBox()
        self.page_size.setRange(50, 5000)
        self.page_size.setSingleStep(50)
        self.page_size.setValue(200)
        self.page_size.setSuffix(" rows/page")
        self.page_size.valueChanged.connect(lambda _: self.go(0))
        self.page_box = QSpinBox()
        self.page_box.setPrefix("Page ")
        self.page_box.setRange(1, 1)
        self.page_box.setKeyboardTracking(False)
        self.page_box.setToolTip("Go to a page")
        self.page_box.valueChanged.connect(lambda number: self.go(number - 1))
        self.page_label = QLabel()
        pager.addWidget(self.prev_button)
        pager.addWidget(self.next_button)
        pager.addWidget(self.page_box)
        pager.addWidget(self.page_size)
        pager.addStretch(1)
        pager.addWidget(self.page_label)
        return pager

    # -- data -------------------------------------------------------------------
    def refresh(self) -> None:
        engine = self.engine
        types = engine.column_types()
        self.column_list.blockSignals(True)
        self.column_list.clear()
        for name in engine.columns:
            info = types[name]
            item = QListWidgetItem(f"{name}  [{info.semantic_type}, {info.storage_dtype}]")
            item.setData(Qt.ItemDataRole.UserRole, name)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self.column_list.addItem(item)
        self.column_list.blockSignals(False)
        self._sync_select_all()
        self._fit_column_list()
        self.search_column.clear()
        self.search_column.addItem(ALL_COLUMNS, "all")
        self.search_column.addItem(SHOWN_COLUMNS, "shown")
        self.filter_column.clear()
        for name in engine.columns:
            self.search_column.addItem(name, "column")
            self.filter_column.addItem(name)
        self.search.clear()
        self.filters = []
        self.sort_by = None
        self.profile_panel.hide()
        self.profile_button.setChecked(False)
        self._set_view(engine.query_rows())

    def _on_dataset_loaded(self) -> None:
        super()._on_dataset_loaded()
        if self.state.engine is None:  # closed: its rows are not kept in memory
            self.view_frame = pd.DataFrame()
            set_frame(self.table, self.view_frame)

    def shown_columns(self) -> list[str]:
        return [
            self.column_list.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(self.column_list.count())
            if self.column_list.item(i).checkState() == Qt.CheckState.Checked
        ]

    def _search_columns(self) -> list[str] | None:
        scope = self.search_column.currentData()
        if scope == "shown":
            return self.shown_columns()
        return [self.search_column.currentText()] if scope == "column" else None

    def apply_search(self) -> None:
        """Recompute the view from the search text, the filters and the sorting."""
        if self.state.engine is None:
            return
        engine = self.engine
        text, columns = self.search.text().strip(), self._search_columns()
        filters, sort_by, ascending = list(self.filters), self.sort_by, self.ascending
        self.state.run(
            "Updating the view",
            lambda: engine.query_rows(
                search=text, columns=columns, filters=filters, sort_by=sort_by, ascending=ascending
            ),
            self._set_view,
        )

    def clear_search(self) -> None:
        """Clear the search, the filters and the sorting, and search all columns again.

        The column checklist (which columns are shown) and the data are not changed.
        """
        self.search.clear()
        self.filters = []
        self.sort_by = None
        if self.search_column.count():
            self.search_column.setCurrentIndex(0)  # ALL_COLUMNS
        if self.state.engine is not None:
            self._set_view(self.engine.query_rows())

    def _set_view(self, frame: Any) -> None:
        self.view_frame = frame
        self._describe_view()
        self.go(0)

    def _describe_view(self) -> None:
        parts: list[str] = []
        if self.search.text().strip():
            parts.insert(0, f"search “{self.search.text().strip()}”")
        if self.sort_by is not None:
            direction = "ascending" if self.ascending else "descending"
            parts.append(f"sorted by {self.sort_by} ({direction})")
        self._show_filters()
        self.view_state.setText(
            "Showing: " + "  •  ".join(parts) if parts else "Showing:" if self.filters else ""
        )
        self.view_state.setVisible(bool(parts or self.filters))
        header = self.table.horizontalHeader()
        columns = list(self.view_frame.columns)
        if self.sort_by in columns:
            header.setSortIndicator(
                columns.index(self.sort_by),
                Qt.SortOrder.AscendingOrder if self.ascending else Qt.SortOrder.DescendingOrder,
            )
        header.setSortIndicatorShown(self.sort_by in columns)

    # -- filters and sorting ------------------------------------------------------
    def _show_filters(self) -> None:
        """One small button per filter, which removes that filter."""
        for button in self.filter_buttons:
            self.state_row.removeWidget(button)
            button.deleteLater()
        self.filter_buttons = []
        for number, item in enumerate(self.filters):
            text = item.describe()
            short = text if len(text) <= 38 else text[:37] + "…"
            button = QPushButton(f"{short}  ✕".replace("&", "&&"))
            button.setObjectName("chip")
            button.setToolTip(f"Remove this filter: {text}")
            button.setAccessibleName(f"Remove filter {text}")
            button.clicked.connect(lambda _c=False, f=item: self.remove_filter(f))
            self.state_row.insertWidget(number + 1, button)
            self.filter_buttons.append(button)

    def remove_filter(self, item: RowFilter) -> None:
        """Take one filter away; the others, the search and the sorting stay."""
        if self.state.engine is None or self.state.tasks.busy:
            self.state.message.emit("Please wait for the current task to finish.")
            return
        self.filters = [f for f in self.filters if f != item]
        self.apply_search()

    def add_filter(self) -> None:
        operator = self.filter_operator.currentText()
        value = self.filter_value.text()
        if FILTER_OPERATORS[operator] and not value.strip():
            self.state.message.emit("Enter a value for the filter.")
            self.filter_value.setFocus()
            return
        self.set_filter(RowFilter(self.filter_column.currentText(), operator, value))
        self.filter_value.clear()

    def set_filter(self, item: RowFilter) -> None:
        """Add a filter; it narrows the rows further. A failing filter is not kept."""
        if self.state.engine is None or item in self.filters:
            return
        engine = self.engine
        self.filters.append(item)
        text, columns = self.search.text().strip(), self._search_columns()
        filters, sort_by, ascending = list(self.filters), self.sort_by, self.ascending

        def failed(message: str) -> None:
            self.filters = [f for f in self.filters if f != item]
            self.state.error.emit(message)

        started = self.state.run(
            "Filtering",
            lambda: engine.query_rows(
                search=text, columns=columns, filters=filters, sort_by=sort_by, ascending=ascending
            ),
            self._set_view,
            failed,
        )
        if not started:
            self.filters.remove(item)

    def _header_clicked(self, section: int) -> None:
        """Sort by a column: ascending, then descending, then the original order."""
        name = str(self.view_frame.columns[section])
        if self.sort_by != name:
            self.sort(name, ascending=True)
        elif self.ascending:
            self.sort(name, ascending=False)
        else:
            self.sort(None)

    def sort(self, column: str | None, *, ascending: bool = True) -> None:
        self.sort_by, self.ascending = column, ascending
        self.apply_search()

    # -- paging -----------------------------------------------------------------
    @property
    def page_count(self) -> int:
        size = self.page_size.value()
        return max(1, -(-len(self.view_frame) // size))

    def go(self, number: int) -> None:
        number = min(max(number, 0), self.page_count - 1)
        self.page_number = number
        size = self.page_size.value()
        set_frame(
            self.table,
            page(self.view_frame, number, size),
            show_index=True,
            highlight_missing=True,
        )
        self._apply_hidden()
        total = len(self.view_frame)
        start = number * size + 1 if total else 0
        end = min((number + 1) * size, total)
        self.page_label.setText(
            f"Rows {start:,}–{end:,} of {total:,}  (page {number + 1} of {self.page_count})"
        )
        self.page_box.blockSignals(True)
        self.page_box.setRange(1, self.page_count)
        self.page_box.setValue(number + 1)
        self.page_box.blockSignals(False)
        self.page_box.setEnabled(self.page_count > 1)
        self.prev_button.setEnabled(number > 0)
        self.next_button.setEnabled(number < self.page_count - 1)

    # -- copy ---------------------------------------------------------------------
    def _cell_text(self, row: int, column: int) -> str:
        model = self.table.model()
        value = model.data(model.index(row, column))
        return "" if value is None else str(value).replace("\t", " ").replace("\n", " ")

    def copy_cells(self) -> None:
        """Copy the selected cells as tab-separated text (hidden columns are left out)."""
        cells = {
            (i.row(), i.column())
            for i in self.table.selectedIndexes()
            if not self.table.isColumnHidden(i.column())
        }
        if not cells:
            return
        rows, columns = sorted({r for r, _ in cells}), sorted({c for _, c in cells})
        lines = [
            "\t".join(self._cell_text(r, c) if (r, c) in cells else "" for c in columns)
            for r in rows
        ]
        QGuiApplication.clipboard().setText("\n".join(lines))
        self.state.message.emit(f"Copied {len(cells):,} cell(s)")

    def copy_rows(self) -> None:
        """Copy the rows of the selected cells, with the column names on top."""
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        columns = [
            c for c in range(self.table.model().columnCount()) if not self.table.isColumnHidden(c)
        ]
        if not rows or not columns:
            return
        names = [str(self.view_frame.columns[c]) for c in columns]
        lines = ["\t".join(names)]
        lines += ["\t".join(self._cell_text(r, c) for c in columns) for r in rows]
        QGuiApplication.clipboard().setText("\n".join(lines))
        self.state.message.emit(f"Copied {len(rows):,} row(s)")

    def _table_menu(self, position: QPoint) -> None:
        index = self.table.indexAt(position)
        if not index.isValid():
            return
        name = str(self.view_frame.columns[index.column()])
        value = self._cell_value(index.row(), index.column())
        menu = QMenu(self)
        actions = [
            ("Copy selected cells", self.copy_cells),
            ("Copy selected rows with column names", self.copy_rows),
            ("Show only rows with this value", lambda: self._filter_cell(name, value, False)),
            ("Hide rows with this value", lambda: self._filter_cell(name, value, True)),
            ("Sort ascending", lambda: self.sort(name)),
            ("Sort descending", lambda: self.sort(name, ascending=False)),
            ("Column profile", lambda: self.show_profile(name)),
        ]
        for i, (text, handler) in enumerate(actions):
            if i in (2, 4, 6):
                menu.addSeparator()
            action = QAction(text, menu)
            action.triggered.connect(lambda _c=False, h=handler: h())
            menu.addAction(action)
        menu.exec(self.table.viewport().mapToGlobal(position))

    def _cell_value(self, row: int, column: int) -> Any:
        model = self.table.model()
        assert isinstance(model, DataFrameModel)
        return model.frame.iat[row, column]

    def _filter_cell(self, column: str, value: Any, exclude: bool) -> None:
        if value is None or pd.isna(value):
            operator, text = ("is not missing" if exclude else "is missing"), ""
        else:
            # repr() keeps every digit of a float, str() is what other values compare as
            text = repr(float(value)) if isinstance(value, float) else str(value)
            operator = "is not exactly" if exclude else "is exactly"
        self.set_filter(RowFilter(column, operator, text))

    # -- column profile -------------------------------------------------------------
    def _column_selected(self, item: QListWidgetItem | None, _old: object = None) -> None:
        if item is not None and self.profile_panel.isVisible():
            self.show_profile(item.data(Qt.ItemDataRole.UserRole))

    def _profile_toggled(self, on: bool) -> None:
        if not on:
            self.profile_panel.hide()
            return
        item = self.column_list.currentItem() or self.column_list.item(0)
        if item is not None:
            self.show_profile(item.data(Qt.ItemDataRole.UserRole))

    def show_profile(self, name: str) -> None:
        """Statistics and distinct values of a column below the table."""
        if self.state.engine is None:
            return
        engine = self.engine

        def show(result: Any) -> None:
            details, counts = result
            self.profiled = name
            self.profile_text.setHtml(column_detail_html(details))
            set_frame(self.values_table, counts, statistics=False)
            self.profile_panel.show()
            self.profile_button.setChecked(True)

        started = self.state.run(
            "Profiling the column",
            lambda: (
                engine.profile()[name].to_dict(),
                engine.value_counts(name, limit=MAX_VALUES),
            ),
            show,
        )
        if not started:
            self.profile_button.setChecked(self.profile_panel.isVisible())

    def _filter_value_row(self, row: int, exclude: bool) -> None:
        model = self.values_table.model()
        if isinstance(model, DataFrameModel):
            self._filter_cell(self.profiled, model.frame.iat[row, 0], exclude)

    def open_target(self, target: dict[str, Any]) -> None:
        if "column" in target:
            self.show_profile(str(target["column"]))
        if "filter" in target:
            self.set_filter(target["filter"])

    # -- column checklist ---------------------------------------------------------------
    def _apply_hidden(self) -> None:
        positions = {name: i for i, name in enumerate(self.view_frame.columns)}
        for i in range(self.column_list.count()):
            item = self.column_list.item(i)
            position = positions.get(item.data(Qt.ItemDataRole.UserRole))
            hidden = item.checkState() != Qt.CheckState.Checked
            if position is not None and self.table.isColumnHidden(position) != hidden:
                self.table.setColumnHidden(position, hidden)

    def _toggle_column(self, _item: QListWidgetItem) -> None:
        self._apply_hidden()
        self._sync_select_all()

    def _sync_select_all(self) -> None:
        """Mirror the checklist in the "Select all" box: all, some or none checked."""
        total, checked = self.column_list.count(), len(self.shown_columns())
        if total and checked == total:
            state = Qt.CheckState.Checked
        elif checked:
            state = Qt.CheckState.PartiallyChecked
        else:
            state = Qt.CheckState.Unchecked
        self.select_all.blockSignals(True)
        self.select_all.setCheckState(state)
        self.select_all.blockSignals(False)
        self.select_all.setEnabled(total > 0)

    def _select_all_clicked(self) -> None:
        total = self.column_list.count()
        target = (
            Qt.CheckState.Unchecked
            if total and len(self.shown_columns()) == total
            else Qt.CheckState.Checked
        )
        self.column_list.blockSignals(True)
        for i in range(total):
            self.column_list.item(i).setCheckState(target)
        self.column_list.blockSignals(False)
        self._apply_hidden()
        self._sync_select_all()

    def _fit_column_list(self) -> None:
        """Size the checklist to its longest entry so the table gets the remaining width."""
        frame = 2 * self.column_list.frameWidth()
        padding = 12  # item padding (the hint already includes the check box)
        scrollbar = self.column_list.verticalScrollBar().sizeHint().width()
        content = max(
            self.column_list.sizeHintForColumn(0) + padding + scrollbar + frame,
            self.columns_heading.sizeHint().width(),
            self.select_all.sizeHint().width(),
        )
        width = min(max(content, COLUMN_LIST_MIN_WIDTH), COLUMN_LIST_MAX_WIDTH)
        total = sum(self.splitter.sizes()) or self.splitter.width()
        self.splitter.setSizes([width, max(total - width, 1)])
