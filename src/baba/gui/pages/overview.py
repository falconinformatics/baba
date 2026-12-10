"""Dataset overview dashboard."""

from __future__ import annotations

from typing import Any

from matplotlib.figure import Figure
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from baba.eda import visualization as viz
from baba.eda.overview import DatasetOverview, format_bytes
from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets import CardGrid, FigureWidget

CARDS = [
    "Rows",
    "Columns",
    "Completeness",
    "Missing cells",
    "Numerical",
    "Categorical",
    "Boolean",
    "Date/time",
    "Other / mixed",
    "Duplicate rows",
    "Empty rows / columns",
    "Memory",
]


def type_distribution_figure(overview: DatasetOverview) -> Figure:
    fig = Figure(figsize=(5, 3), layout="constrained")
    ax = fig.add_subplot()
    items = [(k, v) for k, v in overview.type_counts.items() if v]
    palette = [viz.PRIMARY, viz.SECONDARY, "#7a9be0", "#8fd3c7", "#b6c9f0", viz.MUTED]
    bars = ax.bar(
        [k for k, _ in items],
        [v for _, v in items],
        color=[palette[i % len(palette)] for i in range(len(items))],
        width=0.6,
    )
    ax.bar_label(bars, padding=3, color=viz.INK, fontsize=9)
    ax.set_title("Columns by detected type")
    ax.set_ylabel("Columns")
    ax.margins(y=0.15)
    return viz.apply_theme(fig, grid="y")


class OverviewPage(Page):
    title = "Dataset overview"
    subtitle = "Size, completeness and structure of the dataset at a glance."

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.cards = CardGrid(CARDS)
        self.layout_.addWidget(self.cards)
        self.indicators = QLabel()
        self.indicators.setWordWrap(True)
        self.layout_.addWidget(self.indicators)
        charts = QHBoxLayout()
        self.types_chart = FigureWidget()
        self.missing_chart = FigureWidget()
        charts.addWidget(self.types_chart)
        charts.addWidget(self.missing_chart)
        self.layout_.addLayout(charts, 1)

    def refresh(self) -> None:
        engine = self.engine
        self.state.run("Computing overview", lambda: (engine.overview(), engine.data), self._show)

    def _show(self, result: Any) -> None:
        overview, data = result
        o: DatasetOverview = overview
        self.cards.set_values(
            {
                "Rows": f"{o.rows:,}",
                "Columns": f"{o.columns}",
                "Completeness": f"{o.completeness_percent:.1f}%",
                "Missing cells": f"{o.missing_cells:,} ({o.missing_percent:.1f}%)",
                "Numerical": o.numeric_columns,
                "Categorical": o.categorical_columns,
                "Boolean": o.boolean_columns,
                "Date/time": o.datetime_columns,
                "Other / mixed": o.other_columns,
                "Duplicate rows": f"{o.duplicate_rows:,} ({o.duplicate_percent:.1f}%)",
                "Empty rows / columns": f"{o.empty_rows:,} / {len(o.empty_columns)}",
                "Memory": format_bytes(o.memory_bytes),
            }
        )
        notes = list(o.quality_indicators)
        if self.state.engine is not None and len(self.state.engine.history):
            notes.insert(0, "Showing the cleaned (working) dataset.")
        self.indicators.setText("  •  ".join(notes))
        self.types_chart.set_figure(type_distribution_figure(o))
        self.missing_chart.set_figure(viz.missing_values_chart(data))
