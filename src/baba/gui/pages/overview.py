"""Dataset overview dashboard."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QScrollArea, QVBoxLayout, QWidget

from baba import charts
from baba.eda.inference import MIXED
from baba.eda.overview import DatasetOverview, format_bytes
from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets import CardGrid, FigureWidget, set_tone, status_label

#: The figures that say most. The number of columns of each type, the unique and the empty
#: rows and columns follow in one line below them.
CARDS = [
    "Rows",
    "Columns",
    "Completeness",
    "Quality score",
    "Missing cells",
    "Complete rows",
    "Duplicate rows",
    "Memory",
]


class OverviewPage(Page):
    title = "Dataset overview"
    nav_title = "Overview"
    nav_icon = "nav-overview.svg"
    subtitle = "Size, completeness and structure of the dataset at a glance."

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        content = QWidget()
        content.setObjectName("pageContent")
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 8, 0)
        body.setSpacing(12)
        self.cards = CardGrid(CARDS)
        self.cards.cards["Completeness"].setToolTip(
            "Share of cells that hold a value. The quality score also counts blank text as missing."
        )
        body.addWidget(self.cards)
        self.indicators = status_label()
        body.addWidget(self.indicators)
        grid = QGridLayout()
        grid.setSpacing(12)
        self.types_chart = FigureWidget()
        self.shares_chart = FigureWidget()
        self.missing_chart = FigureWidget()
        self.columns_chart = FigureWidget()
        for i, chart in enumerate(self._charts()):
            chart.setMinimumHeight(330)
            grid.addWidget(chart, i // 2, i % 2)
            grid.setColumnStretch(i % 2, 1)
        body.addLayout(grid, 1)
        self.types_chart.mark_clicked.connect(lambda kind: state.go("EDAPage", types=kind))
        self.missing_chart.mark_clicked.connect(lambda name: state.go("EDAPage", column=name))
        self.columns_chart.mark_clicked.connect(lambda name: state.go("QualityPage", column=name))
        self.shares_chart.mark_clicked.connect(self._open_share)
        scroll = QScrollArea()
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        self.layout_.addWidget(scroll, 1)

    def _charts(self) -> list[FigureWidget]:
        return [self.types_chart, self.shares_chart, self.missing_chart, self.columns_chart]

    def _open_share(self, part: str) -> None:
        if part in ("missing", "filled", "with gaps", "complete"):
            self.state.go("EDAPage", tab="Missing values")
        else:
            self.state.go("QualityPage", check="duplicate_rows")

    def refresh(self) -> None:
        engine = self.engine

        def work() -> tuple[Any, ...]:
            # Charts are built in the worker too, so the GUI thread never scans the data.
            overview, score = engine.overview(), engine.quality_score()
            frame = engine._frame("current")
            return (
                overview,
                score,
                charts.type_composition(overview),
                charts.data_shares(overview),
                charts.completeness_by_column(frame, engine.config),
                charts.column_heatmap(score, limit=12),
            )

        self.state.run("Computing overview", work, self._show)

    def _show(self, result: Any) -> None:
        o: DatasetOverview
        o, score, *figures = result
        self.cards.set_values(
            {
                "Rows": f"{o.rows:,}",
                "Columns": f"{o.columns:,}",
                "Completeness": f"{o.completeness_percent:.1f}%",
                "Quality score": "n/a" if score.overall is None else f"{score.overall:.1f}",
                "Missing cells": f"{o.missing_cells:,} ({o.missing_percent:.1f}%)",
                "Complete rows": f"{o.complete_rows:,}",
                "Duplicate rows": f"{o.duplicate_rows:,} ({o.duplicate_percent:.1f}%)",
                "Memory": format_bytes(o.memory_bytes),
            }
        )
        self.cards.set_warning("Missing cells", o.missing_cells > 0)
        self.cards.set_warning("Duplicate rows", o.duplicate_rows > 0)
        self.cards.setToolTip(
            f"Column types: {o.numeric_columns:,} numerical, {o.categorical_columns:,} "
            f"categorical, {o.boolean_columns:,} boolean, {o.datetime_columns:,} date/time, "
            f"{o.other_columns:,} other or mixed.   Unique rows: "
            f"{o.rows - o.duplicate_rows:,}.   Empty rows: {o.empty_rows:,}.   "
            f"Empty columns: {len(o.empty_columns):,}."
        )
        # what the cards above do not say already
        notes = [f"{o.empty_rows:,} fully empty row(s)."] if o.empty_rows else []
        if o.empty_columns:
            named = f" ({', '.join(o.empty_columns[:3])})" if len(o.empty_columns) <= 3 else ""
            effect = "" if o.complete_rows else ": no row is complete until they are removed"
            notes.append(f"{len(o.empty_columns):,} fully empty column(s){named}{effect}.")
        if o.type_counts.get(MIXED):
            notes.append(f"{o.type_counts[MIXED]:,} column(s) with mixed value types.")
        self.indicators.setText("  •  ".join(notes))
        set_tone(self.indicators, "warning")
        for widget, figure in zip(self._charts(), figures, strict=True):
            widget.set_figure(figure)
