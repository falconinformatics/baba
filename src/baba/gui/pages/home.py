"""Home page: dataset import (browse, Ctrl+O, or drop a file anywhere on the page)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QPushButton,
    QTextEdit,
    QWidget,
)

from baba.eda.overview import format_bytes
from baba.engine import BABA
from baba.exceptions import BABAError
from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets import set_tone, status_label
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


class HomePage(Page):
    title = "Import dataset"
    nav_title = "Import"
    subtitle = "Open a CSV or Excel file. Everything runs locally; no data leaves this computer."
    requires_data = False

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.setAcceptDrops(True)
        self.browse_button = QPushButton("Open a file…")
        self.browse_button.setObjectName("primary")
        self.browse_button.setToolTip("Choose a CSV or Excel file (Ctrl+O)")
        self.browse_button.clicked.connect(self.browse)
        open_hint = QLabel(
            "CSV, TSV, TXT, XLSX or XLSM  ·  or drag a file onto this page  ·  "
            "read locally, never modified"
        )
        open_hint.setObjectName("hint")
        open_row = QHBoxLayout()
        open_row.addWidget(self.browse_button)
        open_row.addSpacing(12)
        open_row.addWidget(open_hint, 1)
        self.layout_.addLayout(open_row)
        open_shortcut = QShortcut(QKeySequence(QKeySequence.StandardKey.Open), self)
        open_shortcut.activated.connect(self.browse)

        options = QFormLayout()
        options.setHorizontalSpacing(14)
        self.encoding = QComboBox()
        self.encoding.addItems(ENCODINGS)
        self.encoding.setToolTip(
            "Text encoding of CSV/TXT files. Auto-detect reads the byte-order mark, "
            "then tries UTF-8 and Windows-1252."
        )
        self.delimiter = QComboBox()
        self.delimiter.addItems(list(DELIMITERS))
        self.delimiter.setToolTip("Field separator of CSV/TXT files.")
        options.addRow("CSV encoding", self.encoding)
        options.addRow("CSV delimiter", self.delimiter)
        hint = QLabel(
            "Excel workbooks with several worksheets ask which sheet to load. "
            "Import notes (renamed headers, encoding fallbacks) are listed below after loading."
        )
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        row = QHBoxLayout()
        row.addLayout(options)
        row.addSpacing(24)
        row.addWidget(hint, 1, Qt.AlignmentFlag.AlignBottom)
        self.layout_.addLayout(row)

        self.status = status_label("No dataset loaded.")
        self.layout_.addWidget(self.status)
        self.info = QTextEdit()
        self.info.setReadOnly(True)
        self.info.setPlaceholderText("File details and import notes appear here after loading.")
        self.layout_.addWidget(self.info, 1)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        urls = event.mimeData().urls()
        if urls and Path(urls[0].toLocalFile()).suffix.lower() in SUPPORTED_EXTENSIONS:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        urls = event.mimeData().urls()
        if urls:
            self.open_path(urls[0].toLocalFile())
            event.acceptProposedAction()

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
        set_tone(self.status, None)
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
        set_tone(self.status, "warning" if info.warnings else "success")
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
        self.status.setText("Loading failed. " + message)
        set_tone(self.status, "error")
        self.state.error.emit(message)
