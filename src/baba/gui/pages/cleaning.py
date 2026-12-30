"""Cleaning page: review recommendations, approve operations, execute."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTableView,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from baba import _json
from baba.cleaning import CleaningOperation, CleaningPlan, available_operations, get_operation
from baba.cleaning.base import GROUPS
from baba.cleaning.engine import CleaningResult
from baba.cleaning.preview import CleaningPreview
from baba.cleaning.recommendations import RISKS
from baba.eda.inference import NUMERIC
from baba.exceptions import BABAError, CleaningError
from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets import (
    BoxedCheckBox,
    WrappedLabel,
    confirm,
    hint_label,
    make_table_view,
    panel,
    readable_steps,
    section_label,
    set_frame,
    set_tone,
    show_message,
    status_label,
)
from baba.gui.widgets.forms import ColumnPicker, OperationList, ParamForm, fields_of_operation
from baba.io.exporter import export_text

#: Ways to treat missing values, for number columns and for all others. Only what works for
#: the column is offered: a text column has no median, and a number is no category.
MISSING_NUMERIC = ["impute_median", "impute_mean", "impute_mode", "fill_value", "drop_missing_rows"]
MISSING_OTHER = ["impute_mode", "fill_missing_category", "fill_value", "drop_missing_rows"]
MISSING_ALTERNATIVES = list(dict.fromkeys([*MISSING_NUMERIC, *MISSING_OTHER]))
MANUAL = "Added manually"
#: Operations listed in the question before a run.
MAX_LISTED = 15
SAFE_HEADERS = ["Run", "Operation", "Columns", "Why"]
STEP_COLUMNS = [
    "operation",
    "columns",
    "status",
    "affected_cells",
    "rows_before",
    "rows_after",
    "error",
]
APPROVAL_HEADERS = ["Approve", "Operation", "Columns", "Parameters (JSON)", "Why", "Risks"]


def _item(text: str, editable: bool = False) -> QTableWidgetItem:
    item = QTableWidgetItem(text)
    flags = item.flags()
    item.setFlags(
        flags | Qt.ItemFlag.ItemIsEditable if editable else flags & ~Qt.ItemFlag.ItemIsEditable
    )
    item.setToolTip(text[:1000])
    return item


def _check_item(checked: bool) -> QTableWidgetItem:
    item = QTableWidgetItem()
    item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
    item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
    return item


def _cell(table: QTableWidget, row: int, col: int) -> QTableWidgetItem:
    item = table.item(row, col)
    if item is None:  # every cell is populated by _fill_tables
        raise CleaningError(f"Table cell ({row}, {col}) is empty.")
    return item


#: Largest height of a widget in Qt (not exported by PySide6).
QWIDGETSIZE_MAX = 16777215
#: Safe operations shown without dragging the splitter, when the window has room.
SAFE_START_ROWS = 3
#: Safe operations shown without scrolling (there are at most six kinds).
SAFE_MAX_ROWS = 6
#: Approval proposals that are always visible, however small the window.
APPROVAL_MIN_ROWS = 3


def _rows_height(table: QTableWidget, rows: int) -> int:
    """Height that shows the header and ``rows`` rows (plus a horizontal scroll bar)."""
    header = table.horizontalHeader().sizeHint().height()
    scrollbar = table.horizontalScrollBar().sizeHint().height()
    return header + rows * table.verticalHeader().defaultSectionSize() + scrollbar + 4


class _Panel(QWidget):
    """A panel that is never lower than its content at its current width, so the page scrolls
    before wrapped texts and tables are pushed into each other. With ``fit`` it is never
    higher than that table needs either, so no gaps open between its parts."""

    fit: QTableWidget | None = None

    def event(self, event: QEvent) -> bool:
        done = super().event(event)
        layout = self.layout()
        if layout is not None and event.type() in (QEvent.Type.Resize, QEvent.Type.LayoutRequest):
            needed = layout.totalMinimumHeightForWidth(self.width())
            if needed > 0 and needed != self.minimumHeight():
                self.setMinimumHeight(needed)
            if needed > 0 and self.fit is not None:
                highest = needed - self.fit.minimumHeight() + self.fit.maximumHeight()
                if highest != self.maximumHeight():
                    self.setMaximumHeight(highest)
        return done


def _make_table(headers: list[str]) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    table.horizontalHeader().setStretchLastSection(True)
    table.horizontalHeader().setDefaultAlignment(
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
    )
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(36)
    return table


class PreviewPanel(QWidget):
    """What steps would change: a summary and example cells before and after."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.summary = status_label("Nothing is changed by a preview.")
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        self.table = make_table_view()
        self.table.setMinimumHeight(110)
        layout.addWidget(self.summary)
        layout.addWidget(self.table, 1)

    def reset(self, text: str = "Nothing is changed by a preview.") -> None:
        self.summary.setText(text)
        set_tone(self.summary, None)
        set_frame(self.table, pd.DataFrame())

    def show_preview(self, preview: CleaningPreview) -> None:
        lines = [preview.describe(), *preview.warnings]
        self.summary.setText("\n".join(lines))
        risky = bool(preview.warnings or preview.removed_rows or preview.removed_columns)
        set_tone(self.summary, "error" if preview.errors else "warning" if risky else "success")
        if preview.changes.empty and not preview.removed.empty:
            set_frame(self.table, preview.removed, show_index=True, highlight_missing=True)
        else:
            set_frame(self.table, preview.changes, highlight_missing=True)

    def show_error(self, message: str) -> None:
        self.reset(message)
        set_tone(self.summary, "error")


