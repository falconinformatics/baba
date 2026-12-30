"""Home page: dataset import (browse, Ctrl+O, or drop a file anywhere on the page)."""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Any

import pandas as pd
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QKeySequence, QResizeEvent, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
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
from baba.gui.widgets import (
    confirm,
    make_table_view,
    section_label,
    set_frame,
    set_tone,
    status_label,
)
from baba.io.reader import EXCEL_EXTENSIONS, SUPPORTED_EXTENSIONS, list_sheets
from baba.theme import TOKENS

ENCODINGS = ["Auto-detect", "utf-8", "utf-8-sig", "cp1252", "latin-1", "utf-16"]
DELIMITERS = {
    "Auto-detect": None,
    "Comma (,)": ",",
    "Semicolon (;)": ";",
    "Tab": "\t",
    "Pipe (|)": "|",
}
NO_DATASET = "No dataset loaded."
#: Header handling of CSV/TXT files: label -> ``header`` option of the reader.
HEADERS = {"Auto-detect": "auto", "First row": "first_row", "None": "none"}
#: Rows of the preview below the file details.
PREVIEW_ROWS = 100
#: The last detail of the file itself; the details after it say how the file was read.
SIZE_DETAIL = "Rows × columns"
#: Largest height of the file details: many import notes scroll, the preview keeps its room.
DETAILS_MAX_HEIGHT = 170
#: Largest height of a widget in Qt (not exported by PySide6).
QWIDGETSIZE_MAX = 16777215
FILE_FILTER = (
    "Data files (*.csv *.tsv *.txt *.xlsx *.xlsm);;CSV (*.csv *.tsv *.txt);;Excel (*.xlsx *.xlsm)"
)


def file_details_html(details: list[tuple[str, str]], notes: list[str]) -> str:
    """The loaded file's details side by side on one or two lines, then any import notes.

    Paths, sheet names and notes come from the user's file, so every value is escaped
    and is shown literally, never interpreted as markup.
    """
    muted, strong = TOKENS["text_secondary"], TOKENS["text"]
    names = [label for label, _ in details]
    # what the file is on the first line, how it was read on the second
    first = names.index(SIZE_DETAIL) + 1 if SIZE_DETAIL in names else len(names)
    parts = []
    for line in (details[:first], details[first:]):
        pairs = (
            f'<span style="color:{muted}">{escape(label)}:</span>&nbsp;&nbsp;'
            f'<span style="color:{strong}">{escape(value)}</span>'
            for label, value in line
        )
        if line:
            parts.append(
                f'<p style="margin:0 0 8px 0">{"&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; ".join(pairs)}</p>'
            )
    if notes:
        items = "".join(f"<li>{escape(note)}</li>" for note in notes)
        parts.append(
            f'<p style="font-weight:600; margin-top:4px;">Import notes:</p>'
            f'<ul style="margin-top:2px;">{items}</ul>'
        )
    return "".join(parts)


