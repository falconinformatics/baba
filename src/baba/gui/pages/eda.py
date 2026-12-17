"""EDA dashboard: statistics, column detail, missing values, correlation, scatter, outliers."""

from __future__ import annotations

import html
from typing import Any

import pandas as pd
from PySide6.QtCore import QEvent, QObject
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
from baba.gui.widgets import (
    FigureWidget,
    format_statistic,
    make_table_view,
    set_frame,
    set_tone,
    status_label,
)
from baba.theme import TOKENS


def _fmt(value: Any) -> str:
    if value is None:
        return "–"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        # ordinary grouped decimals, never scientific notation (see format_statistic)
        return format_statistic(value) or "–"
    return str(value)


def _rows(pairs: list[tuple[str, Any]]) -> str:
    muted = TOKENS["text_secondary"]
    return "".join(
        f'<tr><td style="color:{muted};font-weight:700;padding:2px 14px 2px 0">'
        f"{html.escape(k)}</td>"
        f'<td style="font-weight:700">{html.escape(_fmt(v))}</td></tr>'
        for k, v in pairs
    )


def _heading(text: str, size: str = "10.5pt", border: str | None = None) -> str:
    """A section heading drawn as a box (a one-cell table: Qt rich text has no div borders)."""
    edge = border or TOKENS["primary"]
    return (
        f'<table width="100%" cellspacing="0" cellpadding="5" '
        f'style="margin-top:10px;margin-bottom:4px;border-style:solid;border-width:1px;'
        f'border-color:{edge};background-color:{TOKENS["sidebar_active"]}">'
        f'<tr><td style="font-weight:700;font-size:{size}">{html.escape(text)}</td></tr>'
        "</table>"
    )


