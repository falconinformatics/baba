"""Report: choose the sections, preview the report and save it."""

from __future__ import annotations

import base64
import re
from pathlib import Path
from typing import Any

from PySide6.QtCore import QMarginsF, QPointF, QRectF, QSizeF, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QImage,
    QPageLayout,
    QPageSize,
    QPainter,
    QPdfWriter,
    QResizeEvent,
    QTextBlock,
    QTextCursor,
    QTextDocument,
    QTextFormat,
    QTextTable,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from baba.exceptions import BABAError
from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets import WrapLayout, panel, set_tone, status_label
from baba.io.exporter import resolve_output_path
from baba.reporting.sections import SECTIONS
from baba.theme import TOKENS

#: Height of the line with the page number (PDF units of 1/96 inch).
PDF_FOOTER = 34
#: Space that must be left on a page for a heading and the start of what follows it.
KEEP_WITH_HEADING = 130
#: A chart in the basic report markup: width, height, PNG data.
CHART_IMAGE = re.compile(
    r'<img width="(\d+)" height="(\d+)" [^>]*?src="data:image/png;base64,([^"]+)"'
)
#: Space around the preview; the width of two charts side by side in full size, and the space
#: around them.
PREVIEW_MARGIN = 20
CHART_ROW_WIDTH = 650
CHART_ROW_SPACE = 28
#: Height of a section heading with its line, and the space around a row of charts.
HEADING_HEIGHT = 70
CHART_PADDING = 14


