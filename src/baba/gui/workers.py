"""Background execution of engine calls so the UI stays responsive."""

from __future__ import annotations

import gc
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal, Slot

from baba.exceptions import BABAError, safe_error_text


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
            # A third-party message can quote a cell value; safe_error_text masks quoted
            # text and shortens the message.
            self.signals.failed.emit(f"Unexpected error: {safe_error_text(exc)}")
        else:
            self.signals.finished.emit(result)
        finally:
            self.signals.done.emit()


class _CollectionGuard(QObject):
    """Keeps Python's garbage collection on the GUI thread while background work runs.

    The collector runs in whichever thread happens to allocate. A replaced chart is a cycle of
    Python objects around a Qt widget; collected inside a worker, that widget would be
    destroyed in the wrong thread, which crashes the program. So automatic collection pauses
    while a worker runs, and a timer on the GUI thread collects in its place.
    """

    INTERVAL_MS = 500

    def __init__(self) -> None:
        super().__init__()
        self._running = 0
        self._resume = False
        self._timer = QTimer(self)
        self._timer.setInterval(self.INTERVAL_MS)
        self._timer.timeout.connect(self._collect)

    def begin(self) -> None:
        if self._running == 0:
            self._resume = gc.isenabled()
            gc.disable()
            self._timer.start()
        self._running += 1

    @Slot()
    def end(self) -> None:
        self._running -= 1
        if self._running == 0:
            self._timer.stop()
            if self._resume:
                gc.enable()

    def _collect(self) -> None:
        """What the automatic collection would do now."""
        for generation in (2, 1, 0):
            threshold = gc.get_threshold()[generation]
            if threshold and gc.get_count()[generation] > threshold:
                gc.collect(generation)
                return


_guard: _CollectionGuard | None = None


def start_worker(worker: Worker) -> None:
    """Run ``worker`` on the thread pool (call this on the GUI thread)."""
    global _guard  # noqa: PLW0603  (garbage collection is a setting of the whole process)
    if _guard is None:
        _guard = _CollectionGuard()
    _guard.begin()
    worker.signals.done.connect(_guard.end)
    QThreadPool.globalInstance().start(worker)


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
        start_worker(worker)
        return True

    def wait(self, msecs: int = 30000) -> bool:
        return bool(self._pool.waitForDone(msecs))

    def _set_busy(self, busy: bool, label: str) -> None:
        self._busy = busy
        self.busy_changed.emit(busy, label)
