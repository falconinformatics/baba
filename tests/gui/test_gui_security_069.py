"""0.6.9 GUI hardening: data-derived text is never rendered as markup; fonts exist."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

from baba.gui.pages import CleaningPage, EDAPage, QualityPage
from baba.gui.widgets import show_message
from baba.gui.window import MainWindow, pick_font_family

pytestmark = pytest.mark.gui

EVIL = "<img src='file:///C:/Windows/win.ini'><b>bold</b>"


@pytest.fixture
def window(qtbot):  # type: ignore[no-untyped-def]
    win = MainWindow()
    qtbot.addWidget(win)
    win.show()
    win.state.error.disconnect()
    yield win
    win.state.tasks.wait()


def test_automatic_labels_are_plain_text_but_about_links_stay_rich(window: MainWindow) -> None:
    formats = {label.textFormat() for label in window.findChildren(QLabel)}
    labels = window.findChildren(QLabel)
    non_empty_auto = [
        label for label in labels if label.textFormat() == Qt.TextFormat.AutoText and label.text()
    ]
    assert non_empty_auto == []
    assert Qt.TextFormat.RichText in formats  # the About page's fixed links
    assert Qt.TextFormat.PlainText in formats


def test_markup_in_a_column_name_is_shown_literally(
    qtbot,
    window: MainWindow,
    tmp_path: Path,  # type: ignore[no-untyped-def]
) -> None:
    csv = tmp_path / "evil.csv"
    pd.DataFrame({EVIL: [1.0, None, 3.0, 4.0] * 5, "ok": list("abcd") * 5}).to_csv(csv, index=False)
    window.open_path(str(csv))
    qtbot.waitUntil(lambda: window.state.engine is not None, timeout=60000)
    qtbot.waitUntil(lambda: not window.state.tasks.busy, timeout=60000)
    for cls in (QualityPage, EDAPage, CleaningPage):
        page = window.page(cls)
        window.nav.setCurrentRow(window.pages.index(page))
        qtbot.waitUntil(lambda: not window.state.tasks.busy, timeout=60000)
        for label in page.findChildren(QLabel):
            assert label.textFormat() != Qt.TextFormat.AutoText or not label.text()


def test_message_boxes_show_text_literally(monkeypatch: pytest.MonkeyPatch, qtbot) -> None:  # type: ignore[no-untyped-def]
    shown: list[QMessageBox] = []
    monkeypatch.setattr(QMessageBox, "exec", lambda self: shown.append(self) or 0)
    show_message(None, QMessageBox.Icon.Warning, "Check", EVIL)
    assert shown[0].textFormat() == Qt.TextFormat.PlainText
    assert shown[0].text() == EVIL


def test_font_family_is_installed_or_none() -> None:
    from PySide6.QtGui import QFontDatabase

    family = pick_font_family()
    assert family is None or family.casefold() in {n.casefold() for n in QFontDatabase.families()}
    assert QApplication.instance() is not None