class ReportPage(Page):
    title = "Report"
    nav_icon = "nav-report.svg"
    subtitle = "Choose what the report contains, check the preview, then save it as one file."

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self._saved: str | None = None
        self.sections = QListWidget()
        self.sections.setAccessibleName("Sections of the report")
        for section in SECTIONS:
            item = QListWidgetItem(section.title)
            item.setData(Qt.ItemDataRole.UserRole, section.key)
            item.setToolTip(section.description)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self.sections.addItem(item)
        self.sections.itemChanged.connect(lambda _item: self._changed())
        self.all_sections = QCheckBox("Select all")
        self.all_sections.setChecked(True)
        self.all_sections.clicked.connect(self._check_all)
        self.report_title = QLineEdit()
        self.report_title.setPlaceholderText("Title of the report")
        self.report_title.textEdited.connect(lambda _text: self._changed())
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText("Your notes, shown below the title (optional)")
        self.notes.setMaximumHeight(84)
        self.notes.textChanged.connect(self._changed)
        self.charts = QCheckBox("Include charts")
        self.charts.setChecked(True)
        self.charts.toggled.connect(lambda _on: self._changed())
        options = QWidget()
        options_layout = QVBoxLayout(options)
        options_layout.setContentsMargins(0, 0, 0, 0)
        options_layout.addWidget(self.report_title)
        options_layout.addWidget(self.notes)
        options_layout.addWidget(self.charts)
        left = QWidget()
        left.setFixedWidth(270)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(panel(self.sections, self.all_sections, title="Sections"), 1)
        left_layout.addWidget(panel(options, title="Title and notes"))

        self.preview_button = QPushButton("Update preview")
        self.preview_button.clicked.connect(self.refresh)
        self.save_button = QPushButton("Save as HTML…")
        self.save_button.setObjectName("primary")
        self.save_button.clicked.connect(self.save_html)
        self.pdf_button = QPushButton("Save as PDF…")
        self.pdf_button.setToolTip("The content of the preview on A4 pages")
        self.pdf_button.clicked.connect(self.save_pdf)
        self.open_button = QPushButton("Open file")
        self.open_button.setToolTip("Open the report that was saved last")
        self.open_button.setEnabled(False)
        self.open_button.clicked.connect(self.open_saved)
        actions = WrapLayout(
            self.preview_button, self.save_button, self.pdf_button, self.open_button
        )
        self.status = status_label()
        self.preview = QTextBrowser()
        self.preview.setAccessibleName("Preview of the report")
        self.preview.setOpenLinks(False)
        self.preview.document().setDocumentMargin(PREVIEW_MARGIN)
        self._html, self._scale = "", 0.0
        self._resized = QTimer(self, singleShot=True, interval=150)
        self._resized.timeout.connect(self._fit_preview)
        self.preview.horizontalScrollBar().rangeChanged.connect(self._fit_scroll_bar)
        right = QVBoxLayout()
        right.addLayout(actions)
        right.addWidget(self.status)
        right.addWidget(self.preview, 1)
        body = QHBoxLayout()
        body.addWidget(left)
        body.addLayout(right, 1)
        self.layout_.addLayout(body, 1)

    # -- choices -----------------------------------------------------------------
    def _fit_scroll_bar(self, _low: int, high: int) -> None:
        """No scroll bar for the pixel or two that rounding the column widths can add."""
        policy = Qt.ScrollBarPolicy
        self.preview.setHorizontalScrollBarPolicy(
            policy.ScrollBarAsNeeded if high > 4 else policy.ScrollBarAlwaysOff
        )

    def chosen_sections(self) -> list[str]:
        items = (self.sections.item(i) for i in range(self.sections.count()))
        return [
            i.data(Qt.ItemDataRole.UserRole)
            for i in items
            if i.checkState() == Qt.CheckState.Checked
        ]

    def _check_all(self, on: bool) -> None:
        self.sections.blockSignals(True)
        for i in range(self.sections.count()):
            self.sections.item(i).setCheckState(
                Qt.CheckState.Checked if on else Qt.CheckState.Unchecked
            )
        self.sections.blockSignals(False)
        self._changed()

    def _changed(self) -> None:
        chosen = len(self.chosen_sections())
        self.all_sections.setChecked(chosen == self.sections.count())
        for button in (self.preview_button, self.save_button, self.pdf_button):
            button.setEnabled(chosen > 0)
        self.status.setText(
            "The preview is out of date. Update it to see your changes."
            if chosen
            else "Select at least one section."
        )
        set_tone(self.status, None if chosen else "warning")

    def options(self) -> dict[str, Any]:
        """The arguments of :meth:`baba.BABA.render_report` for the current choices."""
        return {
            "title": self.report_title.text().strip() or None,
            "notes": self.notes.toPlainText().strip(),
            "sections": self.chosen_sections(),
            "include_charts": self.charts.isChecked(),
        }

    # -- preview --------------------------------------------------------------------
    def _on_dataset_loaded(self) -> None:
        super()._on_dataset_loaded()
        self.report_title.clear()
        self.notes.clear()
        self._saved = None
        self.open_button.setEnabled(False)

    def refresh(self) -> None:
        if not self.chosen_sections():
            return
        engine, options = self.engine, self.options()
        if not self.report_title.text():
            self.report_title.setText(engine.report_title())
        self.state.run(
            "Building the report",
            lambda: engine.render_report(**options, simple=True),
            self._show,
        )

    def _show(self, html: Any) -> None:
        self._html, self._scale = html, 0.0
        # The bar keeps its place: Qt would hide it while the report is replaced, lay the text
        # out over its width as well, and leave the page a little too wide for the view.
        self.preview.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self._fit_preview()
        self.status.setText("")
        set_tone(self.status, None)

    def _fit_preview(self) -> None:
        """Show the report with its charts no wider than the preview."""
        bar = self.preview.verticalScrollBar()
        room = self.preview.width() - bar.sizeHint().width() - 2 * PREVIEW_MARGIN - CHART_ROW_SPACE
        scale = min(1.0, max(0.3, int(100 * room / CHART_ROW_WIDTH) / 100))
        if scale == self._scale or not self._html:
            return
        self._scale = scale
        place = bar.value() / max(1, bar.maximum())

        pictures: list[QImage] = []
        ratio = self.devicePixelRatioF()

        def fitted(found: re.Match[str]) -> str:
            width, height = (int(int(n) * scale) for n in found.groups()[:2])
            # scaled here: the text view itself would shrink a picture without smoothing
            picture = QImage.fromData(base64.b64decode(found[3])).scaled(
                round(width * ratio),
                round(height * ratio),
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            pictures.append(picture)
            name = f"chart:{len(pictures) - 1}"
            return f'<img width="{width}" height="{height}" src="{name}"'

        self.preview.setHtml(CHART_IMAGE.sub(fitted, self._html))
        for number, picture in enumerate(pictures):
            self.preview.document().addResource(
                QTextDocument.ResourceType.ImageResource, QUrl(f"chart:{number}"), picture
            )
        bar.setValue(round(place * bar.maximum()))

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._resized.start()

    # -- saving ---------------------------------------------------------------------
    def _ask(self, title: str, suffix: str) -> str | None:
        source = self.engine.source_info.path
        folder = Path(source).parent if source else Path.home()
        path, _ = QFileDialog.getSaveFileName(
            self,
            title,
            str(folder / f"eda_report.{suffix}"),
            f"{suffix.upper()} (*.{suffix})",
        )
        return path or None

    def _done(self, path: Any) -> None:
        self._saved = str(path)
        self.open_button.setEnabled(True)
        self.status.setText(f"Report saved to {path}")
        set_tone(self.status, "success")
        self.state.message.emit("Report saved")

    def _failed(self, message: str) -> None:
        self.status.setText(f"The report was not saved: {message}")
        set_tone(self.status, "error")

    def save_html(self) -> None:
        if self.state.engine is None or not (path := self._ask("Save report", "html")):
            return
        engine, options = self.engine, self.options()
        self.state.run(
            "Saving the report",
            lambda: engine.generate_report(path, **options),
            self._done,
            self._failed,
        )

    def save_pdf(self) -> None:
        if self.state.engine is None or not (path := self._ask("Save report as PDF", "pdf")):
            return
        engine, options = self.engine, self.options()

        def work() -> str:
            html = engine.render_report(**options, simple=True)
            return write_pdf(
                html, path, engine._protected(), options["title"] or engine.report_title()
            )

        self.state.run("Saving the PDF", work, self._done, self._failed)

    def open_saved(self) -> None:
        if self._saved and Path(self._saved).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._saved))
        else:
            self._failed("The file is no longer there.")


