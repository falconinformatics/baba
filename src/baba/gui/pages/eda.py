"""EDA dashboard: statistics, column detail, missing values, correlation, scatter, outliers."""

from __future__ import annotations

import html
from typing import Any

import pandas as pd
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from baba.eda import EDAResult
from baba.eda.inference import BOOLEAN, CATEGORICAL, MIXED, NUMERIC
from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets import FigureWidget, make_table_view, set_frame
from baba.theme import TOKENS


def _fmt(value: Any) -> str:
    if value is None:
        return "–"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:,.4g}" if abs(value) < 1e6 else f"{value:.4e}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def _rows(pairs: list[tuple[str, Any]]) -> str:
    muted = TOKENS["text_secondary"]
    return "".join(
        f'<tr><td style="color:{muted};padding:2px 14px 2px 0">{html.escape(k)}</td>'
        f"<td>{html.escape(_fmt(v))}</td></tr>"
        for k, v in pairs
    )


def column_detail_html(details: dict[str, Any]) -> str:
    """Readable summary of one column profile (``ColumnProfile.to_dict()``)."""
    e = html.escape
    parts = [
        f'<h3 style="margin:0">{e(str(details["name"]))}</h3>',
        f'<p style="color:{TOKENS["text_secondary"]};margin-top:2px">'
        f"{e(str(details['semantic_type']))} · stored as {e(str(details['storage_dtype']))}</p>",
        "<table>"
        + _rows(
            [
                ("Values", details["count"]),
                ("Missing", f"{details['missing']:,} ({details['missing_percent']:.1f}%)"),
                ("Distinct", f"{details['distinct']:,} ({details['distinct_percent']:.1f}%)"),
                ("Most frequent", details["mode"]),
                ("Frequency of mode", details["mode_frequency"]),
                ("Constant", details["is_constant"]),
                ("Potential identifier", details["is_potential_identifier"]),
            ]
        )
        + "</table>",
    ]
    numeric = details.get("numeric")
    if numeric:
        keys = ["mean", "std", "min", "q1", "median", "q3", "max", "iqr", "skewness", "kurtosis"]
        parts.append("<h4>Statistics</h4><table>")
        parts.append(_rows([(k, numeric.get(k)) for k in keys]))
        parts.append(
            _rows([("zeros", numeric.get("zeros")), ("negatives", numeric.get("negatives"))])
        )
        if numeric.get("infinite_count"):
            parts.append(_rows([("infinite values", numeric["infinite_count"])]))
        parts.append("</table>")
        notes = numeric.get("notes") or []
        if notes:
            parts.append("<ul>" + "".join(f"<li>{e(n)}</li>" for n in notes) + "</ul>")
    categorical = details.get("categorical")
    if categorical:
        parts.append("<h4>Most frequent values</h4><table>")
        parts.append(
            _rows(
                [
                    (str(t["value"]), f"{t['count']:,} ({100 * t['proportion']:.1f}%)")
                    for t in categorical["top_values"][:15]
                ]
            )
        )
        parts.append("</table>")
        if categorical.get("other_count"):
            parts.append(f"<p>{categorical['other_count']:,} other value(s) not listed.</p>")
    boolean = details.get("boolean")
    if boolean:
        parts.append("<h4>Boolean</h4><table>" + _rows(list(boolean.items())) + "</table>")
    dt = details.get("datetime")
    if dt:
        parts.append(
            "<h4>Dates</h4><table>"
            + _rows(
                [("earliest", dt["min"]), ("latest", dt["max"]), ("range (days)", dt["range_days"])]
            )
            + "</table>"
        )
        parts.extend(f"<p>{e(n)}</p>" for n in dt.get("notes") or [])
    flags = details.get("flags") or []
    if flags:
        warn = TOKENS["warning_text"]
        parts.append(
            f'<h4 style="color:{warn}">Findings</h4><ul>'
            + "".join(f"<li>{e(str(x))}</li>" for x in flags)
            + "</ul>"
        )
    return "".join(parts)


