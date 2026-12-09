"""Background execution of engine calls so the UI stays responsive."""

from __future__ import annotations

import traceback
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

from baba.exceptions import BABAError


class WorkerSignals(QObject):
    finished = Signal(object)
    failed = Signal(str)
    done = Signal()


class Worker(QRunnable):
    """Runs ``func()`` on the thread pool and reports the result via signals."""

    def __init__(self, func: Callable[[], Any]) -> None:
        super().__init__()
        self.func = func
        self.signals = WorkerSignals()
        self.setAutoDelete(True)

    @Slot()
    def run(self) -> None:
        try:
            result = self.func()
        except BABAError as exc:
            self.signals.failed.emit(str(exc))
        except MemoryError:
            self.signals.failed.emit("Not enough memory to complete the operation.")
        except Exception as exc:  # report unexpected errors instead of crashing the GUI
            # Only the exception type and message are shown, never cell data dumps.
            detail = traceback.format_exception_only(type(exc), exc)[-1].strip()
            self.signals.failed.emit(f"Unexpected error: {detail}")
        else:
            self.signals.finished.emit(result)
        finally:
            self.signals.done.emit()


class TaskRunner(QObject):
    """Runs one task at a time and exposes busy state."""

    busy_changed = Signal(bool, str)
    error = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._busy = False
        self._pool = QThreadPool.globalInstance()
        self._workers: set[Worker] = set()

    @property
    def busy(self) -> bool:
        return self._busy

    def run(
        self,
        label: str,
        func: Callable[[], Any],
        on_result: Callable[[Any], None] | None = None,
        on_error: Callable[[str], None] | None = None,
    ) -> bool:
        """Start ``func`` in the background. Returns False if another task is running."""
        if self._busy:
            return False
        worker = Worker(func)
        self._workers.add(worker)
        if on_result is not None:
            worker.signals.finished.connect(on_result)
        worker.signals.failed.connect(on_error or self.error.emit)

        def _done() -> None:
            self._workers.discard(worker)
            self._set_busy(False, "")

        worker.signals.done.connect(_done)
        self._set_busy(True, label)
        self._pool.start(worker)
        return True

    def wait(self, msecs: int = 30000) -> bool:
        return bool(self._pool.waitForDone(msecs))

    def _set_busy(self, busy: bool, label: str) -> None:
        self._busy = busy
        self.busy_changed.emit(busy, label)
