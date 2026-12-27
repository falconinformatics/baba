"""Export page: data, report, logs, or the complete project in one folder."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from baba.exceptions import ConfigurationError, ExportError
from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets import (
    hint_label,
    make_table_view,
    panel,
    section_label,
    set_frame,
    set_tone,
    status_label,
)

#: Outputs of "Export everything": key of BABA.project_files, label, ticked by default.
OUTPUTS = (
    ("csv", "Data as CSV", True),
    ("xlsx", "Data as XLSX", False),
    ("report", "HTML report", True),
    ("cleaning_log", "Cleaning log", True),
    ("validation", "Validation report", True),
    ("feature_log", "Feature log", True),
    ("feature_pipeline", "Feature pipeline", False),
    ("rules", "Validation rules", False),
    ("summary", "Project summary", True),
)
PREVIEW_ROWS = 50
#: What the validation says about the data that is about to be written: text and tone.
CHECKED = {
    "PASS": ("Validation passed.", "success"),
    "WARNING": ("Validation passed with warnings; see Quality Assurance & Validation.", "warning"),
    "FAIL": (
        "A check or a rule fails for this data; see Quality Assurance & Validation first.",
        "error",
    ),
}


class ExportPage(Page):
    title = "Export"
    nav_icon = "nav-export.svg"
    subtitle = "Save the current data and the documents that explain it."
    #: Name of the file being written, from the worker thread.
    writing = Signal(str)

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.status = status_label()
        self.layout_.addWidget(self.status)
        self.writing.connect(lambda name: self.status.setText(f"Writing {name}…"))
        # One at a time
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        self.csv_button = QPushButton("Export data as CSV…")
        self.xlsx_button = QPushButton("Export data as XLSX…")
        self.report_button = QPushButton("Generate HTML report…")
        self.log_button = QPushButton("Export cleaning log…")
        self.validation_button = QPushButton("Export validation report…")
        self.features_button = QPushButton("Export feature log…")
        self.csv_button.clicked.connect(lambda: self.export_data("csv"))
        self.xlsx_button.clicked.connect(lambda: self.export_data("xlsx"))
        self.report_button.clicked.connect(self.export_report)
        self.log_button.clicked.connect(self.export_log)
        self.validation_button.clicked.connect(self.export_validation)
        self.features_button.clicked.connect(self.export_feature_log)
        buttons = (
            self.csv_button,
            self.xlsx_button,
            self.report_button,
            self.log_button,
            self.validation_button,
            self.features_button,
        )
        for i, button in enumerate(buttons):
            grid.addWidget(button, i // 3, i % 3)
        self.layout_.addLayout(grid)

        # Everything at once
        self.name = QLineEdit()
        self.name.setAccessibleName("File name of the data")
        self.name.textChanged.connect(lambda _text: self._show_files())
        self.outputs: dict[str, QCheckBox] = {}
        checks = QGridLayout()
        checks.setHorizontalSpacing(18)
        for i, (key, text, on) in enumerate(OUTPUTS):
            box = QCheckBox(text)
            box.setChecked(on)
            box.toggled.connect(lambda _on: self._show_files())
            self.outputs[key] = box
            checks.addWidget(box, i // 3, i % 3)
        self.charts = QCheckBox("Include charts in the report")
        self.charts.setChecked(True)
        self.files_label = hint_label()
        self.all_button = QPushButton("Export everything to a folder…")
        self.all_button.setObjectName("primary")
        self.all_button.clicked.connect(self.export_all)
        project = QWidget()
        project_layout = QVBoxLayout(project)
        project_layout.setContentsMargins(0, 0, 0, 0)
        project_layout.setSpacing(8)
        name_row = QHBoxLayout()
        name_label = QLabel("Data file name")
        name_label.setBuddy(self.name)
        name_row.addWidget(name_label)
        name_row.addWidget(self.name, 1)
        name_row.addWidget(self.charts)
        project_layout.addLayout(name_row)
        project_layout.addLayout(checks)
        project_layout.addWidget(self.files_label)
        project_layout.addWidget(self.all_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self.layout_.addWidget(panel(project, title="Complete project"))

        bottom = QSplitter()
        bottom.setChildrenCollapsible(False)
        self.preview = make_table_view()
        self.preview_label = section_label("Data to export")
        self.log = QListWidget()
        self.log.setAccessibleName("Export log")
        for label, widget in (
            (self.preview_label, self.preview),
            (section_label("Export log"), self.log),
        ):
            box_ = QWidget()
            box_layout = QVBoxLayout(box_)
            box_layout.setContentsMargins(0, 0, 0, 0)
            box_layout.addWidget(label)
            box_layout.addWidget(widget, 1)
            bottom.addWidget(box_)
        bottom.setSizes([600, 400])
        self.layout_.addWidget(bottom, 1)

    def refresh(self) -> None:
        engine = self.engine
        rows, columns = engine.shape
        self.preview_label.setText(f"Data to export ({rows:,} rows × {columns:,} columns)")
        set_frame(self.preview, engine.preview(PREVIEW_ROWS), highlight_missing=True)
        self._show_files()
        self.state.run("Checking the data", lambda: engine.results().status, self._show_state)

    def _show_state(self, status: Any) -> None:
        """Say whether the data holds up before it is written."""
        text, tone = CHECKED[status]
        self.status.setText(text)
        set_tone(self.status, tone)

    def _on_dataset_loaded(self) -> None:
        super()._on_dataset_loaded()
        if self.state.engine is not None:
            self.name.clear()
            default = Path(self.engine.project_files(["csv"])["csv"]).stem
            self.name.setPlaceholderText(default)

    def chosen_outputs(self) -> list[str]:
        return [key for key, box in self.outputs.items() if box.isChecked()]

    def _show_files(self) -> None:
        """List the files that "Export everything" would write."""
        if self.state.engine is None:
            return
        chosen = self.chosen_outputs()
        self.all_button.setEnabled(bool(chosen))
        if not chosen:
            text = "Tick at least one output."
        else:
            try:
                text = "Files: " + ", ".join(
                    self.engine.project_files(chosen, self._typed_name()).values()
                )
            except ConfigurationError as exc:  # said while the name is being typed
                text = str(exc)
        self.files_label.setText(text)

    def _default_dir(self) -> str:
        path = self.state.engine.source_info.path if self.state.engine else None
        return str(Path(path).parent) if path else str(Path.home())

    def _typed_name(self) -> str | None:
        """The file name as typed, without extension, or None for the default name."""
        typed = self.name.text().strip()
        for suffix in (".csv", ".xlsx"):
            typed = typed.removesuffix(suffix)
        return typed or None

    def _stem(self) -> str:
        return self._typed_name() or Path(self.engine.project_files(["csv"])["csv"]).stem

    def _ask(self, title: str, name: str, file_filter: str) -> str | None:
        path, _ = QFileDialog.getSaveFileName(
            self, title, str(Path(self._default_dir()) / name), file_filter
        )
        return path or None

    def _done(self, message: str) -> None:
        self.log.insertItem(0, f"✔ {message}")
        self.status.setText(message)
        set_tone(self.status, "success")
        self.state.message.emit(message)

    def _failed(self, message: str) -> None:
        self.log.insertItem(0, f"✖ {message}")
        self.status.setText(f"Export failed: {message}")
        set_tone(self.status, "error")
        self.state.error.emit(message)

    def export_data(self, fmt: str) -> None:
        if self.state.engine is None:
            return
        path = self._ask(
            "Export data",
            f"{self._stem()}.{fmt}",
            "CSV (*.csv)" if fmt == "csv" else "Excel (*.xlsx)",
        )
        if not path:
            return
        engine = self.engine
        self.state.run(
            "Exporting data",
            lambda: engine.export(path, file_format=fmt),
            lambda r: self._done(
                f"Saved {r.rows:,} rows to {r.path}"
                + (f" ({'; '.join(r.warnings)})" if r.warnings else "")
            ),
            self._failed,
        )

    def export_report(self) -> None:
        if self.state.engine is None:
            return
        path = self._ask("Save HTML report", "eda_report.html", "HTML (*.html)")
        if not path:
            return
        engine, charts = self.engine, self.charts.isChecked()
        self.state.run(
            "Generating report",
            lambda: engine.generate_report(path, include_charts=charts),
            lambda p: self._done(f"Report saved to {p}"),
            self._failed,
        )

    def export_log(self) -> None:
        if self.state.engine is None:
            return
        path = self._ask("Save cleaning log", "cleaning_log.csv", "CSV (*.csv)")
        if not path:
            return
        engine = self.engine
        self.state.run(
            "Exporting cleaning log",
            lambda: engine.export_cleaning_log(path),
            lambda r: self._done(f"Cleaning log ({r.rows} operation(s)) saved to {r.path}"),
            self._failed,
        )

    def export_validation(self) -> None:
        """The checks and rule results; the chosen extension decides the format."""
        if self.state.engine is None:
            return
        path = self._ask(
            "Save validation report",
            "validation_report.csv",
            "CSV (*.csv);;Excel (*.xlsx);;HTML (*.html);;JSON (*.json)",
        )
        if not path:
            return
        engine = self.engine
        self.state.run(
            "Exporting the validation report",
            lambda: engine.export_validation_report(path),
            lambda r: self._done(f"Validation report ({r.rows} check(s)) saved to {r.path}"),
            self._failed,
        )

    def export_feature_log(self) -> None:
        if self.state.engine is None:
            return
        path = self._ask("Save feature log", "feature_log.csv", "CSV (*.csv)")
        if not path:
            return
        engine = self.engine
        self.state.run(
            "Exporting the feature log",
            lambda: engine.export_feature_log(path),
            lambda r: self._done(f"Feature log ({r.rows} step(s)) saved to {r.path}"),
            self._failed,
        )

    def _confirm_replace(self, existing: list[Path]) -> bool:
        """Ask once before replacing files; ``True`` only for an explicit Replace."""
        names = "\n".join(f"  {p.name}" for p in existing)
        box = QMessageBox(
            QMessageBox.Icon.Warning,
            "Replace existing files?",
            f"The folder already contains:\n{names}\n\nReplace them with the new export?",
            QMessageBox.StandardButton.Cancel,
            self,
        )
        replace = box.addButton("Replace", QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        return box.clickedButton() is replace

    def export_all(self) -> None:
        """Write every ticked output to one folder, after asking about existing files."""
        chosen = self.chosen_outputs()
        if self.state.engine is None or not chosen:
            return
        name = self._typed_name()
        if any(ch in (name or "") for ch in '\\/:*?"<>|'):
            self._failed('The file name must not contain any of \\ / : * ? " < > |')
            return
        engine, charts = self.engine, self.charts.isChecked()
        try:
            files = engine.project_files(chosen, name)
        except ConfigurationError as exc:  # for example a name that ends with a dot
            self._failed(str(exc))
            return
        folder = QFileDialog.getExistingDirectory(self, "Choose export folder", self._default_dir())
        if not folder:
            return
        existing = [p for p in (Path(folder) / file for file in files.values()) if p.exists()]
        if existing and not self._confirm_replace(existing):
            self.status.setText("Export cancelled: no files were written.")
            set_tone(self.status, None)
            return

        def work() -> dict[str, str]:
            # The replacement was confirmed for these files only: a file that appeared
            # after the user's answer is not replaced.
            appeared = [
                file
                for file in files.values()
                if (Path(folder) / file).exists() and Path(folder) / file not in existing
            ]
            if appeared:
                raise ExportError(f"Already in this folder: {', '.join(appeared)}.")
            return engine.export_project(
                folder,
                chosen,
                name=name,
                overwrite=bool(existing),
                include_charts=charts,
                progress=self.writing.emit,
            )

        def done(paths: Any) -> None:
            for p in paths.values():
                self.log.insertItem(0, f"✔ Saved {p}")
            message = f"{len(paths)} file(s) saved to {folder}"
            self.status.setText(message)
            set_tone(self.status, "success")
            self.state.message.emit(message)

        self.state.run("Exporting all outputs", work, done, self._failed)
