"""The pages working together: every page on real data, links between pages, and the
rules that protect the data (previews, approvals, undo, overwriting)."""

from __future__ import annotations

import re
import threading
from collections.abc import Iterator
from html import unescape
from pathlib import Path
from typing import Any, ClassVar

import pandas as pd
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from matplotlib.text import Text
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QFontDatabase, QTextDocument
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QLabel,
    QListWidget,
    QMessageBox,
    QWidget,
)

from baba import BABA, CleaningPlan
from baba.cleaning import CleaningOperation
from baba.dataset import RowFilter
from baba.gui.pages import (
    PAGE_CLASSES,
    CleaningPage,
    EDAPage,
    ExplorerPage,
    ExportPage,
    FeaturesPage,
    HomePage,
    OverviewPage,
    QualityPage,
    ReportPage,
    ResultsPage,
    ValidationPage,
)
from baba.gui.pages.cleaning import AddOperationDialog
from baba.gui.pages.report import write_pdf
from baba.gui.pages.validation import RuleDialog
from baba.gui.widgets import FigureWidget, chart_queue
from baba.gui.window import MainWindow, apply_style
from baba.validation.rules import ValidationRule

pytestmark = pytest.mark.gui
FLAGS = Qt.MatchFlag.MatchFixedString  # not case-sensitive


class Driver:
    """The window plus the waiting that the background work needs."""

    def __init__(self, window: MainWindow, qtbot: Any) -> None:
        self.window, self.qtbot = window, qtbot
        self.errors: list[str] = []
        window.state.error.disconnect()
        window.state.error.connect(self.errors.append)

    @property
    def engine(self) -> BABA:
        engine = self.window.state.engine
        assert engine is not None
        return engine

    def idle(self) -> None:
        app = QApplication.instance()
        for _ in range(3):  # a finished task can start the next one (page refresh, charts)
            self.qtbot.waitUntil(
                lambda: not self.window.state.tasks.busy and not chart_queue().busy, timeout=60000
            )
            assert app is not None
            app.processEvents()

    def load(self, frame: pd.DataFrame) -> None:
        self.window.state.set_engine(BABA(data=frame))
        self.idle()

    def show(self, page_class: type, tab: int | None = None) -> Any:
        page: Any = self.window.page(page_class)
        self.window.nav.setCurrentRow(self.window.pages.index(page))
        self.idle()
        if tab is not None:
            page.tabs.setCurrentIndex(tab)
            self.idle()
        return page

    @property
    def current(self) -> str:
        return type(self.window.stack.currentWidget()).__name__


@pytest.fixture
def app(qtbot: Any) -> Iterator[Driver]:
    window = MainWindow(custom_title_bar=False)
    qtbot.addWidget(window)
    window.resize(1280, 820)
    window.show()
    driver = Driver(window, qtbot)
    yield driver
    driver.idle()


def model_frame(view: Any) -> pd.DataFrame:
    model = view.model()
    head = list(model.frame.columns)  # the headings on screen are written out ("Rows before")
    rows = [
        [model.index(r, c).data() for c in range(model.columnCount())]
        for r in range(model.rowCount())
    ]
    return pd.DataFrame(rows, columns=head)


# -- navigation ----------------------------------------------------------------------
def test_the_pages_are_in_the_agreed_order(app: Driver) -> None:
    names = [app.window.nav.item(i).text() for i in range(app.window.nav.count())]
    assert names == [
        "Import",
        "Overview",
        "Explorer",
        "Analyze",
        "Quality Inspection",
        "Cleaning",
        "Quality Assurance & Validation",
        "Feature Engineering",
        "Results",
        "Report",
        "Export",
        "Documentation",
        "About",
    ]
    assert len(PAGE_CLASSES) == 13


def test_pages_that_need_data_are_locked_without_it(app: Driver, messy_df: pd.DataFrame) -> None:
    def enabled() -> list[bool]:
        nav = app.window.nav
        return [bool(nav.item(i).flags() & Qt.ItemFlag.ItemIsEnabled) for i in range(nav.count())]

    assert enabled() == [True] + [False] * 10 + [True] * 2
    app.load(messy_df)
    assert enabled() == [True] * 13


def test_no_sidebar_label_is_cut_off(app: Driver) -> None:
    nav = app.window.nav
    fonts = bool(QFontDatabase.families())  # without fonts Qt draws boxes of another width
    for size in ((1280, 820), (1920, 1080), (960, 620)):
        app.window.resize(*size)
        app.idle()
        for i in range(nav.count()):
            text = nav.item(i).text()
            needed = nav.fontMetrics().horizontalAdvance(text) + nav.iconSize().width()
            assert not fonts or needed < nav.viewport().width(), text
        # every entry is on screen, or the list can be scrolled to it
        last = nav.visualItemRect(nav.item(nav.count() - 1))
        assert last.bottom() <= nav.viewport().height() or nav.verticalScrollBar().maximum() > 0


