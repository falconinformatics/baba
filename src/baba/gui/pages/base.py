"""Base class for GUI pages."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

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
    show_subtitle = False
    #: Optional short note in small grey text at the top right of the page header.
    header_note = ""
    requires_data = True

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        self._seen_version: tuple[int, ...] | None = None
        self._target: dict[str, Any] | None = None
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
        row = QHBoxLayout()
        row.setSpacing(12)
        if icon is not None:
            row.addWidget(icon, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(heading, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch(1)
        if self.header_note:
            self.note_label = QLabel(self.header_note)
            self.note_label.setObjectName("pageNote")
            self.note_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
            row.addWidget(self.note_label, 0, Qt.AlignmentFlag.AlignVCenter)
        # The way through a session: every working page offers the one that follows it.
        self.flow_button = QPushButton()
        self.flow_button.setObjectName("flow")
        self.flow_button.hide()
        self.flow_button.clicked.connect(self._flow_clicked)
        self._go_next: Callable[[], None] | None = None
        row.addWidget(self.flow_button, 0, Qt.AlignmentFlag.AlignVCenter)
        header_layout.addLayout(row)
        if self.subtitle and self.show_subtitle:
            sub = QLabel(self.subtitle)
            sub.setObjectName("pageSubtitle")
            sub.setWordWrap(True)
            header_layout.addWidget(sub)
        self.layout_.addWidget(header)
        state.dataset_loaded.connect(self._on_dataset_loaded)

    def set_next(self, name: str, go: Callable[[], None]) -> None:
        """Offer the page ``name`` in the header, once there is data to go on with."""
        self.flow_button.setText(f"Next: {name}  \u203a".replace("&", "&&"))
        self.flow_button.setToolTip("Go on to the next step of the session")
        self._go_next = go
        self.state.dataset_loaded.connect(lambda: self.flow_button.setVisible(self.state.has_data))

    def _flow_clicked(self) -> None:
        if self._go_next is not None:
            self._go_next()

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
        if self.state.tasks.busy:
            return  # the window calls this again when the running task has finished
        if self._data_key() != self._seen_version:
            self.mark_current()
            self.refresh()

    def _data_key(self) -> tuple[int, ...]:
        """Changes whenever the data, the dataset or the validation rules change."""
        engine = self.state.engine
        return (-1,) if engine is None else (id(engine), engine.version, engine.rules_version)

    def mark_current(self) -> None:
        """The page shows the data as it is now; no refresh is needed until it changes."""
        self._seen_version = self._data_key()

    def refresh(self) -> None:
        """Recompute and redraw the page."""

    def set_target(self, target: dict[str, Any]) -> None:
        """Remember what another page asked to show; see :meth:`open_target`."""
        self._target = target or None

    def flush_target(self) -> None:
        """Show the requested target. Called by the window once the page is up to date."""
        target, self._target = self._target, None
        if target:
            self.open_target(target)

    def open_target(self, target: dict[str, Any]) -> None:
        """Show what another page asked for (a column, a filter, a tab)."""
