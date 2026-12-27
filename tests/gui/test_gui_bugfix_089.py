"""Regression tests for the GUI side of the 0.8.9 audit bugs (BUG-004, 005, 007, 013)."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from baba import BABA, CleaningOperation, CleaningPlan
from baba.gui.pages import CleaningPage, ExplorerPage, ExportPage
from baba.gui.pages.eda import _fmt, column_detail_html
from baba.gui.widgets.common import DataFrameModel, format_cell, format_statistic
from baba.gui.window import MainWindow

pytestmark = pytest.mark.gui
EXPONENT = re.compile(r"\d[eE][+-]?\d")


@pytest.fixture
def window(qtbot) -> MainWindow:  # type: ignore[no-untyped-def]
    win = MainWindow(custom_title_bar=False)
    qtbot.addWidget(win)
    win.resize(1280, 820)
    win.show()
    return win


def _cells(model: DataFrameModel) -> list[str]:
    return [
        str(model.data(model.index(r, c)))
        for r in range(model.rowCount())
        for c in range(model.columnCount())
    ]


# --- BUG-004: Explorer shows stored values -----------------------------------------------


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (1234567.891, "1234567.891"),
        (50123.45, "50123.45"),
        (43788.79, "43788.79"),
        (0.1 + 0.2, "0.30000000000000004"),  # not rounded: the stored value
        (1e-07, "0.0000001"),
        (1.5e16, "15000000000000000"),
        (np.float32(0.1), "0.1"),
        (float("inf"), "inf"),
        (float("nan"), ""),
    ],
)
def test_bug004_format_cell(value: float, text: str) -> None:
    assert format_cell(value) == text


def test_bug004_explorer_shows_full_values(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    frame = pd.DataFrame(
        {"income": [1234567.891, 50123.45, 43788.79], "big": [1e20, 9007199254740993, 1.0]}
    )
    window.state.set_engine(BABA(data=frame))
    page = window.page(ExplorerPage)
    window.nav.setCurrentRow(window.pages.index(window.page(ExplorerPage)))
    qtbot.waitUntil(lambda: page.table.model() is not None and page.table.model().rowCount() == 3)
    cells = _cells(page.table.model())
    for expected in ("1234567.891", "50123.45", "43788.79", "100000000000000000000"):
        assert expected in cells
    assert not any(EXPONENT.search(c) for c in cells)
    assert window.state.engine is not None
    assert window.state.engine.data.equals(frame)  # display only


def test_bug004_search_finds_the_displayed_value(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    window.state.set_engine(BABA(data=pd.DataFrame({"income": [50123.45, 43788.79]})))
    page = window.page(ExplorerPage)
    window.nav.setCurrentRow(window.pages.index(window.page(ExplorerPage)))
    page.refresh()
    page.search.setText("50123.45")
    page.apply_search()
    qtbot.waitUntil(lambda: page.table.model().rowCount() == 1, timeout=10000)
    assert "50123.45" in _cells(page.table.model())
    assert "43788.79" not in _cells(page.table.model())


# --- BUG-005: Export everything never overwrites silently ---------------------------------


@pytest.fixture
def export_page(window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> object:
    from PySide6.QtWidgets import QFileDialog

    window.state.set_engine(BABA(data=pd.DataFrame({"a": [1, 2], "b": ["x", "y"]})))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(tmp_path))
    page = window.page(ExportPage)
    yield page  # type: ignore[misc]
    # let a running export finish before the window is destroyed
    import time

    deadline = time.monotonic() + 60
    from PySide6.QtWidgets import QApplication

    while window.state.tasks.busy and time.monotonic() < deadline:
        QApplication.processEvents()
        time.sleep(0.02)


def test_bug005_cancel_keeps_existing_files(
    qtbot,
    export_page: ExportPage,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,  # type: ignore[no-untyped-def]
) -> None:
    mine = tmp_path / "eda_report.html"
    mine.write_text("my own report", encoding="utf-8")
    asked: list[list[str]] = []
    monkeypatch.setattr(
        ExportPage,
        "_confirm_replace",
        lambda self, files: asked.append([p.name for p in files]) or False,
    )
    export_page.export_all()
    qtbot.wait(300)
    assert asked == [["eda_report.html"]]
    assert mine.read_text(encoding="utf-8") == "my own report"
    assert not (tmp_path / "cleaned_dataset.csv").exists()  # nothing written at all
    assert "cancelled" in export_page.status.text()


def test_bug005_replace_overwrites_after_confirmation(
    qtbot,
    export_page: ExportPage,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,  # type: ignore[no-untyped-def]
) -> None:
    mine = tmp_path / "eda_report.html"
    mine.write_text("my own report", encoding="utf-8")
    monkeypatch.setattr(ExportPage, "_confirm_replace", lambda self, files: True)
    export_page.export_all()
    qtbot.waitUntil((tmp_path / "cleaning_log.csv").exists, timeout=20000)
    qtbot.waitUntil(lambda: "my own report" not in mine.read_text(encoding="utf-8"), timeout=20000)
    qtbot.waitUntil(lambda: not export_page.state.tasks.busy, timeout=20000)


def test_bug005_empty_folder_is_not_asked(
    qtbot,
    export_page: ExportPage,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,  # type: ignore[no-untyped-def]
) -> None:
    def never(self, files):  # type: ignore[no-untyped-def]
        raise AssertionError("asked although no file exists")

    monkeypatch.setattr(ExportPage, "_confirm_replace", never)
    export_page.export_all()
    qtbot.waitUntil((tmp_path / "cleaning_log.csv").exists, timeout=20000)
    qtbot.waitUntil(lambda: not export_page.state.tasks.busy, timeout=20000)
    qtbot.wait(500)


# --- BUG-007: column detail uses the Statistics precision ----------------------------------


def test_bug007_column_detail_matches_statistics_tab() -> None:
    frame = pd.DataFrame(
        {"income": [23130.5, 84700.25, 1.5, 12.125], "id": [1000, 1001, 1003, 1100]}
    )
    engine = BABA(data=frame)
    for name in ("income", "id"):
        details = engine.profile()[name].to_dict()
        html = column_detail_html(details)
        for key in ("mean", "median", "max", "std"):
            value = details["numeric"][key]
            assert _fmt(value) == format_statistic(value)
            assert format_statistic(value) in html
        assert not EXPONENT.search(html)


# --- BUG-013: the approval table has room ---------------------------------------------------


def test_bug013_approval_table_shows_several_rows(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    window.showMaximized()
    rng = np.random.default_rng(1)
    frame = pd.DataFrame(
        {f"c{i}": np.where(rng.random(60) < 0.3, np.nan, rng.normal(size=60)) for i in range(8)}
    )
    window.state.set_engine(BABA(data=frame))
    page = window.page(CleaningPage)
    window.nav.setCurrentRow(window.pages.index(window.page(CleaningPage)))
    page.plan = window.state.engine.suggest_cleaning()
    page._fill_tables()
    qtbot.wait(100)
    table = page.approval_table
    assert table.rowCount() >= 6
    row_height = table.verticalHeader().defaultSectionSize()
    assert table.viewport().height() >= 4 * row_height
    # the safe panel is only as tall as its rows, so it no longer takes a third
    assert page.safe_box.height() < table.height()


def test_bug013_approval_behaviour_unchanged(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    frame = pd.DataFrame({"a": [1.0, np.nan, 3.0, np.nan], "b": ["x", "y", "x", "y"]})
    window.state.set_engine(BABA(data=frame))
    page = window.page(CleaningPage)
    page.plan = window.state.engine.suggest_cleaning()
    page._fill_tables()
    assert all(not op.approved for op in page.plan.approval_operations)


def test_plan_parameters_never_show_exponents() -> None:
    from baba import _json

    plan = CleaningPlan([CleaningOperation("fill_value", ["a"], params={"value": 1e-07})])
    assert "0.0000001" in _json.dumps(plan.operations[0].params)


def test_sidebar_text_is_larger_than_the_page_text() -> None:
    from baba.gui.window import stylesheet

    rule = re.search(r"QListWidget#nav \{[^}]*\}", stylesheet())
    assert rule and "font-size: 11.5pt" in rule.group(0)
    base = re.search(r"font-size: ([\d.]+)pt", stylesheet())
    assert base and base.group(1) == "9.5"
