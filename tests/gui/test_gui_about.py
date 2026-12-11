"""About page, custom title bar and sidebar (offscreen Qt)."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from baba import _about
from baba.gui.pages import AboutPage
from baba.gui.titlebar import TITLE_BAR_HEIGHT, TitleBar
from baba.gui.window import MainWindow, window_title

pytestmark = pytest.mark.gui


@pytest.fixture
def window(qtbot):  # type: ignore[no-untyped-def]
    win = MainWindow()
    qtbot.addWidget(win)
    win.show()
    yield win
    win.state.tasks.wait()


def _labels(widget) -> list[str]:  # type: ignore[no-untyped-def]
    return [label.text() for label in widget.findChildren(QLabel)]


def test_workflow_heading_removed_and_nav_starts_with_import(window: MainWindow) -> None:
    texts = [t.lower() for t in _labels(window)]
    assert "workflow" not in texts
    assert window.nav.item(0).text() == "Import"
    sidebar = window.nav.parentWidget()
    assert window.nav.geometry().top() <= sidebar.layout().contentsMargins().top() + 1


def test_about_page_reachable_without_data(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    about = window.page(AboutPage)
    row = window.pages.index(about)
    assert window.nav.item(row).text() == "About"
    assert window.nav.item(row).flags() & Qt.ItemFlag.ItemIsEnabled
    window.nav.setCurrentRow(row)
    assert window.stack.currentWidget() is about


def test_about_page_content(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    about = window.page(AboutPage)
    texts = _labels(about)
    joined = "\n".join(texts)
    assert "About" in texts and "About Baba" not in texts
    assert _about.PRODUCT_TAGLINE in texts
    assert {"Product", "Company", "Authors", "Licences"} <= set(texts)
    assert _about.PRODUCT_DESCRIPTION in texts
    assert about.version_value.text() == _about.version()
    for value in (_about.INITIAL_RELEASE, _about.LATEST_UPDATE, _about.LICENSE_NAME):
        assert value in texts
    assert _about.LICENSE_DESCRIPTION in texts
    assert _about.COMPANY_COPYRIGHT in texts
    for name in _about.AUTHORS:
        assert name in about.authors_label.text()
    assert not about.product_logo.pixmap().isNull()
    assert not about.company_logo.pixmap().isNull()  # official logo is packaged
    for href in (
        f'href="{_about.COMPANY_WEBSITE}"',
        f'href="{_about.COMPANY_LINKEDIN}"',
        'href="mailto:info@falconinformatics.com"',
        'href="mailto:cs@falconinformatics.com"',
    ):
        assert href in joined, href
    links = [lb for lb in about.findChildren(QLabel) if "href=" in lb.text()]
    assert links and all(lb.openExternalLinks() for lb in links)
    assert "LICENSE file</a>" not in joined and "gnu.org" not in joined  # no licence links


def test_company_logo_placeholder(qtbot, window: MainWindow, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(_about, "company_logo_available", lambda: False)
    page = AboutPage(window.state)
    qtbot.addWidget(page)
    assert page.company_logo.text() == _about.COMPANY_NAME
    assert page.company_logo.property("placeholder") is True


def test_about_page_scrolls_when_short(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    about = window.page(AboutPage)
    window.nav.setCurrentRow(window.pages.index(about))
    window.resize(960, 620)
    qtbot.wait(50)
    from PySide6.QtWidgets import QScrollArea

    scroll = about.findChild(QScrollArea, "aboutScroll")
    assert scroll is not None and scroll.widgetResizable()


def test_custom_title_bar(qtbot) -> None:  # type: ignore[no-untyped-def]
    win = MainWindow(custom_title_bar=True)
    qtbot.addWidget(win)
    win.show()
    bar = win.title_bar
    assert isinstance(bar, TitleBar)
    assert bar.height() == TITLE_BAR_HEIGHT and 42 <= TITLE_BAR_HEIGHT <= 48
    assert win.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert bar.title.text() == win.windowTitle() == window_title()
    assert bar.title.text().startswith("Baba ")
    assert _about.version() in bar.title.text()
    # icon and title are vertically centred in the bar
    for widget in (bar.icon, bar.title):
        centre = widget.geometry().center().y()
        assert abs(centre - TITLE_BAR_HEIGHT / 2) <= 1
    # buttons fill the bar height at the right edge, in order
    buttons = [bar.minimize_button, bar.maximize_button, bar.close_button]
    assert [b.height() for b in buttons] == [TITLE_BAR_HEIGHT] * 3
    assert buttons[0].x() < buttons[1].x() < buttons[2].x()
    assert buttons[2].geometry().right() == bar.width() - 1
    assert not bar.title.geometry().intersects(buttons[0].geometry())
    # caption area vs buttons
    assert bar.is_caption_point(bar.title.geometry().center())
    assert not bar.is_caption_point(bar.close_button.geometry().center())
    # maximise / restore toggles state and the glyph
    bar.maximize_button.click()
    qtbot.waitUntil(win.isMaximized, timeout=3000)
    assert bar.maximize_button.restored_glyph
    bar.maximize_button.click()
    qtbot.waitUntil(lambda: not win.isMaximized(), timeout=3000)
    assert not bar.maximize_button.restored_glyph
    win.setWindowTitle("changed")
    assert bar.title.text() == "changed"
    bar.close_button.click()
    qtbot.waitUntil(lambda: not win.isVisible(), timeout=3000)


def test_native_title_bar_off_windows_platform(window: MainWindow) -> None:
    # offscreen test platform: the native title bar is kept
    assert window.title_bar is None
    assert window.windowTitle() == window_title()