def column_detail_html(details: dict[str, Any]) -> str:
    """Readable summary of one column profile (``ColumnProfile.to_dict()``)."""
    e = html.escape
    parts = [
        _heading(str(details["name"]), size="12pt"),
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
        parts.append(_heading("Statistics") + "<table>")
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
        parts.append(_heading("Most frequent values") + "<table>")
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
        parts.append(_heading("Boolean") + "<table>" + _rows(list(boolean.items())) + "</table>")
    dt = details.get("datetime")
    if dt:
        parts.append(
            _heading("Dates")
            + "<table>"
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
            _heading("Findings", border=warn)
            + "<ul>"
            + "".join(f"<li>{e(str(x))}</li>" for x in flags)
            + "</ul>"
        )
    return "".join(parts)


#: The missing-values chart never gets squeezed to a sliver beside the table.
MISSING_CHART_MIN_WIDTH = 320
#: The strong-pairs list is 380 px when there is room (its three columns in full) and
#: narrower only in a small window, so the correlation heatmap gets most of the width.
CORR_TABLE_WIDTH = 380
CORR_TABLE_MIN_WIDTH = 270
CORR_TABLE_MAX_WIDTH = 480
#: The heatmap stays readable beside the list in the smallest window (both minimums fit
#: side by side there).
CORR_CHART_MIN_WIDTH = 330


def _picker_row(text: str, combo: QComboBox) -> QHBoxLayout:
    """A highlighted ``label + picker`` row (the label is the picker's buddy)."""
    row = QHBoxLayout()
    label = QLabel(text)
    label.setObjectName("pickerLabel")
    label.setBuddy(combo)
    combo.setProperty("variant", "picker")
    row.addWidget(label)
    row.addWidget(combo)
    row.addStretch(1)
    return row


def _tab(*widgets: QWidget, layout: QVBoxLayout | None = None) -> QWidget:
    page = QWidget()
    lay = layout or QVBoxLayout()
    page.setLayout(lay)
    for widget in widgets:
        lay.addWidget(widget)
    return page


class EDAPage(Page):
    title = "Exploratory data analysis"
    nav_title = "Analyze"
    nav_icon = "nav-analyze.svg"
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
        # The chart type picker is highlighted (blue outline) so it is easy to find.
        self.chart_kind = QComboBox()
        self.chart_kind.setObjectName("chartKind")
        self.chart_kind.setToolTip("Choose the chart for this column")
        self.chart_kind.currentTextChanged.connect(
            lambda _: self.show_column(self.column_combo.currentText())
        )
        row.addWidget(self.column_combo, 1)
        row.addSpacing(10)
        chart_label = QLabel("Chart")
        chart_label.setObjectName("chartLabel")
        chart_label.setBuddy(self.chart_kind)
        row.addWidget(chart_label)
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

        # Missing values: a summary banner on top, then the table and the chart side by side.
        self.missing_table = make_table_view()
        self.missing_chart = FigureWidget()
        self.missing_chart.setMinimumWidth(MISSING_CHART_MIN_WIDTH)
        self.missing_summary = status_label()
        missing_split = QSplitter()
        missing_split.setChildrenCollapsible(False)
        missing_split.addWidget(self.missing_table)
        missing_split.addWidget(self.missing_chart)
        missing_split.setStretchFactor(0, 3)
        missing_split.setStretchFactor(1, 2)
        missing_split.setSizes([3000, 2000])  # table 60 %, chart 40 % of the width
        missing = QWidget()
        missing_layout = QVBoxLayout(missing)
        missing_layout.addWidget(self.missing_summary)
        missing_layout.addWidget(missing_split, 1)
        self.tabs.addTab(missing, "Missing values")

        # Correlation: method picker, a short note, a result banner, then the heatmap
        # (the list of strong pairs appears beside it only when there are any).
        corr = QWidget()
        corr_layout = QVBoxLayout(corr)
        self.corr_method = QComboBox()
        self.corr_method.addItems(["pearson", "spearman"])
        self.corr_method.currentTextChanged.connect(lambda _: self.show_correlation())
        corr_layout.addLayout(_picker_row("Method", self.corr_method))
        self.corr_note = QLabel()
        self.corr_note.setObjectName("hint")
        self.corr_note.setWordWrap(True)
        corr_layout.addWidget(self.corr_note)
        self.corr_status = status_label()
        corr_layout.addWidget(self.corr_status)
        self.corr_split = corr_split = QSplitter()
        corr_split.setChildrenCollapsible(False)
        self.corr_chart = FigureWidget()
        self.corr_chart.setMinimumWidth(CORR_CHART_MIN_WIDTH)
        self.corr_table = make_table_view()
        self.corr_table.setMinimumWidth(CORR_TABLE_MIN_WIDTH)
        self.corr_table.setMaximumWidth(CORR_TABLE_MAX_WIDTH)
        corr_split.addWidget(self.corr_chart)
        corr_split.addWidget(self.corr_table)
        corr_split.setStretchFactor(0, 3)
        corr_split.installEventFilter(self)  # re-fit the list on show / resize
        corr_layout.addWidget(corr_split, 1)
        self.tabs.addTab(corr, "Correlation")

        # Scatter: sky-blue column pickers and the Plot action button.
        scatter = QWidget()
        scatter_layout = QVBoxLayout(scatter)
        row = QHBoxLayout()
        self.scatter_x = QComboBox()
        self.scatter_y = QComboBox()
        for combo in (self.scatter_x, self.scatter_y):
            combo.setProperty("variant", "sky")
        self.plot_button = plot_button = QPushButton("Plot")
        plot_button.setObjectName("primary")
        plot_button.clicked.connect(self.show_scatter)
        for text, combo in (("X", self.scatter_x), ("Y", self.scatter_y)):
            label = QLabel(text)
            label.setObjectName("pickerLabel")
            label.setBuddy(combo)
            combo.setAccessibleName(f"{text} column")
            row.addWidget(label)
            row.addWidget(combo, 1)
            row.addSpacing(8)
        row.addWidget(plot_button)
        scatter_layout.addLayout(row)
        self.scatter_chart = FigureWidget()
        scatter_layout.addWidget(self.scatter_chart, 1)
        self.tabs.addTab(scatter, "Scatter")

        # Outliers
        out = QWidget()
        out_layout = QVBoxLayout(out)
        self.outlier_method = QComboBox()
        self.outlier_method.addItems(["iqr", "zscore"])
        self.outlier_method.currentTextChanged.connect(lambda _: self.show_outliers())
        out_layout.addLayout(_picker_row("Method", self.outlier_method))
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
        set_frame(self.stats_table, self.result.profile.to_frame(), statistics=True)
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
        if m.total_missing:
            text = (
                f"{m.total_missing:,} missing cells ({m.missing_percent:.2f}%) in "
                f"{m.affected_columns} column(s); {m.rows_with_missing:,} row(s) have at least "
                "one missing value."
            )
            if m.patterns:
                text += "\nShared patterns: " + "; ".join(
                    ", ".join(p.columns) + f" ({p.rows_affected:,} rows)" for p in m.patterns[:5]
                )
        else:
            text = "No missing values."
        self.missing_summary.setText(text)
        set_tone(self.missing_summary, "warning" if m.total_missing else "success")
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
        threshold = self.engine.config.strong_correlation
        if pairs.empty:
            self.corr_status.setText(f"No strong correlations (|r| ≥ {threshold:.2f}).")
            set_tone(self.corr_status, "success")
        else:
            self.corr_status.setText(
                f"{len(pairs):,} strong correlation(s) (|r| ≥ {threshold:.2f}), listed on the "
                "right. Correlation is not causation."
            )
            set_tone(self.corr_status, None)
        set_frame(self.corr_table, pairs.round({"r": 3}))
        # The pairs list only takes room when there is something to list.
        self.corr_table.setVisible(not pairs.empty)
        self._fit_corr_split()

    def _fit_corr_split(self) -> None:
        """Give the strong-pairs list its preferred width, or what the heatmap leaves."""
        split = self.corr_split
        if self.corr_table.isHidden() or not split.isVisible():
            return
        total = split.width() - split.handleWidth()
        table = max(CORR_TABLE_MIN_WIDTH, min(CORR_TABLE_WIDTH, total - CORR_CHART_MIN_WIDTH))
        if split.sizes()[1] != table:
            split.setSizes([total - table, table])

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.corr_split and event.type() in (QEvent.Type.Show, QEvent.Type.Resize):
            self._fit_corr_split()
        return super().eventFilter(watched, event)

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
