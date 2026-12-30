"""The way from page to page, and the animations on it."""

from __future__ import annotations

from collections.abc import Iterator

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

from matplotlib.backends.backend_agg import FigureCanvasAgg
from PySide6.QtWidgets import QScrollArea, QWidget

from baba import BABA
from baba.gui.pages import (
    PAGE_CLASSES,
    AboutPage,
    DocumentationPage,
    EDAPage,
    ExplorerPage,
    ExportPage,
    ResultsPage,
)
from baba.gui.pages.results import NO_RULES
from baba.gui.widgets import FigureWidget, PageTabs, chart_queue, motion
from baba.gui.window import MainWindow

pytestmark = pytest.mark.gui


@pytest.fixture
def window(qtbot) -> Iterator[MainWindow]:  # type: ignore[no-untyped-def]
    w = MainWindow(custom_title_bar=False)
    qtbot.addWidget(w)
    w.resize(1280, 820)
    w.show()
    yield w
    qtbot.waitUntil(lambda: not w.state.tasks.busy and not chart_queue().busy, timeout=60000)


@pytest.fixture
def moving(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("motion", "nav", "notice"):
        monkeypatch.setattr(f"baba.gui.widgets.{name}.enabled", lambda: True)


def frame() -> pd.DataFrame:
    rng = np.random.default_rng(0)
    price = rng.normal(100, 10, 300)
    return pd.DataFrame(
        {
            "row": rng.permutation(300),
            "stock": rng.integers(0, 50, 300),
            "price": price,
            "cost": price * 0.6 + rng.normal(0, 1, 300),
        }
    )


def idle(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    qtbot.wait(20)
    qtbot.waitUntil(lambda: not window.state.tasks.busy and not chart_queue().busy, timeout=60000)


def test_the_header_leads_through_the_session(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    assert all(page.flow_button.isHidden() for page in window.pages)  # there is no data yet
    window.state.set_engine(BABA(data=frame()))
    idle(qtbot, window)
    visited = []
    for _ in window.pages:
        page = window.stack.currentWidget()
        visited.append(type(page))
        if page.flow_button.isHidden():  # type: ignore[attr-defined]
            break
        page.flow_button.click()  # type: ignore[attr-defined]
        idle(qtbot, window)
    working = [cls for cls in PAGE_CLASSES if cls not in (DocumentationPage, AboutPage)]
    assert visited == working and visited[-1] is ExportPage


def test_the_way_on_leaves_the_pager_of_the_explorer_alone(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    window.state.set_engine(BABA(data=frame()))
    page = window.page(ExplorerPage)
    assert isinstance(page, ExplorerPage)
    window.nav.setCurrentRow(window.pages.index(page))
    idle(qtbot, window)
    assert page.next_button is not page.flow_button and "Analyze" not in page.next_button.text()
    page.next_button.click()
    assert page.page_number == 1 and window.stack.currentWidget() is page


def test_scatter_opens_on_the_columns_that_are_related(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    window.state.set_engine(BABA(data=frame()))
    page = window.page(EDAPage)
    assert isinstance(page, EDAPage)
    window.nav.setCurrentRow(window.pages.index(page))
    qtbot.waitUntil(lambda: page.result is not None, timeout=30000)
    idle(qtbot, window)
    assert {page.scatter_x.currentText(), page.scatter_y.currentText()} == {"price", "cost"}


def test_a_pass_without_rules_says_what_was_checked(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    window.state.set_engine(BABA(data=frame()))
    page = window.page(ResultsPage)
    assert isinstance(page, ResultsPage)
    window.nav.setCurrentRow(window.pages.index(page))
    qtbot.waitUntil(lambda: page.results is not None, timeout=30000)
    assert NO_RULES in page.status.text()


def veils(window: MainWindow) -> list[QWidget]:
    return [v for v in window.findChildren(motion.Veil) if v.isVisible()]


@pytest.mark.usefixtures("moving")
def test_pages_and_tabs_fade_and_leave_nothing_behind(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    window.state.set_engine(BABA(data=frame()))
    idle(qtbot, window)
    for row in (*range(len(window.pages)), 3, 1, 0):
        window.nav.setCurrentRow(row)  # quicker than any animation
        assert window.stack.currentWidget() is window.pages[row]  # the new page is there at once
    assert veils(window) and window.nav.pill() is not None
    idle(qtbot, window)
    qtbot.waitUntil(lambda: not veils(window) and window.nav.pill() is None, timeout=5000)
    page = window.page(EDAPage)
    assert isinstance(page, EDAPage)
    window.nav.setCurrentRow(window.pages.index(page))
    qtbot.waitUntil(lambda: page.result is not None, timeout=30000)
    for i in (*range(page.tabs.count()), 2, 0):
        page.tabs.setCurrentIndex(i)
    idle(qtbot, window)
    qtbot.waitUntil(lambda: not veils(window), timeout=5000)


@pytest.mark.usefixtures("moving")
def test_the_guide_scrolls_to_a_section(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    page = window.page(DocumentationPage)
    assert isinstance(page, DocumentationPage)
    window.nav.setCurrentRow(window.pages.index(page))
    page.go_to("clean")
    qtbot.wait(50)
    bar = page.view.verticalScrollBar()
    page.view.go_to_section(2)
    assert bar.value() < page.view._top_of(2) - 22  # on its way
    qtbot.waitUntil(lambda: page.view.section_in_view() == 2, timeout=3000)


def test_turning_the_wheel_stops_the_movement(qtbot, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(motion, "enabled", lambda: True)
    area, content = QScrollArea(), QWidget()
    qtbot.addWidget(area)
    content.setFixedSize(100, 5000)
    area.setWidget(content)
    area.resize(200, 200)
    area.show()
    bar = area.verticalScrollBar()
    motion.scroll_to(bar, 4000)
    qtbot.waitUntil(lambda: bar.value() > 0, timeout=2000)
    bar.setValue(10)  # the reader takes over
    qtbot.wait(motion.SLIDE + 200)
    assert bar.value() == 10


def test_nothing_moves_when_animations_are_off(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    assert not motion.enabled()  # there is no screen in the tests
    window.nav.setCurrentRow(len(window.pages) - 1)
    assert not veils(window) and window.nav.pill() is None


def test_a_chart_is_drawn_only_when_it_can_be_seen(qtbot, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    drawn = []
    draw = FigureCanvasAgg.draw
    monkeypatch.setattr(FigureCanvasAgg, "draw", lambda self: (drawn.append(1), draw(self)))
    tabs, chart = PageTabs(), FigureWidget()
    qtbot.addWidget(tabs)
    tabs.add_view(QWidget(), "Table")
    tabs.add_view(chart, "Chart")
    tabs.resize(600, 500)
    tabs.show()
    chart.load(lambda: BABA(data=frame()).plot("histogram", "price"))
    qtbot.waitUntil(lambda: not chart_queue().busy, timeout=20000)
    qtbot.wait(50)
    assert not drawn  # its tab is not open
    tabs.setCurrentIndex(1)
    qtbot.waitUntil(lambda: len(drawn) == 1, timeout=5000)
    tabs.setCurrentIndex(0)
    tabs.resize(500, 450)
    tabs.resize(600, 500)
    tabs.setCurrentIndex(1)
    qtbot.wait(100)
    assert len(drawn) == 1  # it looks as before
    tabs.resize(500, 450)
    qtbot.waitUntil(lambda: len(drawn) == 2, timeout=5000)
