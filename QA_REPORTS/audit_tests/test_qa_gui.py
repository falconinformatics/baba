"""Automated GUI interaction tests (offscreen Qt via pytest-qt).

Every control is operated programmatically and its *effect* is checked against the
engine (not merely that a click did not crash). Native dialogs are replaced with
stubs that record what was asked and return a chosen answer.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("pytestqt")

from openpyxl import Workbook  # noqa: E402
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QDropEvent  # noqa: E402
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMessageBox  # noqa: E402

from baba.dataset import search_rows  # noqa: E402
from baba.gui.pages import (  # noqa: E402
    AboutPage,
    CleaningPage,
    EDAPage,
    ExplorerPage,
    ExportPage,
    HomePage,
    OverviewPage,
    QualityPage,
    ValidationPage,
)
from baba.gui.pages.cleaning import AddOperationDialog  # noqa: E402
from baba.gui.pages.eda import column_detail_html  # noqa: E402
from baba.gui.widgets.common import DataFrameModel  # noqa: E402
from baba.gui.window import MainWindow  # noqa: E402
from conftest_data import messy  # noqa: E402

pytestmark = pytest.mark.gui


class Dialogs:
    """Records message boxes and answers questions."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.shown: list[tuple[str, str]] = []
        self.answer = QMessageBox.StandardButton.Yes
        monkeypatch.setattr(QMessageBox, "question", self._question)
        monkeypatch.setattr(QMessageBox, "information", self._info)
        monkeypatch.setattr(QMessageBox, "exec", lambda box: self._exec(box))

    def _question(self, _parent, title, text, *a, **k):
        self.shown.append(("question", f"{title}: {text}"))
        return self.answer

    def _info(self, _parent, title, text, *a, **k):
        self.shown.append(("information", f"{title}: {text}"))
        return QMessageBox.StandardButton.Ok

    def _exec(self, box):
        self.shown.append(("box", f"{box.windowTitle()}: {box.text()}"))
        return 0


@pytest.fixture
def dialogs(monkeypatch):
    return Dialogs(monkeypatch)


@pytest.fixture
def window(qtbot, dialogs):
    win = MainWindow()
    qtbot.addWidget(win)
    win.show()
    errors: list[str] = []
    win.state.error.disconnect()
    win.state.error.connect(errors.append)
    win.errors = errors  # type: ignore[attr-defined]
    messages: list[str] = []
    win.state.message.connect(messages.append)
    win.messages = messages  # type: ignore[attr-defined]
    yield win
    win.state.tasks.wait()


@pytest.fixture
def csv_path(tmp_path) -> Path:
    p = tmp_path / "customers.csv"
    messy().to_csv(p, index=False)
    return p


def idle(qtbot, win):
    qtbot.waitUntil(lambda: not win.state.tasks.busy, timeout=120000)


def load(qtbot, win, path):
    win.open_path(str(path))
    qtbot.waitUntil(lambda: win.state.engine is not None or bool(win.errors), timeout=120000)
    idle(qtbot, win)


def show(qtbot, win, cls):
    page = win.page(cls)
    win.nav.setCurrentRow(win.pages.index(page))
    idle(qtbot, win)
    return page


def model_frame(view) -> pd.DataFrame:
    model = view.model()
    assert isinstance(model, DataFrameModel)
    return model.frame


# ---------------------------------------------------------------------------
# Start-up, navigation and import
# ---------------------------------------------------------------------------


def test_startup_state(window):
    assert window.windowTitle() == "BABA" or window.windowTitle()
    assert len(window.pages) == 9
    enabled = [bool(window.nav.item(i).flags() & Qt.ItemFlag.ItemIsEnabled) for i in range(9)]
    assert enabled == [True, False, False, False, False, False, False, False, True]
    window.nav.setCurrentRow(4)  # Quality without data -> back to Import
    assert window.stack.currentWidget() is window.page(HomePage)
    window.nav.setCurrentRow(8)
    assert window.stack.currentWidget() is window.page(AboutPage)
    assert window.statusBar().currentMessage() == "Load a dataset to begin."