def _tab(*widgets: QWidget, layout: QVBoxLayout | None = None) -> QWidget:
    page = QWidget()
    lay = layout or QVBoxLayout()
    page.setLayout(lay)
    for widget in widgets:
        lay.addWidget(widget)
    return page


class EDAPage(Page):
    title = "Exploratory data analysis"
    nav_title = "EDA"
    subtitle = "Distributions, statistics, correlations and outliers for every column."

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.result: EDAResult | None = None
        self.tabs = QTabWidget()
        self.layout_.addWidget(self.tabs, 1)

        # Statistics
        self.stats_table = make_table_view()
        self.tabs.addTab(_tab(self.stats_table), "Statistics")

        # Column detail
        detail = QWidget()
        detail_layout = QVBoxLayout(detail)
        row = QHBoxLayout()
        row.addWidget(QLabel("Column"))
        self.column_combo = QComboBox()
        self.column_combo.currentTextChanged.connect(self.show_column)
        self.chart_kind = QComboBox()
        self.chart_kind.currentTextChanged.connect(
            lambda _: self.show_column(self.column_combo.currentText())
        )
        row.addWidget(self.column_combo, 1)
        row.addWidget(QLabel("Chart"))
        row.addWidget(self.chart_kind)
        detail_layout.addLayout(row)
        splitter = QSplitter()
        self.column_text = QTextEdit()
        self.column_text.setReadOnly(True)
        self.column_chart = FigureWidget()
        splitter.addWidget(self.column_text)
        splitter.addWidget(self.column_chart)
        splitter.setStretchFactor(1, 2)
        detail_layout.addWidget(splitter, 1)
        self.tabs.addTab(detail, "Column detail")

        # Missing values
        self.missing_table = make_table_view()
        self.missing_chart = FigureWidget()
        self.missing_summary = QLabel()
        self.missing_summary.setWordWrap(True)
        missing_split = QSplitter()
        missing_split.addWidget(self.missing_table)
        missing_split.addWidget(self.missing_chart)
        self.tabs.addTab(_tab(self.missing_summary, missing_split), "Missing values")

        # Correlation
        corr = QWidget()
        corr_layout = QVBoxLayout(corr)
        row = QHBoxLayout()
        row.addWidget(QLabel("Method"))
        self.corr_method = QComboBox()
        self.corr_method.addItems(["pearson", "spearman"])
        self.corr_method.currentTextChanged.connect(lambda _: self.show_correlation())
        row.addWidget(self.corr_method)
        row.addStretch(1)
        corr_layout.addLayout(row)
        self.corr_note = QLabel()
        self.corr_note.setWordWrap(True)
        corr_layout.addWidget(self.corr_note)
        corr_split = QSplitter()
        self.corr_chart = FigureWidget()
        self.corr_table = make_table_view()
        corr_split.addWidget(self.corr_chart)
        corr_split.addWidget(self.corr_table)
        corr_split.setStretchFactor(0, 2)
        corr_layout.addWidget(corr_split, 1)
        self.tabs.addTab(corr, "Correlation")

        # Scatter
        scatter = QWidget()
        scatter_layout = QVBoxLayout(scatter)
        row = QHBoxLayout()
        self.scatter_x = QComboBox()
        self.scatter_y = QComboBox()
        plot_button = QPushButton("Plot")
        plot_button.clicked.connect(self.show_scatter)
        row.addWidget(QLabel("X"))
        row.addWidget(self.scatter_x, 1)
        row.addWidget(QLabel("Y"))
        row.addWidget(self.scatter_y, 1)
        row.addWidget(plot_button)
        scatter_layout.addLayout(row)
        self.scatter_chart = FigureWidget()
        scatter_layout.addWidget(self.scatter_chart, 1)
        self.tabs.addTab(scatter, "Scatter")

        # Outliers
        out = QWidget()
        out_layout = QVBoxLayout(out)
        row = QHBoxLayout()
        row.addWidget(QLabel("Method"))
        self.outlier_method = QComboBox()
        self.outlier_method.addItems(["iqr", "zscore"])
        self.outlier_method.currentTextChanged.connect(lambda _: self.show_outliers())
        row.addWidget(self.outlier_method)
        row.addStretch(1)
        out_layout.addLayout(row)
        self.outlier_note = QLabel()
        self.outlier_note.setWordWrap(True)
        out_layout.addWidget(self.outlier_note)
        self.outlier_table = make_table_view()
        out_layout.addWidget(self.outlier_table, 1)
        self.tabs.addTab(out, "Outliers")

    def refresh(self) -> None:
        engine = self.engine
        self.state.run("Running exploratory analysis", engine.analyze, self._show)

    def _show(self, result: Any) -> None:
        self.result = result
        assert self.result is not None
        set_frame(self.stats_table, self.result.profile.to_frame())
        columns = list(self.result.profile.columns)
        self.column_combo.blockSignals(True)
        self.column_combo.clear()
        self.column_combo.addItems(columns)
        self.column_combo.blockSignals(False)
        numeric = [p.name for p in self.result.profile if p.semantic_type == NUMERIC]
        for combo, default in ((self.scatter_x, 0), (self.scatter_y, 1)):
            combo.clear()
            combo.addItems(numeric)
            if len(numeric) > default:
                combo.setCurrentIndex(default)
        if columns:
            self.show_column(columns[0])
        self.show_missing()
        self.show_correlation()
        self.show_outliers()
        if len(numeric) >= 2:
            self.show_scatter()

    def show_column(self, name: str) -> None:
        if self.result is None or not name or name not in self.result.profile.columns:
            return
        p = self.result.profile[name]
        kinds = (
            ["histogram", "boxplot"]
            if p.semantic_type == NUMERIC
            else (["bar"] if p.semantic_type in (CATEGORICAL, BOOLEAN, MIXED) else [])
        )
        if [self.chart_kind.itemText(i) for i in range(self.chart_kind.count())] != kinds:
            self.chart_kind.blockSignals(True)
            self.chart_kind.clear()
            self.chart_kind.addItems(kinds)
            self.chart_kind.blockSignals(False)
        self.column_text.setHtml(column_detail_html(p.to_dict()))
        kind = self.chart_kind.currentText()
        if kind:
            self.column_chart.set_figure(self.engine.plot(kind, name))  # type: ignore[arg-type]
        else:
            self.column_chart.clear()

    def show_missing(self) -> None:
        if self.result is None:
            return
        m = self.result.missing
        text = (
            f"{m.total_missing:,} missing cells ({m.missing_percent:.2f}%) in "
            f"{m.affected_columns} column(s); {m.rows_with_missing:,} row(s) have at least "
            "one missing value."
        )
        if m.patterns:
            text += " Shared patterns: " + "; ".join(
                ", ".join(p.columns) + f" ({p.rows_affected} rows)" for p in m.patterns[:5]
            )
        self.missing_summary.setText(text)
        set_frame(
            self.missing_table,
            m.to_frame() if m.columns else pd.DataFrame({"message": ["No missing values"]}),
        )
        self.missing_chart.set_figure(self.engine.plot("missing"))

    def show_correlation(self) -> None:
        if self.result is None:
            return
        method = self.corr_method.currentText()
        result = self.result.correlations[method]
        self.corr_note.setText(" ".join(result.notes))
        self.corr_chart.set_figure(self.engine.plot("correlation", method=method))  # type: ignore[arg-type]
        pairs = pd.DataFrame(result.strong_pairs, columns=["column_a", "column_b", "r"])
        set_frame(
            self.corr_table,
            pairs if not pairs.empty else pd.DataFrame({"message": ["No strong correlations"]}),
        )

    def show_scatter(self) -> None:
        x, y = self.scatter_x.currentText(), self.scatter_y.currentText()
        if self.state.engine is None or not x or not y:
            return
        self.scatter_chart.set_figure(self.engine.plot("scatter", x, y=y))

    def show_outliers(self) -> None:
        if self.result is None:
            return
        report = self.result.outliers[self.outlier_method.currentText()]
        self.outlier_note.setText(" ".join(report.notes))
        frame = report.to_frame()
        set_frame(
            self.outlier_table,
            frame if not frame.empty else pd.DataFrame({"message": ["No numeric columns"]}),
        )
