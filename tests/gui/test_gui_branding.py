"""GUI resources, branding and presentation details (offscreen Qt)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QLabel

from baba import theme
from baba._brand import SUBLINE, TAGLINE
from baba.gui.pages import CleaningPage, EDAPage, ExplorerPage, QualityPage, ValidationPage
from baba.gui.pages.eda import column_detail_html
from baba.gui.pages.quality import HEADERS
from baba.gui.widgets import DataFrameModel, set_tone, status_label
from baba.gui.window import MainWindow, app_icon, apply_style, resource_url, stylesheet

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


def _idle(qtbot, win: MainWindow) -> None:  # type: ignore[no-untyped-def]
    qtbot.waitUntil(lambda: not win.state.tasks.busy, timeout=60000)


def _load(qtbot, win: MainWindow, path: Path) -> None:  # type: ignore[no-untyped-def]
    win.open_path(str(path))
    qtbot.waitUntil(lambda: win.state.engine is not None, timeout=60000)
    _idle(qtbot, win)


def _show(qtbot, win: MainWindow, cls: type) -> object:  # type: ignore[no-untyped-def]
    page = win.page(cls)
    win.nav.setCurrentRow(win.pages.index(page))
    _idle(qtbot, win)
    return page


def test_stylesheet_renders_with_tokens_and_icons(qtbot) -> None:  # type: ignore[no-untyped-def]
    qss = stylesheet()
    assert "${" not in qss
    assert theme.NAVY in qss and theme.BLUE in qss and theme.ORANGE in qss
    for name in ("chevron-down.svg", "chevron-up.svg", "check.svg"):
        assert Path(resource_url(name)).is_file()
    app = QApplication.instance()
    assert app is not None
    apply_style(app)  # type: ignore[arg-type]
    assert app.styleSheet() == qss  # type: ignore[union-attr]


def test_application_icon_and_logo_load(window: MainWindow) -> None:
    icon = app_icon()
    assert not icon.isNull()
    assert not window.windowIcon().isNull()
    pixmap = window.brand_logo.pixmap()
    assert not pixmap.isNull()
    # rendered at the SVG's own aspect ratio (no distortion)
    ratio = pixmap.width() / pixmap.height()
    assert 2.4 < ratio < 2.7
    labels = {label.text() for label in window.findChildren(QLabel)}
    assert TAGLINE in labels and SUBLINE in labels
    assert TAGLINE in window.windowTitle()


def test_sidebar_labels_and_keyboard_focus(window: MainWindow) -> None:
    assert [window.nav.item(i).text() for i in range(window.nav.count())] == [
        "Import",
        "Overview",
        "Explorer",
        "EDA",
        "Quality",
        "Cleaning",
        "Validation",
        "Export",
        "About",
    ]
    assert window.nav.focusPolicy() != Qt.FocusPolicy.NoFocus
    assert window.page_names()[0] == "Import dataset"  # full titles stay on the pages


def test_status_tone_property(qtbot) -> None:  # type: ignore[no-untyped-def]
    label = status_label("x")
    qtbot.addWidget(label)
    for tone in ("success", "warning", "error"):
        set_tone(label, tone)
        assert label.property("tone") == tone
    set_tone(label, None)
    assert label.property("tone") == ""


def test_missing_highlight_only_for_raw_data() -> None:
    frame = pd.DataFrame({"a": [1.0, None], "b": ["x", None]})
    raw = DataFrameModel(frame, highlight_missing=True)
    derived = DataFrameModel(frame)
    idx = raw.index(1, 0)
    color = raw.data(idx, Qt.ItemDataRole.BackgroundRole)
    assert isinstance(color, QColor) and color.name().upper() == theme.TOKENS["missing_cell"]
    assert raw.data(idx, Qt.ItemDataRole.ToolTipRole) == "Missing value"
    assert derived.data(derived.index(1, 0), Qt.ItemDataRole.BackgroundRole) is None
    align = raw.data(raw.index(0, 0), Qt.ItemDataRole.TextAlignmentRole)
    assert align & int(Qt.AlignmentFlag.AlignRight)


def test_pages_present_brand_states(
    qtbot,
    window: MainWindow,
    messy_csv: Path,  # type: ignore[no-untyped-def]
) -> None:
    _load(qtbot, window, messy_csv)
    home = window.pages[0]
    assert home.status.property("tone") in {"success", "warning"}

    quality = _show(qtbot, window, QualityPage)
    assert [quality.table.horizontalHeaderItem(i).text() for i in range(len(HEADERS))] == HEADERS
    report = window.state.engine.check_quality()
    first = report.issues[0]
    assert quality.table.item(0, 0).text() == first.severity.capitalize()
    assert quality.table.item(0, 4).text() == first.recommendation
    assert quality.table.item(0, 5).text() in {
        "Safe, runs automatically",
        "Requires your approval",
        "Review only",
    }
    assert quality.summary.property("tone") == "warning"
    assert "Recommended correction" in quality.detail.toPlainText()

    explorer = _show(qtbot, window, ExplorerPage)
    assert explorer.table.model().highlight_missing is True

    eda = _show(qtbot, window, EDAPage)
    assert eda.stats_table.model().highlight_missing is False
    eda.column_combo.setCurrentText("age")
    text = eda.column_text.toPlainText()
    assert "Statistics" in text and "median" in text and "{" not in text

    cleaning = _show(qtbot, window, CleaningPage)
    cleaning.run(include_approval=False)
    _idle(qtbot, window)
    assert cleaning.result_label.property("tone") == "success"

    validation = _show(qtbot, window, ValidationPage)
    validation.refresh()
    _idle(qtbot, window)
    assert validation.status.property("tone") in {"success", "warning"}
    assert window.errors == []  # type: ignore[attr-defined]


def test_column_detail_html_escapes_values() -> None:
    from baba import BABA

    profile = BABA(data=pd.DataFrame({"c": ["<b>x</b>", "y", "y"]})).profile()["c"]
    html = column_detail_html(profile.to_dict())
    assert "<b>x</b>" not in html and "&lt;b&gt;x&lt;/b&gt;" in html
