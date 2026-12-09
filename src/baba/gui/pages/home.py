"""Home page: dataset import (browse or drag and drop)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from baba.eda.overview import format_bytes
from baba.engine import BABA
from baba.exceptions import BABAError
from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.io.reader import EXCEL_EXTENSIONS, SUPPORTED_EXTENSIONS, list_sheets

ENCODINGS = ["Auto-detect", "utf-8", "utf-8-sig", "cp1252", "latin-1", "utf-16"]
DELIMITERS = {
    "Auto-detect": None,
    "Comma (,)": ",",
    "Semicolon (;)": ";",
    "Tab": "\t",
    "Pipe (|)": "|",
}
FILE_FILTER = (
    "Data files (*.csv *.tsv *.txt *.xlsx *.xlsm);;CSV (*.csv *.tsv *.txt);;Excel (*.xlsx *.xlsm)"
)


class DropArea(QFrame):
    def __init__(self, on_drop: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("dropArea")
        self.setAcceptDrops(True)
        self._on_drop = on_drop
        layout = QVBoxLayout(self)
        label = QLabel("Drop a CSV or XLSX file here\nor use Browse…")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setObjectName("dropLabel")
        layout.addWidget(label)
        self.setMinimumHeight(150)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        urls = event.mimeData().urls()
        if urls and Path(urls[0].toLocalFile()).suffix.lower() in SUPPORTED_EXTENSIONS:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        urls = event.mimeData().urls()
        if urls:
            self._on_drop(urls[0].toLocalFile())
            event.acceptProposedAction()


class HomePage(Page):
    title = "Import dataset"
    requires_data = False

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        intro = QLabel(
            "Load a dataset to start. Everything runs locally; no data leaves this computer."
        )
        intro.setWordWrap(True)
        self.layout_.addWidget(intro)
        self.drop_area = DropArea(self.open_path)
        self.layout_.addWidget(self.drop_area)

        options = QFormLayout()
        self.encoding = QComboBox()
        self.encoding.addItems(ENCODINGS)
        self.delimiter = QComboBox()
        self.delimiter.addItems(list(DELIMITERS))
        options.addRow("CSV encoding", self.encoding)
        options.addRow("CSV delimiter", self.delimiter)
        row = QHBoxLayout()
        self.browse_button = QPushButton("Browse…")
        self.browse_button.setObjectName("primary")
        self.browse_button.clicked.connect(self.browse)
        row.addLayout(options)
        row.addStretch(1)
        row.addWidget(self.browse_button, alignment=Qt.AlignmentFlag.AlignBottom)
        self.layout_.addLayout(row)

        self.status = QLabel("No dataset loaded.")
        self.status.setObjectName("statusText")
        self.layout_.addWidget(self.status)
        self.info = QTextEdit()
        self.info.setReadOnly(True)
        self.layout_.addWidget(self.info, 1)
        self._pending_path: str | None = None

    def browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Open dataset", "", FILE_FILTER)
        if path:
            self.open_path(path)

    def choose_sheet(self, sheets: list[str]) -> str | None:
        sheet, ok = QInputDialog.getItem(
            self, "Select worksheet", "The workbook has several sheets. Load:", sheets, 0, False
        )
        return sheet if ok else None

    def read_options(self, path: str) -> dict[str, Any] | None:
        suffix = Path(path).suffix.lower()
        options: dict[str, Any] = {}
        if suffix in EXCEL_EXTENSIONS:
            try:
                sheets = list_sheets(path)
            except BABAError as exc:
                self.state.error.emit(str(exc))
                return None
            if len(sheets) > 1:
                sheet = self.choose_sheet(sheets)
                if sheet is None:
                    return None
                options["sheet"] = sheet
            elif sheets:
                options["sheet"] = sheets[0]
        elif suffix in SUPPORTED_EXTENSIONS:
            if self.encoding.currentIndex() > 0:
                options["encoding"] = self.encoding.currentText()
            delimiter = DELIMITERS[self.delimiter.currentText()]
            if delimiter:
                options["delimiter"] = delimiter
        return options

    def open_path(self, path: str) -> None:
        suffix = Path(path).suffix.lower()
        if suffix not in SUPPORTED_EXTENSIONS:
            self.state.error.emit(
                f"Unsupported file type {suffix or '(none)'}. Supported: "
                f"{', '.join(SUPPORTED_EXTENSIONS)}"
            )
            return
        options = self.read_options(path)
        if options is None:
            return
        self.status.setText(f"Loading {Path(path).name}…")
        self._pending_path = path
        self.state.run(
            f"Loading {Path(path).name}",
            lambda: BABA(path, **options),
            self._loaded,
            self._failed,
        )

    def _loaded(self, engine: BABA) -> None:
        self.state.set_engine(engine)
        info = engine.source_info
        rows, cols = engine.shape
        self.status.setText(f"Loaded {Path(info.path or '').name}: {rows:,} rows × {cols} columns")
        lines = [
            f"File: {info.path}",
            f"Format: {info.source_type.upper()}",
            f"Size: {format_bytes(info.file_size_bytes or 0)}",
            f"Rows × columns: {rows:,} × {cols}",
        ]
        if info.encoding:
            lines.append(f"Encoding: {info.encoding}")
        if info.delimiter:
            lines.append(f"Delimiter: {info.delimiter!r}")
        if info.sheet_name:
            lines.append(f"Sheet: {info.sheet_name} (of {len(info.available_sheets)})")
        if info.warnings:
            lines.append("")
            lines.append("Import notes:")
            lines.extend(f"  • {w}" for w in info.warnings)
        self.info.setPlainText("\n".join(lines))
        self.state.message.emit(f"Loaded {rows:,} rows × {cols} columns")

    def _failed(self, message: str) -> None:
        self.status.setText("Loading failed.")
        self.state.error.emit(message)
