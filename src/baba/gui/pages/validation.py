"""Validation page: before/after comparison, checks, history."""

from __future__ import annotations

from typing import Any

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QListWidget, QPushButton, QTabWidget, QWidget

from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets import make_table_view, set_frame, set_tone, status_label
from baba.validation.checks import ValidationReport


class ValidationPage(Page):
    title = "Validation"
    nav_icon = "nav-validation.svg"
    subtitle = "Confirm the cleaned data against the original before you export."

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.run_button = QPushButton("Run validation")
        self.run_button.setObjectName("primary")
        self.run_button.clicked.connect(self.refresh)
        self.layout_.addWidget(self.run_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self.status = status_label("Validation compares the original data with the cleaned data.")
        self.layout_.addWidget(self.status)
        self.tabs = QTabWidget()
        self.comparison = make_table_view()
        self.checks = make_table_view()
        self.dtypes = make_table_view()
        self.warnings = QListWidget()
        self.warnings.setWordWrap(True)
        self.history = make_table_view()
        self.tabs.addTab(self.comparison, "Before / after")
        self.tabs.addTab(self.checks, "Checks")
        self.tabs.addTab(self.dtypes, "Type changes")
        self.tabs.addTab(self.warnings, "Warnings")
        self.tabs.addTab(self.history, "Cleaning history")
        self.layout_.addWidget(self.tabs, 1)

    def refresh(self) -> None:
        if self.state.engine is None:
            return
        engine = self.engine
        self.state.run(
            "Validating", lambda: (engine.validate(), engine.history.to_frame()), self._show
        )

    def _show(self, result: Any) -> None:
        report: ValidationReport
        report, history = result
        failed = report.failed_checks()
        if self.state.engine is not None and not len(self.state.engine.history):
            self.status.setText("No cleaning has been applied yet; the datasets are identical.")
            set_tone(self.status, None)
        elif report.passed:
            self.status.setText(
                "Validation passed" + (f" with {len(failed)} warning(s)." if failed else ".")
            )
            set_tone(self.status, "warning" if failed else "success")
        else:
            self.status.setText(
                "Validation FAILED: "
                + "; ".join(c.message for c in failed if c.severity == "error")
            )
            set_tone(self.status, "error")
        set_frame(self.comparison, report.comparison)
        set_frame(self.checks, report.checks_frame())
        set_frame(
            self.dtypes, pd.DataFrame(report.dtype_changes, columns=["column", "before", "after"])
        )
        self.warnings.clear()
        self.warnings.addItems(report.warnings or ["No warnings."])
        set_frame(self.history, history)
