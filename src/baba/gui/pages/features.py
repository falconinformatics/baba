"""Feature engineering: add new columns computed from existing ones."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from baba import _json, charts
from baba._numbers import significant
from baba.eda.inference import (
    BOOLEAN,
    CATEGORICAL,
    DATETIME,
    MIXED,
    NUMERIC,
    ColumnTypeInfo,
)
from baba.eda.temporal import is_date_column
from baba.exceptions import BABAError
from baba.features import (
    FeatureError,
    FeatureOutcome,
    FeatureRecord,
    FeatureSpec,
    FeatureStep,
    available_features,
    get_feature,
    pipeline_from_json,
)
from baba.features.base import DATE, GROUPS, TEXT, labels
from baba.features.base import NUMERIC as WANTS_NUMBERS
from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets import (
    FigureWidget,
    PageTabs,
    WrappedLabel,
    confirm,
    hint_label,
    make_table_view,
    panel,
    set_frame,
    set_tone,
    status_label,
)
from baba.gui.widgets.forms import ColumnPicker, OperationList, ParamForm, fields_of_feature

NO_COLUMN = "(none)"
PREVIEW_ROWS = 100
ACCEPTS = {
    WANTS_NUMBERS: "numeric columns",
    TEXT: "text columns",
    DATE: "columns with dates",
}


def suitable(spec: FeatureSpec, info: ColumnTypeInfo) -> bool:
    """Whether a column can be used by an operation (it still reports any problem itself)."""
    if spec.accepts == WANTS_NUMBERS:
        return info.semantic_type in (NUMERIC, BOOLEAN)
    if spec.accepts == TEXT:
        return info.semantic_type in (CATEGORICAL, MIXED)
    if spec.accepts == DATE:
        return info.semantic_type == DATETIME or is_date_column(info)
    return True


class FeaturesPage(Page):
    title = "Feature Engineering"
    nav_icon = "nav-features.svg"
    subtitle = (
        "Derive new columns from existing ones. Every step adds columns; nothing existing is "
        "changed, and each step can be undone and repeated on other data."
    )

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self._types: dict[str, ColumnTypeInfo] = {}
        self.outcome: FeatureOutcome | None = None
        self.tabs = PageTabs()
        # The target and the training rows come first: features learn from them. The page
        # opens on Create, because setting them is optional.
        self.tabs.add_view(self._modeling_tab(), "Target and training rows")
        self.tabs.add_view(self._create_tab(), "Create")
        self.tabs.add_view(self._history_tab(), "Applied steps")
        self.tabs.add_view(self._selection_tab(), "Feature selection")
        self.tabs.setCurrentIndex(1)
        self.layout_.addWidget(self.tabs, 1)
        self.operations.list.setCurrentRow(1)

    # -- tabs ------------------------------------------------------------------
    def _create_tab(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        specs = sorted(available_features().values(), key=lambda s: GROUPS.index(s.group))
        self.operations = OperationList([(s.group, s.name, s.label, s.description) for s in specs])
        self.operations.setFixedWidth(245)
        self.operations.chosen.connect(self._choose)
        layout.addWidget(self.operations)
        self.description = QLabel()
        self.description.setWordWrap(True)
        self.implication = hint_label()
        self.columns = ColumnPicker()
        self.columns.changed.connect(self._stale)
        self.form = ParamForm()
        self.form.changed.connect(self._stale)
        form_page = QWidget()
        form_page.setObjectName("pageContent")
        form_layout = QVBoxLayout(form_page)
        form_layout.setContentsMargins(0, 0, 6, 0)
        form_layout.addWidget(self.form)
        form_layout.addStretch(1)
        form_scroll = QScrollArea()
        form_scroll.setObjectName("pageScroll")
        form_scroll.setWidgetResizable(True)
        form_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        form_scroll.setWidget(form_page)
        self.preview_button = QPushButton("Preview")
        self.preview_button.clicked.connect(self.preview)
        self.add_button = QPushButton("Add feature")
        self.add_button.setObjectName("primary")
        self.add_button.clicked.connect(self.add_feature)
        actions = QHBoxLayout()
        actions.addWidget(self.preview_button)
        actions.addWidget(self.add_button)
        self.columns_panel = panel(self.columns, title="Columns")
        inputs = QWidget()
        inputs_layout = QHBoxLayout(inputs)
        inputs_layout.setContentsMargins(0, 0, 0, 0)
        inputs_layout.addWidget(self.columns_panel, 1)
        side = QWidget()
        side_layout = QVBoxLayout(side)
        side_layout.setContentsMargins(0, 0, 0, 0)
        side_layout.addWidget(panel(form_scroll, title="Parameters"), 1)
        side_layout.addLayout(actions)
        inputs_layout.addWidget(side, 1)
        self.status = status_label()
        self.preview_table = make_table_view()
        self.chart = FigureWidget()
        self.chart.setMinimumHeight(190)
        self.chart_source = QComboBox()
        self.chart_source.setProperty("variant", "skySubtle")
        self.chart_source.setAccessibleName("New column to draw")
        self.chart_source.currentTextChanged.connect(lambda _: self._draw())
        chart_box = QWidget()
        chart_layout = QVBoxLayout(chart_box)
        chart_layout.setContentsMargins(0, 0, 0, 0)
        chart_layout.addWidget(self.chart_source)
        chart_layout.addWidget(self.chart, 1)
        output = QSplitter()
        output.setChildrenCollapsible(False)
        output.addWidget(self.preview_table)
        output.addWidget(chart_box)
        output.setSizes([400, 460])
        self.output = output
        right = QVBoxLayout()
        right.addWidget(self.description)
        right.addWidget(self.implication)
        split = QSplitter(Qt.Orientation.Vertical)
        split.setChildrenCollapsible(False)
        split.addWidget(inputs)
        split.addWidget(output)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        right.addWidget(split, 1)
        right.addWidget(self.status)
        layout.addLayout(right, 1)
        return page

    def _history_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        row = QHBoxLayout()
        self.undo_button = QPushButton("Undo last step")
        self.undo_button.clicked.connect(self.undo)
        self.save_button = QPushButton("Save pipeline…")
        self.save_button.setToolTip("Save the steps with their learned parameters")
        self.save_button.clicked.connect(self.save_pipeline)
        self.load_button = QPushButton("Apply saved pipeline…")
        self.load_button.setToolTip("Repeat saved steps on this data, with the same parameters")
        self.load_button.clicked.connect(self.load_pipeline)
        for button in (self.undo_button, self.save_button, self.load_button):
            row.addWidget(button)
        row.addStretch(1)
        layout.addLayout(row)
        self.history_note = hint_label()
        layout.addWidget(self.history_note)
        self.history_table = make_table_view(
            empty="Steps applied on the Create tab are listed here."
        )
        layout.addWidget(self.history_table, 1)
        return page

    def _selection_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        row = QHBoxLayout()
        self.advice_button = QPushButton("Review the columns")
        self.advice_button.setObjectName("primary")
        self.advice_button.clicked.connect(self.review_columns)
        row.addWidget(self.advice_button)
        row.addStretch(1)
        layout.addLayout(row)
        self.advice_button.setToolTip(
            "Looks for columns that carry little or repeated information. The result is "
            "advice with a reason for every column; no column is removed."
        )
        self.advice_note = hint_label()
        layout.addWidget(self.advice_note)
        self.advice_table = make_table_view(
            empty="Click Review the columns to see what each column contributes."
        )
        layout.addWidget(self.advice_table, 1)
        return page

    def _modeling_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        intro = hint_label(
            "Both settings are optional. Choose them before you create columns if the data will "
            "be used to train a model."
        )
        layout.addWidget(intro)
        self.target = QComboBox()
        self.split_column = QComboBox()
        cards = QHBoxLayout()
        cards.setSpacing(12)
        for title, combo, about in (
            (
                "Target column",
                self.target,
                "The column a model will predict later. You are warned when a new column would "
                "give the answer away.",
            ),
            (
                "Column that marks the split",
                self.split_column,
                "Tells training rows from test rows. Whatever is learned from the data (a mean, "
                "bin edges, the order of categories) is then learned from the training rows only.",
            ),
        ):
            combo.setProperty("variant", "skySubtle")
            combo.setAccessibleName(title)
            combo.setToolTip(about)
            text = WrappedLabel()
            text.setObjectName("hint")
            text.setText(about)
            text.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            card = panel(combo, text, title=title)
            inner = card.layout()
            assert isinstance(inner, QVBoxLayout)
            inner.addStretch(1)  # titles and fields line up whatever the length of the texts
            cards.addWidget(card, 1)
        layout.addLayout(cards)
        self.split_column.currentTextChanged.connect(lambda _: self._fill_split_values())
        self.train_values = ColumnPicker()
        self.train_values.search.setPlaceholderText("Find a value…")
        self.split_box = panel(self.train_values, title="Values of the training rows")
        layout.addWidget(self.split_box, 1)
        self.modeling_button = QPushButton("Use these settings")
        self.modeling_button.setObjectName("primary")
        self.modeling_button.clicked.connect(self.apply_modeling)
        layout.addWidget(self.modeling_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self.modeling_status = status_label()
        layout.addWidget(self.modeling_status)
        layout.addStretch(1)
        return page

    # -- data --------------------------------------------------------------------
    def refresh(self) -> None:
        engine = self.engine
        self._types = engine.column_types()
        context = engine.modeling
        for combo, value in ((self.target, context.target), (self.split_column, None)):
            keep = value or context.split_column if combo is self.split_column else value
            combo.blockSignals(True)
            combo.clear()
            combo.addItems([NO_COLUMN, *self._types])
            combo.setCurrentText(keep if keep in self._types else NO_COLUMN)
            combo.blockSignals(False)
        self._fill_split_values()
        self.train_values.select(context.train_values)
        self._describe_modeling()
        self._show_history()
        set_frame(self.advice_table, pd.DataFrame())
        current = self.operations.current()
        if current:
            self._choose(current, keep=True)

    def _choose(self, name: str, keep: bool = False) -> None:
        """Show the inputs of an operation; ticked columns stay ticked where they fit."""
        spec = get_feature(name)
        self.description.setText(f"{spec.label}: {spec.description}")
        self.implication.setText(spec.implication)
        low, high = spec.columns
        fitting = {n: t.semantic_type for n, t in self._types.items() if suitable(spec, t)}
        self.columns.blockSignals(True)
        self.columns.set_columns(fitting, fitting)
        self.columns.blockSignals(False)
        self.columns_panel.setVisible(high != 0)
        kind = ACCEPTS.get(spec.accepts, "columns")
        count = f"{low} " if low == high else "one or more " if low == 1 else f"{low} or more "
        self.columns.setToolTip(f"Tick {count}{kind}")
        if self._types and high != 0 and not fitting:
            self.implication.setText(
                f"{spec.implication} This dataset has no {kind}; the Cleaning page can "
                "convert columns to another type."
            )
        values = self._entered() if keep else {}
        groups = [n for n, t in self._types.items() if t.semantic_type != NUMERIC] or list(
            self._types
        )
        self.form.set_fields(fields_of_feature(spec), groups, values)
        self._stale()

    def _entered(self) -> dict[str, Any]:
        try:
            return {k: v for k, v in self.form.values().items() if k != "name"}
        except BABAError:
            return {}

    def _stale(self) -> None:
        self.outcome = None
        self.output.hide()
        self.status.setText(f"{self._learns_from()}Preview the result, then add it to the data.")
        set_tone(self.status, None)

    def _learns_from(self) -> str:
        """Which rows the chosen operation learns from, if it learns anything."""
        name = self.operations.current()
        if not name or not get_feature(name).learns or self.state.engine is None:
            return ""
        context = self.engine.modeling
        if not context.split_column:
            return "This operation learns from all rows. "
        return (
            f"This operation learns from the training rows only ({context.split_column} is "
            f"{', '.join(context.train_values)}). "
        )

    def step(self) -> FeatureStep:
        spec = get_feature(self.operations.current() or "")
        columns = self.columns.selected() if spec.columns[1] != 0 else []
        return FeatureStep(spec.name, columns, self.form.values())

    # -- preview and apply -----------------------------------------------------------
    def _failed(self, message: str) -> None:
        self._stale()
        self.status.setText(message)
        set_tone(self.status, "error")

    def preview(self) -> None:
        if self.state.engine is None:
            return
        try:
            step = self.step()
        except BABAError as exc:
            self._failed(str(exc))
            return
        engine = self.engine
        self.state.run(
            "Previewing the feature",
            lambda: engine.preview_feature(step),
            self._show_preview,
            self._failed,
        )

    def _show_preview(self, outcome: Any) -> None:
        self.outcome = outcome
        summary = outcome.summary()
        source = self.engine._frame("current")[outcome.step.columns].head(PREVIEW_ROWS)
        new = outcome.data.head(PREVIEW_ROWS).copy()
        for i, kind in enumerate(new.dtypes):
            if pd.api.types.is_float_dtype(kind):  # the data itself keeps every digit
                new.isetitem(
                    i, new.iloc[:, i].map(lambda v: float(significant(v, 6)), na_action="ignore")
                )
        table = pd.concat([source, new], axis=1)
        set_frame(self.preview_table, table, show_index=True, highlight_missing=True)
        self.chart_source.blockSignals(True)
        self.chart_source.clear()
        self.chart_source.addItems(list(outcome.data.columns))
        self.chart_source.blockSignals(False)
        self.output.show()
        self._draw()
        listed = ", ".join(f"{r[0]} ({r[1]})" for r in summary.head(6).itertuples(index=False))
        more = f" and {len(summary) - 6} more" if len(summary) > 6 else ""
        learned = ""
        if outcome.step.fitted:
            text = _json.dumps(outcome.step.fitted)
            learned = f"Learned from the data: {text if len(text) < 160 else text[:160] + '…'}. "
        self.status.setText(
            f"{len(summary)} new column(s): {listed}{more}. {learned}" + " ".join(outcome.warnings)
        )
        set_tone(self.status, "warning" if outcome.warnings else "success")

    def _draw(self) -> None:
        """The source column and the new column, side by side."""
        name = self.chart_source.currentText()
        if self.outcome is None or not name or self.state.engine is None:
            return
        outcome, engine = self.outcome, self.engine
        new = outcome.data[name]
        columns = outcome.step.columns
        source = next((c for c in columns if name.startswith(c)), columns[0] if columns else None)
        self.chart.load(
            lambda: charts.feature_change(
                None if source is None else engine._frame("current")[source],
                new,
                engine.config,
            )
        )

    def add_feature(self) -> None:
        """Add the new columns to the working data (undoable; nothing existing changes)."""
        if self.state.engine is None:
            return
        try:
            step = self.step()
        except BABAError as exc:
            self._failed(str(exc))
            return
        engine = self.engine
        self.state.run(
            "Adding the feature", lambda: engine.add_feature(step), self._added, self._failed
        )

    def _added(self, record: Any) -> None:
        result: FeatureRecord = record
        self.state.notify_data_changed()
        self.mark_current()
        self.refresh()
        self.status.setText(
            f"Added {', '.join(result.outputs[:8])}{' …' if len(result.outputs) > 8 else ''}. "
            + " ".join(result.warnings)
        )
        set_tone(self.status, "warning" if result.warnings else "success")
        self.state.message.emit(f"{len(result.outputs)} column(s) added")

    # -- history -----------------------------------------------------------------------
    def _show_history(self) -> None:
        engine = self.engine
        log = engine.feature_log()
        set_frame(self.history_table, log.drop(columns=["timestamp"]))
        self.history_note.setText(f"{len(log)} step(s) applied." if len(log) else "")
        label = engine.undo_label
        last_is_feature = label is not None and engine.undo_kind == "feature"
        self.undo_button.setEnabled(last_is_feature)
        self.undo_button.setToolTip(
            f"Take back: {label}"
            if last_is_feature
            else "The last change was a cleaning run: take it back on the Cleaning page"
            if label
            else "Nothing to take back"
        )
        self.save_button.setEnabled(bool(len(log)))

    def undo(self) -> None:
        """Take back the last feature step (a cleaning run is undone on the Cleaning page)."""
        if self.state.engine is None or self.state.tasks.busy:
            return
        label = self.engine.undo_label
        if self.engine.undo_kind != "feature" or not confirm(
            self,
            "Undo the last step?",
            f"This takes back: {label}. The data and the history return to the state before it.",
            "Undo",
        ):
            return
        self.engine.undo()
        self.state.notify_data_changed()

    def save_pipeline(self) -> None:
        if self.state.engine is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save feature pipeline", "feature_pipeline.json", "Feature pipeline (*.json)"
        )
        if not path:
            return
        try:
            self.engine.export_feature_pipeline(path)
        except BABAError as exc:
            self.state.error.emit(str(exc))
            return
        self.state.message.emit(f"Pipeline saved to {path}")

    def load_pipeline(self) -> None:
        """Apply the steps of a saved pipeline to this data, after asking."""
        if self.state.engine is None or self.state.tasks.busy:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Apply feature pipeline", "", "Feature pipeline (*.json)"
        )
        if not path:
            return
        try:
            steps = pipeline_from_json(Path(path).read_text(encoding="utf-8"))
            if not steps:
                raise FeatureError("The pipeline has no steps.")
        except (OSError, UnicodeDecodeError) as exc:
            self.state.error.emit(f"The pipeline could not be read: {type(exc).__name__}.")
            return
        except BABAError as exc:
            self.state.error.emit(str(exc))
            return
        listing = "\n".join(f"•  {s.describe()}" for s in steps[:15])
        if not confirm(
            self,
            f"Apply {len(steps)} step(s)?",
            f"New columns are added; nothing existing is changed.\n\n{listing}",
            "Apply",
        ):
            return
        engine = self.engine

        def done(records: Any) -> None:
            self.state.notify_data_changed()
            self.state.message.emit(f"{len(records)} step(s) applied")

        self.state.run("Applying the pipeline", lambda: engine.apply_features(steps), done)

    # -- selection and modelling ----------------------------------------------------------
    def review_columns(self) -> None:
        if self.state.engine is None:
            return
        self.state.run(
            "Reviewing the columns", self.engine.suggest_feature_selection, self._show_advice
        )

    def _show_advice(self, report: Any) -> None:
        set_frame(self.advice_table, report.to_frame(), statistics=True)
        self.advice_note.setText(" ".join(report.notes))

    def _fill_split_values(self) -> None:
        name = self.split_column.currentText()
        chosen = self.split_column.currentIndex() > 0 and self.state.engine is not None
        self.split_box.setVisible(chosen)
        self.train_values.set_columns([])
        if not chosen:
            return
        found = labels(self.engine._frame("current"), name).dropna().value_counts()
        if len(found) > 200:
            self.train_values.set_columns([])
            self.modeling_status.setText(
                f"{name} has {len(found):,} different values; choose a column that marks the "
                "split, such as one holding “train” and “test”."
            )
            set_tone(self.modeling_status, "warning")
            return
        self.train_values.set_columns(
            found.index.tolist(), {str(v): f"{n:,} rows" for v, n in found.items()}, keep=False
        )

    def apply_modeling(self) -> None:
        if self.state.engine is None:
            return
        target = self.target.currentText() if self.target.currentIndex() > 0 else None
        split = self.split_column.currentText() if self.split_column.currentIndex() > 0 else None
        try:
            if split is not None and not self.train_values.selected():
                raise FeatureError("Tick the values that mark the training rows.")
            self.engine.set_modeling(target, split, self.train_values.selected() if split else ())
        except BABAError as exc:
            self.modeling_status.setText(str(exc))
            set_tone(self.modeling_status, "error")
            return
        self._describe_modeling()
        self._stale()

    def _describe_modeling(self) -> None:
        context = self.engine.modeling
        parts = []
        if context.target:
            parts.append(f"Target: {context.target}.")
        if context.split_column:
            parts.append(
                f"Training rows: {context.split_column} is {', '.join(context.train_values)}."
            )
        self.modeling_status.setText(" ".join(parts))
        set_tone(self.modeling_status, "success" if parts else None)