def test_import_csv_details(qtbot, window, csv_path):
    load(qtbot, window, csv_path)
    home = window.page(HomePage)
    assert window.state.engine.shape == (123, 12)
    assert "123 rows" in home.status.text()
    html = home.info.toPlainText()
    assert "customers.csv" in html and "utf-8" in html
    assert all(window.nav.item(i).flags() & Qt.ItemFlag.ItemIsEnabled for i in range(9))


def test_import_errors_shown(qtbot, window, tmp_path):
    window.open_path(str(tmp_path / "x.json"))
    assert window.errors and "Unsupported" in window.errors[-1]
    load(qtbot, window, tmp_path / "missing.csv")
    assert "not found" in window.errors[-1]
    empty = tmp_path / "empty.csv"
    empty.write_text("")
    load(qtbot, window, empty)
    assert "empty" in window.errors[-1].lower()
    assert "Loading failed" in window.page(HomePage).status.text()
    assert window.state.engine is None  # still usable, nothing loaded


def test_delimiter_and_encoding_overrides(qtbot, window, tmp_path):
    p = tmp_path / "semi.csv"
    p.write_bytes("a;b\nCafé;1\n".encode("cp1252"))
    home = window.page(HomePage)
    home.delimiter.setCurrentText("Comma (,)")
    load(qtbot, window, p)
    assert window.state.engine.shape[1] == 1  # forced comma: one column
    home.delimiter.setCurrentText("Semicolon (;)")
    home.encoding.setCurrentText("cp1252")
    window.state.engine = None
    load(qtbot, window, p)
    assert window.state.engine.columns == ["a", "b"]
    assert window.state.engine.data.loc[0, "a"] == "Café"


def _workbook(path: Path) -> Path:
    wb = Workbook()
    wb.active.title = "One"
    wb.active.append(["a"])
    wb.active.append([1])
    two = wb.create_sheet("Two")
    two.append(["b", "c"])
    two.append([2, 3])
    wb.save(path)
    return path


def test_excel_sheet_choice_and_cancel(qtbot, window, tmp_path, monkeypatch):
    p = _workbook(tmp_path / "w.xlsx")
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a, **k: ("Two", True))
    load(qtbot, window, p)
    assert window.state.engine.columns == ["b", "c"]
    engine = window.state.engine
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a, **k: ("One", False))
    window.open_path(str(p))
    idle(qtbot, window)
    assert window.state.engine is engine  # cancelled: previous dataset kept


def test_ctrl_o_shortcut_and_browse(qtbot, window, csv_path, monkeypatch):
    calls = []

    def fake(*a, **k):
        calls.append(a)
        return str(csv_path), ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", fake)
    home = window.page(HomePage)
    home.setFocus()
    qtbot.keyClick(home, Qt.Key.Key_O, Qt.KeyboardModifier.ControlModifier)
    qtbot.waitUntil(lambda: window.state.engine is not None, timeout=60000)
    idle(qtbot, window)
    assert calls, "Ctrl+O did not open the file dialog"
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: ("", ""))
    qtbot.mouseClick(home.browse_button, Qt.MouseButton.LeftButton)  # cancel: no change


