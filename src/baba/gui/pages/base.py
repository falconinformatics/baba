"""Base class for GUI pages."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from baba.engine import BABA
from baba.gui.state import AppState


class Page(QWidget):
    """A page that refreshes lazily when shown and the data version changed."""

    title = "Page"
    subtitle = ""
    requires_data = True

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        self._seen_version: tuple[int, int] | None = None
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(28, 22, 28, 18)
        self.layout_.setSpacing(12)
        heading = QLabel(self.title)
        heading.setObjectName("pageTitle")
        self.layout_.addWidget(heading)
        if self.subtitle:
            sub = QLabel(self.subtitle)
            sub.setObjectName("pageSubtitle")
            sub.setWordWrap(True)
            self.layout_.addWidget(sub)
        state.dataset_loaded.connect(self._on_dataset_loaded)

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
