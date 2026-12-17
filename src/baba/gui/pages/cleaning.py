"""Cleaning page: review recommendations, approve operations, execute."""

from __future__ import annotations

import json
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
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
from baba.cleaning.engine import CleaningResult
from baba.exceptions import CleaningError
from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets import (
    make_table_view,
    section_label,
    set_frame,
    set_tone,
    show_message,
    status_label,
)

MISSING_ALTERNATIVES = [
    "impute_median",
    "impute_mean",
    "impute_mode",
    "fill_missing_category",
    "fill_value",
    "drop_missing_rows",
]
SAFE_HEADERS = ["Run", "Operation", "Columns", "Why"]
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


#: Safe operations shown without scrolling (there are at most six kinds).
SAFE_MAX_ROWS = 6
#: Approval proposals that are always visible, however small the window.
APPROVAL_MIN_ROWS = 3


def _rows_height(table: QTableWidget, rows: int) -> int:
    """Height that shows the header and ``rows`` rows (plus a horizontal scroll bar)."""
    header = table.horizontalHeader().sizeHint().height()
    scrollbar = table.horizontalScrollBar().sizeHint().height()
    return header + rows * table.verticalHeader().defaultSectionSize() + scrollbar + 4


def _make_table(headers: list[str]) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    table.horizontalHeader().setStretchLastSection(True)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(38)
    return table