def test_drop_file_on_home(qtbot, window, csv_path):
    home = window.page(HomePage)
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(csv_path))])
    event = QDropEvent(
        QPointF(10, 10), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    home.dropEvent(event)
    qtbot.waitUntil(lambda: window.state.engine is not None, timeout=60000)
    idle(qtbot, window)
    assert window.state.engine.shape == (123, 12)


# ---------------------------------------------------------------------------
# Analysis pages
# ---------------------------------------------------------------------------


def test_overview_cards_match_engine(qtbot, window, csv_path):
    load(qtbot, window, csv_path)
    page = show(qtbot, window, OverviewPage)
    o = window.state.engine.overview()
    values = {c.title_label.text(): c.value_label.text() for c in page.cards.cards.values()}
    assert values["Rows"] == f"{o.rows:,}"
    assert values["Duplicate rows"].startswith(f"{o.duplicate_rows:,}")
    assert values["Completeness"] == f"{o.completeness_percent:.1f}%"


def test_explorer_search_paging_hiding(qtbot, window, csv_path):
    load(qtbot, window, csv_path)
    page = show(qtbot, window, ExplorerPage)
    data = window.state.engine.data
    assert len(model_frame(page.table)) == min(200, len(data))
    page.search.setText("paris")
    qtbot.mouseClick(page.search_button, Qt.MouseButton.LeftButton)
    idle(qtbot, window)
    expected = search_rows(data, "paris")
    assert len(page.view_frame) == len(expected) > 0
    page.search_column.setCurrentText("city")
    qtbot.keyClick(page.search, Qt.Key.Key_Return)
    idle(qtbot, window)
    assert len(page.view_frame) == len(search_rows(data, "paris", "city"))
    qtbot.mouseClick(page.clear_button, Qt.MouseButton.LeftButton)
    assert len(page.view_frame) == len(data)
    page.page_size.setValue(50)
    assert page.page_count == 3 and not page.prev_button.isEnabled()
    qtbot.mouseClick(page.next_button, Qt.MouseButton.LeftButton)
    qtbot.mouseClick(page.next_button, Qt.MouseButton.LeftButton)
    assert page.page_number == 2 and not page.next_button.isEnabled()
    assert len(model_frame(page.table)) == 123 - 100
    assert "Rows 101–123 of 123" in page.page_label.text()
    item = page.column_list.item(1)
    item.setCheckState(Qt.CheckState.Unchecked)
    assert page.table.isColumnHidden(1)
    page.search.setText("zzz-no-match")
    page.apply_search()
    idle(qtbot, window)
    assert len(page.view_frame) == 0 and "Rows 0–0 of 0" in page.page_label.text()


def test_explorer_displays_values_faithfully(qtbot, window, tmp_path):
    p = tmp_path / "precise.csv"
    pd.DataFrame({"amount": [1234567.891, 50123.45], "id": ["a", "b"]}).to_csv(p, index=False)
    load(qtbot, window, p)
    page = show(qtbot, window, ExplorerPage)
    model = page.table.model()
    shown = [model.data(model.index(r, 0)) for r in range(2)]
    assert shown == ["1234567.891", "50123.45"], f"explorer shows {shown}"


def test_eda_controls(qtbot, window, csv_path):
    load(qtbot, window, csv_path)
    page = show(qtbot, window, EDAPage)
    engine = window.state.engine
    assert len(model_frame(page.stats_table)) == len(engine.columns)
    page.tabs.setCurrentIndex(1)
    page.column_combo.setCurrentText("income")
    assert "income" in page.column_text.toPlainText()
    assert [page.chart_kind.itemText(i) for i in range(page.chart_kind.count())] == [
        "histogram",
        "boxplot",
    ]
    page.chart_kind.setCurrentText("boxplot")
    page.column_combo.setCurrentText("city")
    assert page.chart_kind.currentText() == "bar"
    page.column_combo.setCurrentText("empty")
    assert page.chart_kind.count() == 0
    page.corr_method.setCurrentText("spearman")
    assert "Spearman" in page.corr_note.text()
    page.scatter_x.setCurrentText("age")
    page.scatter_y.setCurrentText("income")
    qtbot.mouseClick(page.plot_button, Qt.MouseButton.LeftButton)
    page.outlier_method.setCurrentText("zscore")
    assert set(model_frame(page.outlier_table)["method"]) == {"zscore"}
    missing = model_frame(page.missing_table)
    assert set(missing["column"]) == {c.column for c in engine.missing_values().columns}


def test_column_detail_number_format():
    html = column_detail_html(
        {
            "name": "income", "semantic_type": "numeric", "storage_dtype": "float64",
            "count": 3, "missing": 0, "missing_percent": 0.0, "distinct": 3,
            "distinct_percent": 100.0, "mode": None, "mode_frequency": None,
            "is_constant": False, "is_potential_identifier": False,
            "numeric": {"mean": 50123.45, "std": 1.0, "min": 1.0, "q1": 1.0, "median": 1.0,
                        "q3": 1.0, "max": 1.0, "iqr": 0.0, "skewness": 0.0, "kurtosis": 0.0,
                        "zeros": 0, "negatives": 0},
        }
    )
    assert "5.012e+04" not in html, "a mean of 50,123.45 is shown in scientific notation"


def test_quality_table_and_detail(qtbot, window, csv_path):
    load(qtbot, window, csv_path)
    page = show(qtbot, window, QualityPage)
    report = window.state.engine.check_quality()
    assert page.table.rowCount() == len(report) > 0
    page.table.selectRow(len(report) - 1)
    assert report.issues[-1].title in page.detail.toPlainText()


# ---------------------------------------------------------------------------
# Cleaning, validation, export
# ---------------------------------------------------------------------------


def test_cleaning_page_workflow(qtbot, window, csv_path, dialogs, monkeypatch):
    load(qtbot, window, csv_path)
    page = show(qtbot, window, CleaningPage)
    engine = window.state.engine
    assert page.safe_table.rowCount() == len(page.plan.safe_operations) > 0
    assert page.approval_table.rowCount() == len(page.plan.approval_operations) > 0
    # nothing selected -> information box, no change
    for r in range(page.safe_table.rowCount()):
        page.safe_table.item(r, 0).setCheckState(Qt.CheckState.Unchecked)
    v0 = engine.version
    qtbot.mouseClick(page.run_safe_button, Qt.MouseButton.LeftButton)
    assert dialogs.shown[-1][0] == "information" and engine.version == v0
    for r in range(page.safe_table.rowCount()):
        page.safe_table.item(r, 0).setCheckState(Qt.CheckState.Checked)
    qtbot.mouseClick(page.run_safe_button, Qt.MouseButton.LeftButton)
    idle(qtbot, window)
    assert engine.version > v0 and len(engine.history) > 0
    assert "succeeded" in page.result_label.text()
    # invalid JSON parameters -> warning, nothing runs
    row = 0
    page.approval_table.item(row, 0).setCheckState(Qt.CheckState.Checked)
    page.approval_table.item(row, 3).setText("{broken")
    n = len(engine.history)
    qtbot.mouseClick(page.run_all_button, Qt.MouseButton.LeftButton)
    assert any("not valid JSON" in s[1] for s in dialogs.shown) and len(engine.history) == n
    page.refresh()
    idle(qtbot, window)
    # approve one operation, answer No -> not run; answer Yes -> runs
    page.approval_table.item(0, 0).setCheckState(Qt.CheckState.Checked)
    dialogs.answer = QMessageBox.StandardButton.No
    qtbot.mouseClick(page.run_all_button, Qt.MouseButton.LeftButton)
    assert len(engine.history) == n
    dialogs.answer = QMessageBox.StandardButton.Yes
    page.approval_table.item(0, 0).setCheckState(Qt.CheckState.Checked)
    qtbot.mouseClick(page.run_all_button, Qt.MouseButton.LeftButton)
    idle(qtbot, window)
    assert len(engine.history) > n
    # reset
    qtbot.mouseClick(page.reset_button, Qt.MouseButton.LeftButton)
    idle(qtbot, window)
    assert len(engine.history) == 0 and engine.data.equals(engine.original)


def test_cleaning_method_switch_and_add_dialog(qtbot, window, csv_path):
    load(qtbot, window, csv_path)
    page = show(qtbot, window, CleaningPage)
    combo_rows = [
        r for r in range(page.approval_table.rowCount()) if page.approval_table.cellWidget(r, 1)
    ]
    assert combo_rows, "no missing-value operation with a method picker"
    combo = page.approval_table.cellWidget(combo_rows[0], 1)
    combo.setCurrentIndex(combo.findData("fill_value"))
    assert '"value": null' in page.approval_table.item(combo_rows[0], 3).text()
    dlg = AddOperationDialog(window.state.engine.columns, page)
    dlg.operation.setCurrentIndex(dlg.operation.findData("standardize_case"))
    dlg.columns.item(3).setCheckState(Qt.CheckState.Checked)  # city
    dlg.params.setPlainText('{"case": "upper"}')
    op = dlg.build()
    assert op.operation == "standardize_case" and op.columns == ["city"] and op.approved
    dlg.params.setPlainText("[1, 2]")
    with pytest.raises(Exception):
        dlg.build()


def test_validation_page(qtbot, window, csv_path):
    load(qtbot, window, csv_path)
    page = show(qtbot, window, ValidationPage)
    assert "No cleaning" in page.status.text()
    window.state.engine.clean()
    window.state.notify_data_changed()
    qtbot.mouseClick(page.run_button, Qt.MouseButton.LeftButton)
    idle(qtbot, window)
    assert page.status.text().startswith("Validation passed")
    assert len(model_frame(page.checks)) == 7
    assert len(model_frame(page.history)) == len(window.state.engine.history)


def test_export_buttons(qtbot, window, csv_path, tmp_path, monkeypatch):
    load(qtbot, window, csv_path)
    page = show(qtbot, window, ExportPage)
    out = tmp_path / "out"
    out.mkdir()
    targets = iter(
        [out / "d.csv", out / "d.xlsx", out / "r.html", out / "log.csv", csv_path]
    )
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(next(targets)), ""))
    for button in (page.csv_button, page.xlsx_button, page.report_button, page.log_button):
        qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
        idle(qtbot, window)
    for name in ("d.csv", "d.xlsx", "r.html", "log.csv"):
        assert (out / name).stat().st_size > 0
    assert pd.read_csv(out / "d.csv").shape == window.state.engine.shape
    before = csv_path.read_bytes()
    qtbot.mouseClick(page.csv_button, Qt.MouseButton.LeftButton)  # source file -> refused
    idle(qtbot, window)
    assert "source" in window.errors[-1] and csv_path.read_bytes() == before
    assert page.log.count() == 5
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: ("", ""))
    qtbot.mouseClick(page.csv_button, Qt.MouseButton.LeftButton)  # cancel
    assert page.log.count() == 5