def _chart_row(block: QTextBlock) -> tuple[QTextTable, float] | None:
    """The table and height of a row of charts, if ``block`` is the first block of one."""
    table = QTextCursor(block).currentTable()
    if table is None or table.cellAt(0, 0).firstCursorPosition().block() != block:
        return None
    heights = [0.0]
    for column in range(table.columns()):
        fragments = table.cellAt(0, column).firstCursorPosition().block().begin()
        while not fragments.atEnd():
            picture = fragments.fragment().charFormat().toImageFormat()
            if picture.isValid():
                heights.append(picture.height())
            fragments += 1
    return (table, max(heights) + CHART_PADDING) if max(heights) else None


def _following_charts(heading: QTextBlock) -> tuple[QTextTable, float] | None:
    """The row of charts that comes right after a heading (and the line below it)."""
    block = heading.next()
    while block.isValid():
        if row := _chart_row(block):
            return row
        if block.text().strip():
            return None
        block = block.next()
    return None


def _keep_together(document: QTextDocument, height: float) -> None:
    """Start a new page before a row of charts that would be split, and before a heading that
    would be separated from what it introduces."""
    always = QTextFormat.PageBreakFlag.PageBreak_AlwaysBefore
    layout = document.documentLayout()
    block = document.begin()
    while block.isValid():
        heading = block.blockFormat().headingLevel() > 1
        row = _following_charts(block) if heading else _chart_row(block)
        if heading or row:
            top = layout.blockBoundingRect(block).top() % height
            needed = KEEP_WITH_HEADING if heading else 0.0
            if row:
                needed = max(needed, row[1] + (HEADING_HEIGHT if heading else 0.0))
            if top > 0 and top + needed > height:
                if heading:
                    block_format = block.blockFormat()
                    block_format.setPageBreakPolicy(always)
                    QTextCursor(block).setBlockFormat(block_format)
                elif row:
                    table_format = row[0].format()
                    table_format.setPageBreakPolicy(always)
                    row[0].setFormat(table_format)
                # laid out again as a whole: Qt loses blocks between tables otherwise
                document.markContentsDirty(0, document.characterCount())
        block = block.next()


def write_pdf(html: str, path: str, protected: list[str], title: str) -> str:
    """Lay out basic report HTML on A4 pages and write it next to its final place first, so
    a failure never leaves half a file."""
    target = Path(resolve_output_path(path, protected=protected))
    partial = target.with_name(f"{target.name}.part")
    writer = QPdfWriter(str(partial))
    writer.setTitle(title)
    writer.setResolution(96)
    writer.setPageLayout(
        QPageLayout(
            QPageSize(QPageSize.PageSizeId.A4),
            QPageLayout.Orientation.Portrait,
            QMarginsF(14, 14, 14, 14),
            QPageLayout.Unit.Millimeter,
        )
    )
    page = QSizeF(writer.width(), writer.height() - PDF_FOOTER)
    document = QTextDocument()
    document.setDocumentMargin(0)
    document.setHtml(html)
    document.setPageSize(page)
    _keep_together(document, page.height())
    painter = QPainter(writer)
    font = QFont(document.defaultFont())
    font.setPointSizeF(7.5)
    pages = document.pageCount()
    for number in range(pages):
        if number:
            writer.newPage()
        painter.save()
        painter.translate(0, -number * page.height())
        document.drawContents(painter, QRectF(QPointF(0, number * page.height()), page))
        painter.restore()
        painter.setFont(font)
        painter.setPen(QColor(TOKENS["text_secondary"]))
        foot = QRectF(0, page.height(), page.width(), PDF_FOOTER)
        bottom = Qt.AlignmentFlag.AlignBottom
        painter.drawText(foot, bottom | Qt.AlignmentFlag.AlignLeft, title)
        painter.drawText(
            foot, bottom | Qt.AlignmentFlag.AlignRight, f"Page {number + 1} of {pages}"
        )
    painter.end()
    del writer  # closes the file
    try:
        if not partial.exists() or partial.stat().st_size == 0:
            raise BABAError("The PDF could not be written. Is the folder writable?")
        partial.replace(target)
    except OSError as exc:
        raise BABAError(f"The PDF could not be written: {type(exc).__name__}.") from exc
    finally:
        partial.unlink(missing_ok=True)
    return str(target)
