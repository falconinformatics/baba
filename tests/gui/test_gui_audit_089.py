"""0.8.9 audit: GUI background tasks never leak cell values and Reset waits for them."""

from __future__ import annotations

import threading

import pandas as pd
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtWidgets import QMessageBox

from baba import BABA
from baba.gui.pages import CleaningPage
from baba.gui.window import MainWindow
from baba.gui.workers import TaskRunner

pytestmark = pytest.mark.gui


def test_unexpected_worker_errors_mask_quoted_values(qtbot) -> None:  # type: ignore[no-untyped-def]
    runner = TaskRunner()
    messages: list[str] = []

    def fail() -> None:
        raise ValueError("could not convert string to float: 'Alice Smith 4111-1111'")

    with qtbot.waitSignal(runner.busy_changed, timeout=10000, check_params_cb=lambda b, _: not b):
        runner.run("x", fail, on_error=messages.append)
    assert messages and messages[0].startswith("Unexpected error: ValueError")
    assert "Alice" not in messages[0]


def test_reset_is_refused_while_a_task_is_running(
    qtbot,  # type: ignore[no-untyped-def]
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    window = MainWindow()
    qtbot.addWidget(window)
    window.state.set_engine(BABA(data=pd.DataFrame({"t": [" a ", "b", "b"], "n": [1, 2, 2]})))
    window.state.engine.clean()
    assert len(window.state.engine.history)
    page = window.page(CleaningPage)
    asked: list[str] = []
    monkeypatch.setattr(
        QMessageBox, "question", lambda *a, **k: asked.append("asked") or QMessageBox.Yes
    )
    release = threading.Event()
    window.state.run("Working", lambda: release.wait(10))
    try:
        assert window.state.tasks.busy
        page.reset_data()
        assert asked == []  # refused before asking
        assert len(window.state.engine.history)  # nothing was reset
    finally:
        release.set()
        qtbot.waitUntil(lambda: not window.state.tasks.busy, timeout=10000)
    page.reset_data()
    assert asked == ["asked"]
    assert len(window.state.engine.history) == 0
    # the reset proposes a new plan: the window must not be closed before that has ended
    qtbot.waitUntil(lambda: not window.state.tasks.busy, timeout=10000)
