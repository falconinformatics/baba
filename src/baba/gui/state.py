"""Application state shared by all pages."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, Signal

from baba.engine import BABA
from baba.gui.workers import TaskRunner


class AppState(QObject):
    """Owns the current :class:`BABA` engine and the background task runner."""

    dataset_loaded = Signal()
    data_changed = Signal()
    error = Signal(str)
    message = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.engine: BABA | None = None
        self.tasks = TaskRunner(self)
        self.tasks.error.connect(self.error.emit)

    @property
    def has_data(self) -> bool:
        return self.engine is not None

    def set_engine(self, engine: BABA) -> None:
        self.engine = engine
        self.dataset_loaded.emit()
        self.data_changed.emit()

    def notify_data_changed(self) -> None:
        self.data_changed.emit()

    def run(
        self,
        label: str,
        func: Callable[[], Any],
        on_result: Callable[[Any], None] | None = None,
        on_error: Callable[[str], None] | None = None,
    ) -> bool:
        started = self.tasks.run(label, func, on_result, on_error)
        if not started:
            self.message.emit("Please wait for the current task to finish.")
        return started
