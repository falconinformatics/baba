"""Export page: cleaned data, HTML report, cleaning log."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QGridLayout,
    QListWidget,
    QMessageBox,
    QPushButton,
    QWidget,
)

from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets import section_label, set_tone, status_label


class ExportPage(Page):
    title = "Export"
    nav_icon = "nav-export.svg"
    subtitle = "Save the cleaned data, the cleaning log and the HTML report."

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.status = status_label(
            "Exports use the current (cleaned) data. The source file is never overwritten, "
            "and files are written atomically (a failed export leaves no partial file)."
        )
        self.layout_.addWidget(self.status)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        self.csv_button = QPushButton("Export data as CSV…")
        self.xlsx_button = QPushButton("Export data as XLSX…")
        self.report_button = QPushButton("Generate HTML report…")
        self.log_button = QPushButton("Export cleaning log…")
        self.all_button = QPushButton("Export everything to a folder…")
        self.all_button.setObjectName("primary")
        self.charts = QCheckBox("Include charts in the report")
        self.charts.setChecked(True)
        self.csv_button.clicked.connect(lambda: self.export_data("csv"))
        self.xlsx_button.clicked.connect(lambda: self.export_data("xlsx"))
        self.report_button.clicked.connect(self.export_report)
        self.log_button.clicked.connect(self.export_log)
        self.all_button.clicked.connect(self.export_all)
        grid.addWidget(self.csv_button, 0, 0)
        grid.addWidget(self.xlsx_button, 0, 1)
        grid.addWidget(self.report_button, 1, 0)
        grid.addWidget(self.charts, 1, 1)
        grid.addWidget(self.log_button, 2, 0)
        grid.addWidget(self.all_button, 2, 1)
        self.layout_.addLayout(grid)
        self.layout_.addWidget(section_label("Export log"))
        self.log = QListWidget()
        self.layout_.addWidget(self.log, 1)

    def _default_dir(self) -> str:
        path = self.state.engine.source_info.path if self.state.engine else None
        return str(Path(path).parent) if path else str(Path.home())

    def _stem(self) -> str:
        path = self.state.engine.source_info.path if self.state.engine else None
        return f"{Path(path).stem}_cleaned" if path else "cleaned_dataset"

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
        if self.state.engine is None:
            return
        folder = QFileDialog.getExistingDirectory(self, "Choose export folder", self._default_dir())
        if not folder:
            return
        engine, charts, stem = self.engine, self.charts.isChecked(), self._stem()
        base = Path(folder)
        targets = [base / f"{stem}.csv", base / "eda_report.html", base / "cleaning_log.csv"]
        existing = [p for p in targets if p.exists()]
        if existing and not self._confirm_replace(existing):
            self.status.setText("Export cancelled: no files were written.")
            set_tone(self.status, None)
            return

        def work() -> list[str]:
            # Each write refuses to replace a file that appeared after the user's answer.
            replace = set(existing)
            data = engine.export(targets[0], overwrite=targets[0] in replace)
            report = engine.generate_report(
                targets[1], include_charts=charts, overwrite=targets[1] in replace
            )
            log = engine.export_cleaning_log(targets[2], overwrite=targets[2] in replace)
            return [data.path, report, log.path]

        def done(paths: Any) -> None:
            for p in paths:
                self._done(f"Saved {p}")

        self.state.run("Exporting all outputs", work, done, self._failed)
