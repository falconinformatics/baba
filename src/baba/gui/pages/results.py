"""Results: the outcome of the session, compared with the data as loaded."""

from __future__ import annotations

from typing import Any

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from baba import charts
from baba.eda.inference import NUMERIC
from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets import (
    CardGrid,
    FigureWidget,
    PageTabs,
    WrappedLabel,
    make_table_view,
    panel,
    readable_steps,
    set_frame,
    set_tone,
    status_label,
)
from baba.results import NEW, REMAINING, RESOLVED, SessionResults

CARDS = [
    "Rows",
    "Columns",
    "Missing cells",
    "Duplicate rows",
    "Quality score",
    "Findings",
    "Cleaning steps",
    "Feature steps",
]
STATUS_TEXT = {
    "PASS": ("success", "PASS: every check and rule holds for the current data."),
    "WARNING": ("warning", "WARNING: nothing failed, but some checks or rules need a look."),
    "FAIL": ("error", "FAIL: a check or a rule does not hold for the current data."),
}
#: Without rules nothing says whether the values are right, only that the cleaning was sound.
NO_RULES = "PASS: the built-in checks hold. You have not defined rules of your own yet."


def _change(before: float | None, after: float | None, digits: int = 0) -> str:
    """``1,200`` when nothing changed, else ``1,300 → 1,200``."""
    texts = ["n/a" if v is None else f"{v:,.{digits}f}" for v in (before, after)]
    return texts[1] if texts[0] == texts[1] else f"{texts[0]} → {texts[1]}"