class HomePage(Page):
    title = "Import dataset"
    nav_title = "Import"
    nav_icon = "nav-import.svg"
    subtitle = "Open a CSV or Excel file."
    show_subtitle = True
    header_note = "All processing happens locally. Your data never leaves this device."
    requires_data = False

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.setAcceptDrops(True)  # dropping a file onto the page still opens it
        # Browse chooses the file; Process imports it with the encoding and delimiter set
        # below (so a CSV can be re-imported after changing them). Both are normal buttons.
        self.selected_path: str | None = None
        self.browse_button = QPushButton("Browse file…")
        self.browse_button.setToolTip("Choose a CSV or Excel file (Ctrl+O)")
        self.browse_button.clicked.connect(self.browse)
        # the chosen file's name, between Browse and Process (read-only)
        self.file_name = QLineEdit()
        self.file_name.setObjectName("fileName")
        self.file_name.setReadOnly(True)
        self.file_name.setPlaceholderText("No file chosen")
        self.file_name.setMinimumWidth(260)
        self.file_name.setAccessibleName("Chosen file")
        self.process_button = QPushButton("Process")
        self.process_button.setToolTip("Import the chosen file")
        self.process_button.setEnabled(False)  # until a file is chosen
        self.process_button.clicked.connect(self.process)
        self.clear_button = QPushButton("Clear")
        self.clear_button.setToolTip("Close the data and start again with an empty page")
        self.clear_button.setEnabled(False)  # until there is something to clear
        self.clear_button.clicked.connect(self.clear)
        self.file_types = QLabel("csv, xlsx, xlsm, txt, tsv")
        self.file_types.setObjectName("fileTypes")
        # Browse, file name, Process and Clear side by side; the file types stand below the name.
        open_grid = QGridLayout()
        open_grid.setHorizontalSpacing(16)
        open_grid.setVerticalSpacing(4)
        open_grid.addWidget(self.browse_button, 0, 0)
        open_grid.addWidget(self.file_name, 0, 1)
        open_grid.addWidget(self.process_button, 0, 2)
        open_grid.addWidget(self.clear_button, 0, 3)
        open_grid.addWidget(self.file_types, 1, 1)
        open_grid.setColumnStretch(4, 1)
        self.layout_.addLayout(open_grid)
        open_shortcut = QShortcut(QKeySequence(QKeySequence.StandardKey.Open), self)
        open_shortcut.activated.connect(self.browse)

        self.encoding = QComboBox()
        self.encoding.addItems(ENCODINGS)
        self.encoding.setToolTip(
            "Text encoding of CSV/TXT files. Auto-detect reads the byte-order mark, "
            "then tries UTF-8 and Windows-1252."
        )
        self.delimiter = QComboBox()
        self.delimiter.addItems(list(DELIMITERS))
        self.delimiter.setToolTip("Field separator of CSV/TXT files.")
        self.header = QComboBox()
        self.header.addItems(list(HEADERS))
        self.header.setToolTip(
            "Where the column names of CSV/TXT files come from. Without a header row the "
            "columns are named column_1, column_2 and so on."
        )
        for combo in (self.encoding, self.delimiter, self.header):
            combo.setProperty("variant", "skySubtle")
        self._csv_options = [
            (combo, combo.toolTip()) for combo in (self.encoding, self.delimiter, self.header)
        ]
        # Encoding, delimiter and header side by side on one row.
        row = QHBoxLayout()
        for text, combo in (
            ("Encoding", self.encoding),
            ("Delimiter", self.delimiter),
            ("Header", self.header),
        ):
            label = QLabel(text)
            label.setBuddy(combo)
            if row.count():
                row.addSpacing(18)
            row.addWidget(label)
            row.addSpacing(10)
            row.addWidget(combo)
        row.addStretch(1)
        self.layout_.addLayout(row)

        self.status = status_label(NO_DATASET)
        self.layout_.addWidget(self.status)
        self.info = QTextEdit()
        self.info.setReadOnly(True)
        self.info.document().setDocumentMargin(12)
        self.info.setPlaceholderText("File details and import notes appear here after loading.")
        # The first rows as loaded, below the details (hidden until something is loaded).
        self.preview = make_table_view()
        self.preview.setAccessibleName("Preview of the loaded data")
        self.preview_label = section_label("Preview")
        self.preview_box = QWidget()
        preview_layout = QVBoxLayout(self.preview_box)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        preview_layout.addWidget(self.preview_label)
        preview_layout.addWidget(self.preview, 1)
        self.preview_box.hide()
        # The details are only as high as their text; the preview gets the rest of the page.
        self.layout_.addWidget(self.info, 1)
        self.layout_.addWidget(self.preview_box, 4)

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
        """Choose a file; it is imported when Process is clicked."""
        path, _ = QFileDialog.getOpenFileName(self, "Open dataset", "", FILE_FILTER)
        if path:
            self.select_path(path)

    def select_path(self, path: str) -> None:
        self.selected_path = path
        self.file_name.setText(Path(path).name)
        self.file_name.setToolTip(path)
        self.file_name.setCursorPosition(0)
        self.process_button.setEnabled(True)
        self.clear_button.setEnabled(True)
        excel = Path(path).suffix.lower() in EXCEL_EXTENSIONS
        for combo, tip in self._csv_options:  # an Excel file knows all three itself
            combo.setEnabled(not excel)
            combo.setToolTip("Only for CSV and text files" if excel else tip)

    def _fit_info(self) -> None:
        """Make the details as high as their text, up to ``DETAILS_MAX_HEIGHT``."""
        if self.state.engine is None:  # nothing below it yet: it fills the page
            self.info.setMinimumHeight(0)
            self.info.setMaximumHeight(QWIDGETSIZE_MAX)
            return
        frame = 2 * self.info.frameWidth()
        needed = round(self.info.document().size().height()) + frame
        self.info.setFixedHeight(min(needed, DETAILS_MAX_HEIGHT))

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit_info()

    def clear(self) -> None:
        """Forget the chosen file, close the dataset and reset the reading options."""
        if self.state.tasks.busy:
            self.state.message.emit("Please wait for the current task to finish.")
            return
        if not self._may_replace(
            "Close the current dataset?", "Closing the dataset discards them.", "Close it"
        ):
            return
        self.selected_path = None
        self.file_name.clear()
        self.file_name.setToolTip("")
        self.process_button.setEnabled(False)
        self.clear_button.setEnabled(False)
        for combo, tip in self._csv_options:
            combo.setCurrentIndex(0)
            combo.setEnabled(True)
            combo.setToolTip(tip)
        self.status.setText(NO_DATASET)
        set_tone(self.status, None)
        self.info.clear()
        set_frame(self.preview, pd.DataFrame())
        self.preview_box.hide()
        self.state.clear()
        self._fit_info()

    def process(self) -> None:
        """Import the chosen file (again, with the current encoding and delimiter)."""
        if self.selected_path:
            self.open_path(self.selected_path)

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
                self._failed(str(exc))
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
            if self.header.currentIndex() > 0:
                options["header"] = HEADERS[self.header.currentText()]
        return options

    def _may_replace(self, title: str, consequence: str, action: str) -> bool:
        """Leaving the dataset ends the current session: ask when work would be lost."""
        engine = self.state.engine
        if engine is None or not (len(engine.history) or engine.feature_history):
            return True
        return confirm(
            self,
            title,
            f"{len(engine.history)} cleaning step(s) and {len(engine.feature_history)} feature "
            f"step(s) were applied to the current dataset. {consequence} "
            "Export first if you want to keep the result.",
            action,
        )

    def open_path(self, path: str) -> None:
        suffix = Path(path).suffix.lower()
        if suffix not in SUPPORTED_EXTENSIONS:
            self.state.error.emit(
                f"Unsupported file type {suffix or '(none)'}. Supported: "
                f"{', '.join(SUPPORTED_EXTENSIONS)}"
            )
            return
        if not self._may_replace(
            "Replace the current dataset?", "Loading another file discards them.", "Load the file"
        ):
            return
        options = self.read_options(path)
        if options is None:
            return
        self.select_path(path)  # Process re-imports it, e.g. with another delimiter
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
        self.status.setText(
            f"Loaded: {Path(info.path or '').name}\nshape: ({rows:,} rows × {cols} columns)"
        )
        set_tone(self.status, "warning" if info.warnings else "success")
        details = [
            ("File", str(info.path)),
            ("Format", info.source_type.upper()),
            ("Size", format_bytes(info.file_size_bytes or 0)),
            (SIZE_DETAIL, f"{rows:,} × {cols}"),
        ]
        if info.encoding:
            details.append(("Encoding", info.encoding))
        if info.delimiter:
            details.append(("Delimiter", repr(info.delimiter)))
        if info.sheet_name:
            details.append(("Sheet", f"{info.sheet_name} (of {len(info.available_sheets)})"))
        if info.source_type == "csv":
            details.append(("Header row", "yes" if info.has_header else "none found"))
        self.info.setHtml(file_details_html(details, list(info.warnings)))
        frame = engine.preview(PREVIEW_ROWS)
        self.preview_label.setText(
            f"Preview (first {len(frame):,} rows)" if rows > len(frame) else "Preview (all rows)"
        )
        set_frame(self.preview, frame, highlight_missing=True)
        self.preview_box.show()
        self._fit_info()

    def _failed(self, message: str) -> None:
        self.status.setText("Loading failed. " + message)
        set_tone(self.status, "error")
        self.state.error.emit(message)
