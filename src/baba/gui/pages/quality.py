"""Data quality findings."""

from __future__ import annotations

import html
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QWidget,
)

from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.quality.checks import QualityReport

SEVERITY_COLORS = {"high": "#c2364a", "medium": "#c9731f", "low": "#1f7fb8", "info": "#6b8597"}
HEADERS = ["ID", "Severity", "Issue", "Columns", "Affected", "Proposed action", "Automation"]


class QualityPage(Page):
    title = "Data quality"
    subtitle = "Issues found in the data, ranked by severity, with the recommended fix."

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.summary = QLabel()
        self.layout_.addWidget(self.summary)
        splitter = QSplitter(Qt.Orientation.Vertical)
        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemSelectionChanged.connect(self._show_detail)
        self.detail = QTextEdit()
        self.detail.setReadOnly(True)
        splitter.addWidget(self.table)
        splitter.addWidget(self.detail)
        splitter.setStretchFactor(0, 3)
        self.layout_.addWidget(splitter, 1)
        self.report: QualityReport | None = None

    def refresh(self) -> None:
        self.state.run("Checking data quality", self.engine.check_quality, self._show)

    def _show(self, report: Any) -> None:
        self.report = report
        counts = report.severity_counts()
        self.summary.setText(
            f"{len(report)} finding(s): " + ", ".join(f"{n} {s}" for s, n in counts.items())
            if len(report)
            else "No data quality issues detected."
        )
        self.table.setRowCount(len(report))
        for row, issue in enumerate(report.issues):
            automation = (
                "Safe (automatic)"
                if issue.safe_to_automate
                else "Needs approval"
                if issue.operation
                else "Review only"
            )
            values = [
                issue.issue_id,
                issue.severity,
                issue.title,
                ", ".join(issue.columns),
                str(issue.affected_count),
                issue.operation or "-",
                automation,
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col == 1:
                    item.setForeground(QColor(SEVERITY_COLORS.get(issue.severity, "#000")))
                self.table.setItem(row, col, item)
        self.table.resizeColumnsToContents()
        if len(report):
            self.table.selectRow(0)
        else:
            self.detail.clear()

    def _show_detail(self) -> None:
        if self.report is None:
            return
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        issue = self.report.issues[rows[0].row()]
        e = html.escape
        self.detail.setHtml(
            f"<h3>{e(issue.title)}</h3>"
            f"<p><b>Severity:</b> {issue.severity} &nbsp; <b>Affected:</b> "
            f"{issue.affected_count}</p>"
            f"<p><b>Columns:</b> {e(', '.join(issue.columns)) or 'whole dataset'}</p>"
            f"<p>{e(issue.description)}</p>"
            f"<p><b>Recommendation:</b> {e(issue.recommendation)}</p>"
            f"<p><b>Proposed action:</b> {e(issue.operation or 'none (review only)')}"
            + (
                " — safe to automate"
                if issue.safe_to_automate
                else " — requires your approval"
                if issue.operation
                else ""
            )
            + "</p>"
        )
