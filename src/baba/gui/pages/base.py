"""Base class for GUI pages."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from baba.engine import BABA
from baba.gui.state import AppState


class Page(QWidget):
    """A page that refreshes lazily when shown and the data version changed."""

    title = "Page"
    #: Shorter label for the sidebar (defaults to ``title``).
    nav_title = ""
    #: Sidebar icon: an SVG file in ``baba.gui.resources`` (none when empty).
    nav_icon = ""
    subtitle = ""
    #: Show ``subtitle`` under the page title. It is always the sidebar tooltip.
    show_subtitle = True
    #: Optional short note in small grey text at the top right of the page header.
    header_note = ""
    requires_data = True

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        self._seen_version: tuple[int, int] | None = None
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(28, 20, 28, 18)
        self.layout_.setSpacing(12)
        header = QWidget()
        header.setObjectName("pageHeader")
        header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 12)
        header_layout.setSpacing(2)
        heading = QLabel(self.title)
        heading.setObjectName("pageTitle")
        heading.setAccessibleName(self.title)
        icon = self.heading_icon()
        if icon is None and not self.header_note:
            header_layout.addWidget(heading)
        else:
            row = QHBoxLayout()
            row.setSpacing(10)
            if icon is not None:
                row.addWidget(icon, 0, Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(heading, 0, Qt.AlignmentFlag.AlignVCenter)
            row.addStretch(1)
            if self.header_note:
                self.note_label = QLabel(self.header_note)
                self.note_label.setObjectName("pageNote")
                self.note_label.setAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop
                )
                row.addWidget(self.note_label, 0, Qt.AlignmentFlag.AlignTop)
            header_layout.addLayout(row)
        if self.subtitle and self.show_subtitle:
            sub = QLabel(self.subtitle)
            sub.setObjectName("pageSubtitle")
            sub.setWordWrap(True)
            header_layout.addWidget(sub)
        self.layout_.addWidget(header)
        state.dataset_loaded.connect(self._on_dataset_loaded)

    def heading_icon(self) -> QWidget | None:
        """Optional small icon shown before the page title."""
        return None

    @property
    def engine(self) -> BABA:
        if self.state.engine is None:
            raise RuntimeError("No dataset loaded")
        return self.state.engine

    def _on_dataset_loaded(self) -> None:
        self._seen_version = None

    def on_show(self) -> None:
        """Called by the window when this page becomes visible."""
        if self.requires_data and self.state.engine is None:
            return
        key = (id(self.state.engine), self.state.engine.version if self.state.engine else -1)
        if key != self._seen_version:
            self._seen_version = key
            self.refresh()

    def refresh(self) -> None:
        """Recompute and redraw the page."""
