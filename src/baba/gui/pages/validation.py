"""Quality assurance: user-defined rules, checks of the changes, and what became of the
findings. Quality Inspection looks for problems; this page verifies the result."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from baba.exceptions import BABAError
from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets import (
    PageTabs,
    confirm,
    heading,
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
from baba.results import SessionResults
from baba.validation.rules import (
    RULE_KINDS,
    RuleReport,
    ValidationRule,
    load_rules,
    rules_to_json,
)

#: Violating records listed below a rule.
MAX_RECORDS = 500
RULE_COLUMNS = ["status", "rule", "type", "severity", "checked", "violations", "violations_%"]
SEVERITY_TEXT = {"error": "error: a violation fails", "warning": "warning: never fails"}


class RuleDialog(QDialog):
    """Define or change one validation rule."""

    def __init__(
        self, state: AppState, rule: ValidationRule | None = None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit rule" if rule else "Add rule")
        self.resize(880, 600)
        assert state.engine is not None
        types = state.engine.column_types()
        self._columns = list(types)
        self._rule = rule
        self.kinds = OperationList(
            [("What to check", k.name, k.label, k.description) for k in RULE_KINDS.values()]
        )
        self.kinds.setFixedWidth(250)
        self.kinds.chosen.connect(self._update)
        self.description = QLabel()
        self.description.setWordWrap(True)
        self.description.setTextFormat(Qt.TextFormat.PlainText)
        self.columns = ColumnPicker()
        self.columns.set_columns(types, {n: t.semantic_type for n, t in types.items()})
        self.form = ParamForm()
        self.severity = QComboBox()
        for name, text in SEVERITY_TEXT.items():
            self.severity.addItem(text, name)
        self.tolerance = QDoubleSpinBox()
        self.tolerance.setRange(0, 100)
        self.tolerance.setDecimals(2)
        self.tolerance.setSuffix(" %")
        self.tolerance.setToolTip("Violations up to this share give a warning instead of a failure")
        self.note = QLineEdit()
        self.note.setPlaceholderText("optional, shown instead of the automatic text")
        common = QWidget()
        common_form = QFormLayout(common)
        common_form.setContentsMargins(0, 0, 0, 0)
        common_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        common_form.addRow("Severity", self.severity)
        common_form.addRow("Tolerated violations", self.tolerance)
        common_form.addRow("Description", self.note)
        side = QWidget()
        side_layout = QVBoxLayout(side)
        side_layout.setContentsMargins(0, 0, 0, 0)
        side_layout.addWidget(self.form)
        side_layout.addWidget(common)
        side_layout.addStretch(1)
        self.columns_panel = panel(self.columns, title="Columns")
        middle = QHBoxLayout()
        middle.addWidget(self.columns_panel, 1)
        middle.addWidget(panel(side, title="Rule"), 1)
        right = QVBoxLayout()
        right.addWidget(self.description)
        right.addLayout(middle, 1)
        top = QHBoxLayout()
        top.addWidget(self.kinds)
        top.addLayout(right, 1)
        layout = QVBoxLayout(self)
        layout.addLayout(top, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        save = buttons.addButton(
            "Save rule" if rule else "Add rule", QDialogButtonBox.ButtonRole.AcceptRole
        )
        save.setObjectName("primary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.kinds.choose(rule.kind if rule else next(iter(RULE_KINDS)))
        if rule is not None:
            self.columns.select(rule.columns)
            self.severity.setCurrentIndex(self.severity.findData(rule.severity))
            self.tolerance.setValue(rule.tolerance)
            self.note.setText(rule.description)

    def _update(self, name: str) -> None:
        spec = RULE_KINDS[name]
        low, high = spec.columns
        need = "" if high == 0 else f" Tick {low} columns." if low == high and low > 1 else ""
        self.description.setText(f"{spec.label}: {spec.description}{need}")
        self.columns_panel.setVisible(high != 0)
        same = self._rule is not None and self._rule.kind == name
        values = self._rule.params if same and self._rule is not None else {}
        if name == "schema" and not same:
            values = {"expected": self._columns}
        self.form.set_fields(fields_of_operation(spec), self._columns, values)

    def build(self) -> ValidationRule:
        kind = self.kinds.current() or ""
        extra = {"rule_id": self._rule.rule_id} if self._rule is not None else {}
        return ValidationRule(
            kind=kind,
            columns=self.columns.selected() if RULE_KINDS[kind].columns[1] != 0 else [],
            params=self.form.values(),
            severity=self.severity.currentData(),
            tolerance=self.tolerance.value(),
            description=self.note.text().strip(),
            **extra,
        )


def _content(rule: ValidationRule) -> dict[str, Any]:
    """What a rule checks, without its number."""
    return {k: v for k, v in rule.to_dict().items() if k != "rule_id"}


class ValidationPage(Page):
    title = "Quality Assurance & Validation"
    nav_icon = "nav-validation.svg"
    subtitle = (
        "Verify the current data against your rules and against the original before you export."
    )

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.run_button = QPushButton("Run validation")
        self.run_button.setObjectName("primary")
        self.run_button.clicked.connect(self.refresh)
        self.status = status_label("Validation compares the original data with the cleaned data.")
        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(self.status, 1)
        top.addWidget(self.run_button)
        self.layout_.addLayout(top)
        self.tabs = PageTabs()
        self.comparison = make_table_view()
        self.checks = make_table_view()
        self.dtypes = make_table_view(empty="No column changed its type.")
        self.warnings = QListWidget()
        self.warnings.setWordWrap(True)
        self.history = make_table_view(empty="No cleaning operation has been applied yet.")
        self.issues = make_table_view()
        self.tabs.add_view(self._rules_tab(), "Rules")
        # first what has to hold, then what changed, then how
        self.tabs.add_view(
            self._stacked((self.checks, "", 3), (self.warnings, "Warnings", 1)), "Checks"
        )
        self.tabs.add_view(
            self._stacked((self.comparison, "", 3), (self.dtypes, "Type changes", 1)),
            "Before / after",
        )
        self.tabs.add_view(self.issues, "Findings")
        self.tabs.add_view(self.history, "Cleaning history")
        self.layout_.addWidget(self.tabs, 1)
        self.report: RuleReport | None = None

    @staticmethod
    def _stacked(*parts: tuple[QWidget, str, int]) -> QWidget:
        """Views below each other, each with an optional heading and a share of the height."""
        page = QWidget()
        layout = QVBoxLayout(page)
        for view, title, share in parts:
            if title:
                layout.addWidget(section_label(title))
            view.setMinimumHeight(110)  # the headings and a line of text stay readable
            layout.addWidget(view, share)
        return page

    def _rules_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        row = QHBoxLayout()
        self.rule_buttons: dict[str, QPushButton] = {}
        for text, tip, handler in (
            ("Add rule…", "Define what must hold for the data", self.add_rule),
            ("Edit…", "Change the selected rule", self.edit_rule),
            ("Remove", "Remove the selected rules", self.remove_rules),
            ("Suggest rules", "Rules that describe the data as it is now", self.suggest_rules),
            ("Load…", "Load rules from a file", self.load),
            ("Save…", "Save the rules to use them on another file", self.save),
        ):
            button = QPushButton(text)
            button.setObjectName("accent")
            button.setToolTip(tip)
            button.clicked.connect(lambda _c=False, h=handler: h())
            row.addWidget(button)
            self.rule_buttons[text] = button
        row.addStretch(1)
        layout.addLayout(row)
        self.rules_table = make_table_view(empty="Add a rule, or start from suggestions.")
        self.rules_table.setToolTip("Select a rule to list the records that violate it.")
        self.rules_table.doubleClicked.connect(lambda _i: self.edit_rule())
        self.rules_table.row_changed.connect(self.show_violations)
        self.rule_detail = status_label()
        self.violations = make_table_view()
        self.violations.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.rule_result = bottom = QWidget()  # takes room only while a rule is open
        bottom.hide()
        bottom_layout = QVBoxLayout(bottom)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.addWidget(self.rule_detail)
        bottom_layout.addWidget(self.violations, 1)
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self.rules_table)
        splitter.addWidget(bottom)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, 1)
        return page

    # -- validation ------------------------------------------------------------
    def refresh(self) -> None:
        if self.state.engine is None:
            return
        engine = self.engine
        self.state.run(
            "Validating", lambda: (engine.results(), engine.history.to_frame()), self._show
        )

    def _show(self, result: Any) -> None:
        results: SessionResults
        results, history = result
        report, rules = results.validation, results.rules
        failed = report.failed_checks()
        changed = bool(results.operations or results.features)
        texts, tone = [], "success"
        broken = rules.counts()["FAIL"] + rules.counts()["ERROR"]
        if not changed:
            texts.append("No cleaning has been applied yet; the datasets are identical.")
            tone = ""
        elif report.passed and broken:
            texts.append("The checks of the changes passed, but not every rule does.")
        elif report.passed:
            texts.append(
                "Validation passed" + (f" with {len(failed)} warning(s)." if failed else ".")
            )
            tone = "warning" if failed else "success"
        else:
            texts.append(
                "Validation FAILED: "
                + "; ".join(c.message for c in failed if c.severity == "error")
            )
            tone = "error"
        if len(rules):
            counts = rules.counts()
            texts.append(
                f"Rules: {counts['PASS']} passed, {counts['WARNING']} with warnings, "
                f"{counts['FAIL']} failed"
                + (f", {counts['ERROR']} could not be checked." if counts["ERROR"] else ".")
            )
            worst = {"PASS": "success", "WARNING": "warning", "FAIL": "error"}[rules.status]
            order = ["", "success", "warning", "error"]
            tone = max(tone, worst, key=order.index)
        self.status.setText(" ".join(texts))
        set_tone(self.status, tone or None)
        set_frame(self.comparison, report.comparison, statistics=True)
        checks = report.checks_frame()
        checks["name"] = checks["name"].map(heading)
        checks["passed"] = checks["passed"].map({True: "yes", False: "no"})
        set_frame(self.checks, checks)
        issues = results.issues_frame()
        set_frame(
            self.issues,
            issues if len(issues) else pd.DataFrame({"message": ["No findings, before or after."]}),
            statistics=True,
        )
        set_frame(
            self.dtypes, pd.DataFrame(report.dtype_changes, columns=["column", "before", "after"])
        )
        self.warnings.clear()
        self.warnings.addItems(report.warnings or ["No warnings."])
        set_frame(self.history, readable_steps(history))
        self._show_rules(rules)

    def _show_rules(self, report: RuleReport) -> None:
        self.report = report
        frame = report.to_frame()
        set_frame(self.rules_table, frame[[*RULE_COLUMNS, "message"]], statistics=True)
        self.rule_buttons["Edit…"].setEnabled(bool(len(report)))
        self.rule_buttons["Remove"].setEnabled(bool(len(report)))
        self.rule_buttons["Save…"].setEnabled(bool(len(report)))
        self.rule_detail.setText("")
        set_tone(self.rule_detail, None)
        self.rule_detail.hide()
        self.violations.hide()
        self.rule_result.hide()

    def show_violations(self, row: int) -> None:
        """The records that violate a rule."""
        if self.report is None or row >= len(self.report) or self.state.engine is None:
            return
        result = self.report.results[row]
        self.rule_detail.setText(f"{result.rule.describe()}: {result.message}")
        set_tone(
            self.rule_detail,
            {"PASS": "success", "WARNING": "warning"}.get(result.status, "error"),
        )
        self.rule_result.show()
        self.rule_detail.show()
        listed = result.mask is not None and result.violations > 0
        self.violations.setVisible(listed)
        if listed and result.mask is not None:
            frame = self.engine._frame("current")
            rows = frame[result.mask.to_numpy(dtype=bool)].head(MAX_RECORDS)
            set_frame(self.violations, rows, show_index=True, highlight_missing=True)

    # -- editing rules -----------------------------------------------------------
    def _apply(self, rules: list[ValidationRule]) -> None:
        """Use ``rules`` from now on; the window then refreshes the page on display."""
        self.engine.set_rules(rules)
        self.tabs.setCurrentIndex(0)
        self.state.notify_data_changed()

    def _ready(self) -> bool:
        if self.state.engine is None:
            return False
        if self.state.tasks.busy:
            self.state.message.emit("Please wait for the current task to finish.")
            return False
        return True

    def _edit(self, rule: ValidationRule | None) -> ValidationRule | None:
        dialog = RuleDialog(self.state, rule, self)
        while dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                return dialog.build()
            except BABAError as exc:
                show_message(self, QMessageBox.Icon.Warning, "Check the rule", str(exc))
        return None

    def add_rule(self) -> None:
        if self._ready() and (rule := self._edit(None)) is not None:
            self._apply([*self.engine.rules, rule])

    def _selected_rows(self) -> list[int]:
        return sorted({i.row() for i in self.rules_table.selectedIndexes()})

    def edit_rule(self) -> None:
        rows = self._selected_rows()
        if not self._ready() or not rows:
            self.state.message.emit("Select a rule first.")
            return
        rules = self.engine.rules
        changed = self._edit(rules[rows[0]])
        if changed is not None:
            rules[rows[0]] = changed
            self._apply(rules)

    def remove_rules(self) -> None:
        rows = self._selected_rows()
        if not self._ready() or not rows:
            self.state.message.emit("Select a rule first.")
            return
        self._apply([r for i, r in enumerate(self.engine.rules) if i not in rows])

    def suggest_rules(self) -> None:
        """Add rules that describe the current data, after asking."""
        if not self._ready():
            return
        engine = self.engine
        known = {(r.kind, tuple(r.columns)) for r in engine.rules}

        def offer(found: Any) -> None:
            new = [r for r in found if (r.kind, tuple(r.columns)) not in known]
            if not new:
                self.state.message.emit("There is nothing to add to the current rules.")
                return
            listing = "\n".join(f"•  {r.describe()}" for r in new[:15])
            more = f"\n… and {len(new) - 15} more" if len(new) > 15 else ""
            if confirm(
                self,
                f"Add {len(new)} suggested rule(s)?",
                "These describe the data as it is now, so they pass today. They are useful for "
                "later versions of the data, not as proof that this one is right.\n\n"
                f"{listing}{more}",
                "Add rules",
            ):
                self._apply([*engine.rules, *new])

        self.state.run("Looking for rules", engine.suggest_rules, offer)

    def load(self) -> None:
        if not self._ready():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Load rules", "", "Validation rules (*.json)")
        if not path:
            return
        try:
            loaded = load_rules(path)
        except BABAError as exc:
            self.state.error.emit(str(exc))
            return
        known = [_content(r) for r in self.engine.rules]
        new = [r for r in loaded if _content(r) not in known]
        if new:
            self._apply([*self.engine.rules, *new])
        double = len(loaded) - len(new)
        self.state.message.emit(
            f"{len(new)} rule(s) loaded from {Path(path).name}"
            + (f"; {double} left out, because the same rule exists" if double else "")
        )

    def save(self) -> None:
        if not self._ready():
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save rules", "validation_rules.json", "Validation rules (*.json)"
        )
        if not path:
            return
        try:
            export_text(rules_to_json(self.engine.rules), path, protected=self.engine._protected())
        except BABAError as exc:
            self.state.error.emit(str(exc))
            return
        self.state.message.emit(f"Rules saved to {path}")