def test_export_all_overwrites_existing_files_without_asking(
    qtbot, window, csv_path, tmp_path, monkeypatch, dialogs
):
    load(qtbot, window, csv_path)
    page = show(qtbot, window, ExportPage)
    folder = tmp_path / "shared"
    folder.mkdir()
    precious = folder / "eda_report.html"
    precious.write_text("someone else's report")
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(folder))
    qtbot.mouseClick(page.all_button, Qt.MouseButton.LeftButton)
    idle(qtbot, window)
    assert sorted(p.name for p in folder.iterdir()) == [
        "cleaning_log.csv",
        "customers_cleaned.csv",
        "eda_report.html",
    ]
    asked = any("overwrite" in s[1].lower() or "replace" in s[1].lower() for s in dialogs.shown)
    assert asked or precious.read_text() == "someone else's report", (
        "an existing eda_report.html was replaced without confirmation"
    )


# ---------------------------------------------------------------------------
# Robustness
# ---------------------------------------------------------------------------


def test_busy_guard_and_repeated_clicks(qtbot, window, csv_path):
    load(qtbot, window, csv_path)
    page = show(qtbot, window, ValidationPage)
    for _ in range(5):
        page.run_button.click()
    assert any("wait" in m.lower() for m in window.messages)
    idle(qtbot, window)
    assert window.nav.isEnabled()


