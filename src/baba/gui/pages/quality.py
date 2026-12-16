"""Data quality findings."""

from __future__ import annotations

import html
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QWidget,
)

from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets import set_tone, status_label
from baba.quality.checks import QualityReport
from baba.theme import SEVERITY_COLORS, TOKENS

HEADERS = ["Severity", "Issue", "Columns", "Affected", "Recommended correction", "Approval"]
SEVERITY_COLUMN = 0


class QualityPage(Page):
    title = "Data quality"
    nav_title = "Quality"
    nav_icon = "nav-quality.svg"
    subtitle = "Issues found in the data, ranked by severity, with the recommended fix."

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.summary = status_label()
        self.layout_.addWidget(self.summary)
        splitter = QSplitter(Qt.Orientation.Vertical)
        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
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
            f"{len(report)} finding(s): " + ", ".join(f"{n} {s}" for s, n in counts.items() if n)
            if len(report)
            else "No data quality issues detected."
        )
        serious = bool(counts.get("high") or counts.get("medium"))
        set_tone(self.summary, "warning" if serious else "success" if not len(report) else None)
        self.table.setRowCount(len(report))
        for row, issue in enumerate(report.issues):
            values = [
                issue.severity.capitalize(),
                issue.title,
                ", ".join(issue.columns) or "whole dataset",
                f"{issue.affected_count:,}",
                issue.recommendation,
                _approval_text(issue.safe_to_automate, issue.operation),
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(issue.description if col == 1 else value)
                if col == SEVERITY_COLUMN:
                    item.setForeground(QColor(SEVERITY_COLORS.get(issue.severity, TOKENS["text"])))
                    font = item.font()
                    font.setBold(issue.severity in ("high", "medium"))
                    item.setFont(font)
                if col == 3:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                self.table.setItem(row, col, item)
        self.table.resizeColumnsToContents()
        for col in range(self.table.columnCount()):
            self.table.setColumnWidth(col, min(self.table.columnWidth(col), 420))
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
        color = SEVERITY_COLORS.get(issue.severity, TOKENS["text"])
        muted = TOKENS["text_secondary"]
        self.detail.setHtml(
            f'<h3 style="margin-bottom:2px">{e(issue.title)}</h3>'
            f'<p style="color:{muted};margin-top:0">'
            f'<span style="color:{color};font-weight:600">{e(issue.severity.capitalize())}'
            f"</span> &nbsp;·&nbsp; {issue.affected_count:,} affected &nbsp;·&nbsp; "
            f"Columns: {e(', '.join(issue.columns)) or 'whole dataset'} &nbsp;·&nbsp; "
            f"ID {e(issue.issue_id)}</p>"
            f"<p>{e(issue.description)}</p>"
            f"<p><b>Recommended correction:</b> {e(issue.recommendation)}</p>"
            f"<p><b>Proposed operation:</b> {e(issue.operation or 'none (review only)')}"
            f" &nbsp;·&nbsp; {e(_approval_text(issue.safe_to_automate, issue.operation))}</p>"
        )


def _approval_text(safe: bool, operation: str | None) -> str:
    if operation is None:
        return "Review only"
    return "Safe, runs automatically" if safe else "Requires your approval"
