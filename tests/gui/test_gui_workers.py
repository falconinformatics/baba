"""Background work must not destroy interface objects outside the GUI thread."""

from __future__ import annotations

import gc
import threading
from typing import Any

import pytest

pytest.importorskip("PySide6")

from baba.gui.workers import TaskRunner

pytestmark = pytest.mark.gui


class _Cycle:
    """Garbage that only the cyclic collector can free, like a replaced chart."""

    freed_in: list[int] = []  # noqa: RUF012

    def __init__(self) -> None:
        self.me = self

    def __del__(self) -> None:
        self.freed_in.append(threading.get_ident())


def _allocate() -> int:
    kept = []
    for _ in range(200_000):  # far beyond every collection threshold
        kept.append([[]])
        _Cycle()
    return threading.get_ident()


def test_garbage_is_never_collected_in_a_worker_thread(qtbot: Any) -> None:
    _Cycle.freed_in.clear()
    assert gc.isenabled()
    tasks = TaskRunner()
    seen: list[int] = []
    tasks.run("allocating", _allocate, seen.append)
    assert not gc.isenabled()  # paused while the worker runs
    qtbot.waitUntil(lambda: not tasks.busy and gc.isenabled(), timeout=60000)
    gc.collect()
    assert seen and seen[0] != threading.get_ident()
    assert len(_Cycle.freed_in) == 200_000
    assert set(_Cycle.freed_in) == {threading.get_ident()}


def test_collection_resumes_after_a_failed_task(qtbot: Any) -> None:
    tasks = TaskRunner()
    messages: list[str] = []

    def fail() -> None:
        raise RuntimeError("boom")

    tasks.run("failing", fail, on_error=messages.append)
    qtbot.waitUntil(lambda: not tasks.busy and gc.isenabled(), timeout=10000)
    assert messages and "Unexpected error" in messages[0]
