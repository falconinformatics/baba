"""GUI tests (offscreen Qt). Skipped automatically when PySide6 is not installed."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from baba import BABA, CleaningPlan
from baba.gui.pages import (
    CleaningPage,
    EDAPage,
    ExplorerPage,
    ExportPage,
    HomePage,
    OverviewPage,
    QualityPage,
    ValidationPage,
)
from baba.gui.window import MainWindow

pytestmark = pytest.mark.gui


@pytest.fixture
def window(qtbot):  # type: ignore[no-untyped-def]
    win = MainWindow()
    qtbot.addWidget(win)
    win.show()
    errors: list[str] = []
    win.state.error.disconnect()
    win.state.error.connect(errors.append)
    win.errors = errors  # type: ignore[attr-defined]
    yield win
    win.state.tasks.wait()


def wait_idle(qtbot, win: MainWindow) -> None:  # type: ignore[no-untyped-def]
    qtbot.waitUntil(lambda: not win.state.tasks.busy, timeout=60000)


def load(qtbot, win: MainWindow, path: Path) -> None:  # type: ignore[no-untyped-def]
    win.open_path(str(path))
    qtbot.waitUntil(lambda: win.state.engine is not None, timeout=60000)
    wait_idle(qtbot, win)


def show(qtbot, win: MainWindow, cls: type) -> object:  # type: ignore[no-untyped-def]
    page = win.page(cls)
    win.nav.setCurrentRow(win.pages.index(page))
    wait_idle(qtbot, win)
    return page


def test_startup_and_navigation_guard(window: MainWindow) -> None:
    assert window.page_names()[0] == "Import dataset"
    assert len(window.pages) == 13  # eleven workflow pages, Documentation and About
    window.nav.setCurrentRow(3)
    assert window.stack.currentWidget() is window.page(HomePage)
    assert not (window.nav.item(1).flags() & Qt.ItemFlag.ItemIsEnabled)


def test_full_workflow(
    qtbot,
    window: MainWindow,
    messy_csv: Path,
    tmp_path: Path,  # type: ignore[no-untyped-def]
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    load(qtbot, window, messy_csv)
    assert window.state.engine is not None and window.state.engine.shape == (63, 9)
    assert window.nav.item(1).flags() & Qt.ItemFlag.ItemIsEnabled

    overview = show(qtbot, window, OverviewPage)
    assert overview.cards.cards["Rows"].value_label.text() == "63"

    explorer = show(qtbot, window, ExplorerPage)
    assert explorer.table.model().rowCount() == 63
    explorer.search.setText("london")
    explorer.apply_search()
    wait_idle(qtbot, window)
    assert 0 < explorer.table.model().rowCount() < 63
    explorer.column_list.item(0).setCheckState(Qt.CheckState.Unchecked)
    assert explorer.table.isColumnHidden(0)

    eda = show(qtbot, window, EDAPage)
    assert eda.result is not None and eda.stats_table.model().rowCount() == 9
    eda.column_combo.setCurrentText("city")
    assert eda.chart_kind.currentData() == "bar"

    quality = show(qtbot, window, QualityPage)
    assert quality.table.rowCount() == len(window.state.engine.check_quality())

    cleaning = show(qtbot, window, CleaningPage)
    assert cleaning.safe_table.rowCount() > 0 and cleaning.approval_table.rowCount() > 0
    cleaning.run(include_approval=False)
    wait_idle(qtbot, window)
    assert window.state.engine.shape == (60, 8)
    assert len(window.state.engine.history) > 0

    validation = show(qtbot, window, ValidationPage)
    validation.refresh()
    wait_idle(qtbot, window)
    assert validation.status.text().startswith("Validation passed")

    export = show(qtbot, window, ExportPage)
    target = tmp_path / "out"
    target.mkdir()
    monkeypatch.setattr(
        "PySide6.QtWidgets.QFileDialog.getExistingDirectory", lambda *a, **k: str(target)
    )
    export.export_all()
    wait_idle(qtbot, window)
    names = {p.name for p in target.iterdir()}
    assert {"messy_cleaned.csv", "eda_report.html", "cleaning_log.csv"} <= names
    assert window.errors == []  # type: ignore[attr-defined]


def test_gui_matches_api(
    qtbot,
    window: MainWindow,
    messy_csv: Path,  # type: ignore[no-untyped-def]
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Same input and same approved operations give identical results in both interfaces."""
    load(qtbot, window, messy_csv)
    cleaning = show(qtbot, window, CleaningPage)
    # approve the age imputation in the GUI
    for row in range(cleaning.approval_table.rowCount()):
        op = cleaning.plan[cleaning.approval_table.item(row, 1).data(Qt.ItemDataRole.UserRole)]
        if op.operation == "impute_median" and op.columns == ["age"]:
            cleaning.approval_table.item(row, 0).setCheckState(Qt.CheckState.Checked)
    monkeypatch.setattr(
        "PySide6.QtWidgets.QMessageBox.question", lambda *a, **k: QMessageBox.StandardButton.Yes
    )
    cleaning.run(include_approval=True)
    wait_idle(qtbot, window)
    gui_data = window.state.engine.data

    api = BABA(messy_csv)
    plan = api.suggest_cleaning()
    for op in plan.approval_operations:
        if op.operation == "impute_median" and op.columns == ["age"]:
            op.approve()
    api.clean(CleaningPlan([op for op in plan if op.approved]))
    pd.testing.assert_frame_equal(gui_data, api.data)
    assert api.overview().to_dict() == window.state.engine.overview().to_dict()


