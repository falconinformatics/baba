"""Quality inspection: findings, score, charts and candidate keys."""

from __future__ import annotations

import html
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from baba import charts
from baba.cleaning import get_operation
from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets import (
    FigureWidget,
    PageTabs,
    fit_rows,
    make_table_view,
    set_frame,
    set_tone,
    status_label,
)
from baba.quality.checks import SEVERITY_ORDER, QualityIssue, QualityReport
from baba.quality.keys import UNIQUE
from baba.quality.keys import WITHOUT_DUPLICATES as NO_REPEATS
from baba.quality.score import ROW_CHECKS, QualityScore
from baba.theme import SEVERITY_COLORS, TOKENS

HEADERS = [
    "Severity",
    "Issue",
    "Columns",
    "Affected",
    "Recommended correction",
    "Approval",
    "Dimension",
]
#: Affected records listed below a finding.
MAX_ROWS_SHOWN = 500
#: Columns in the heat map: those with the lowest quality.
HEATMAP_COLUMNS = 14
#: Charts shrink to this height before anything has to be scrolled.
CHART_MIN_HEIGHT = 150
ALL = "All"
SEVERITY_COLUMN = 0


class QualityPage(Page):
    title = "Quality Inspection"
    nav_icon = "nav-quality.svg"
    subtitle = (
        "What is wrong with the data as it is now: findings by severity and quality dimension, "
        "how many records they affect, and what to do about them."
    )

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.summary = status_label()
        self.layout_.addWidget(self.summary)
        self.report: QualityReport | None = None
        self.score: QualityScore | None = None
        self.tabs = PageTabs()
        self.tabs.add_view(self._findings_tab(), "Findings")
        self.tabs.add_view(self._score_tab(), "Score")
        self.tabs.add_view(self._charts_tab(), "Charts")
        self.tabs.add_view(self._keys_tab(), "Keys and integrity")
        self.layout_.addWidget(self.tabs, 1)

    def _findings_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        row = QHBoxLayout()
        self.severity_filter = QComboBox()
        self.severity_filter.addItems([ALL, *(s.capitalize() for s in SEVERITY_ORDER)])
        self.dimension_filter = QComboBox()
        self.dimension_filter.addItem(ALL)
        self.column_filter = QComboBox()
        self.column_filter.addItem(ALL)
        for text, combo in (
            ("Severity", self.severity_filter),
            ("Dimension", self.dimension_filter),
            ("Column", self.column_filter),
        ):
            combo.setProperty("variant", "skySubtle")
            combo.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            combo.setMinimumContentsLength(2)
            combo.setMaximumWidth(220)
            combo.currentTextChanged.connect(lambda _: self._apply_filter())
            label = QLabel(text)
            label.setBuddy(combo)
            row.addWidget(label)
            row.addWidget(combo, 4)
            row.addSpacing(6)
        row.addStretch(1)
        self.rows_button = QPushButton("Show records")
        self.rows_button.setToolTip("List the records behind the selected finding")
        self.rows_button.clicked.connect(self.show_records)
        self.clean_button = QPushButton("Fix in Cleaning")
        self.clean_button.setToolTip("Go to the proposed operation for this finding")
        self.clean_button.clicked.connect(self.fix_in_cleaning)
        row.addWidget(self.rows_button)
        row.addWidget(self.clean_button)
        layout.addLayout(row)
        splitter = QSplitter(Qt.Orientation.Vertical)
        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.itemSelectionChanged.connect(self._show_detail)
        self.detail = QTextEdit()
        self.detail.setReadOnly(True)
        self.detail.document().setDocumentMargin(12)
        self.records = make_table_view()
        self.records.hide()
        splitter.addWidget(self.table)
        splitter.addWidget(self.detail)
        splitter.addWidget(self.records)
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 2)
        splitter.setStretchFactor(2, 3)
        layout.addWidget(splitter, 1)
        return page

    def _score_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.score_table = make_table_view()
        self.score_chart = FigureWidget()
        self.radar_chart = FigureWidget()
        for chart in (self.score_chart, self.radar_chart):
            chart.setMinimumHeight(CHART_MIN_HEIGHT)  # the page fits the window
        self.score_chart.mark_clicked.connect(self.filter_dimension)
        row = QHBoxLayout()
        row.addWidget(self.score_chart, 3)
        row.addWidget(self.radar_chart, 2)
        layout.addLayout(row, 1)
        layout.addWidget(self.score_table, 1)  # up to its last row (see fit_rows)
        return page

    def _charts_tab(self) -> QWidget:
        content = QWidget()
        content.setObjectName("pageContent")
        grid = QGridLayout(content)
        grid.setContentsMargins(0, 0, 0, 0)
        self.severity_chart, self.dimension_chart = FigureWidget(), FigureWidget()
        self.heatmap, self.scatter_chart = FigureWidget(), FigureWidget()
        self.severity_chart.mark_clicked.connect(
            lambda severity: self._filter(self.severity_filter, severity.capitalize())
        )
        self.dimension_chart.mark_clicked.connect(self.filter_dimension)
        for chart in (self.heatmap, self.scatter_chart):
            chart.mark_clicked.connect(lambda name: self._filter(self.column_filter, name))
        charts_ = (self.severity_chart, self.dimension_chart, self.heatmap, self.scatter_chart)
        for i, chart in enumerate(charts_):
            chart.setMinimumHeight(CHART_MIN_HEIGHT)
            grid.addWidget(chart, i // 2, i % 2)
            grid.setColumnStretch(i % 2, 1)
            grid.setRowStretch(i // 2, 2 + i // 2)
        # only these charts scroll in a low window, not the page with its buttons
        scroll = QScrollArea()
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(scroll)
        return page

    def _keys_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.keys_status = status_label()
        self.keys_status.setToolTip(
            "Columns (or pairs of columns) whose values identify a record. This is checked on "
            "the data; whether a column is meant to be a key is yours to decide. To check values "
            "against another file, add a “Reference check” rule on the Quality Assurance & "
            "Validation page."
        )
        layout.addWidget(self.keys_status)
        self.keys_table = make_table_view()
        layout.addWidget(self.keys_table, 1)
        return page

    # -- data -------------------------------------------------------------------
    def refresh(self) -> None:
        engine = self.engine

        def work() -> tuple[Any, ...]:
            report, score = engine.check_quality(), engine.quality_score()
            return (
                report,
                score,
                engine.candidate_keys(),
                [
                    charts.score_breakdown(score),
                    charts.score_radar(score),
                    charts.issues_by_severity(report),
                    charts.issues_by_dimension(report),
                    charts.column_heatmap(score, limit=HEATMAP_COLUMNS),
                    charts.completeness_validity(score),
                ],
            )

        self.state.run("Checking data quality", work, self._show)

    def _show(self, result: Any) -> None:
        report, score, keys, figures = result
        self.report, self.score = report, score
        widgets = (
            self.score_chart,
            self.radar_chart,
            self.severity_chart,
            self.dimension_chart,
            self.heatmap,
            self.scatter_chart,
        )
        for widget, figure in zip(widgets, figures, strict=True):
            widget.set_figure(figure)
        set_frame(self.score_table, score.to_frame(), statistics=True)
        fit_rows(self.score_table)
        # one readable line per column that is drawn, however small the window
        drawn = min(len(score.columns), HEATMAP_COLUMNS)
        self.heatmap.setMinimumHeight(max(200, 20 * drawn + 80))
        for described in (self.score_chart, self.score_table):
            described.setToolTip(score.method)
        set_frame(self.keys_table, keys, statistics=True)
        complete, after = (keys[keys["verdict"] == v]["columns"] for v in (UNIQUE, NO_REPEATS))
        if len(complete):
            text = f"{len(complete)} column(s) or pair(s) identify every record."
        elif len(after):
            names = " and ".join(after[:2])
            text = f"{names} will identify every record once the exact duplicate rows are removed."
        else:
            text = "No column, and no pair of columns that was tried, identifies every record."
        self.keys_status.setText(text)
        set_tone(self.keys_status, "success" if len(complete) else None)
        self._refill(self.dimension_filter, sorted(report.by_dimension()))
        self._refill(self.column_filter, self.engine.columns)
        self._fill_findings(report)

    @staticmethod
    def _refill(combo: QComboBox, items: list[str]) -> None:
        combo.blockSignals(True)
        combo.clear()
        combo.addItems([ALL, *items])
        combo.blockSignals(False)

    def _fill_findings(self, report: QualityReport) -> None:
        counts = report.severity_counts()
        overall = self.score.overall if self.score is not None else None
        scored = f"Quality score {overall:.1f} of 100. " if overall is not None else ""
        self.summary.setText(
            scored
            + f"{len(report)} finding(s): "
            + ", ".join(f"{n} {s}" for s, n in counts.items() if n)
            if len(report)
            else f"{scored}No data quality issues detected."
        )
        # The colour follows the worst finding: only a high one is alarming
        tone = "warning" if counts.get("high") else None if len(report) else "success"
        set_tone(self.summary, tone)
        self.table.setRowCount(len(report))
        for row, issue in enumerate(report.issues):
            values = [
                issue.severity.capitalize(),
                issue.title,
                ", ".join(issue.columns) or "whole dataset",
                issue.affected_text,
                issue.recommendation,
                _approval_text(issue.safe_to_automate, issue.operation),
                issue.dimension,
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
        self.table.clearSelection()
        self.records.hide()
        self.severity_filter.setCurrentIndex(0)
        self._apply_filter()

    # -- filtering ------------------------------------------------------------------
    def _filter(self, combo: QComboBox, value: str) -> None:
        """Show the findings with one value of a filter (the others are cleared)."""
        for other in (self.severity_filter, self.dimension_filter, self.column_filter):
            if other is not combo:
                other.setCurrentIndex(0)
        combo.setCurrentText(value)
        self.tabs.setCurrentIndex(0)

    def filter_dimension(self, name: str) -> None:
        self._filter(self.dimension_filter, name)

    def _apply_filter(self) -> None:
        if self.report is None:
            return
        severity = self.severity_filter.currentText().lower()
        dimension, column = self.dimension_filter.currentText(), self.column_filter.currentText()
        first = None
        for row, issue in enumerate(self.report.issues):
            visible = (
                severity in (ALL.lower(), issue.severity)
                and (self.dimension_filter.currentIndex() <= 0 or dimension == issue.dimension)
                and (self.column_filter.currentIndex() <= 0 or column in issue.columns)
            )
            self.table.setRowHidden(row, not visible)
            if visible and first is None:
                first = row
        if first is None:
            self.table.clearSelection()
            self.detail.setPlainText("No finding matches these filters.")
            self.rows_button.setEnabled(False)
            self.clean_button.setEnabled(False)
        else:
            self.table.selectRow(first)

    def open_target(self, target: dict[str, Any]) -> None:
        if "column" in target:
            self._filter(self.column_filter, str(target["column"]))
        elif self.report is not None and "check" in target:
            self.tabs.setCurrentIndex(0)
            for row, issue in enumerate(self.report.issues):
                if issue.check == target["check"]:
                    self.table.selectRow(row)

    # -- the selected finding -----------------------------------------------------------
    def _selected(self) -> QualityIssue | None:
        rows = self.table.selectionModel().selectedRows()
        if self.report is None or not rows:
            return None
        return self.report.issues[rows[0].row()]

    def show_records(self) -> None:
        """List the records behind the selected finding."""
        issue = self._selected()
        if issue is None or self.state.engine is None:
            return
        engine = self.engine

        def show(frame: Any) -> None:
            if frame is None:
                self.records.hide()
                self.state.message.emit("This finding is about a column, not single records.")
                return
            set_frame(self.records, frame, show_index=True, highlight_missing=True)
            self.records.show()

        def work() -> Any:
            found = engine.issue_rows(issue)
            return None if found is None else found.head(MAX_ROWS_SHOWN)

        self.state.run("Finding the records", work, show)

    def fix_in_cleaning(self) -> None:
        """Open the Cleaning page with the operation proposed for the selected finding."""
        issue = self._selected()
        if issue is not None and issue.operation is not None:
            self.state.go("CleaningPage", operation=issue.operation, columns=list(issue.columns))

    def _show_detail(self) -> None:
        issue = self._selected()
        if issue is None:
            return
        self.records.hide()
        rows = issue.check in ROW_CHECKS
        self.rows_button.setEnabled(rows)
        self.rows_button.setToolTip(
            "List the records behind the selected finding"
            if rows
            else "This finding is about a column as a whole, not about single records"
        )
        self.clean_button.setEnabled(issue.operation is not None)
        self.clean_button.setToolTip(
            "Go to the proposed operation for this finding"
            if issue.operation
            else "There is no operation for this finding: it needs your judgement"
        )
        e = html.escape
        proposed = get_operation(issue.operation).label if issue.operation else "none (review only)"
        color = SEVERITY_COLORS.get(issue.severity, TOKENS["text"])
        muted = TOKENS["text_secondary"]
        self.detail.setHtml(
            f'<h3 style="margin-bottom:2px">{e(issue.title)}</h3>'
            f'<p style="color:{muted};margin-top:0">'
            f'<span style="color:{color};font-weight:600">{e(issue.severity.capitalize())}'
            f"</span> &nbsp;·&nbsp; {issue.affected_text} affected &nbsp;·&nbsp; "
            f"Columns: {e(', '.join(issue.columns)) or 'whole dataset'} &nbsp;·&nbsp; "
            f"{e(issue.dimension)} &nbsp;·&nbsp; ID {e(issue.issue_id)}</p>"
            f"<p>{e(issue.description)}</p>"
            f"<p><b>Recommended correction:</b> {e(issue.recommendation)}</p>"
            f"<p><b>Proposed operation:</b> {e(proposed)}"
            f" &nbsp;·&nbsp; {e(_approval_text(issue.safe_to_automate, issue.operation))}</p>"
        )


def _approval_text(safe: bool, operation: str | None) -> str:
    if operation is None:
        return "Review only"
    return "Safe, runs automatically" if safe else "Requires your approval"
