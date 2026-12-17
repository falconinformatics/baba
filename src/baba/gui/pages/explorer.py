"""Data explorer: paged table, search and column selection."""

from __future__ import annotations

from typing import Any

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from baba.dataset import page, search_rows
from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets import make_table_view, set_frame

ALL_COLUMNS = "All columns"
#: Width range of the column checklist: wide enough for "name  [type, dtype]", and no
#: wider, so the data table gets the rest of the page.
COLUMN_LIST_MIN_WIDTH = 170
COLUMN_LIST_MAX_WIDTH = 300


class ExplorerPage(Page):
    title = "Data explorer"
    nav_title = "Explorer"
    nav_icon = "nav-explorer.svg"
    subtitle = (
        "Browse, search and filter the working data, one page at a time. Missing values are shaded."
    )

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.view_frame = pd.DataFrame()
        self.page_number: int = 0
        controls = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search values (case-insensitive)…")
        self.search.returnPressed.connect(self.apply_search)
        self.search_column = QComboBox()
        self.search_column.setProperty("variant", "skySubtle")
        self.search_button = QPushButton("Search")
        self.search_button.clicked.connect(self.apply_search)
        self.clear_button = QPushButton("Clear")
        self.clear_button.clicked.connect(self.clear_search)
        controls.addWidget(self.search, 2)
        controls.addWidget(self.search_column, 1)
        controls.addWidget(self.search_button)
        controls.addWidget(self.clear_button)
        self.layout_.addLayout(controls)

        self.splitter = splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(6)  # a narrow gutter between the checklist and the table
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        self.columns_heading = QLabel("Columns (uncheck to hide)")
        left_layout.addWidget(self.columns_heading)
        self.column_list = QListWidget()
        self.column_list.itemChanged.connect(self._toggle_column)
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
        self.table = make_table_view()
        splitter.addWidget(self.table)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setCollapsible(0, False)
        self.layout_.addWidget(splitter, 1)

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
        self.page_label = QLabel()
        pager.addWidget(self.prev_button)
        pager.addWidget(self.next_button)
        pager.addWidget(self.page_size)
        pager.addStretch(1)
        pager.addWidget(self.page_label)
        self.layout_.addLayout(pager)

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
        self.search_column.addItems([ALL_COLUMNS, *engine.columns])
        self.search.clear()
        self.view_frame = engine.data
        self.go(0)

    def apply_search(self) -> None:
        if self.state.engine is None:
            return
        text = self.search.text().strip()
        column = self.search_column.currentText()
        column_arg = None if column == ALL_COLUMNS else column
        engine = self.engine
        self.state.run(
            "Searching",
            lambda: search_rows(engine.data, text, column_arg),
            self._set_view,
        )

    def clear_search(self) -> None:
        """Clear the search text and set the column filter back to "All columns".

        The column checklist (which columns are shown) and the data are not changed.
        """
        self.search.clear()
        if self.search_column.count():
            self.search_column.setCurrentIndex(0)  # ALL_COLUMNS
        if self.state.engine is not None:
            self._set_view(self.engine.data)

    def _set_view(self, frame: Any) -> None:
        self.view_frame = frame
        self.go(0)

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
        self.prev_button.setEnabled(number > 0)
        self.next_button.setEnabled(number < self.page_count - 1)

    def _apply_hidden(self) -> None:
        columns = list(self.view_frame.columns)
        for i in range(self.column_list.count()):
            item = self.column_list.item(i)
            name = item.data(Qt.ItemDataRole.UserRole)
            if name in columns:
                self.table.setColumnHidden(
                    columns.index(name), item.checkState() != Qt.CheckState.Checked
                )

    def _toggle_column(self, _item: QListWidgetItem) -> None:
        self._apply_hidden()
        self._sync_select_all()

    def _checked_count(self) -> int:
        return sum(
            self.column_list.item(i).checkState() == Qt.CheckState.Checked
            for i in range(self.column_list.count())
        )

    def _sync_select_all(self) -> None:
        """Mirror the checklist in the "Select all" box: all, some or none checked."""
        total, checked = self.column_list.count(), self._checked_count()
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
            if total and self._checked_count() == total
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