def test_excel_sheet_selection(
    qtbot,
    window: MainWindow,
    messy_xlsx: Path,  # type: ignore[no-untyped-def]
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = window.page(HomePage)
    monkeypatch.setattr(home, "choose_sheet", lambda sheets: "small")
    load(qtbot, window, messy_xlsx)
    assert window.state.engine.source_info.sheet_name == "small"
    assert window.state.engine.shape == (3, 2)


def test_load_error_is_reported(qtbot, window: MainWindow, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    bad = tmp_path / "empty.csv"
    bad.write_text("")
    window.open_path(str(bad))
    wait_idle(qtbot, window)
    assert window.state.engine is None
    assert window.errors and "empty" in window.errors[0].lower()  # type: ignore[attr-defined]
    window.open_path(str(tmp_path / "file.json"))
    assert "Unsupported" in window.errors[-1]  # type: ignore[attr-defined]


def test_a_damaged_workbook_replaces_the_status_of_the_file_before(
    qtbot,
    window: MainWindow,
    tmp_path: Path,  # type: ignore[no-untyped-def]
) -> None:
    (tmp_path / "empty.csv").write_text("")
    (tmp_path / "damaged.xlsx").write_text("no workbook")
    for name in ("empty.csv", "damaged.xlsx"):
        window.open_path(str(tmp_path / name))
        wait_idle(qtbot, window)
    status = window.page(HomePage).status.text()  # type: ignore[attr-defined]
    assert "damaged.xlsx" in status and "empty.csv" not in status
    assert len(window.errors) == 2  # type: ignore[attr-defined]


def test_busy_runner_rejects_duplicate_tasks(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    import threading

    gate = threading.Event()
    assert window.state.tasks.run("slow", gate.wait)
    assert window.state.tasks.busy
    assert not window.state.tasks.run("second", lambda: None)
    gate.set()
    wait_idle(qtbot, window)


def test_worker_error_path(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    def boom() -> None:
        raise ValueError("bad thing")

    window.state.run("boom", boom)
    wait_idle(qtbot, window)
    assert "bad thing" in window.errors[-1]  # type: ignore[attr-defined]


def test_smoke_entry_point() -> None:
    """``python -m baba --smoke-test`` starts the GUI and exits cleanly.

    Run in a subprocess: quitting a QApplication event loop inside the test
    process would stop the global thread pool used by later GUI tests.
    """
    import os
    import subprocess
    import sys

    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    proc = subprocess.run(
        [sys.executable, "-m", "baba", "--smoke-test"],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "Baba GUI smoke test OK: 13 pages" in proc.stdout