class ResultsPage(Page):
    title = "Results"
    nav_icon = "nav-results.svg"
    subtitle = "What the session achieved: the current data compared with the data as loaded."

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.results: SessionResults | None = None
        self.status = status_label()
        self.layout_.addWidget(self.status)
        self.tabs = PageTabs()
        self.tabs.add_view(self._summary_tab(), "Summary")
        self.tabs.add_view(self._charts_tab(), "Before and after")
        self.tabs.add_view(self._findings_tab(), "Findings")
        self.columns_table = make_table_view()
        self.tabs.add_view(self.columns_table, "Columns")
        self.operations_table = make_table_view(empty="No cleaning operation has been applied yet.")
        self.features_table = make_table_view(empty="No column has been created yet.")
        steps = QWidget()
        steps_layout = QVBoxLayout(steps)
        steps_layout.addWidget(panel(self.operations_table, title="Cleaning operations"), 1)
        steps_layout.addWidget(panel(self.features_table, title="Feature engineering"), 1)
        self.tabs.add_view(steps, "Steps")
        self.layout_.addWidget(self.tabs, 1)

    def _summary_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.cards = CardGrid(CARDS)
        layout.addWidget(self.cards)
        self.observations = WrappedLabel()
        self.observations.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(panel(self.observations, title="Observations"))
        self.score_chart = FigureWidget()
        self.score_chart.setMinimumHeight(200)
        self.scores_table = make_table_view()
        row = QHBoxLayout()
        row.addWidget(self.score_chart, 5)
        row.addWidget(self.scores_table, 4)
        layout.addLayout(row, 1)
        return page

    def _charts_tab(self) -> QWidget:
        content = QWidget()
        content.setObjectName("pageContent")
        grid = QGridLayout(content)
        grid.setContentsMargins(0, 0, 8, 0)
        self.counts_chart, self.missing_chart = FigureWidget(), FigureWidget()
        self.issues_chart, self.distribution_chart = FigureWidget(), FigureWidget()
        self.radar_chart, self.types_chart = FigureWidget(), FigureWidget()
        self.issues_chart.mark_clicked.connect(self.show_findings)
        self.column_combo = QComboBox()
        self.column_combo.setProperty("variant", "skySubtle")
        self.column_combo.setAccessibleName("Column to compare")
        self.column_combo.currentTextChanged.connect(lambda _: self._draw_distribution())
        distribution = QWidget()
        distribution_layout = QVBoxLayout(distribution)
        distribution_layout.setContentsMargins(0, 0, 0, 0)
        distribution_layout.addWidget(self.column_combo)
        distribution_layout.addWidget(self.distribution_chart, 1)
        cells: list[QWidget] = [
            self.counts_chart,
            self.issues_chart,
            self.missing_chart,
            distribution,
            self.radar_chart,
            self.types_chart,
        ]
        for i, cell in enumerate(cells):
            cell.setMinimumHeight(290 if i < 2 else 330)
            grid.addWidget(cell, i // 2, i % 2)
            grid.setColumnStretch(i % 2, 1)
        scroll = QScrollArea()
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(scroll)
        return page

    def _findings_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        row = QHBoxLayout()
        self.finding_filter = QComboBox()
        self.finding_filter.setProperty("variant", "skySubtle")
        self.finding_filter.addItem("All findings", "")
        for status in (RESOLVED, REMAINING, NEW):
            self.finding_filter.addItem(status.capitalize(), status)
        self.finding_filter.currentTextChanged.connect(lambda _: self._show_findings())
        label = QLabel("Show")
        label.setBuddy(self.finding_filter)
        row.addWidget(label)
        row.addWidget(self.finding_filter)
        row.addStretch(1)
        layout.addLayout(row)
        self.findings_table = make_table_view()
        layout.addWidget(self.findings_table, 1)
        return page

    # -- data --------------------------------------------------------------------
    def refresh(self) -> None:
        engine = self.engine

        def work() -> tuple[Any, ...]:
            results = engine.results()
            before, after = results.before, results.after
            counts = {s: len(results.by_status(s)) for s in (RESOLVED, REMAINING, NEW)}
            rows: list[tuple[str, float, float]] = [
                ("Rows", before.rows, after.rows),
                ("Columns", before.columns, after.columns),
                ("Missing cells", before.missing_cells, after.missing_cells),
                ("Duplicate rows", before.duplicate_rows, after.duplicate_rows),
            ]
            original, current = engine._frame("original"), engine._frame("current")
            return (
                results,
                engine.history.to_frame(),
                engine.feature_log(),
                charts.score_change(results.scores_frame()),
                charts.counts_change(rows, "Size and gaps, original and current"),
                charts.issue_change(counts[RESOLVED], counts[REMAINING], counts[NEW]),
                charts.missing_change(original, current, engine.config),
                charts.score_radar(results.score_after, before=results.score_before),
                charts.type_composition(after),
            )

        self.state.run("Comparing with the original", work, self._show)

    def _show(self, payload: Any) -> None:
        results, history, features, *figures = payload
        self.results = results
        tone, text = STATUS_TEXT[results.status]
        if results.status == "PASS" and not len(results.rules):
            text = NO_RULES
        if not results.operations and not results.features:
            text = f"{text} Nothing has been changed yet, so before and after are the same."
        self.status.setText(text)
        set_tone(self.status, tone)
        before, after = results.before, results.after
        done = [r for r in results.operations if r.status == "success"]
        self.cards.set_values(
            {
                "Rows": _change(before.rows, after.rows),
                "Columns": _change(before.columns, after.columns),
                "Missing cells": _change(before.missing_cells, after.missing_cells),
                "Duplicate rows": _change(before.duplicate_rows, after.duplicate_rows),
                "Quality score": _change(
                    results.score_before.overall, results.score_after.overall, 1
                ),
                "Findings": _change(results.findings_before, results.findings_after),
                "Cleaning steps": f"{len(done):,}",
                "Feature steps": f"{len(results.features):,}",
            }
        )
        self.observations.setText("\n".join(f"•  {o}" for o in results.observations))
        for widget, figure in zip(
            (
                self.score_chart,
                self.counts_chart,
                self.issues_chart,
                self.missing_chart,
                self.radar_chart,
                self.types_chart,
            ),
            figures,
            strict=True,
        ):
            widget.set_figure(figure)
        set_frame(self.scores_table, results.scores_frame().round(2), statistics=True)
        set_frame(self.columns_table, results.types_frame())
        set_frame(self.operations_table, readable_steps(history))
        set_frame(self.features_table, features)
        self._show_findings()
        shared = [
            c
            for c, kind in after.column_types.items()
            if kind == NUMERIC and before.column_types.get(c) == NUMERIC
        ]
        # A column whose values changed is the interesting one to start with.
        changed = {c for r in done for c in r.modified_columns}
        shared.sort(key=lambda c: c not in changed)
        current = self.column_combo.currentText()
        self.column_combo.blockSignals(True)
        self.column_combo.clear()
        self.column_combo.addItems(shared)
        if current in shared and changed <= {current}:
            self.column_combo.setCurrentText(current)
        self.column_combo.blockSignals(False)
        self._draw_distribution()

    def show_findings(self, status: str) -> None:
        """Open the Findings tab for ``resolved``, ``remaining`` or ``new``."""
        self.finding_filter.setCurrentIndex(self.finding_filter.findData(status))
        self.tabs.setCurrentIndex(2)

    def _show_findings(self) -> None:
        if self.results is None:
            return
        frame = self.results.issues_frame()
        if self.finding_filter.currentIndex() > 0:
            frame = frame[frame["status"] == self.finding_filter.currentData()]
        if frame.empty:
            frame = pd.DataFrame({"message": ["No findings of this kind."]})
        set_frame(self.findings_table, frame, statistics=True)

    def _draw_distribution(self) -> None:
        name = self.column_combo.currentText()
        if self.state.engine is None:
            return
        if not name:
            self.distribution_chart.show_text("There is no numeric column in both versions.")
            return
        engine = self.engine
        self.distribution_chart.load(
            lambda: charts.distribution_change(
                engine._frame("original")[name],
                engine._frame("current")[name],
                name,
                engine.config,
            )
        )
