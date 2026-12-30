"""Analysis: statistics, column detail, missing values, correlation, comparisons, time, 3-D
views and outliers."""

from __future__ import annotations

import html
from typing import Any

import pandas as pd
from matplotlib.figure import Figure
from PySide6.QtCore import QEvent, QModelIndex, QObject, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from baba import charts
from baba.eda import EDAResult
from baba.eda.correlation import CORRELATION_METHODS, EXPLANATIONS
from baba.eda.inference import BOOLEAN, CATEGORICAL, DATETIME, MIXED, NUMERIC
from baba.eda.temporal import (
    AGGREGATIONS,
    CALENDAR_PARTS,
    PERIODS,
    as_dates,
    calendar_counts,
    has_times,
    is_date_column,
    period_counts,
    suggest_period,
)
from baba.eda.visualization import correlation_heatmap
from baba.engine import BABA
from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets import (
    FigureWidget,
    PageTabs,
    format_statistic,
    hint_label,
    make_table_view,
    set_frame,
    set_tone,
    status_label,
)
from baba.gui.widgets.forms import ColumnPicker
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
        f'<tr><td style="color:{muted};padding:2px 14px 2px 0">'
        f"{html.escape(k)}</td>"
        f'<td style="font-weight:600">{html.escape(_fmt(v))}</td></tr>'
        for k, v in pairs
    )


def _heading(text: str, size: str = "9.5pt", border: str | None = None) -> str:
    """A section heading drawn as a box (a one-cell table: Qt rich text has no div borders)."""
    edge = border or TOKENS["selected"]
    return (
        f'<table width="100%" cellspacing="0" cellpadding="5" '
        f'style="margin-top:10px;margin-bottom:4px;border-style:solid;border-width:1px;'
        f'border-color:{edge};background-color:{TOKENS["selected_soft"]}">'
        f'<tr><td style="font-weight:600;font-size:{size}">{html.escape(text)}</td></tr>'
        "</table>"
    )


#: Statistics that are abbreviated in tables, written out where there is room.
STATISTIC_NAMES = {
    "std": "Standard deviation",
    "cv": "Coefficient of variation",
    "min": "Minimum",
    "q1": "Lower quartile (Q1)",
    "q3": "Upper quartile (Q3)",
    "max": "Maximum",
    "iqr": "Interquartile range",
}


