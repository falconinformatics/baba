"""GUI change requirements: Import, Explorer, Cleaning, About, statistics display, messages."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QMessageBox, QPushButton

from baba import BABA
from baba.gui.pages import AboutPage, CleaningPage, EDAPage, ExplorerPage, HomePage
from baba.gui.pages.about import paragraphs_html
from baba.gui.pages.eda import _fmt, column_detail_html
from baba.gui.pages.explorer import ALL_COLUMNS, COLUMN_LIST_MAX_WIDTH
from baba.gui.widgets import format_statistic
from baba.gui.widgets.common import DataFrameModel
from baba.gui.window import MainWindow, stylesheet
from baba.theme import TOKENS

pytestmark = pytest.mark.gui


@pytest.fixture
def window(qtbot) -> Iterator[MainWindow]:  # type: ignore[no-untyped-def]
    win = MainWindow(custom_title_bar=False)
    qtbot.addWidget(win)
    win.resize(1280, 820)
    win.show()
    yield win
    # closing the window during a task asks whether to quit, and nobody would answer
    qtbot.waitUntil(lambda: not win.state.tasks.busy, timeout=60000)


def _tick(qtbot, box) -> None:  # type: ignore[no-untyped-def]
    """Click a check box near its left edge."""
    qtbot.mouseClick(box, Qt.MouseButton.LeftButton, pos=QPoint(8, box.height() // 2))


def _load(qtbot, window: MainWindow, frame: pd.DataFrame) -> None:  # type: ignore[no-untyped-def]
    window.state.set_engine(BABA(data=frame))
    qtbot.waitUntil(lambda: not window.state.tasks.busy, timeout=10000)


def _show(qtbot, window: MainWindow, cls: type) -> object:  # type: ignore[no-untyped-def]
    page = window.page(cls)
    window.nav.setCurrentRow(window.pages.index(page))
    qtbot.waitUntil(lambda: not window.state.tasks.busy, timeout=20000)
    return page


# -- 1. Import ----------------------------------------------------------------
def test_import_has_one_file_action(window: MainWindow) -> None:
    home = window.page(HomePage)
    buttons = [b.text() for b in home.findChildren(QPushButton) if b is not home.flow_button]
    assert buttons == ["Browse file…", "Process", "Clear"]
    assert home.browse_button.objectName() != "primary"  # normal buttons, not green
    assert home.process_button.objectName() != "primary"
    assert not home.process_button.isEnabled()  # nothing chosen yet
    assert not home.clear_button.isEnabled()


def test_browse_chooses_and_process_imports(
    qtbot,  # type: ignore[no-untyped-def]
    window: MainWindow,
    messy_csv: object,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtWidgets import QFileDialog

    home = window.page(HomePage)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(messy_csv), ""))
    qtbot.mouseClick(home.browse_button, Qt.MouseButton.LeftButton)
    assert window.state.engine is None  # choosing does not import
    assert home.process_button.isEnabled()
    assert home.file_name.text() == Path(str(messy_csv)).name and home.file_name.isReadOnly()
    # order: Browse, file name, Process
    xs = [
        w.mapTo(home, w.rect().topLeft()).x()
        for w in (home.browse_button, home.file_name, home.process_button)
    ]
    assert xs == sorted(xs)
    qtbot.mouseClick(home.process_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: window.state.engine is not None, timeout=20000)
    first = window.state.engine
    # Process again re-imports (e.g. after changing the delimiter)
    home.delimiter.setCurrentText("Comma (,)")
    qtbot.mouseClick(home.process_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: window.state.engine is not first, timeout=20000)
    # cancelling the dialog keeps the chosen file
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: ("", ""))
    qtbot.mouseClick(home.browse_button, Qt.MouseButton.LeftButton)
    assert home.selected_path == str(messy_csv)


def test_no_darker_accent_edges_anywhere() -> None:
    qss = stylesheet()
    assert "3px solid" not in qss
    for selector in ("QLabel#statusText", "QPushButton#primary", "QFrame#card", "QWidget#panel"):
        for block in qss.split(selector)[1:]:
            rule = block.split("}")[0]
            assert "border-left" not in rule and "border-top" not in rule, selector


def test_import_privacy_note_top_right(window: MainWindow) -> None:
    from PySide6.QtWidgets import QLabel

    home = window.page(HomePage)
    assert home.subtitle == "Open a CSV or Excel file."
    assert home.note_label.objectName() == "pageNote"
    title = home.findChild(QLabel, "pageTitle")
    note_left = home.note_label.mapTo(home, home.note_label.rect().topLeft())
    assert note_left.x() > title.mapTo(home, title.rect().topRight()).x()
    assert abs(note_left.y() - title.mapTo(home, title.rect().topLeft()).y()) < title.height()
    qss = stylesheet()
    rule = qss[qss.index("QLabel#pageNote") :].split("}")[0]
    assert TOKENS["text_secondary"] in rule


def test_import_and_explorer_dropdowns_are_subtle_sky_blue(window: MainWindow) -> None:
    home = window.page(HomePage)
    explorer = window.page(ExplorerPage)
    for combo in (home.encoding, home.delimiter, explorer.search_column):
        assert combo.property("variant") == "skySubtle"
    qss = stylesheet()
    rule = qss[qss.index('QComboBox[variant="skySubtle"] {') :].split("}")[0]
    assert f"background: {TOKENS['selected_soft']}" in rule
    assert "font-weight" not in rule  # regular weight, readable
    selected = qss[qss.index("QComboBox QAbstractItemView::item:selected") :].split("}")[0]
    assert f"background: {TOKENS['selected_soft']}" in selected
    assert f"color: {TOKENS['text']}" in selected


# -- 2. Explorer ----------------------------------------------------------------
def _explorer(qtbot, window: MainWindow) -> ExplorerPage:  # type: ignore[no-untyped-def]
    frame = pd.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "paris"], "c": [1.5, None, 2.5]})
    _load(qtbot, window, frame)
    page = _show(qtbot, window, ExplorerPage)
    assert isinstance(page, ExplorerPage)
    return page


def test_partial_select_all_has_its_own_look() -> None:
    qss = stylesheet()
    rule = qss[qss.index("QCheckBox::indicator:indeterminate") :].split("}")[0]
    assert "dash.svg" in rule and f"background: {TOKENS['primary']}" in rule


def test_explorer_select_all_columns(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    page = _explorer(qtbot, window)
    box = page.select_all
    assert box.text() == "Select all" and box.isEnabled()
    assert box.checkState() == Qt.CheckState.Checked  # every column shown after loading
    # below the list
    assert (
        box.mapTo(page, box.rect().topLeft()).y()
        > page.column_list.mapTo(page, page.column_list.rect().bottomLeft()).y()
    )
    page.column_list.item(1).setCheckState(Qt.CheckState.Unchecked)
    assert box.checkState() == Qt.CheckState.PartiallyChecked
    assert page.table.isColumnHidden(1)
    _tick(qtbot, box)
    assert box.checkState() == Qt.CheckState.Checked
    assert all(
        page.column_list.item(i).checkState() == Qt.CheckState.Checked
        for i in range(page.column_list.count())
    )
    assert not any(page.table.isColumnHidden(i) for i in range(3))
    _tick(qtbot, box)  # all shown: clicking hides all
    assert box.checkState() == Qt.CheckState.Unchecked
    assert all(page.table.isColumnHidden(i) for i in range(3))
    _tick(qtbot, box)
    assert box.checkState() == Qt.CheckState.Checked


def test_explorer_clear_resets_search_and_column_filter_only(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    page = _explorer(qtbot, window)
    page.column_list.item(2).setCheckState(Qt.CheckState.Unchecked)  # hide "c"
    page.search.setText("paris")
    page.search_column.setCurrentText("b")
    page.apply_search()
    qtbot.waitUntil(lambda: len(page.view_frame) == 1, timeout=10000)
    data_before = window.state.engine.data.copy()
    qtbot.mouseClick(page.clear_button, Qt.MouseButton.LeftButton)
    assert page.search.text() == ""
    assert page.search_column.currentText() == ALL_COLUMNS
    assert len(page.view_frame) == 3
    # visibility checklist and data untouched
    assert page.column_list.item(2).checkState() == Qt.CheckState.Unchecked
    assert page.table.isColumnHidden(2)
    assert page.select_all.checkState() == Qt.CheckState.PartiallyChecked
    pd.testing.assert_frame_equal(window.state.engine.data, data_before)


def test_explorer_checklist_is_no_wider_than_needed(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    page = _explorer(qtbot, window)
    left, table = page.splitter.sizes()
    assert left <= COLUMN_LIST_MAX_WIDTH
    assert table > 2 * left  # the table gets most of the width
    assert page.splitter.handleWidth() <= 8


# -- 3. Cleaning ----------------------------------------------------------------
def test_cleaning_select_all_only_ticks_approvals(
    qtbot,  # type: ignore[no-untyped-def]
    window: MainWindow,
    messy_df: pd.DataFrame,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[str] = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: asked.append("q"))
    _load(qtbot, window, messy_df)
    page = _show(qtbot, window, CleaningPage)
    assert isinstance(page, CleaningPage)
    qtbot.waitUntil(lambda: page.approval_table.rowCount() > 1, timeout=20000)
    rows = page.approval_table.rowCount()
    box = page.approve_all
    assert box.text() == "Select all" and box.isEnabled()
    assert box.checkState() == Qt.CheckState.Unchecked
    version, history = window.state.engine.version, len(window.state.engine.history)

    def ticks() -> list[bool]:
        return [
            page.approval_table.item(r, 0).checkState() == Qt.CheckState.Checked
            for r in range(rows)
        ]

    _tick(qtbot, box)
    assert all(ticks()) and box.checkState() == Qt.CheckState.Checked
    # nothing ran and nothing was confirmed
    assert asked == [] and not window.state.tasks.busy
    assert window.state.engine.version == version
    assert len(window.state.engine.history) == history
    # individual boxes still work, and the box shows the partial state
    page.approval_table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
    assert box.checkState() == Qt.CheckState.PartiallyChecked
    _tick(qtbot, box)
    assert all(ticks())
    _tick(qtbot, box)
    assert not any(ticks()) and box.checkState() == Qt.CheckState.Unchecked
    # safe operations are not affected by the approval "Select all"
    safe = [page.safe_table.item(r, 0).checkState() for r in range(page.safe_table.rowCount())]
    assert all(state == Qt.CheckState.Checked for state in safe)


# -- 4. About ---------------------------------------------------------------------
def test_about_description_is_justified(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    html = paragraphs_html(("one", "two"), justify=True)
    assert html.count('align="justify"') == 2 and "line-height:" in html
    assert 'align="justify"' not in paragraphs_html(("one",))
    about = _show(qtbot, window, AboutPage)
    assert isinstance(about, AboutPage)
    assert 'align="justify"' in about.description_label.text()


def test_about_cards_fill_more_of_the_page(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    from PySide6.QtWidgets import QApplication, QFrame

    from baba.gui.window import apply_style

    app = QApplication.instance()
    assert isinstance(app, QApplication)
    apply_style(app)  # the heights below are those of the styled application
    about = _show(qtbot, window, AboutPage)
    assert isinstance(about, AboutPage)
    qtbot.wait(100)
    cards = [c for c in about.findChildren(QFrame, "aboutCard") if c.isVisible()]
    bottom = max(c.mapTo(about, c.rect().bottomLeft()).y() for c in cards)
    empty = about.height() - bottom
    assert empty < 0.15 * about.height()  # was about 20% at 1280 × 820


# -- 5. Statistics display ----------------------------------------------------------
@pytest.mark.parametrize(
    ("value", "text"),
    [
        (4993100000.0, "4,993,100,000"),
        (4993123456.78, "4,993,123,456.78"),
        (1234567.891, "1,234,567.891"),
        (50123.45, "50,123.45"),
        (-12345.67891, "-12,345.6789"),
        (0.000123, "0.000123"),
        (1.23456789e-10, "0.000000000123457"),
        (3.0, "3"),
        (-0.0, "0"),
        (9007199254740993, "9,007,199,254,740,993"),
        (np.int64(4707135553), "4,707,135,553"),
        (np.float64(2.5), "2.5"),
        (float("inf"), "inf"),
        (float("nan"), ""),
        (None, ""),
    ],
)
def test_format_statistic(value: object, text: str) -> None:
    assert format_statistic(value) == text
    assert "e+" not in format_statistic(value) and "e-" not in format_statistic(value)


def test_statistics_panels_never_use_scientific_notation(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    rng = np.random.default_rng(0)
    frame = pd.DataFrame(
        {"order_item_id": rng.integers(10**7, 10**10, 200), "tiny": rng.normal(0, 1e-7, 200)}
    )
    engine = BABA(data=frame)
    profile = engine.profile()
    details = profile["order_item_id"].to_dict()
    html = column_detail_html(details)
    assert "e+0" not in html and "e-0" not in html
    assert _fmt(details["numeric"]["mean"]) == format_statistic(details["numeric"]["mean"])
    # the computed values are unchanged
    assert details["numeric"]["mean"] == pytest.approx(frame["order_item_id"].mean())
    tiny_html = column_detail_html(profile["tiny"].to_dict())
    assert "e-0" not in tiny_html
    _load(qtbot, window, frame)
    eda = _show(qtbot, window, EDAPage)
    assert isinstance(eda, EDAPage)
    qtbot.waitUntil(lambda: eda.result is not None, timeout=20000)
    model = eda.stats_table.model()
    assert isinstance(model, DataFrameModel) and model.statistics
    shown = [
        model.data(model.index(r, c))
        for r in range(model.rowCount())
        for c in range(model.columnCount())
    ]
    assert not [s for s in shown if s and ("e+" in s or "e-0" in s)]
    # the Explorer keeps its compact data format
    assert DataFrameModel(frame).statistics is False


# -- 6. Messages --------------------------------------------------------------------
def test_no_standing_load_a_dataset_message(window: MainWindow) -> None:
    assert window.notice.message == "" and window.notice.isHidden()
    assert window.page(HomePage).status.text() == "No dataset loaded."  # on the Import page
    window.state.message.emit("Loaded 3 rows × 2 columns")  # transient feedback still works
    assert window.notice.message == "Loaded 3 rows × 2 columns"
    assert not window.notice.isHidden()
    window.notice.show_message("")
    assert window.notice.isHidden()


def test_no_strip_is_kept_at_the_bottom_of_the_window(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    from PySide6.QtWidgets import QStatusBar

    assert window.findChild(QStatusBar) is None
    window.show()
    qtbot.wait(50)
    page = window.page_scroll
    assert page.mapTo(window, page.rect().bottomLeft()).y() >= window.height() - 2


def test_a_task_shows_its_name_only_when_it_takes_a_while(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    notice = window.notice
    notice.set_task("Validating")
    assert notice.isHidden()  # most tasks end before anyone could read it
    qtbot.waitUntil(lambda: not notice.isHidden(), timeout=3000)
    assert notice.label.text() == "Validating…" and not notice.progress.isHidden()
    notice.set_task("")
    assert notice.isHidden()