class AddOperationDialog(QDialog):
    """Configure any registered operation by hand."""

    def __init__(self, columns: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add cleaning operation")
        self.resize(520, 520)
        layout = QFormLayout(self)
        self.operation = QComboBox()
        for name, spec in sorted(available_operations().items()):
            self.operation.addItem(f"{spec.label}  ({name})", name)
        self.operation.currentIndexChanged.connect(self._update)
        self.description = QLabel()
        self.description.setWordWrap(True)
        self.columns = QListWidget()
        for col in columns:
            item = QListWidgetItem(col)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            self.columns.addItem(item)
        self.params = QPlainTextEdit()
        self.params.setMaximumHeight(110)
        layout.addRow("Operation", self.operation)
        layout.addRow("", self.description)
        layout.addRow("Columns", self.columns)
        layout.addRow("Parameters (JSON)", self.params)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)
        self._update()

    def _update(self) -> None:
        spec = get_operation(self.operation.currentData())
        kind = "safe" if spec.is_safe else "requires approval"
        need = (
            "Select one or more columns."
            if spec.requires_columns
            else "Columns are optional (default: all applicable)."
        )
        self.description.setText(f"{spec.description} [{kind}] {need}")
        params = dict(spec.defaults)
        for name in spec.required_params:
            params.setdefault(name, None)
        self.params.setPlainText(_json.dumps(params, indent=1))

    def selected_columns(self) -> list[str]:
        return [
            self.columns.item(i).text()
            for i in range(self.columns.count())
            if self.columns.item(i).checkState() == Qt.CheckState.Checked
        ]

    def build(self) -> CleaningOperation:
        try:
            params = json.loads(self.params.toPlainText() or "{}")
        except json.JSONDecodeError as exc:
            raise CleaningError(f"Parameters are not valid JSON: {exc.msg}") from None
        if not isinstance(params, dict):
            raise CleaningError("Parameters must be a JSON object.")
        op = CleaningOperation(
            operation=self.operation.currentData(),
            columns=self.selected_columns(),
            params=params,
            issue="Added manually",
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
        self.generate_button = QPushButton("Regenerate recommendations")
        self.generate_button.clicked.connect(self.refresh)
        self.add_button = QPushButton("Add operation…")
        self.add_button.clicked.connect(self.add_operation)
        self.reset_button = QPushButton("Reset to original data")
        self.reset_button.setObjectName("danger")
        self.reset_button.setToolTip("Discard all cleaning and the cleaning history")
        self.reset_button.clicked.connect(self.reset_data)
        top.addWidget(self.generate_button)
        top.addWidget(self.add_button)
        top.addStretch(1)
        top.addWidget(self.reset_button)
        self.layout_.addLayout(top)

        splitter = QSplitter(Qt.Orientation.Vertical)
        safe_box = QWidget()
        safe_box.setObjectName("panel")
        safe_box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        safe_layout = QVBoxLayout(safe_box)
        safe_layout.setContentsMargins(12, 8, 12, 10)
        safe_layout.addWidget(section_label("Safe automatic operations"))
        self.safe_hint = QLabel()
        safe_layout.addWidget(self.safe_hint)
        self.safe_table = _make_table(SAFE_HEADERS)
        safe_layout.addWidget(self.safe_table)
        # never taller than its content, so spare height goes to the approval panel
        safe_box.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.safe_box = safe_box
        splitter.addWidget(safe_box)

        approval_box = QWidget()
        approval_box.setObjectName("panel")
        approval_box.setProperty("tone", "warning")
        approval_box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        approval_layout = QVBoxLayout(approval_box)
        approval_layout.setContentsMargins(12, 8, 12, 10)
        approval_title = section_label("Operations that need your approval")
        approval_title.setProperty("tone", "warning")
        approval_layout.addWidget(approval_title)
        approval_layout.addWidget(
            QLabel(
                "Review each proposal, choose a method, edit parameters if needed and tick "
                "Approve. Nothing here runs unless you approve it."
            )
        )
        self.approval_table = _make_table(APPROVAL_HEADERS)
        self.approval_table.itemChanged.connect(self._approval_item_changed)
        # The table takes the panel's spare height (not the notes) and always shows at
        # least APPROVAL_MIN_ROWS proposals.
        self.approval_table.setMinimumHeight(_rows_height(self.approval_table, APPROVAL_MIN_ROWS))
        approval_layout.addWidget(self.approval_table, 1)
        # Ticks or clears every Approve box at once. It only changes the ticks: nothing
        # runs until "Run safe + approved operations" is clicked and confirmed.
        self.approve_all = QCheckBox("Select all")
        self.approve_all.setTristate(True)
        self.approve_all.setToolTip(
            "Tick or clear every Approve box. Nothing runs until you click "
            "Run safe + approved operations."
        )
        self.approve_all.clicked.connect(self._approve_all_clicked)
        approval_layout.addWidget(self.approve_all)
        self.notes = QLabel()
        self.notes.setWordWrap(True)
        approval_layout.addWidget(self.notes)
        splitter.addWidget(approval_box)

        results_box = QWidget()
        results_layout = QVBoxLayout(results_box)
        results_layout.setContentsMargins(0, 0, 0, 0)
        run_row = QHBoxLayout()
        self.run_safe_button = QPushButton("Run safe operations")
        self.run_safe_button.setObjectName("primary")
        self.run_safe_button.clicked.connect(lambda: self.run(include_approval=False))
        self.run_all_button = QPushButton("Run safe + approved operations")
        self.run_all_button.setObjectName("primary")
        self.run_all_button.clicked.connect(lambda: self.run(include_approval=True))
        run_row.addWidget(section_label("Results"))
        run_row.addStretch(1)
        run_row.addWidget(self.run_safe_button)
        run_row.addWidget(self.run_all_button)
        results_layout.addLayout(run_row)
        self.result_label = status_label("No cleaning has run in this session.")
        results_layout.addWidget(self.result_label)
        self.results: QTableView = make_table_view()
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
        self.state.run(
            "Generating cleaning recommendations", self.engine.suggest_cleaning, self.set_plan
        )

    def set_plan(self, plan: Any) -> None:
        self.plan = plan
        self._fill_tables()
        self.notes.setText("Notes: " + " • ".join(plan.notes) if plan.notes else "")

    def _fit_safe_table(self) -> None:
        """Make the safe table only as tall as its rows (up to SAFE_MAX_ROWS)."""
        rows = min(max(self.safe_table.rowCount(), 1), SAFE_MAX_ROWS)
        self.safe_table.setMaximumHeight(_rows_height(self.safe_table, rows))

    def _fill_tables(self) -> None:
        safe = self.plan.safe_operations
        self.safe_hint.setText(
            "These do not change the meaning of any value. Uncheck any you want to skip."
            if safe
            else "No safe operations are pending: the data has no whitespace, blank, empty or "
            "duplicate problems left to fix automatically."
        )
        self.safe_table.setRowCount(len(safe))
        for row, op in enumerate(safe):
            self.safe_table.setItem(row, 0, _check_item(bool(op.approved)))
            name = _item(op.label)
            name.setData(Qt.ItemDataRole.UserRole, op.op_id)
            self.safe_table.setItem(row, 1, name)
            self.safe_table.setItem(row, 2, _item(", ".join(op.columns) or "all"))
            self.safe_table.setItem(row, 3, _item(op.rationale))
        approval = self.plan.approval_operations
        self.approval_table.setRowCount(len(approval))
        for row, op in enumerate(approval):
            self.approval_table.setItem(row, 0, _check_item(bool(op.approved)))
            if op.operation in MISSING_ALTERNATIVES:
                combo = QComboBox()
                for alt in MISSING_ALTERNATIVES:
                    combo.addItem(get_operation(alt).label, alt)
                combo.setCurrentIndex(MISSING_ALTERNATIVES.index(op.operation))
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
        replacement = CleaningOperation(
            operation=operation,
            columns=old.columns,
            issue=old.issue,
            rationale=old.rationale,
            risks=old.risks,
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

    def add_operation(self) -> None:
        if self.state.engine is None:
            return
        dialog = AddOperationDialog(self.engine.columns, self)
        while dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                op = dialog.build()
            except CleaningError as exc:
                show_message(self, QMessageBox.Icon.Warning, "Invalid operation", str(exc))
                continue
            self.plan.operations.append(op)
            self._fill_tables()
            break

    # -- execution --------------------------------------------------------
    def _sync_from_tables(self, include_approval: bool) -> CleaningPlan:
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
                if op.approved:
                    op.validate()
                selected.append(op)
        return CleaningPlan([op for op in selected if op.approved], list(self.plan.notes))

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
            listing = "\n".join(f"• {op.describe()}" for op in approval)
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
        set_frame(self.results, outcome.to_frame())
        self.set_plan(new_plan)
        self._seen_version = (id(self.state.engine), self.engine.version)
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
            "Discard all cleaning and the cleaning history, and return to the data as loaded?",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.engine.reset()
            self.state.notify_data_changed()
            self.result_label.setText("Data reset to the original; cleaning history cleared.")
            set_tone(self.result_label, None)
            set_frame(self.results, self.engine.history.to_frame())
            self.refresh()