def test_every_page_and_tab_fills_from_the_data_without_errors(
    app: Driver, messy_df: pd.DataFrame
) -> None:
    app.load(messy_df)
    for page_class in PAGE_CLASSES:
        page = app.show(page_class)
        tabs = getattr(page, "tabs", None)
        for i in range(tabs.count() if tabs is not None else 0):
            tabs.setCurrentIndex(i)
            app.idle()
            for chart in tabs.currentWidget().findChildren(FigureWidget):
                assert chart.placeholder.text() != "Drawing the chart…" or chart.figure
    assert app.errors == []
    pd.testing.assert_frame_equal(app.engine.data, app.engine.original)


@pytest.mark.parametrize(
    "frame",
    [
        pd.DataFrame({"only": ["a"]}),
        pd.DataFrame({"a": [None, None], "b": [None, None]}),
        pd.DataFrame({"n": [1.0]}),
    ],
    ids=["one-cell", "all-missing", "one-number"],
)
def test_awkward_datasets_open_on_every_page(app: Driver, frame: pd.DataFrame) -> None:
    app.load(frame)
    for page_class in PAGE_CLASSES:
        page = app.show(page_class)
        tabs = getattr(page, "tabs", None)
        for i in range(tabs.count() if tabs is not None else 0):
            tabs.setCurrentIndex(i)
            app.idle()
    assert app.errors == []


def test_a_file_without_records_is_refused_with_an_explanation(app: Driver, tmp_path: Path) -> None:
    path = tmp_path / "header_only.csv"
    path.write_text("a,b\n", encoding="utf-8")
    app.window.open_path(str(path))
    app.idle()
    assert app.window.state.engine is None and len(app.errors) == 1