def test_close_while_busy_asks(qtbot, window, csv_path, dialogs):
    load(qtbot, window, csv_path)
    window.state.run("slow", lambda: __import__("time").sleep(0.5))
    dialogs.answer = QMessageBox.StandardButton.No
    window.close()
    assert window.isVisible() and dialogs.shown[-1][0] == "question"
    idle(qtbot, window)


def test_resize_minimum_and_maximize(qtbot, window, csv_path):
    load(qtbot, window, csv_path)
    window.resize(400, 300)
    assert window.width() >= 960 and window.height() >= 620
    if window.title_bar is not None:
        window.title_bar.toggle_maximized()
        qtbot.waitUntil(window.isMaximized, timeout=3000)
        window.title_bar.toggle_maximized()
        qtbot.waitUntil(lambda: not window.isMaximized(), timeout=3000)
    for cls in (OverviewPage, ExplorerPage, EDAPage, QualityPage, CleaningPage, ExportPage):
        show(qtbot, window, cls)
        window.resize(960, 620)
        window.resize(1600, 1000)


def test_large_dataset_through_gui(qtbot, window, tmp_path):
    rng = np.random.default_rng(3)
    n = 120_000
    df = pd.DataFrame(
        {
            "a": rng.normal(size=n),
            "b": rng.integers(0, 100, n),
            "c": rng.choice(["x", "y", "z", " x"], n),
            "d": np.where(rng.random(n) < 0.1, np.nan, rng.random(n)),
        }
    )
    p = tmp_path / "big.csv"
    df.to_csv(p, index=False)
    load(qtbot, window, p)
    for cls in (OverviewPage, ExplorerPage, EDAPage, QualityPage, CleaningPage, ValidationPage):
        show(qtbot, window, cls)
    assert not window.errors
