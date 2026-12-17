"""About page, custom title bar and sidebar (offscreen Qt)."""

from __future__ import annotations

import html

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel

from baba import _about
from baba.gui.pages import AboutPage
from baba.gui.titlebar import TITLE_BAR_HEIGHT, TITLE_BAR_ICON, TITLE_BAR_ICON_GAP, TitleBar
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
    assert {"Company", "Authors", "Licences"} <= set(texts)
    assert "Product" not in texts  # no heading band above the product details
    # description: one paragraph each, escaped, with the plain text for screen readers
    assert about.description_label.accessibleDescription() == _about.PRODUCT_DESCRIPTION
    for paragraph in _about.PRODUCT_DESCRIPTION_PARAGRAPHS:
        assert html.escape(paragraph) in about.description_label.text()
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
    # product and company with a single dash; tagline in the logo box, version in the footer
    assert bar.title.text() == "Baba - Falcon Informatics"
    # a larger icon, with the title close beside it
    pixmap = bar.icon.pixmap()
    assert round(pixmap.width() / pixmap.devicePixelRatio()) == TITLE_BAR_ICON == 28
    gap = bar.title.geometry().left() - bar.icon.geometry().right() - 1
    assert 0 <= gap <= TITLE_BAR_ICON_GAP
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


def test_about_page_layout(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    from baba.gui.pages.about import LOGO_WIDTH, PRODUCT_ICON_SIZE

    about = window.page(AboutPage)
    window.nav.setCurrentRow(window.pages.index(about))
    window.resize(1280, 820)
    qtbot.wait(50)
    # the Baba icon fills the logo column's width
    assert PRODUCT_ICON_SIZE == LOGO_WIDTH
    pixmap = about.product_logo.pixmap()
    assert pixmap.width() / pixmap.devicePixelRatio() == LOGO_WIDTH
    # product and company share one card (no heading band between them)
    cards = [c for c in about.findChildren(QFrame, "aboutCard") if c.isVisibleTo(about)]
    assert (
        about.product_logo.parentWidget().parentWidget()
        is about.company_logo.parentWidget().parentWidget()
    )
    assert about.product_logo.parentWidget().parentWidget() in cards
    # "Company" on the same line as the company name, to its left
    labels = {lb.text(): lb for lb in about.findChildren(QLabel)}
    company, name = labels["Company"], labels[_about.COMPANY_NAME]

    def top(label: QLabel) -> int:
        return label.mapTo(about, label.rect().topLeft()).y()

    assert abs(top(company) - top(name)) <= 2
    assert (
        company.mapTo(about, company.rect().topRight()).x()
        < name.mapTo(about, name.rect().topLeft()).x()
    )
    # copyright at the bottom right of the company details
    footnote = labels[_about.COMPANY_COPYRIGHT]
    assert (
        footnote.mapTo(about, footnote.rect().topLeft()).x()
        > name.mapTo(about, name.rect().topLeft()).x()
    )


def test_about_fits_wide_windows_and_compacts_narrow_ones(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    from baba.gui.pages.about import COMPACT_BELOW

    about = window.page(AboutPage)
    window.nav.setCurrentRow(window.pages.index(about))
    grid = about._company_grid
    # default size: product details in two columns, copyright on the last contact line
    window.resize(1280, 820)
    qtbot.waitUntil(lambda: about.width() >= COMPACT_BELOW, timeout=3000)
    assert about.compact is False
    assert about._product_grid.getItemPosition(about._product_grid.indexOf(about.version_value))[
        :2
    ] == (0, 1)
    licence_value = about._product_pairs[1][1]
    assert about._product_grid.getItemPosition(about._product_grid.indexOf(licence_value))[:2] == (
        0,
        3,
    )
    row, col, _, _ = grid.getItemPosition(grid.indexOf(about.copyright_label))
    assert (row, col) == (about._company_last_row, 2)
    # minimum size: one column, copyright on its own line, nothing wider than the page
    window.resize(960, 620)
    qtbot.waitUntil(lambda: about.width() < COMPACT_BELOW, timeout=3000)
    assert about.compact is True
    assert about._product_grid.getItemPosition(about._product_grid.indexOf(licence_value))[:2] == (
        1,
        1,
    )
    row, col, _, _ = grid.getItemPosition(grid.indexOf(about.copyright_label))
    assert (row, col) == (about._company_last_row + 1, 0)
    # back to wide
    window.resize(1280, 820)
    qtbot.waitUntil(lambda: about.compact is False, timeout=3000)


def test_company_logo_is_centred_below_the_heading(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    about = window.page(AboutPage)
    window.nav.setCurrentRow(window.pages.index(about))
    window.resize(1280, 820)
    qtbot.wait(50)
    cell = about.company_logo.parentWidget()
    heading = next(lb for lb in cell.findChildren(QLabel) if lb.text() == "Company")
    space_top = heading.geometry().bottom()
    logo = about.company_logo.geometry()
    above = logo.top() - space_top
    below = cell.height() - logo.bottom()
    assert abs(above - below) <= 12  # the logo sits in the middle of the space below "Company"


def test_about_description_and_card_order(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    first = _about.PRODUCT_DESCRIPTION_PARAGRAPHS[0]
    assert first.startswith("Brings together data understanding")
    assert not _about.PRODUCT_DESCRIPTION.startswith("Baba")
    assert "Raju Kumar Allam" in _about.AUTHORS and "RajuKumar Allam" not in _about.AUTHORS
    about = window.page(AboutPage)
    window.nav.setCurrentRow(window.pages.index(about))
    qtbot.wait(50)
    cards = {c.accessibleName(): c for c in about.findChildren(QFrame, "aboutCard")}
    authors, licences = cards["Authors"], cards["Licences"]
    assert licences.geometry().top() > authors.geometry().bottom()  # licences below authors
    assert abs(licences.geometry().left() - authors.geometry().left()) <= 1