# -- import ----------------------------------------------------------------------
def test_loading_over_applied_work_asks_first(
    app: Driver, messy_csv: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.window.open_path(str(messy_csv))
    app.idle()
    first = app.engine
    first.clean()
    asked: list[str] = []
    monkeypatch.setattr(
        "baba.gui.pages.home.confirm", lambda *a: asked.append(a[1]) is not None or False
    )
    app.window.open_path(str(messy_csv))
    app.idle()
    assert len(asked) == 1 and app.engine is first
    monkeypatch.setattr("baba.gui.pages.home.confirm", lambda *a: True)
    app.window.open_path(str(messy_csv))
    app.idle()
    assert app.engine is not first


def test_clear_closes_the_data_and_resets_the_page(
    app: Driver, messy_csv: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home: Any = app.show(HomePage)
    home.select_path(str(messy_csv))
    home.clear_button.click()  # only chosen: nothing is asked
    assert home.selected_path is None and home.file_name.text() == ""
    home.delimiter.setCurrentText("Comma (,)")
    app.window.open_path(str(messy_csv))
    app.idle()
    app.show(ExplorerPage)
    app.show(HomePage)
    app.engine.clean()
    monkeypatch.setattr("baba.gui.pages.home.confirm", lambda *a: False)
    home.clear_button.click()
    assert app.window.state.engine is not None  # applied work is never lost without asking
    monkeypatch.setattr("baba.gui.pages.home.confirm", lambda *a: True)
    home.clear_button.click()
    app.idle()
    assert app.window.state.engine is None
    assert home.status.text() == "No dataset loaded." and home.info.toPlainText() == ""
    assert home.delimiter.currentIndex() == 0 and home.preview_box.isHidden()
    assert not home.process_button.isEnabled() and not home.clear_button.isEnabled()
    nav = app.window.nav
    assert not nav.item(1).flags() & Qt.ItemFlag.ItemIsEnabled
    assert app.window.page(ExplorerPage).view_frame.empty  # its rows are not kept in memory
    app.window.open_path(str(messy_csv))  # and everything works again
    app.idle()
    assert app.engine.shape[0] > 0 and app.errors == []


def test_file_details_leave_the_room_to_the_preview(app: Driver, messy_csv: Path) -> None:
    app.window.open_path(str(messy_csv))
    app.idle()
    home: Any = app.show(HomePage)
    assert home.info.height() <= 170 < home.preview.height()
    assert home.info.verticalScrollBar().maximum() == 0


def test_quality_inspection_fits_the_window(app: Driver) -> None:
    """The page itself never scrolls, also with many columns."""
    app.load(pd.DataFrame({f"c{i}": range(i, i + 30) for i in range(40)}))
    for size in ((1536, 824), (1280, 700)):
        app.window.resize(*size)
        page = app.show(QualityPage)
        for i in range(page.tabs.count()):
            page.tabs.setCurrentIndex(i)
            app.idle()
            assert app.window.page_scroll.verticalScrollBar().maximum() == 0, (size, i)


def test_import_shows_a_preview_of_the_file(app: Driver, messy_csv: Path) -> None:
    app.window.open_path(str(messy_csv))
    app.idle()
    home: Any = app.show(HomePage)
    table = model_frame(home.preview)
    assert {"customer_id", "city"} <= set(table.columns)
    assert len(table) == min(100, app.engine.shape[0])


# -- links between pages ---------------------------------------------------------------
def test_chart_marks_lead_to_the_page_that_explains_them(
    app: Driver, messy_df: pd.DataFrame
) -> None:
    app.load(messy_df)
    overview = app.show(OverviewPage)
    overview.missing_chart.mark_clicked.emit("age")
    app.idle()
    eda: Any = app.window.page(EDAPage)
    assert app.current == "EDAPage" and eda.column_combo.currentText() == "age"
    app.show(OverviewPage)
    overview._open_share("duplicates")
    app.idle()
    assert app.current == "QualityPage"


def test_group_comparisons_start_without_identifiers(app: Driver) -> None:
    app.load(
        pd.DataFrame(
            {
                "customer_id": range(1000, 1060),
                "age": [20 + i % 7 for i in range(60)],
                "income": [100.5 + i % 11 for i in range(60)],
                "visits": [i % 5 for i in range(60)],
                "city": ["Paris", "Rome", "Oslo"] * 20,
            }
        )
    )
    page = app.show(EDAPage)
    assert page.compare_columns.selected() == ["age", "income", "visits"]


def test_quality_findings_show_their_records_and_open_cleaning(
    app: Driver, messy_df: pd.DataFrame
) -> None:
    app.load(messy_df)
    page = app.show(QualityPage)
    assert page.table.rowCount() == len(app.engine.check_quality().issues)
    issues = page.report.issues
    row = next(i for i, issue in enumerate(issues) if issue.check == "duplicate_rows")
    page.table.selectRow(row)
    page.show_records()
    app.idle()
    assert page.records.model().rowCount() == issues[row].affected_count
    severity = issues[row].severity
    page.severity_filter.setCurrentIndex(page.severity_filter.findText(severity, FLAGS))
    shown = [r for r in range(page.table.rowCount()) if not page.table.isRowHidden(r)]
    assert shown == [i for i, issue in enumerate(issues) if issue.severity == severity]
    assert len(shown) < page.table.rowCount()
    page.clean_button.click()
    app.idle()
    assert app.current == "CleaningPage"


# -- explorer ----------------------------------------------------------------------
def test_explorer_filters_sorts_and_copies_what_is_shown(app: Driver) -> None:
    frame = pd.DataFrame({"n": range(500), "g": ["a", "b"] * 250, "v": [0.1 + 0.2] * 500})
    app.load(frame)
    page = app.show(ExplorerPage)
    page.set_filter(RowFilter("g", "equals", "b"))
    app.idle()
    page.sort("n", ascending=False)
    app.idle()
    assert len(page.view_frame) == 250 and page.view_frame["n"].iloc[0] == 499
    assert "g" in page.view_state.text() and "descending" in page.view_state.text()
    page.table.setCurrentIndex(page.table.model().index(0, 2))
    page.copy_cells()
    assert float(QApplication.clipboard().text()) == 0.1 + 0.2  # full precision
    last = page.page_count - 1
    page.go(last)
    assert not page.next_button.isEnabled() and page.prev_button.isEnabled()
    page.clear_search()
    assert len(page.view_frame) == 500 and page.filters == []
    pd.testing.assert_frame_equal(app.engine.data, app.engine.original)


def test_explorer_profile_panel(app: Driver, messy_df: pd.DataFrame) -> None:
    app.load(messy_df)
    page = app.show(ExplorerPage)
    page.show_profile("city")
    app.idle()
    assert page.profile_panel.isVisible() and "city" in page.profile_text.toPlainText()
    assert page.values_table.model().rowCount() == messy_df["city"].nunique() + 1


# -- analyze ----------------------------------------------------------------------
def test_column_detail_starts_with_a_measurement_that_the_picker_shows(app: Driver) -> None:
    app.load(pd.DataFrame({"code": range(1000, 1040), "price": [1.5, 2.5, 4.0, 9.0] * 10}))
    page = app.show(EDAPage)
    assert page.column_combo.currentText() == "price"  # not the identifier
    assert page.column_text.toPlainText().strip().startswith("price")


def test_kendall_is_computed_when_it_is_chosen(app: Driver, messy_df: pd.DataFrame) -> None:
    app.load(messy_df)
    page = app.show(EDAPage)
    names = [page.tabs.tabText(i) for i in range(page.tabs.count())]
    page.tabs.setCurrentIndex(names.index("Correlation"))
    assert "kendall" not in page.result.correlations
    page.corr_method.setCurrentText("Kendall")
    app.idle()
    assert "kendall" in page.result.correlations and page.corr_chart.figure is not None


def test_three_dimensional_charts_turn_zoom_and_reset(app: Driver, messy_df: pd.DataFrame) -> None:
    app.load(messy_df)
    page = app.show(EDAPage)
    names = [page.tabs.tabText(i) for i in range(page.tabs.count())]
    page.tabs.setCurrentIndex(names.index("3D"))
    app.idle()
    chart = page.spatial_chart
    axes = chart.figure.axes[0]
    assert axes.name == "3d" and axes.get_xlabel() and axes.get_zlabel()
    before = axes.elev, axes.azim
    axes.view_init(elev=80, azim=10)
    chart.zoom_by(1.5)
    chart.reset_view()
    assert (axes.elev, axes.azim) == before


# -- cleaning ----------------------------------------------------------------------
def test_previewing_the_plan_changes_nothing(
    app: Driver, messy_df: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.load(messy_df)
    page = app.show(CleaningPage)
    seen: list[Any] = []
    monkeypatch.setattr(page, "show_preview_dialog", seen.append)
    page.preview()
    app.idle()
    assert seen and seen[0].ok
    assert len(app.engine.history) == 0
    pd.testing.assert_frame_equal(app.engine.data, app.engine.original)


def test_a_loaded_plan_waits_for_approval_again(
    app: Driver, messy_df: pd.DataFrame, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "plan.json"
    plan = CleaningPlan(
        [
            CleaningOperation("impute_median", ["age"], approved=True),
            CleaningOperation("drop_columns", ["not here"], approved=True),
        ]
    )
    path.write_text(plan.to_json(), encoding="utf-8")
    app.load(messy_df)
    page = app.show(CleaningPage)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(path), ""))
    page.load_plan()
    assert [(op.operation, op.approved) for op in page.plan] == [("impute_median", False)]
    assert page.approval_table.item(0, 0).checkState() == Qt.CheckState.Unchecked
    told: list[str] = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: told.append(a[1]))
    page.run(True)
    app.idle()
    assert told == ["Nothing to run"]
    assert app.engine.data["age"].isna().sum() == app.engine.original["age"].isna().sum()


def test_add_operation_dialog_previews_and_builds(app: Driver, messy_df: pd.DataFrame) -> None:
    app.load(messy_df)
    page = app.show(CleaningPage)
    dialog = AddOperationDialog(app.window.state, page)
    app.qtbot.addWidget(dialog)
    dialog.operations.choose("impute_by_group")
    dialog.columns.select(["age"])
    from baba.exceptions import BABAError

    with pytest.raises(BABAError):  # the grouping column has not been chosen
        dialog.build()
    dialog.operations.choose("impute_median")
    dialog.columns.select(["age"])
    dialog.preview()
    app.idle()
    assert dialog.build().operation == "impute_median"
    assert app.engine.data["age"].isna().any()
    assert len(app.engine.history) == 0


def test_undo_in_the_cleaning_page(
    app: Driver, messy_df: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.load(messy_df)
    page = app.show(CleaningPage)
    assert not page.undo_button.isEnabled()
    page.run(False)
    app.idle()
    assert page.undo_button.isEnabled() and len(app.engine.history)
    monkeypatch.setattr("baba.gui.pages.cleaning.confirm", lambda *a: False)
    page.undo()
    assert len(app.engine.history)
    monkeypatch.setattr("baba.gui.pages.cleaning.confirm", lambda *a: True)
    page.undo()
    app.idle()
    assert len(app.engine.history) == 0 and not page.undo_button.isEnabled()
    pd.testing.assert_frame_equal(app.engine.data, app.engine.original)


# -- validation ----------------------------------------------------------------------
def test_rules_report_real_violations_and_their_records(
    app: Driver, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.load(pd.DataFrame({"age": [10, 30, 400, None], "name": list("abcd")}))
    page = app.show(ValidationPage)
    rule = ValidationRule("range", ["age"], {"max": 120})
    monkeypatch.setattr(RuleDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(RuleDialog, "build", lambda self: rule)
    page.add_rule()
    app.idle()
    table = model_frame(page.rules_table)
    assert table["status"].tolist() == ["FAIL"] and str(table["violations"][0]) == "1"
    page.show_violations(0)
    app.idle()
    # the quality score and the results page use the same rules
    assert app.engine.quality_score()["Accuracy (your rules)"].score == pytest.approx(200 / 3)
    assert app.show(ResultsPage).results.status == "FAIL"
    app.show(ValidationPage)
    page.rules_table.selectRow(0)
    page.remove_rules()
    app.idle()
    assert app.engine.rules == []


def test_suggested_rules_are_only_added_after_a_yes(
    app: Driver, messy_df: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.load(messy_df)
    page = app.show(ValidationPage)
    monkeypatch.setattr("baba.gui.pages.validation.confirm", lambda *a: False)
    page.suggest_rules()
    app.idle()
    assert app.engine.rules == []
    monkeypatch.setattr("baba.gui.pages.validation.confirm", lambda *a: True)
    page.suggest_rules()
    app.idle()
    assert app.engine.rules and app.engine.validate_rules().status == "PASS"


# -- feature engineering ---------------------------------------------------------------
def test_feature_preview_add_and_undo(app: Driver, monkeypatch: pytest.MonkeyPatch) -> None:
    app.load(pd.DataFrame({"n": [1.0, 2.0, 4.0], "g": ["a", "b", "a"]}))
    page = app.show(FeaturesPage)
    page.operations.choose("minmax_scale")
    page.columns.select(["n"])
    page.preview()
    app.idle()
    assert page.output.isVisible() and app.engine.columns == ["n", "g"]
    page.add_feature()
    app.idle()
    assert len(app.engine.columns) == 3 and page.history_table.model().rowCount() == 1
    monkeypatch.setattr("baba.gui.pages.features.confirm", lambda *a: True)
    page.undo()
    app.idle()
    assert app.engine.columns == ["n", "g"] and not app.engine.feature_history


def test_feature_mistakes_are_explained_on_the_page(app: Driver) -> None:
    app.load(pd.DataFrame({"n": [1.0, 2.0], "g": ["a", "b"]}))
    page = app.show(FeaturesPage)
    page.operations.choose("expression")
    page.add_feature()
    app.idle()
    assert page.status.text() and app.engine.columns == ["n", "g"]
    assert app.errors == []


# -- results and report ----------------------------------------------------------------
def test_results_follow_cleaning(app: Driver, messy_df: pd.DataFrame) -> None:
    app.load(messy_df)
    app.engine.clean()
    app.window.state.notify_data_changed()
    page = app.show(ResultsPage)
    expected = app.engine.results()
    assert page.results.status == expected.status
    page.show_findings("resolved")
    frame = expected.issues_frame()
    assert page.findings_table.model().rowCount() == int((frame["status"] == "resolved").sum())


def test_report_saves_the_chosen_sections_as_html_and_pdf(
    app: Driver, messy_df: pd.DataFrame, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.load(messy_df)
    page = app.show(ReportPage)
    assert "customer_id" in page.preview.toPlainText()
    for i in range(page.sections.count()):
        page.sections.item(i).setCheckState(
            Qt.CheckState.Checked if i < 2 else Qt.CheckState.Unchecked
        )
    page.notes.setPlainText("Checked by the data team")
    html, pdf = tmp_path / "r.html", tmp_path / "r.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(html), ""))
    page.save_html()
    app.idle()
    text = html.read_text(encoding="utf-8")
    assert text.count("<section id=") == 2 and "Checked by the data team" in text
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(pdf), ""))
    page.save_pdf()
    app.idle()
    assert pdf.read_bytes().startswith(b"%PDF-") and pdf.stat().st_size > 2000
    assert not list(tmp_path.glob("*.part"))
    page._check_all(False)
    assert not page.save_button.isEnabled() and "at least one" in page.status.text()


def test_the_pdf_never_replaces_the_source_file(
    app: Driver, messy_csv: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.window.open_path(str(messy_csv))
    app.idle()
    before = messy_csv.read_bytes()
    page = app.show(ReportPage)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(messy_csv), ""))
    page.save_pdf()
    app.idle()
    assert "not saved" in page.status.text() and messy_csv.read_bytes() == before


# -- export ----------------------------------------------------------------------
def test_complete_project_export(
    app: Driver, messy_df: pd.DataFrame, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.load(messy_df)
    page = app.show(ExportPage)
    page.charts.setChecked(False)
    page.name.setText("clients")
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(tmp_path))
    page.export_all()
    app.idle()
    expected = set(app.engine.project_files(page.chosen_outputs(), "clients").values())
    assert {p.name for p in tmp_path.iterdir()} == expected
    asked: list[Any] = []
    monkeypatch.setattr(page, "_confirm_replace", lambda files: bool(asked.append(files)))
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    page.export_all()
    app.idle()
    assert len(asked[0]) == len(expected)
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before
    page.name.setText("a/b")
    assert "is not a file name" in page.files_label.text()
    page.export_all()
    assert "must not contain" in page.status.text()


def test_switching_pages_quickly_leaves_a_consistent_window(
    app: Driver, messy_df: pd.DataFrame
) -> None:
    app.load(messy_df)
    pages = [EDAPage, QualityPage, ResultsPage, FeaturesPage, OverviewPage, CleaningPage]
    for page_class in pages * 3:
        app.window.nav.setCurrentRow(app.window.pages.index(app.window.page(page_class)))
        app.qtbot.wait(5)
    app.idle()
    assert app.current == "CleaningPage" and app.errors == []
    page: Any = app.window.page(CleaningPage)
    assert len(page.plan) == len(app.engine.suggest_cleaning())


def test_fitting_the_columns_of_a_wide_table_does_not_read_every_cell(app: Driver) -> None:
    from baba.gui.widgets.common import DataFrameModel, make_table_view, set_frame

    class Counting(DataFrameModel):
        rows: ClassVar[set[int]] = set()

        def data(self, index: Any, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
            self.rows.add(index.row())
            return super().data(index, role)

    view = make_table_view(Counting())
    app.qtbot.addWidget(view)
    set_frame(view, pd.DataFrame([[0.5] * 600] * 400))
    assert 20 <= len(Counting.rows) <= 60  # it took half a minute when every row was measured


@pytest.mark.parametrize("size", [(960, 620), (1280, 820)])
def test_a_small_window_scrolls_instead_of_squeezing_the_page(
    app: Driver, messy_df: pd.DataFrame, size: tuple[int, int]
) -> None:
    apply_style(QApplication.instance())  # type: ignore[arg-type]  # as users see it
    app.load(messy_df)
    app.window.resize(*size)
    for page_class in PAGE_CLASSES:
        page = app.show(page_class)
        app.qtbot.wait(50)  # Qt hands a new size from layout to layout, one step at a time

        def fits(page: QWidget = page) -> None:
            needed = page.minimumSizeHint()
            assert page.width() >= needed.width() and page.height() >= needed.height()

        app.qtbot.waitUntil(fits, timeout=5000)
    cleaning: Any = app.show(CleaningPage)
    table, box = cleaning.approval_table.geometry(), cleaning.approve_all.geometry()
    assert not table.intersects(box)


def test_a_page_opened_during_a_task_is_filled_when_the_task_ends(
    app: Driver, messy_df: pd.DataFrame
) -> None:
    app.load(messy_df)
    release = threading.Event()
    app.window.state.tasks.run("busy", lambda: release.wait(30))
    page: Any = app.window.page(CleaningPage)
    app.window.nav.setCurrentRow(app.window.pages.index(page))
    assert len(page.plan) == 0
    release.set()
    app.idle()
    assert app.errors == []
    assert len(page.plan) == len(app.engine.suggest_cleaning()) > 0


# -- every option checked ------------------------------------------------------------------
def test_one_filter_can_be_removed_without_losing_the_others(app: Driver) -> None:
    app.load(pd.DataFrame({"g": ["a", "b", "b", "c"], "v": [1, 2, 3, 4]}))
    page = app.show(ExplorerPage)
    page.set_filter(RowFilter("v", "at least", "2"))
    app.idle()
    page.set_filter(RowFilter("g", "equals", "b"))
    app.idle()
    assert len(page.view_frame) == 2 and len(page.filter_buttons) == 2
    page.filter_buttons[1].click()
    app.idle()
    assert [f.column for f in page.filters] == ["v"] and len(page.view_frame) == 3
    page.filter_buttons[0].click()
    app.idle()
    assert not page.filter_buttons and len(page.view_frame) == 4 and page.view_state.isHidden()


def test_csv_options_are_off_for_excel_files(app: Driver) -> None:
    page = app.window.page(HomePage)
    page.select_path("sales.xlsx")
    assert not any(c.isEnabled() for c in (page.encoding, page.delimiter, page.header))
    page.select_path("sales.csv")
    assert all(c.isEnabled() for c in (page.encoding, page.delimiter, page.header))


def _options(combo: Any) -> list[str]:
    return [combo.itemText(i) for i in range(combo.count())]


def test_analyze_only_offers_what_makes_sense_for_the_data(app: Driver) -> None:
    rows = 200
    days = pd.date_range("2024-01-01", periods=rows)
    app.load(
        pd.DataFrame(
            {
                "group": ["a", "b"] * (rows // 2),
                "price": [f"{i * 3 + 0.5:.2f}" for i in range(rows)],
                "code text": [f"{i} kg" for i in range(rows)],
                "x": [float(i % 17) for i in range(rows)],
                "y": [float(i % 23) for i in range(rows)],
                "z": [float(i % 29) for i in range(rows)],
                "day": days,
                "moment": days + pd.to_timedelta(range(rows), unit="h"),
            }
        )
    )
    page = app.show(EDAPage)
    assert _options(page.compare_group) == ["group"]
    page.tabs.setCurrentIndex(page._tab_index("Time"))
    page.time_column.setCurrentText("day")
    app.idle()
    assert "hour" not in _options(page.time_period)
    assert "hour of day" not in _options(page.time_part)
    assert page.time_part.currentText() == "day of week"
    page.time_column.setCurrentText("moment")
    app.idle()
    assert "hour" in _options(page.time_period) and "hour of day" in _options(page.time_part)
    page.show_column("day")
    assert "hour of day" not in [
        page.chart_kind.itemData(i) for i in range(page.chart_kind.count())
    ]


def test_scatter_follows_its_inputs_and_explains_one_column_twice(app: Driver) -> None:
    app.load(pd.DataFrame({"a": [1.0, 2, 3], "b": [3.0, 1, 2], "c": [5.0, 4, 6]}))
    page = app.show(EDAPage)
    page.tabs.setCurrentIndex(page._tab_index("Scatter"))
    page.scatter_y.setCurrentText("c")
    app.idle()
    figure = page.scatter_chart.figure
    assert figure is not None and figure.axes[0].get_title() == "c vs a"
    page.scatter_x.setCurrentText("c")
    app.idle()
    assert page.scatter_chart.figure is None


def test_the_keyboard_selects_outliers_and_rules(app: Driver, messy_df: pd.DataFrame) -> None:
    app.load(messy_df)
    app.engine.set_rules([ValidationRule("not_missing", [c]) for c in list(app.engine.columns)[:3]])
    page = app.show(ValidationPage)
    page.rules_table.setCurrentIndex(page.rules_table.model().index(1, 0))
    assert not page.rule_result.isHidden()
    first = page.rule_detail.text()
    app.qtbot.keyClick(page.rules_table, Qt.Key.Key_Down)
    assert page.rule_detail.text() != first


def test_fix_in_cleaning_selects_the_proposed_operation(
    app: Driver, messy_df: pd.DataFrame
) -> None:
    app.load(messy_df)
    page = app.show(QualityPage)
    assert page.report is not None
    row = next(i for i, x in enumerate(page.report.issues) if x.operation is not None)
    page.table.selectRow(row)
    issue = page.report.issues[row]
    page.clean_button.click()
    app.idle()
    cleaning = app.window.page(CleaningPage)
    assert app.current == "CleaningPage"
    chosen = cleaning._selected_id()
    assert chosen is not None and cleaning.plan[chosen].operation == issue.operation


def test_show_records_is_only_offered_for_findings_about_records(
    app: Driver, messy_df: pd.DataFrame
) -> None:
    app.load(messy_df)
    page = app.show(QualityPage)
    assert page.report is not None
    for row, issue in enumerate(page.report.issues):
        page.table.selectRow(row)
        assert page.rows_button.isEnabled() == (app.engine.issue_rows(issue) is not None)


def test_missing_value_methods_fit_the_column(app: Driver) -> None:
    app.load(
        pd.DataFrame(
            {
                "n": [1.0, None, 3, 4, 5, 6, 7, 8, 9, 10],
                "t": ["a", None, "b", "a", "b", "a", "b", "a", "b", "a"],
            }
        )
    )
    page = app.show(CleaningPage)
    offered = {}
    for row in range(page.approval_table.rowCount()):
        combo = page.approval_table.cellWidget(row, 1)
        if combo is not None:
            name = page.approval_table.item(row, 2).text()
            offered[name] = [combo.itemData(i) for i in range(combo.count())]
            before = page.approval_table.item(row, 5).text()
            combo.setCurrentIndex(combo.findData("drop_missing_rows"))
            assert page.approval_table.item(row, 5).text() != before  # risks of the new method
            assert "%). Remove rows" in page.approval_table.item(row, 4).text()
    assert "fill_missing_category" not in offered["n"] and "impute_median" in offered["n"]
    assert "impute_median" not in offered["t"] and "fill_missing_category" in offered["t"]


def test_an_operation_can_be_edited_and_stays_when_proposals_are_renewed(
    app: Driver, messy_df: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.load(messy_df)
    page = app.show(CleaningPage)
    column = next(c for c in app.engine.columns if c)
    page.plan.operations.append(
        CleaningOperation("fill_value", [column], {"value": "x"}, issue="Added manually")
    )
    page._fill_tables()
    op_id = page.plan.operations[-1].op_id
    row = next(
        r
        for r in range(page.approval_table.rowCount())
        if page.approval_table.item(r, 1).data(Qt.ItemDataRole.UserRole) == op_id
    )
    page.approval_table.selectRow(row)
    assert page.edit_button.isEnabled()

    def answer(dialog: AddOperationDialog) -> int:
        assert dialog.columns.selected() == [column]
        assert dialog.form.values() == {"value": "x"}
        dialog.form.inputs["value"].setText("y")
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(AddOperationDialog, "exec", answer)
    page.edit_operation()
    mine = [op for op in page.plan.operations if op.issue == "Added manually"]
    assert [op.params for op in mine] == [{"value": "y"}]
    page.generate_button.click()
    app.idle()
    mine = [op for op in page.plan.operations if op.issue == "Added manually"]
    assert [op.params for op in mine] == [{"value": "y"}]
    page.open_target({"operation": "fill_value", "columns": [column]})
    monkeypatch.setattr(AddOperationDialog, "exec", lambda dialog: AddOperationDialog.REMOVE)
    page.edit_operation()
    assert not [op for op in page.plan.operations if op.issue == "Added manually"]


def test_loading_the_same_rules_twice_adds_them_once(
    app: Driver, messy_df: pd.DataFrame, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.load(messy_df)
    app.engine.set_rules([ValidationRule("row_count", params={"min": 1})])
    page = app.show(ValidationPage)
    path = tmp_path / "rules.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(path), ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(path), ""))
    page.save()
    page.load()
    app.idle()
    assert len(app.engine.rules) == 1


def test_pdf_keeps_every_heading_and_numbers_its_pages(
    app: Driver, messy_df: pd.DataFrame, tmp_path: Path
) -> None:
    pdf_reader = pytest.importorskip("PySide6.QtPdf")  # not part of PySide6-Essentials
    if not QFontDatabase.families():
        pytest.skip("no fonts to write text with")
    html = BABA(data=messy_df).render_report(simple=True, include_charts=True)
    path = write_pdf(html, str(tmp_path / "report.pdf"), [], "Data analysis report")
    document = pdf_reader.QPdfDocument()
    document.load(path)
    pages = [document.getAllText(i).text() for i in range(document.pageCount())]
    document.close()
    text = "".join("".join(pages).split())
    headings = re.findall(r"<h[23][^>]*>(.*?)</h[23]>", html, re.S)
    assert len(headings) > 15 and len(pages) > 2
    for heading in headings:
        assert "".join(unescape(re.sub(r"<[^>]+>", "", heading)).split()) in text, heading
    assert f"Page1of{len(pages)}" in text


def test_pages_say_something_only_when_there_is_something_to_say(
    app: Driver, messy_df: pd.DataFrame
) -> None:
    """Explanations are tooltips; an empty message takes no room on any page."""
    app.load(messy_df)
    for page_class in PAGE_CLASSES:
        page = app.show(page_class)
        for label in page.findChildren(QLabel):
            if label.objectName() in {"statusText", "hint"} and not label.text():
                assert label.isHidden(), page_class.__name__
    assert app.show(ReportPage).status.isHidden()


def test_report_preview_fits_every_window(app: Driver, messy_df: pd.DataFrame) -> None:
    app.load(messy_df)
    page = app.show(ReportPage)
    widths = []
    for size in ((1536, 824), (1280, 760), (1024, 700)):
        app.window.resize(*size)
        app.qtbot.waitUntil(lambda: not page._resized.isActive())
        widths.append(page._scale)
        assert page.preview.horizontalScrollBar().maximum() <= 4, size
        shown = page.preview.document().resource(
            QTextDocument.ResourceType.ImageResource, QUrl("chart:0")
        )
        assert not shown.isNull()
        assert "base64" not in page.preview.document().toHtml()  # every chart was fitted
    assert widths == sorted(widths, reverse=True) and widths[-1] < 1.0
    page._html = "<p>kept</p>"  # a new size lays out the same report, it never rebuilds it
    app.window.resize(1500, 800)
    app.qtbot.waitUntil(lambda: "kept" in page.preview.toPlainText())


def test_report_preview_is_laid_out_for_one_width_only(app: Driver, messy_df: pd.DataFrame) -> None:
    app.load(messy_df)
    page = app.show(ReportPage)
    view, bar = page.preview, page.preview.horizontalScrollBar()
    rooms: set[int] = set()
    bar.rangeChanged.connect(lambda _low, _high: rooms.add(view.viewport().width()))
    for width in (1536, 1477, 1270, 1086, 1024):
        app.window.resize(width, 760)
        app.qtbot.waitUntil(lambda: not page._resized.isActive())
        rooms.clear()
        page._scale = 0.0
        page._fit_preview()
        assert rooms <= {view.viewport().width()}, width  # the vertical bar never came and went
        assert bar.maximum() <= 4, width


def shown_texts(window: MainWindow) -> list[str]:
    """Every text the window holds, also on pages and tabs that are not visible now."""
    texts: list[str] = [window.windowTitle()]
    for widget in window.findChildren(QWidget):
        texts.append(widget.toolTip())
        for name in ("text", "toPlainText", "currentText", "placeholderText"):
            read = getattr(widget, name, None)
            if callable(read):
                texts.append(str(read()))
        if isinstance(widget, QComboBox):
            texts += [widget.itemText(i) for i in range(widget.count())]
        elif isinstance(widget, QListWidget):
            texts += [widget.item(i).text() for i in range(widget.count())]
        elif isinstance(widget, QAbstractItemView) and widget.model() is not None:
            model = widget.model()
            role = Qt.Orientation.Horizontal
            for c in range(min(model.columnCount(), 40)):
                texts.append(str(model.headerData(c, role)))
                texts += [str(model.index(r, c).data()) for r in range(min(model.rowCount(), 60))]
        if isinstance(widget, FigureWidget) and widget.figure is not None:
            texts += [t.get_text() for t in widget.figure.findobj(Text)]
    return texts


def test_a_second_dataset_shows_nothing_of_the_first(
    app: Driver, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A whole session on one file, then another file: no page may keep anything of the first."""
    rows = range(40)
    first = pd.DataFrame(
        {
            "alphaid": [f"ALPHA{i:03d}" for i in rows],
            "alphanum": [i * 1.5 if i % 7 else None for i in rows],
            "alphaother": [(i * 37) % 11 for i in rows],
            "alphacity": [" ALPHAtown" if i % 3 else "ALPHAville" for i in rows],
            "alphaday": [f"2024-{i % 12 + 1:02d}-03" for i in rows],
        }
    )
    second = pd.DataFrame({"beta": [1, 2, 3, 4], "gamma": ["p", "q", "p", "q"]})
    first.to_csv(tmp_path / "alphafile.csv", index=False)
    second.to_csv(tmp_path / "betafile.csv", index=False)
    app.window.open_path(str(tmp_path / "alphafile.csv"))
    app.idle()
    engine = app.engine
    engine.clean()
    engine.undo()
    engine.clean()
    engine.set_modeling("alphanum")
    engine.add_feature("log_transform", ["alphanum"])
    engine.set_rules([ValidationRule("range", ["alphanum"], {"max": 5}, description="ALPHA rule")])
    app.window.state.notify_data_changed()
    for page_class in PAGE_CLASSES:
        page = app.show(page_class)
        for i in range(page.tabs.count() if hasattr(page, "tabs") else 0):
            page.tabs.setCurrentIndex(i)
            app.idle()
    assert any("alpha" in t.lower() for t in shown_texts(app.window))

    monkeypatch.setattr("baba.gui.pages.home.confirm", lambda *a: True)
    app.window.open_path(str(tmp_path / "betafile.csv"))
    app.idle()
    assert app.engine is not engine and app.engine.columns == ["beta", "gamma"]
    for page_class in PAGE_CLASSES:
        page = app.show(page_class)
        for i in range(page.tabs.count() if hasattr(page, "tabs") else 0):
            page.tabs.setCurrentIndex(i)
            app.idle()
    left = [t for t in shown_texts(app.window) if "alpha" in t.lower()]
    assert left == []
    assert app.errors == []
    assert not app.engine.rules and not app.engine.feature_history and not app.engine.undo_label


def test_a_narrow_three_dimensional_chart_keeps_its_axis_names(
    app: Driver, messy_df: pd.DataFrame
) -> None:
    app.load(messy_df)
    app.window.resize(1000, 760)
    page = app.show(EDAPage)
    names = [page.tabs.tabText(i) for i in range(page.tabs.count())]
    page.tabs.setCurrentIndex(names.index("3D"))
    app.idle()
    figure = next(c.figure for c in page.findChildren(FigureWidget) if c.isVisible() and c.figure)
    figure.canvas.draw()
    ax = figure.axes[0]
    for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
        box = axis.label.get_window_extent()
        assert box.x0 >= 0 and box.x1 <= figure.bbox.width, axis.label.get_text()