class PreviewDialog(QDialog):
    """The combined effect of the ticked operations, step by step."""

    def __init__(self, preview: CleaningPreview, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Preview of the ticked operations")
        self.resize(860, 620)
        layout = QVBoxLayout(self)
        layout.addWidget(section_label("Effect of every step"))
        steps = make_table_view()
        set_frame(steps, pd.DataFrame([r.to_row() for r in preview.records])[STEP_COLUMNS])
        layout.addWidget(steps, 2)
        layout.addWidget(section_label("Example cells, before and after all steps"))
        self.panel = PreviewPanel()
        self.panel.show_preview(preview)
        layout.addWidget(self.panel, 3)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class AddOperationDialog(QDialog):
    """Configure any registered operation by hand, with a preview; with ``op`` it changes
    one that is already listed."""

    #: Result of the dialog when the operation is to be taken off the list.
    REMOVE = 2

    def __init__(
        self,
        state: AppState,
        parent: QWidget | None = None,
        op: CleaningOperation | None = None,
    ) -> None:
        super().__init__(parent)
        self.state = state
        self._op = op
        self.setWindowTitle("Edit cleaning operation" if op else "Add cleaning operation")
        self.resize(940, 680)
        specs = available_operations()
        ordered = [specs[name] for names in GROUPS.values() for name in names if name in specs]
        ordered += [spec for spec in specs.values() if spec not in ordered]
        self.operations = OperationList(
            [(s.group, s.name, s.label, s.description) for s in ordered]
        )
        self.operations.setFixedWidth(290)
        self.operations.chosen.connect(self._update)
        self.description = QLabel()
        self.description.setWordWrap(True)
        self.description.setTextFormat(Qt.TextFormat.PlainText)
        assert state.engine is not None
        types = state.engine.column_types()
        self.columns_available = list(types)
        self.columns = ColumnPicker()
        self.columns.set_columns(types, {n: t.semantic_type for n, t in types.items()})
        self.columns.changed.connect(self._stale)
        self.form = ParamForm()
        self.form.changed.connect(self._stale)
        self.preview_button = QPushButton("Preview")
        self.preview_button.clicked.connect(self.preview)
        self.preview_panel = PreviewPanel()
        right = QVBoxLayout()
        right.addWidget(self.description)
        middle = QHBoxLayout()
        middle.addWidget(panel(self.columns, title="Columns"), 1)
        form_box = QWidget()
        form_layout = QVBoxLayout(form_box)
        form_layout.setContentsMargins(0, 0, 0, 0)
        form_layout.addWidget(self.form)
        form_layout.addStretch(1)
        middle.addWidget(panel(form_box, title="Parameters"), 1)
        right.addLayout(middle, 3)
        right.addWidget(self.preview_button, alignment=Qt.AlignmentFlag.AlignLeft)
        right.addWidget(self.preview_panel, 2)
        top = QHBoxLayout()
        top.addWidget(self.operations)
        top.addLayout(right, 1)
        layout = QVBoxLayout(self)
        layout.addLayout(top, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        add = buttons.addButton(
            "Save changes" if op else "Add to the plan", QDialogButtonBox.ButtonRole.AcceptRole
        )
        add.setObjectName("primary")
        add.setToolTip("Nothing runs yet: the operation is in the list, ticked")
        if op is not None:
            remove = buttons.addButton(
                "Remove from the plan", QDialogButtonBox.ButtonRole.DestructiveRole
            )
            remove.setObjectName("remove")
            remove.clicked.connect(lambda: self.done(self.REMOVE))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        if op is None:
            self.operations.list.setCurrentRow(1)
        else:
            self.operations.choose(op.operation)
            self.columns.select(op.columns)

    def _update(self, name: str) -> None:
        spec = get_operation(name)
        kind = "Safe." if spec.is_safe else "Needs your approval, because it can lose information."
        need = (
            "Tick one or more columns."
            if spec.requires_columns
            else "Without a ticked column it applies wherever it makes sense."
        )
        self.description.setText(f"{spec.label}: {spec.description} {kind} {need}")
        same = self._op is not None and self._op.operation == name
        values = self._op.params if same and self._op is not None else None
        self.form.set_fields(fields_of_operation(spec), self.columns_available, values)
        self._stale()

    def _stale(self) -> None:
        self.preview_panel.reset()

    def preview(self) -> None:
        engine = self.state.engine
        try:
            op = self.build()
        except BABAError as exc:
            self.preview_panel.show_error(str(exc))
            return
        if engine is not None:
            self.state.run(
                "Previewing",
                lambda: engine.preview_cleaning(op),
                self.preview_panel.show_preview,
                self.preview_panel.show_error,
            )

    def build(self) -> CleaningOperation:
        op = CleaningOperation(
            operation=self.operations.current() or "",
            columns=self.columns.selected(),
            params=self.form.values(),
            issue=MANUAL if self._op is None else self._op.issue,
            source_issue=None if self._op is None else self._op.source_issue,
            approved=True,
        )
        op.validate()
        return op


class CleaningPage(Page):
    title = "Data cleaning"
    nav_title = "Cleaning"
    nav_icon = "nav-cleaning.svg"
    subtitle = (
        "Review recommended fixes. Safe steps are pre-selected; "
        "everything else waits for your approval."
    )

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.generate_button = QPushButton("Regenerate")
        self.generate_button.setToolTip("Propose operations again for the data as it is now")
        self.generate_button.clicked.connect(self.refresh)
        self.add_button = QPushButton("Add operation…")
        self.add_button.clicked.connect(self.add_operation)
        self.edit_button = QPushButton("Edit…")
        self.edit_button.setToolTip(
            "Change the columns or parameters of the selected operation, or take it off the list"
        )
        self.edit_button.clicked.connect(self.edit_operation)
        self.preview_button = QPushButton("Preview…")
        self.preview_button.setToolTip("See what the ticked operations would change")
        self.preview_button.clicked.connect(self.preview)
        self.save_button = QPushButton("Save plan…")
        self.save_button.setToolTip("Save these operations to use them on another file")
        self.save_button.clicked.connect(self.save_plan)
        self.load_button = QPushButton("Load plan…")
        self.load_button.setToolTip("Loaded operations wait for your approval again")
        self.load_button.clicked.connect(self.load_plan)
        self.undo_button = QPushButton("Undo")
        self.undo_button.clicked.connect(self.undo)
        self.reset_button = QPushButton("Reset to original")
        self.reset_button.setObjectName("danger")
        self.reset_button.setToolTip(
            "Discard all cleaning and feature engineering and their history"
        )
        self.reset_button.clicked.connect(self.reset_data)
        tools = (self.generate_button, self.add_button, self.save_button, self.load_button)
        for button in tools:
            top.addWidget(button)
        for button in (*tools, self.edit_button):
            button.setObjectName("accent")
        top.addStretch(1)
        top.addWidget(self.undo_button)
        top.addWidget(self.reset_button)
        self.layout_.addLayout(top)

        splitter = QSplitter(Qt.Orientation.Vertical)
        safe_box = _Panel()
        safe_box.setObjectName("panel")
        safe_box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        safe_layout = QVBoxLayout(safe_box)
        safe_layout.setContentsMargins(14, 10, 14, 12)
        safe_title = section_label("Safe automatic operations")
        safe_title.setToolTip(
            "These tidy text and remove empty or exactly repeated rows. Untick a step to skip "
            "it, for example when repeated rows are real, such as identical transactions."
        )
        safe_layout.addWidget(safe_title)
        self.safe_hint = hint_label()  # only when there is nothing to do
        safe_layout.addWidget(self.safe_hint)
        self.safe_table = _make_table(SAFE_HEADERS)
        self.safe_table.setMinimumHeight(_rows_height(self.safe_table, 1))
        safe_layout.addWidget(self.safe_table)
        safe_box.fit = self.safe_table
        # never taller than its content, so spare height goes to the approval panel
        safe_box.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.safe_box = safe_box
        splitter.addWidget(safe_box)

        approval_box = _Panel()
        approval_box.setObjectName("panel")
        approval_box.setProperty("tone", "warning")
        approval_box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        approval_layout = QVBoxLayout(approval_box)
        approval_layout.setContentsMargins(14, 10, 14, 12)
        approval_title = section_label("Operations that need your approval")
        approval_title.setProperty("tone", "warning")
        approval_layout.addWidget(approval_title)
        approval_title.setToolTip(
            "Tick what you approve; nothing else here runs. The steps run in this order: text "
            "and placeholders, types, duplicates, outliers, missing values."
        )
        self.approval_table = _make_table(APPROVAL_HEADERS)
        self.approval_table.itemChanged.connect(self._approval_item_changed)
        for table, other in (
            (self.approval_table, self.safe_table),
            (self.safe_table, self.approval_table),
        ):
            table.itemSelectionChanged.connect(lambda t=table, o=other: self._selected_in(t, o))
        # The table takes the panel's spare height (not the notes) and always shows at
        # least APPROVAL_MIN_ROWS proposals.
        self.approval_table.setMinimumHeight(_rows_height(self.approval_table, APPROVAL_MIN_ROWS))
        approval_layout.addWidget(self.approval_table, 1)
        # Ticks or clears every Approve box at once. It only changes the ticks: nothing
        # runs until "Run safe + approved operations" is clicked and confirmed.
        self.approve_all = BoxedCheckBox("Select all")
        self.approve_all.setTristate(True)
        self.approve_all.setToolTip(
            "Tick or clear every Approve box. Nothing runs until you click "
            "Run safe + approved operations."
        )
        self.approve_all.clicked.connect(self._approve_all_clicked)
        below = QHBoxLayout()
        below.addWidget(self.approve_all)
        below.addStretch(1)
        below.addWidget(self.edit_button)
        approval_layout.addLayout(below)
        self.notes = WrappedLabel()
        self.notes.hide()
        approval_layout.addWidget(self.notes)
        splitter.addWidget(approval_box)

        self.results_box = results_box = QWidget()
        results_layout = QVBoxLayout(results_box)
        results_layout.setContentsMargins(0, 0, 0, 0)
        run_row = QHBoxLayout()
        self.run_safe_button = QPushButton("Run safe operations")
        self.run_safe_button.setObjectName("primary")
        self.run_safe_button.clicked.connect(lambda: self.run(include_approval=False))
        self.run_all_button = QPushButton("Run safe + approved operations")
        self.run_all_button.setObjectName("primary")
        self.run_all_button.clicked.connect(lambda: self.run(include_approval=True))
        self.results_title = section_label("Results")
        run_row.addWidget(self.results_title)
        self.full_history = QCheckBox("All runs")
        self.full_history.setToolTip(
            "Every operation since the data was loaded, not only the last run"
        )
        self.full_history.toggled.connect(lambda _: self._show_results())
        run_row.addSpacing(12)
        run_row.addWidget(self.full_history)
        run_row.addStretch(1)
        run_row.addWidget(self.preview_button)
        run_row.addWidget(self.run_safe_button)
        run_row.addWidget(self.run_all_button)
        results_layout.addLayout(run_row)
        self.result_label = status_label()
        results_layout.addWidget(self.result_label)
        self.results: QTableView = make_table_view()
        self.results.hide()
        results_layout.addWidget(self.results)
        splitter.addWidget(results_box)
        # The approval proposals are what the user reviews, so they get most of the
        # height. The safe table is only as tall as its rows (see _fit_safe_table) and
        # the results stay compact until there is something to show. The splitter
        # remains draggable.
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 6)
        splitter.setStretchFactor(2, 2)
        splitter.setSizes([150, 520, 200])
        self.splitter = splitter
        self.layout_.addWidget(splitter, 1)
        self.plan = CleaningPlan()

    # -- recommendations --------------------------------------------------
    def refresh(self) -> None:
        self._show_undo()
        self._show_results()
        self.state.run(
            "Generating cleaning recommendations",
            self.engine.suggest_cleaning,
            lambda plan: self.set_plan(self._with_manual(plan)),
        )

    def _on_dataset_loaded(self) -> None:
        super()._on_dataset_loaded()
        self.plan = CleaningPlan()  # what was added by hand belonged to the other file

    def _with_manual(self, plan: CleaningPlan) -> CleaningPlan:
        """New proposals together with the operations added by hand that have not run."""
        if self.state.engine is None:
            return plan
        ran = {r.operation_id for r in self.engine.history}
        columns = set(self.engine.columns)
        mine = [
            op
            for op in self.plan.operations
            if op.issue == MANUAL and op.op_id not in ran and set(op.columns) <= columns
        ]
        return CleaningPlan([*plan.operations, *mine], plan.notes).in_run_order()

    def set_plan(self, plan: Any) -> None:
        self.plan = plan
        self._show_undo()
        self._fill_tables()
        self.notes.setText("Notes: " + " • ".join(plan.notes) if plan.notes else "")
        self.notes.setVisible(bool(plan.notes))  # an empty line would squeeze the table

    def _fit_safe_table(self) -> None:
        """Make the safe table only as tall as its rows (up to SAFE_MAX_ROWS)."""
        rows = min(max(self.safe_table.rowCount(), 1), SAFE_MAX_ROWS)
        self.safe_table.setMaximumHeight(_rows_height(self.safe_table, rows))
        # The panels share the height by what they have to show; the splitter stays draggable
        shown = min(rows, SAFE_START_ROWS)
        table = self.safe_table
        height = min(table.sizeHint().height(), table.maximumHeight())
        around = self.safe_box.sizeHint().height() - max(height, table.minimumHeight())
        top = around + _rows_height(self.safe_table, shown)
        total = sum(self.splitter.sizes())
        bottom = self.splitter.sizes()[2]
        if total > top + bottom:
            self.splitter.setSizes([top, total - top - bottom, bottom])

    def _fill_tables(self) -> None:
        safe = self.plan.safe_operations
        self.safe_hint.setText("" if safe else "Nothing left to fix automatically.")
        self.safe_table.setRowCount(len(safe))
        for row, op in enumerate(safe):
            self.safe_table.setItem(row, 0, _check_item(bool(op.approved)))
            name = _item(op.label)
            name.setData(Qt.ItemDataRole.UserRole, op.op_id)
            self.safe_table.setItem(row, 1, name)
            self.safe_table.setItem(row, 2, _item(", ".join(op.columns) or "all"))
            self.safe_table.setItem(row, 3, _item(op.rationale))
        types = {} if self.state.engine is None else self.engine.column_types()
        approval = self.plan.approval_operations
        self.edit_button.setEnabled(False)  # until an operation is selected
        self.approval_table.setRowCount(len(approval))
        for row, op in enumerate(approval):
            self.approval_table.setItem(row, 0, _check_item(bool(op.approved)))
            if op.operation in MISSING_ALTERNATIVES:
                combo = QComboBox()
                numeric = all(c in types and types[c].semantic_type == NUMERIC for c in op.columns)
                offered = MISSING_NUMERIC if numeric else MISSING_OTHER
                if op.operation not in offered:
                    offered = [op.operation, *offered]
                for alt in offered:
                    combo.addItem(get_operation(alt).label, alt)
                combo.setCurrentIndex(offered.index(op.operation))
                combo.setProperty("op_id", op.op_id)
                combo.currentIndexChanged.connect(
                    lambda _i, c=combo: self._change_method(c.property("op_id"), c.currentData())
                )
                self.approval_table.setCellWidget(row, 1, combo)
                holder = _item(op.label)
            else:
                holder = _item(op.label)
            holder.setData(Qt.ItemDataRole.UserRole, op.op_id)
            self.approval_table.setItem(row, 1, holder)
            self.approval_table.setItem(row, 2, _item(", ".join(op.columns)))
            self.approval_table.setItem(row, 3, _item(_json.dumps(op.params), True))
            self.approval_table.setItem(row, 4, _item(op.rationale))
            self.approval_table.setItem(row, 5, _item(op.risks))
        self._sync_approve_all()
        self._fit_safe_table()
        for table in (self.safe_table, self.approval_table):
            table.resizeColumnsToContents()
            for col in range(table.columnCount()):
                table.setColumnWidth(col, min(table.columnWidth(col), 380))

    def _approval_states(self) -> list[Qt.CheckState]:
        return [
            item.checkState()
            for row in range(self.approval_table.rowCount())
            if (item := self.approval_table.item(row, 0)) is not None
        ]

    def _sync_approve_all(self) -> None:
        """Mirror the Approve column in "Select all": all, some or none ticked."""
        states = self._approval_states()
        ticked = sum(state == Qt.CheckState.Checked for state in states)
        if states and ticked == len(states):
            state = Qt.CheckState.Checked
        elif ticked:
            state = Qt.CheckState.PartiallyChecked
        else:
            state = Qt.CheckState.Unchecked
        self.approve_all.blockSignals(True)
        self.approve_all.setCheckState(state)
        self.approve_all.blockSignals(False)
        self.approve_all.setEnabled(bool(states))

    def _approval_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() == 0:
            self._sync_approve_all()

    def _approve_all_clicked(self) -> None:
        states = self._approval_states()
        everything = bool(states) and all(state == Qt.CheckState.Checked for state in states)
        target = Qt.CheckState.Unchecked if everything else Qt.CheckState.Checked
        self.approval_table.blockSignals(True)
        for row in range(self.approval_table.rowCount()):
            item = self.approval_table.item(row, 0)
            if item is not None:
                item.setCheckState(target)
        self.approval_table.blockSignals(False)
        self.approval_table.viewport().update()
        self._sync_approve_all()

    def _change_method(self, op_id: str, operation: str) -> None:
        old = self.plan[op_id]
        # "12 missing value(s) (4.0%)." stays true; the reason for the old method does not
        found = old.rationale.partition("%). ")
        fact = found[0] + found[1] if found[1] else ""
        replacement = CleaningOperation(
            operation=operation,
            columns=old.columns,
            issue=old.issue,
            rationale=fact + get_operation(operation).description,
            risks=RISKS.get(operation, ""),
            source_issue=old.source_issue,
            approved=old.approved,
            op_id=old.op_id,
        )
        if operation == "fill_value":
            replacement.params.setdefault("value", None)
        index = self.plan.operations.index(old)
        self.plan.operations[index] = replacement
        for row in range(self.approval_table.rowCount()):
            if _cell(self.approval_table, row, 1).data(Qt.ItemDataRole.UserRole) == op_id:
                _cell(self.approval_table, row, 3).setText(_json.dumps(replacement.params))
                for column, text in ((4, replacement.rationale), (5, replacement.risks)):
                    _cell(self.approval_table, row, column).setText(text)
                    _cell(self.approval_table, row, column).setToolTip(text)

    def _selected_in(self, table: QTableWidget, other: QTableWidget) -> None:
        """One operation is selected at a time, in one of the two tables."""
        if table.selectedItems():
            other.clearSelection()
        self.edit_button.setEnabled(self._selected_id() is not None)

    def _selected_id(self) -> str | None:
        for table in (self.approval_table, self.safe_table):
            rows = table.selectionModel().selectedRows()
            if rows:
                return str(_cell(table, rows[0].row(), 1).data(Qt.ItemDataRole.UserRole))
        return None

    def edit_operation(self) -> None:
        """Change the selected operation in a form, or take it off the list."""
        op_id = self._selected_id()
        if self.state.engine is None or op_id is None:
            return
        try:
            self._sync_from_tables(include_approval=True, check=False)
        except CleaningError as exc:
            show_message(self, QMessageBox.Icon.Warning, "Check the operations", str(exc))
            return
        old = self.plan[op_id]
        dialog = AddOperationDialog(self.state, self, old)
        while (answer := dialog.exec()) != QDialog.DialogCode.Rejected:
            index = self.plan.operations.index(old)
            if answer == AddOperationDialog.REMOVE:
                del self.plan.operations[index]
            else:
                try:
                    new = dialog.build()
                except BABAError as exc:
                    show_message(self, QMessageBox.Icon.Warning, "Invalid operation", str(exc))
                    continue
                if new.operation == old.operation:
                    new.rationale, new.risks = old.rationale, old.risks
                self.plan.operations[index] = new
                self.plan = self.plan.in_run_order()
            self._fill_tables()
            break

    def open_target(self, target: dict[str, Any]) -> None:
        """Select the proposal for a finding of the Quality Inspection page."""
        wanted, columns = target.get("operation"), set(target.get("columns") or [])
        ops = [
            op
            for op in self.plan.operations
            if op.operation == wanted
            and (not columns or not op.columns or columns & set(op.columns))
        ]
        if not ops:
            self.state.message.emit("No proposal is open for this finding; see the notes below.")
            return
        for table in (self.approval_table, self.safe_table):
            for row in range(table.rowCount()):
                item = _cell(table, row, 1)
                if item.data(Qt.ItemDataRole.UserRole) == ops[0].op_id:
                    table.selectRow(row)
                    table.scrollToItem(item)
                    table.setFocus()

    def add_operation(self) -> None:
        if self.state.engine is None:
            return
        dialog = AddOperationDialog(self.state, self)
        while dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                op = dialog.build()
            except BABAError as exc:
                show_message(self, QMessageBox.Icon.Warning, "Invalid operation", str(exc))
                continue
            self.plan.operations.append(op)
            self.plan = self.plan.in_run_order()  # listed as it will run
            self._fill_tables()
            break

    # -- saved plans, preview, undo -------------------------------------------
    def save_plan(self) -> None:
        """Save every listed operation with its parameters (approvals are not reused)."""
        if self.state.engine is None:
            return
        try:
            self._sync_from_tables(include_approval=True)
        except CleaningError as exc:
            show_message(self, QMessageBox.Icon.Warning, "Check the operations", str(exc))
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save cleaning plan", "cleaning_plan.json", "Cleaning plan (*.json)"
        )
        if not path:
            return
        try:
            export_text(self.plan.to_json(), path, protected=self.engine._protected())
        except BABAError as exc:
            self.state.error.emit(str(exc))
            return
        self.state.message.emit(f"Cleaning plan saved to {path}")

    def load_plan(self) -> None:
        """Replace the listed operations with a saved plan; nothing runs and every operation
        that needs approval waits for it again."""
        if self.state.engine is None:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Load cleaning plan", "", "Cleaning plan (*.json)"
        )
        if not path:
            return
        columns = set(self.engine.columns)
        try:
            plan = CleaningPlan.from_json(Path(path).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError) as exc:
            self.state.error.emit(f"The plan could not be read: {type(exc).__name__}.")
            return
        except BABAError as exc:
            self.state.error.emit(str(exc))
            return
        kept, skipped = [], []
        for op in plan.operations:
            if set(op.columns) <= columns:
                op.approved = op.is_safe
                kept.append(op)
            else:
                skipped.append(op.describe())
        notes = [f"Loaded from {Path(path).name}."]
        if skipped:
            notes.append(f"Left out, because a column does not exist here: {'; '.join(skipped)}.")
        self.set_plan(CleaningPlan(kept, notes).in_run_order())

    def preview(self) -> None:
        """Show the combined effect of the ticked operations without running them."""
        if self.state.engine is None:
            return
        try:
            plan = self._sync_from_tables(include_approval=True)
        except CleaningError as exc:
            show_message(self, QMessageBox.Icon.Warning, "Check the operations", str(exc))
            return
        if not plan.operations:
            self.state.message.emit("Tick the operations to preview.")
            return
        engine = self.engine
        self.state.run(
            "Previewing", lambda: engine.preview_cleaning(plan), self.show_preview_dialog
        )

    def show_preview_dialog(self, preview: Any) -> None:
        PreviewDialog(preview, self).exec()

    def _show_undo(self) -> None:
        label = None if self.state.engine is None else self.engine.undo_label
        self.undo_button.setEnabled(label is not None)
        self.undo_button.setToolTip(
            f"Take back: {label}" if label else "There is nothing to take back"
        )

    def _show_results(self) -> None:
        if self.state.engine is None:
            return
        history, last = self.engine.history, self.engine.last_cleaning_result
        if self.full_history.isChecked():
            set_frame(self.results, readable_steps(history.to_frame()))
        else:
            shown = last.to_frame() if last else history.to_frame().iloc[:0]
            set_frame(self.results, readable_steps(shown))
        # Until something has run, the space belongs to the proposals above
        for widget in (self.results, self.results_title, self.full_history):
            widget.setVisible(bool(len(history)))
        self.results_box.setMaximumHeight(
            QWIDGETSIZE_MAX if len(history) else self.results_box.sizeHint().height()
        )
        if len(history) and not self.result_label.text():
            self.result_label.setText(f"{len(history)} operation(s) applied so far.")
        if not len(history):
            self.result_label.setText("")
            set_tone(self.result_label, None)

    def undo(self) -> None:
        """Take back the last cleaning run or feature step, after asking."""
        if self.state.engine is None or self.state.tasks.busy:
            self.state.message.emit("Please wait for the current task to finish.")
            return
        label = self.engine.undo_label
        if label is None or not confirm(
            self,
            "Undo the last step?",
            f"This takes back: {label}. The data and the history return to the state before it.",
            "Undo",
        ):
            return
        self.engine.undo()
        self.state.notify_data_changed()
        self.result_label.setText(f"Taken back: {label}.")
        set_tone(self.result_label, None)
        self.mark_current()
        self.refresh()

    # -- execution --------------------------------------------------------
    def _sync_from_tables(self, include_approval: bool, check: bool = True) -> CleaningPlan:
        for row in range(self.safe_table.rowCount()):
            op = self.plan[_cell(self.safe_table, row, 1).data(Qt.ItemDataRole.UserRole)]
            op.approved = _cell(self.safe_table, row, 0).checkState() == Qt.CheckState.Checked
        selected: list[CleaningOperation] = list(self.plan.safe_operations)
        if include_approval:
            for row in range(self.approval_table.rowCount()):
                op = self.plan[_cell(self.approval_table, row, 1).data(Qt.ItemDataRole.UserRole)]
                op.approved = (
                    _cell(self.approval_table, row, 0).checkState() == Qt.CheckState.Checked
                )
                try:
                    params = json.loads(_cell(self.approval_table, row, 3).text() or "{}")
                except json.JSONDecodeError as exc:
                    raise CleaningError(
                        f"Parameters of '{op.label}' are not valid JSON: {exc.msg}"
                    ) from None
                if not isinstance(params, dict):
                    raise CleaningError(f"Parameters of '{op.label}' must be a JSON object.")
                op.params = params
                if op.approved and check:
                    op.validate()
                selected.append(op)
        # Both tables together run in one sensible order: see RUN_ORDER
        ticked = CleaningPlan([op for op in selected if op.approved], list(self.plan.notes))
        return ticked.in_run_order()

    def run(self, include_approval: bool) -> None:
        if self.state.engine is None:
            return
        try:
            plan = self._sync_from_tables(include_approval)
        except CleaningError as exc:
            show_message(self, QMessageBox.Icon.Warning, "Check the operations", str(exc))
            return
        if not plan.operations:
            QMessageBox.information(self, "Nothing to run", "No operations are selected.")
            return
        approval = plan.approval_operations
        if approval:
            listing = "\n".join(f"• {op.describe()}" for op in approval[:MAX_LISTED])
            if len(approval) > MAX_LISTED:
                listing += f"\n… and {len(approval) - MAX_LISTED} more (all are ticked in the list)"
            answer = QMessageBox.question(
                self,
                "Confirm approved operations",
                "The following operations can change how values are interpreted:\n\n"
                f"{listing}\n\nThe original dataset stays untouched. Run them?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        engine = self.engine
        self.state.run(
            "Cleaning data",
            lambda: (engine.clean(plan), engine.suggest_cleaning()),
            self._cleaned,
        )

    def _cleaned(self, result: Any) -> None:
        outcome: CleaningResult
        outcome, new_plan = result
        summary = outcome.summary()
        self.result_label.setText(
            f"{summary['succeeded']} succeeded, {summary['no_change']} made no changes, "
            f"{summary['failed']} failed. Rows "
            f"{summary['rows_before']:,} → {summary['rows_after']:,}; columns "
            f"{summary['columns_before']} → {summary['columns_after']}."
        )
        no_effect = bool(outcome.no_change) and not outcome.succeeded
        set_tone(
            self.result_label, "error" if outcome.failed else "warning" if no_effect else "success"
        )
        self._show_results()
        self.set_plan(self._with_manual(new_plan))
        self.mark_current()
        self.state.notify_data_changed()
        if outcome.failed:
            show_message(
                self,
                QMessageBox.Icon.Warning,
                "Some operations failed",
                "\n".join(f"{r.operation}: {r.error}" for r in outcome.failed),
            )
        self.state.message.emit("Cleaning finished")

    def reset_data(self) -> None:
        if self.state.engine is None:
            return
        if self.state.tasks.busy:
            # Resetting while a cleaning task runs would block the window until it ends and
            # then show that task's results for data that no longer exists.
            self.state.message.emit("Please wait for the current task to finish.")
            return
        answer = QMessageBox.question(
            self,
            "Reset to original",
            "Discard all cleaning, all engineered features and both histories, and return to the "
            "data as loaded?",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.engine.reset()
            self.state.notify_data_changed()
            self.result_label.setText("Data reset to the original; cleaning history cleared.")
            set_tone(self.result_label, None)
            self.mark_current()
            self.refresh()