def column_detail_html(details: dict[str, Any]) -> str:
    """Readable summary of one column profile (``ColumnProfile.to_dict()``)."""
    e = html.escape
    parts = [
        _heading(str(details["name"]), size="10.5pt"),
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
        keys = ["mean", "median", "std", "variance", "cv", "min", "q1", "q3", "max"]
        keys += ["range", "iqr", "skewness", "kurtosis"]
        parts.append(_heading("Statistics") + "<table>")
        parts.append(
            _rows(
                [(STATISTIC_NAMES.get(k, k.capitalize()), numeric[k]) for k in keys if k in numeric]
            )
        )
        parts.append(
            _rows([("Zeros", numeric.get("zeros")), ("Negatives", numeric.get("negatives"))])
        )
        if numeric.get("infinite_count"):
            parts.append(_rows([("Infinite values", numeric["infinite_count"])]))
        parts.append(_rows([(k, v) for k, v in (numeric.get("percentiles") or {}).items()]))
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
        if categorical.get("rare_categories"):
            parts.append(
                f"<p>{categorical['rare_categories']:,} rare category(ies) cover "
                f"{categorical['rare_rows']:,} row(s).</p>"
            )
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


#: Views of the Statistics tab: label -> semantic types whose columns it lists.
STATISTICS_VIEWS = ("All columns", "Numeric", "Categorical", "Date and time")
COMPARE_CHARTS = (
    "Box plot by group",
    "Violin plot by group",
    "Density by group",
    "Mean by group",
    "Spider chart",
    "Stacked bars",
    "Pair plot",
    "Parallel coordinates",
)
#: Width from which the calendar pattern also shows as a spider chart.
CALENDAR_WEB_FROM = 640
CHARTS_3D = ("Three columns", "Principal components", "Joint distribution")
NOTHING = "(none)"
RECORDS = "Number of records"
SAME_COLUMN = "Choose different columns: one column says nothing about itself."
AUTOMATIC = "automatic"


def _combo(name: str, variant: str = "skySubtle") -> QComboBox:
    combo = QComboBox()
    combo.setProperty("variant", variant)
    combo.setAccessibleName(name)
    return combo


def _refill(combo: QComboBox, items: list[str], keep: bool = True, default: str = "") -> None:
    """Replace the entries without firing signals; the current one stays if it still exists."""
    current = combo.currentText()
    combo.blockSignals(True)
    combo.clear()
    combo.addItems(items)
    wanted = current if keep and current in items else default
    if wanted in items:
        combo.setCurrentText(wanted)
    combo.blockSignals(False)


#: What a chart of one column is called in the list.
CHART_NAMES = {
    "histogram": "Histogram",
    "boxplot": "Box plot",
    "density": "Density curve",
    "violin": "Violin plot",
    "ecdf": "Cumulative share",
    "qq": "Normal Q-Q plot",
    "bar": "Bar chart",
    "treemap": "Treemap",
    "timeline": "Records over time",
    "month of year": "By month of the year",
    "day of week": "By day of the week",
    "day of month": "By day of the month",
    "hour of day": "By hour of the day",
}
OUTLIER_METHODS = {"iqr": "Quartile fences (IQR)", "zscore": "Z-score"}
#: A column with more different values than this, most of them seen once, is no grouping.
MAX_GROUP_VALUES = 50


def _is_group(distinct: int, rows: int) -> bool:
    """Whether the values of a text column sort the records into groups worth comparing."""
    return 1 < distinct <= max(MAX_GROUP_VALUES, rows // 20)


class EDAPage(Page):
    title = "Exploratory data analysis"
    nav_title = "Analyze"
    nav_icon = "nav-analyze.svg"
    subtitle = "Distributions, statistics, correlations and outliers for every column."

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.result: EDAResult | None = None
        self._timed: set[str] = set()  # date columns with a time of day
        self.tabs = PageTabs()
        self.layout_.addWidget(self.tabs, 1)
        # One column at a time first, then pairs, groups, time and several at once
        self.calendar_box = QWidget()  # watched by eventFilter, which runs from the first tab on
        self.tabs.add_view(self._statistics_tab(), "Statistics")
        self.tabs.add_view(self._column_tab(), "Column detail")
        self.tabs.add_view(self._missing_tab(), "Missing values")
        self.tabs.add_view(self._outlier_tab(), "Outliers")
        self.tabs.add_view(self._correlation_tab(), "Correlation")
        self.tabs.add_view(self._scatter_tab(), "Scatter")
        self.tabs.add_view(self._compare_tab(), "Compare")
        self.tabs.add_view(self._time_tab(), "Time")
        self.tabs.add_view(self._spatial_tab(), "3D")
        # Charts of the tabs that are not visible are drawn when their tab is opened.
        self._stale: set[int] = set()
        self.tabs.currentChanged.connect(self._draw_tab)

    # -- tabs -------------------------------------------------------------------
    def _statistics_tab(self) -> QWidget:
        self.stats_view = _combo("Statistics to show", "picker")
        self.stats_view.addItems(list(STATISTICS_VIEWS))
        self.stats_view.currentTextChanged.connect(lambda _: self.show_statistics())
        self.stats_table = make_table_view()
        self.stats_table.setToolTip("Double-click a column for its details and charts")
        self.stats_table.doubleClicked.connect(self._open_statistics_row)
        layout = QVBoxLayout()
        layout.addLayout(_picker_row("Show", self.stats_view))
        return _tab(self.stats_table, layout=layout)

    def _column_tab(self) -> QWidget:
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
        self.column_text.document().setDocumentMargin(10)
        self.column_chart = FigureWidget()
        splitter.addWidget(self.column_text)
        splitter.addWidget(self.column_chart)
        splitter.setStretchFactor(1, 2)
        detail_layout.addWidget(splitter, 1)
        return detail

    def _missing_tab(self) -> QWidget:
        """A summary banner on top, then the table and the chart side by side."""
        self.missing_table = make_table_view()
        self.missing_chart = FigureWidget()
        self.missing_chart.setMinimumWidth(MISSING_CHART_MIN_WIDTH)
        self.missing_chart.mark_clicked.connect(self.open_column)
        self.missing_summary = status_label()
        self.missing_kind = _combo("Missing values chart", "picker")
        self.missing_kind.addItems(["Share by column", "Pattern of rows"])
        self.missing_kind.currentTextChanged.connect(lambda _: self._draw_missing())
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
        missing_layout.addLayout(_picker_row("Chart", self.missing_kind))
        missing_layout.addWidget(missing_split, 1)
        return missing

    def _correlation_tab(self) -> QWidget:
        """Method picker, a short note, a result banner, then the heatmap (the list of pairs
        appears beside it only when there are strong ones or every pair is asked for)."""
        corr = QWidget()
        corr_layout = QVBoxLayout(corr)
        self.corr_method = QComboBox()
        for method in CORRELATION_METHODS:
            self.corr_method.addItem(method.title(), method)
        self.corr_method.currentTextChanged.connect(lambda _: self.show_correlation())
        self.corr_all = QCheckBox("List every pair")
        self.corr_all.setToolTip("Otherwise only strong correlations are listed")
        self.corr_all.toggled.connect(lambda _: self.show_correlation())
        self.corr_ids = QCheckBox("Include identifiers")
        self.corr_ids.setToolTip(
            "Columns that look like identifiers are left out: their numbers carry no measurement"
        )
        self.corr_ids.toggled.connect(lambda _: self.show_correlation())
        self.corr_ids.hide()  # shown when there is one
        row = _picker_row("Method", self.corr_method)
        row.addWidget(self.corr_ids)
        row.addSpacing(12)
        row.addWidget(self.corr_all)
        corr_layout.addLayout(row)
        self.corr_note = hint_label()
        corr_layout.addWidget(self.corr_note)
        self.corr_status = status_label()
        corr_layout.addWidget(self.corr_status)
        self.corr_split = corr_split = QSplitter()
        corr_split.setChildrenCollapsible(False)
        self.corr_chart = FigureWidget()
        self.corr_chart.setMinimumWidth(CORR_CHART_MIN_WIDTH)
        self.corr_chart.mark_clicked.connect(self._open_pair)
        self.corr_table = make_table_view()
        self.corr_table.setMinimumWidth(CORR_TABLE_MIN_WIDTH)
        self.corr_table.setMaximumWidth(CORR_TABLE_MAX_WIDTH)
        self.corr_table.setToolTip("Double-click a pair for its scatter plot")
        self.corr_table.doubleClicked.connect(self._open_pair_row)
        corr_split.addWidget(self.corr_chart)
        corr_split.addWidget(self.corr_table)
        corr_split.setStretchFactor(0, 3)
        corr_split.installEventFilter(self)  # re-fit the list on show / resize
        corr_layout.addWidget(corr_split, 1)
        return corr

    def _scatter_tab(self) -> QWidget:
        """Sky-blue column pickers and the Plot action button."""
        scatter = QWidget()
        scatter_layout = QVBoxLayout(scatter)
        row = QHBoxLayout()
        self.scatter_x = QComboBox()
        self.scatter_y = QComboBox()
        self.scatter_color = QComboBox()
        self.scatter_size = QComboBox()
        self.plot_button = plot_button = QPushButton("Plot")
        plot_button.setObjectName("primary")
        plot_button.clicked.connect(self.show_scatter)
        self._scatter_inputs = (
            self.scatter_x,
            self.scatter_y,
            self.scatter_color,
            self.scatter_size,
        )
        for combo in self._scatter_inputs:  # the chart follows, as in every other tab
            combo.currentTextChanged.connect(lambda _: self.show_scatter())
        for text, combo in (
            ("X", self.scatter_x),
            ("Y", self.scatter_y),
            ("Colour", self.scatter_color),
            ("Size", self.scatter_size),
        ):
            combo.setProperty("variant", "sky")
            label = QLabel(text)
            label.setObjectName("pickerLabel")
            label.setBuddy(combo)
            combo.setAccessibleName(f"{text} column")
            combo.setMinimumContentsLength(2)
            combo.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            row.addWidget(label)
            row.addWidget(combo, 1)
            row.addSpacing(2)
        row.addWidget(plot_button)
        scatter_layout.addLayout(row)
        self.scatter_chart = FigureWidget()
        scatter_layout.addWidget(self.scatter_chart, 1)
        return scatter

    def _side_form(self, rows: list[tuple[str, QWidget]]) -> tuple[QWidget, dict[str, QLabel]]:
        """A narrow column of labelled inputs beside a chart."""
        side = QWidget()
        side.setFixedWidth(250)
        layout = QVBoxLayout(side)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(4)
        labels = {}
        for text, widget in rows:
            label = QLabel(text)
            label.setBuddy(widget)
            labels[text] = label
            layout.addWidget(label)
            layout.addWidget(widget, 1 if isinstance(widget, ColumnPicker) else 0)
            if not isinstance(widget, ColumnPicker):
                layout.addSpacing(6)
        layout.addStretch(1)
        return side, labels

    def _compare_tab(self) -> QWidget:
        self.compare_kind = _combo("Comparison chart", "picker")
        self.compare_kind.addItems(list(COMPARE_CHARTS))
        self.compare_value = _combo("Numeric column")
        self.compare_group = _combo("Group by")
        self.compare_by = _combo("Split by")
        self.compare_share = QCheckBox("Show shares instead of counts")
        self.compare_columns = ColumnPicker()
        side, self._compare_labels = self._side_form(
            [
                ("Chart", self.compare_kind),
                ("Numeric column", self.compare_value),
                ("Group by", self.compare_group),
                ("Split by", self.compare_by),
                ("Columns", self.compare_columns),
            ]
        )
        side_layout = side.layout()
        assert isinstance(side_layout, QVBoxLayout)
        side_layout.insertWidget(side_layout.count() - 1, self.compare_share)
        self.compare_chart = FigureWidget()
        for combo in (self.compare_value, self.compare_group, self.compare_by):
            combo.currentTextChanged.connect(lambda _: self.show_comparison())
        self.compare_kind.currentTextChanged.connect(lambda _: self.show_comparison())
        self.compare_share.toggled.connect(lambda _: self.show_comparison())
        self.compare_columns.changed.connect(self.show_comparison)
        return self._beside(side, self.compare_chart)

    @staticmethod
    def _beside(side: QWidget, chart: QWidget) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.addWidget(side)
        layout.addWidget(chart, 1)
        return page

    def _time_tab(self) -> QWidget:
        self.time_column = _combo("Date column")
        self.time_value = _combo("Value")
        self.time_period = _combo("Period")
        self.time_period.addItems([AUTOMATIC, *PERIODS])
        self.time_aggregation = _combo("Summary per period")
        self.time_aggregation.addItems(list(AGGREGATIONS))
        self.time_part = _combo("Calendar pattern")
        self.time_part.addItems(list(CALENDAR_PARTS))
        self.time_part.setCurrentText("day of week")
        side, _ = self._side_form(
            [
                ("Date column", self.time_column),
                ("Value", self.time_value),
                ("Summary per period", self.time_aggregation),
                ("Period", self.time_period),
                ("Calendar pattern", self.time_part),
            ]
        )
        self.time_note = hint_label()
        side_layout = side.layout()
        assert isinstance(side_layout, QVBoxLayout)
        side_layout.insertWidget(side_layout.count() - 1, self.time_note)
        self.time_chart = FigureWidget()
        self.calendar_chart, self.calendar_web = FigureWidget(), FigureWidget()
        pattern = self.calendar_box
        pattern.installEventFilter(self)
        pattern_layout = QHBoxLayout(pattern)
        pattern_layout.setContentsMargins(0, 0, 0, 0)
        pattern_layout.addWidget(self.calendar_chart, 3)
        pattern_layout.addWidget(self.calendar_web, 2)
        for combo in (
            self.time_column,
            self.time_value,
            self.time_period,
            self.time_aggregation,
            self.time_part,
        ):
            combo.currentTextChanged.connect(lambda _: self.show_time())
        stack = QSplitter(Qt.Orientation.Vertical)
        stack.setChildrenCollapsible(False)
        stack.addWidget(self.time_chart)
        stack.addWidget(pattern)
        self.time_chart.setMinimumHeight(180)
        stack.setSizes([3000, 3000])  # both charts get the same height
        pattern.setMinimumHeight(210)
        return self._beside(side, stack)

    def _spatial_tab(self) -> QWidget:
        self.spatial_kind = _combo("3-D chart", "picker")
        self.spatial_kind.addItems(list(CHARTS_3D))
        self.spatial_x, self.spatial_y = _combo("X column"), _combo("Y column")
        self.spatial_z, self.spatial_color = _combo("Z column"), _combo("Colour by")
        side, self._spatial_labels = self._side_form(
            [
                ("Chart", self.spatial_kind),
                ("X column", self.spatial_x),
                ("Y column", self.spatial_y),
                ("Z column", self.spatial_z),
                ("Colour by", self.spatial_color),
            ]
        )
        side_layout = side.layout()
        assert isinstance(side_layout, QVBoxLayout)
        self.spatial_chart = FigureWidget()
        for combo in (
            self.spatial_kind,
            self.spatial_x,
            self.spatial_y,
            self.spatial_z,
            self.spatial_color,
        ):
            combo.currentTextChanged.connect(lambda _: self.show_spatial())
        return self._beside(side, self.spatial_chart)

    def _outlier_tab(self) -> QWidget:
        out = QWidget()
        out_layout = QVBoxLayout(out)
        self.outlier_method = QComboBox()
        for method, name in OUTLIER_METHODS.items():
            self.outlier_method.addItem(name, method)
        self.outlier_method.currentTextChanged.connect(lambda _: self.show_outliers())
        out_layout.addLayout(_picker_row("Method", self.outlier_method))
        self.outlier_table = make_table_view()
        self.outlier_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.outlier_table.row_changed.connect(self._draw_outlier)
        self.outlier_chart = FigureWidget()
        split = QSplitter(Qt.Orientation.Vertical)
        split.setChildrenCollapsible(False)
        split.addWidget(self.outlier_table)
        split.addWidget(self.outlier_chart)
        self.outlier_chart.setMinimumHeight(200)
        out_layout.addWidget(split, 1)
        return out

    # -- data ---------------------------------------------------------------------
    def refresh(self) -> None:
        engine = self.engine

        def work() -> tuple[EDAResult, set[str]]:
            types, data = engine.column_types(), engine._frame("current")
            timed = {
                name
                for name, info in types.items()
                if is_date_column(info) and has_times(as_dates(data[name], info))
            }
            return engine.analyze(), timed

        self.state.run("Running exploratory analysis", work, self._show)

    def _show(self, payload: Any) -> None:
        self.result, self._timed = payload
        assert self.result is not None
        profile = self.result.profile
        columns = list(profile.columns)
        types = self.engine.column_types()
        self._numeric = [p.name for p in profile if p.semantic_type == NUMERIC]
        self._dates = [c for c in columns if is_date_column(types[c])]
        groups = [
            p.name
            for p in profile
            if p.semantic_type in (CATEGORICAL, BOOLEAN)
            and _is_group(p.distinct, p.non_null)
            and not (types[p.name].numeric_as_text and p.distinct > 12)
            and p.name not in self._dates
            and not p.is_potential_identifier
        ]
        # a numeric column with few different values (a rating, a month) is a group as well
        groups += [p.name for p in profile if p.name in self._numeric and 1 < p.distinct <= 12]
        # Charts start with measurements: an identifier says nothing about the records
        measures = [n for n in self._numeric if not profile[n].is_potential_identifier]
        measured = measures + [n for n in self._numeric if n not in measures]
        previous = self.column_combo.currentText()
        self.show_statistics()
        _refill(self.column_combo, columns)
        for combo, default in (
            (self.scatter_x, 0),
            (self.scatter_y, 1),
            (self.spatial_x, 0),
            (self.spatial_y, 1),
            (self.spatial_z, 2),
        ):
            before = combo.currentText()
            _refill(combo, self._numeric)
            if before not in self._numeric and len(measured) > default:
                combo.blockSignals(True)
                combo.setCurrentText(measured[default])
                combo.blockSignals(False)
        self._start_with_related(first_time=previous not in columns, among=measures)
        for combo in (self.scatter_color, self.spatial_color):
            _refill(combo, [NOTHING, *groups])
        _refill(self.scatter_size, [NOTHING, *self._numeric])
        _refill(self.compare_value, measured)
        _refill(self.compare_group, groups)
        _refill(self.compare_by, groups[1:] + groups[:1])
        self.compare_columns.blockSignals(True)
        self.compare_columns.set_columns(self._numeric)
        if not self.compare_columns.selected():
            self.compare_columns.select(measures[:5])
        self.compare_columns.blockSignals(False)
        _refill(self.time_column, self._dates)
        _refill(self.time_value, [RECORDS, *self._numeric])
        if columns:
            shown = previous if previous in columns else (measured or columns)[0]
            self.column_combo.blockSignals(True)
            self.column_combo.setCurrentText(shown)
            self.column_combo.blockSignals(False)
            self.show_column(shown)
        self.show_missing()
        self.show_correlation()
        self.show_outliers()
        self._stale = {self._tab_index(name) for name in ("Scatter", "Compare", "Time", "3D")}
        self._draw_tab(self.tabs.currentIndex())

    def _tab_index(self, name: str) -> int:
        return next(i for i in range(self.tabs.count()) if self.tabs.tabText(i) == name)

    def _draw_tab(self, index: int) -> None:
        if index not in self._stale or self.state.engine is None:
            return
        self._stale.discard(index)
        draw = {
            "Scatter": self.show_scatter,
            "Compare": self.show_comparison,
            "Time": self.show_time,
            "3D": self.show_spatial,
        }
        draw[self.tabs.tabText(index)]()

    def open_target(self, target: dict[str, Any]) -> None:
        if "column" in target:
            self.open_column(str(target["column"]))
        elif "types" in target:
            view = {
                NUMERIC: "Numeric",
                CATEGORICAL: "Categorical",
                BOOLEAN: "Categorical",
                DATETIME: "Date and time",
            }.get(str(target["types"]), "All columns")
            self.tabs.setCurrentIndex(self._tab_index("Statistics"))
            self.stats_view.setCurrentText(view)
        elif "tab" in target:
            self.tabs.setCurrentIndex(self._tab_index(str(target["tab"])))

    # -- statistics and columns ---------------------------------------------------------
    def show_statistics(self) -> None:
        if self.result is None:
            return
        profile = self.result.profile
        frame = {
            "Numeric": profile.numeric_frame,
            "Categorical": profile.categorical_frame,
            "Date and time": profile.datetime_frame,
        }.get(self.stats_view.currentText(), profile.to_frame)()
        if frame.empty:
            frame = pd.DataFrame({"message": ["No columns of this type"]})
        set_frame(self.stats_table, frame, statistics=True)

    def _open_statistics_row(self, index: QModelIndex) -> None:
        name = index.model().index(index.row(), 0).data()
        self.open_column(str(name))

    def open_column(self, name: str) -> None:
        """Show the Column detail tab for a column."""
        if self.result is None or name not in self.result.profile.columns:
            return
        self.tabs.setCurrentIndex(self._tab_index("Column detail"))
        self.column_combo.setCurrentText(name)

    def _chart_kinds(self, name: str, semantic_type: str) -> list[str]:
        if semantic_type == NUMERIC:
            return ["histogram", "boxplot", "density", "violin", "ecdf", "qq"]
        kinds = ["bar", "treemap"] if semantic_type in (CATEGORICAL, BOOLEAN, MIXED) else []
        return [*kinds, "timeline", *self._calendar_parts(name)] if name in self._dates else kinds

    def _calendar_parts(self, name: str) -> list[str]:
        """Hours are only offered for dates that have a time of day."""
        return [p for p in CALENDAR_PARTS if p != "hour of day" or name in self._timed]

    def show_column(self, name: str) -> None:
        if self.result is None or not name or name not in self.result.profile.columns:
            return
        p = self.result.profile[name]
        kinds = self._chart_kinds(name, p.semantic_type)
        if [self.chart_kind.itemData(i) for i in range(self.chart_kind.count())] != kinds:
            self.chart_kind.blockSignals(True)
            self.chart_kind.clear()
            for key in kinds:
                self.chart_kind.addItem(CHART_NAMES[key], key)
            self.chart_kind.blockSignals(False)
        self.column_text.setHtml(column_detail_html(p.to_dict()))
        kind = self.chart_kind.currentData()
        engine = self.engine
        if not kind:
            self.column_chart.show_text("There is no chart for this type of column.")
        elif kind in ("timeline", *CALENDAR_PARTS):
            self.column_chart.load(lambda: _date_chart(engine, name, kind))
        else:
            self.column_chart.load(lambda: engine.plot(kind, name))

    # -- missing values -------------------------------------------------------------------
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
            statistics=True,
        )
        self._draw_missing()

    def _draw_missing(self) -> None:
        if self.state.engine is None:
            return
        engine = self.engine
        matrix = self.missing_kind.currentText() == "Pattern of rows"
        self.missing_chart.load(lambda: engine.plot("missing_matrix" if matrix else "missing"))

    # -- correlation -----------------------------------------------------------------------
    def _start_with_related(self, first_time: bool, among: list[str]) -> None:
        """Open the scatter chart on the two columns that are related most: the first two of
        the file usually have nothing to do with each other."""
        assert self.result is not None
        found = self.result.correlations.get("pearson")
        if not first_time or found is None:
            return
        pairs = found.pairs_frame()
        pairs = pairs[pairs["column_a"].isin(among) & pairs["column_b"].isin(among)]
        if pairs.empty:
            return
        profile = self.result.profile
        # the column with more different values is the outcome, on the vertical axis
        x, y = sorted(pairs.iloc[0][["column_a", "column_b"]], key=lambda c: profile[c].distinct)
        for combo, name in ((self.scatter_x, x), (self.scatter_y, y)):
            combo.blockSignals(True)
            combo.setCurrentText(name)
            combo.blockSignals(False)

    def show_correlation(self) -> None:
        if self.result is None:
            return
        method = self.corr_method.currentData()
        engine = self.engine
        if method not in self.result.correlations:  # Kendall is only computed when asked for
            current = self.result

            def ready(found: Any) -> None:
                current.correlations[method] = found
                if self.result is current and self.corr_method.currentData() == method:
                    self.show_correlation()

            if not self.state.run(
                f"Computing {method} correlation",
                lambda: engine.correlations(method),
                ready,
            ):
                self.corr_status.setText("Please wait for the current task, then choose again.")
            return
        result = self.result.correlations[method]
        profile, matrix = self.result.profile, result.matrix
        keys = [n for n in matrix.columns if profile[str(n)].is_potential_identifier]
        self.corr_ids.setVisible(bool(keys))
        # two columns are needed for a matrix, so identifiers stay when little else is there
        left_out = [] if self.corr_ids.isChecked() or len(matrix) - len(keys) < 2 else keys
        # how the method works is a tooltip; the page says only what concerns this data
        self.corr_method.setToolTip("\n".join(n for n in result.notes if n in EXPLANATIONS))
        self.corr_note.setText(" ".join(n for n in result.notes if n not in EXPLANATIONS))
        if left_out:
            matrix = matrix.drop(index=left_out, columns=left_out)
        title = f"{method.title()} correlation"
        self.corr_chart.load(lambda: correlation_heatmap(matrix, title, engine.config))
        every = self.corr_all.isChecked()
        strong = pd.DataFrame(result.strong_pairs, columns=["column_a", "column_b", "r"])
        strong = _without(strong, left_out)
        pairs = _without(result.pairs_frame(), left_out) if every else strong
        threshold = engine.config.strong_correlation
        if strong.empty:
            weaker = _without(result.pairs_frame(), left_out)
            best = ""
            if len(weaker):
                first = weaker.iloc[0]
                best = f" Strongest: {first.column_a} and {first.column_b} (r = {first.r:.2f})."
            self.corr_status.setText(f"No strong correlations (|r| ≥ {threshold:.2f}).{best}")
            set_tone(self.corr_status, None)
        else:
            positive = int((strong["r"] > 0).sum())
            self.corr_status.setText(
                f"{len(strong):,} strong correlation(s) (|r| ≥ {threshold:.2f}): {positive} "
                f"positive, {len(strong) - positive} negative."
            )
            set_tone(self.corr_status, None)
        set_frame(self.corr_table, pairs.round({"r": 3}))
        # The pairs list only takes room when there is something to list.
        self.corr_table.setVisible(not pairs.empty)
        self._fit_corr_split()

    def _open_pair(self, key: str) -> None:
        a, _, b = key.partition("\n")
        self.open_scatter(a, b)

    def _open_pair_row(self, index: QModelIndex) -> None:
        model = index.model()
        self.open_scatter(
            str(model.index(index.row(), 0).data()), str(model.index(index.row(), 1).data())
        )

    def open_scatter(self, x: str, y: str) -> None:
        """Show two columns against each other in the Scatter tab."""
        if x == y:
            self.open_column(x)
            return
        for combo, name in ((self.scatter_x, x), (self.scatter_y, y)):
            combo.blockSignals(True)  # drawn once, below
            combo.setCurrentText(name)
            combo.blockSignals(False)
        self._stale.add(self._tab_index("Scatter"))
        self.tabs.setCurrentIndex(self._tab_index("Scatter"))
        self._draw_tab(self.tabs.currentIndex())

    def _fit_corr_split(self) -> None:
        """Give the strong-pairs list its preferred width, or what the heatmap leaves."""
        split = self.corr_split
        if self.corr_table.isHidden() or not split.isVisible():
            return
        total = split.width() - split.handleWidth()
        table = max(CORR_TABLE_MIN_WIDTH, min(CORR_TABLE_WIDTH, total - CORR_CHART_MIN_WIDTH))
        if split.sizes()[1] != table:
            split.setSizes([total - table, table])

    def _fit_calendar(self) -> None:
        """The spider chart stands beside the bars where there is room for both. The days of
        a month do not run in a circle (the 31st is not next to every 1st)."""
        self.calendar_web.setVisible(
            bool(self.time_column.currentText())
            and self.time_part.currentText() != "day of month"
            and self.calendar_box.width() >= CALENDAR_WEB_FROM
        )

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.corr_split and event.type() in (QEvent.Type.Show, QEvent.Type.Resize):
            self._fit_corr_split()
        if watched is self.calendar_box and event.type() in (QEvent.Type.Show, QEvent.Type.Resize):
            self._fit_calendar()
        return super().eventFilter(watched, event)

    # -- scatter, comparisons, time, 3-D ---------------------------------------------------
    def show_scatter(self) -> None:
        x, y = self.scatter_x.currentText(), self.scatter_y.currentText()
        if self.state.engine is None:
            return
        if not x or not y:
            self.scatter_chart.show_text("A scatter plot needs numeric columns.")
            return
        if x == y:
            self.scatter_chart.show_text(SAME_COLUMN)
            return
        engine = self.engine
        color, size = _chosen(self.scatter_color), _chosen(self.scatter_size)
        if color is None and size is None:
            self.scatter_chart.load(lambda: engine.plot("scatter", x, y=y))
        else:
            self.scatter_chart.load(
                lambda: charts.bubble(
                    engine._frame("current"), x, y, size=size, color=color, config=engine.config
                )
            )

    def show_comparison(self) -> None:
        kind = self.compare_kind.currentText()
        spider = kind == "Spider chart"
        several = spider or kind in ("Pair plot", "Parallel coordinates")
        bars = kind == "Stacked bars"
        shown = {
            "Numeric column": not several and not bars,
            "Group by": spider or not several,
            "Split by": bars or kind == "Parallel coordinates",
            "Columns": several,
        }
        inputs = {
            "Numeric column": self.compare_value,
            "Group by": self.compare_group,
            "Split by": self.compare_by,
            "Columns": self.compare_columns,
        }
        for name, visible in shown.items():
            self._compare_labels[name].setVisible(visible)
            inputs[name].setVisible(visible)
        self.compare_share.setVisible(bars)
        if self.state.engine is None or self.result is None:
            return
        engine, share = self.engine, self.compare_share.isChecked()
        value, group = self.compare_value.currentText(), self.compare_group.currentText()
        by, columns = self.compare_by.currentText(), self.compare_columns.selected()
        if several:
            if len(columns) < (3 if spider else 2):
                self.compare_chart.show_text(
                    "Tick at least three numeric columns."
                    if spider
                    else "Tick the numeric columns to compare."
                )
                return
            if spider and not group:
                self.compare_chart.show_text("This chart needs a column with categories.")
                return
        elif not group or (not bars and not value):
            self.compare_chart.show_text(
                "This chart needs a column with categories"
                + ("." if bars else " and a numeric column.")
            )
            return

        same = (group == value and not several and not bars) or (group == by and bars)
        if same:
            self.compare_chart.show_text(SAME_COLUMN)
            return

        def draw() -> Figure:
            data, config = engine._frame("current"), engine.config
            if spider:
                return charts.group_radar(data, columns, group, config)
            if kind == "Pair plot":
                return charts.pair_plot(data, columns, config)
            if kind == "Parallel coordinates":
                return charts.parallel_coordinates(data, columns, by or None, config)
            if bars:
                return charts.stacked_bars(data, group, by, config, share=share)
            chart = {
                "Box plot by group": charts.grouped_box,
                "Violin plot by group": charts.violin,
                "Density by group": charts.density_by_group,
                "Mean by group": charts.group_means,
            }[kind]
            return chart(data, value, group, config)

        self.compare_chart.load(draw)

    def show_time(self) -> None:
        if self.state.engine is None or self.result is None:
            return
        name, value = self.time_column.currentText(), self.time_value.currentText()
        if not name:
            text = (
                "No column with dates was found. Text columns count when all dates share one "
                "unambiguous format; the Cleaning page can convert others."
            )
            self.time_chart.show_text(text)
            self.calendar_chart.show_text("")
            self.calendar_web.show_text("")
            self._fit_calendar()
            self.time_note.setText("")
            return
        hours = name in self._timed
        _refill(self.time_period, [AUTOMATIC, *(p for p in PERIODS if p != "hour" or hours)])
        _refill(self.time_part, self._calendar_parts(name), default="day of week")
        engine, part = self.engine, self.time_part.currentText()
        period, how = self.time_period.currentText(), self.time_aggregation.currentText()
        self.time_aggregation.setEnabled(value != RECORDS)
        stats = self.result.profile[name].datetime
        self.time_note.setText(
            ""
            if stats is None
            else f"{str(stats.min)[:10]} to {str(stats.max)[:10]}\n"
            f"{self.result.profile[name].missing:,} missing date(s)"
        )

        def over_time() -> Figure:
            dates = as_dates(engine._frame("current")[name], engine.column_types()[name])
            step = suggest_period(dates) if period == AUTOMATIC else period
            if value == RECORDS:
                return charts.period_area(period_counts(dates, step), name, step)
            return charts.trend_line(engine.trend(name, value, step, how), value, step, how)

        self.time_chart.load(over_time)
        self.calendar_chart.load(lambda: _date_chart(engine, name, part))
        self._fit_calendar()
        if part != "day of month":
            self.calendar_web.load(lambda: _date_chart(engine, name, part, web=True))

    def show_spatial(self) -> None:
        kind = self.spatial_kind.currentText()
        projected, joint = kind == "Principal components", kind == "Joint distribution"
        for text, combo, visible in (
            ("X column", self.spatial_x, not projected),
            ("Y column", self.spatial_y, not projected),
            ("Z column", self.spatial_z, not projected and not joint),
            ("Colour by", self.spatial_color, not joint),
        ):
            self._spatial_labels[text].setVisible(visible)
            combo.setVisible(visible)
        self.spatial_kind.setToolTip(
            {
                "Three columns": "Every point is a record.",
                "Principal components": (
                    "All numeric columns, standardised and summarised by the three directions "
                    "with the most variation. Records with a gap in any of them are left out."
                ),
                "Joint distribution": "The height is the number of records.",
            }[kind]
        )
        if self.state.engine is None or self.result is None:
            return
        engine, color = self.engine, _chosen(self.spatial_color)
        x, y, z = (c.currentText() for c in (self.spatial_x, self.spatial_y, self.spatial_z))
        if len(self._numeric) < (2 if joint else 3):
            self.spatial_chart.show_text(
                f"This chart needs at least {2 if joint else 'three'} numeric columns."
            )
            return

        axes = [] if projected else [x, y] if joint else [x, y, z]
        if len(set(axes)) < len(axes):
            self.spatial_chart.show_text(SAME_COLUMN)
            return

        def draw() -> Figure:
            data = engine._frame("current")
            if projected:
                found = engine.projection()
                return charts.projection_3d(
                    found, None if color is None else data[color], engine.config
                )
            if joint:
                return charts.density_3d(data, x, y, config=engine.config)
            return charts.scatter_3d(data, x, y, z, color, config=engine.config)

        self.spatial_chart.load(draw)

    # -- outliers --------------------------------------------------------------------------
    def show_outliers(self) -> None:
        if self.result is None:
            return
        report = self.result.outliers[self.outlier_method.currentData()]
        self.outlier_method.setToolTip("\n".join(report.notes))
        # the method stands above the table; whether it applies is said in words
        frame = report.to_frame().drop(columns="method", errors="ignore")
        if "applicable" in frame:
            frame["applicable"] = frame["applicable"].map({True: "yes", False: "no"})
        set_frame(
            self.outlier_table,
            frame if not frame.empty else pd.DataFrame({"message": ["No numeric columns"]}),
            statistics=True,
        )
        if frame.empty:
            self.outlier_chart.show_text("No numeric columns")
            return
        counts = [c.count or 0 for c in report.columns.values()]
        row = max(range(len(counts)), key=counts.__getitem__)
        self.outlier_table.blockSignals(True)  # drawn once, below
        self.outlier_table.selectRow(row)
        self.outlier_table.blockSignals(False)
        self._draw_outlier(row)

    def _draw_outlier(self, row: int) -> None:
        if self.result is None or self.state.engine is None:
            return
        names = list(self.result.outliers[self.outlier_method.currentData()].columns)
        if row < len(names):
            engine, name = self.engine, names[row]
            self.outlier_chart.load(lambda: engine.plot("boxplot", name))


def _without(pairs: pd.DataFrame, names: list[str]) -> pd.DataFrame:
    """Column pairs in which none of ``names`` takes part."""
    found = pairs["column_a"].isin(names) | pairs["column_b"].isin(names)
    return pairs[~found.astype(bool)].reset_index(drop=True)


def _chosen(combo: QComboBox) -> str | None:
    return combo.currentText() if combo.currentIndex() > 0 else None


def _date_chart(engine: BABA, name: str, kind: str, web: bool = False) -> Figure:
    """Records over time or by calendar part, for a date column."""
    dates = as_dates(engine._frame("current")[name], engine.column_types()[name])
    if kind == "timeline":
        period = suggest_period(dates)
        return charts.period_area(period_counts(dates, period), name, period)
    chart = charts.calendar_radar if web else charts.calendar_bars
    return chart(calendar_counts(dates, kind), name, kind)
