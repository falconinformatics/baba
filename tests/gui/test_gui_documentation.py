"""The Documentation page: its guide is complete, its links work and it names real controls."""

from __future__ import annotations

import re
from collections.abc import Iterator

import pytest

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6")

import pandas as pd
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QComboBox,
    QDialog,
    QLabel,
    QTableWidget,
    QTabWidget,
    QWidget,
)

from baba import BABA
from baba.cleaning import available_operations
from baba.gui.guide import BY_KEY, GROUPS, TOPICS, Topic
from baba.gui.pages import PAGE_CLASSES, CleaningPage, DocumentationPage
from baba.gui.pages.cleaning import AddOperationDialog
from baba.gui.pages.documentation import OUTLINE_FROM, marked
from baba.gui.pages.validation import RuleDialog
from baba.gui.widgets import chart_queue
from baba.gui.widgets.article import Text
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


def guide(window: MainWindow) -> DocumentationPage:
    page = window.page(DocumentationPage)
    assert isinstance(page, DocumentationPage)
    window.nav.setCurrentRow(window.pages.index(page))
    return page


def texts_on(page: DocumentationPage) -> str:
    content = page.view.widget()
    assert content is not None
    return "\n".join(label.text() for label in content.findChildren(QLabel))


def link(page: DocumentationPage, address: str) -> None:
    """Click a link in a text of the topic on display."""
    content = page.view.widget()
    assert content is not None
    content.findChildren(Text)[0].linkActivated.emit(address)


def texts_of(topic: Topic) -> str:
    parts = [topic.intro]
    for t in topic.tasks:
        parts += [t.intro, *t.steps, *t.points, t.note, *(f"{a}\n{b}" for a, b in t.terms)]
        parts += [text for _page, _name, text in t.tiles]
    return "\n".join(parts)


def test_every_link_and_page_in_the_guide_exists() -> None:
    names = {cls.__name__ for cls in PAGE_CLASSES}
    assert len(BY_KEY) == len(TOPICS)
    for topic in TOPICS:
        text = texts_of(topic)
        assert set(re.findall(r"\{(\w+)\}", text)) <= names, topic.key
        assert set(re.findall(r"\[\[(.+?)\]\]", text)) <= set(BY_KEY), topic.key
        assert set(topic.related) <= set(BY_KEY) - {topic.key}, topic.key
        assert not topic.page or topic.page in names
        assert topic.intro and topic.tasks
        assert {page for task in topic.tasks for page, _name, _text in task.tiles} <= names
    assert list(GROUPS) == list(dict.fromkeys(topic.group for topic in TOPICS))
    assert {page for page, _about in GROUPS.values()} <= names


def test_the_guide_covers_every_working_page() -> None:
    covered = {topic.page for topic in TOPICS}
    for cls in PAGE_CLASSES:
        if cls.__name__ not in ("AboutPage", "DocumentationPage"):
            assert cls.__name__ in covered, cls.__name__


def test_the_guide_names_controls_as_they_are_called(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    """A renamed button must be renamed in the guide as well."""
    frame = pd.DataFrame({"a": [1, 2, None, 4], "b": ["x", " y", "x", "z"]})
    window.state.set_engine(BABA(data=frame))
    cleaning = window.page(CleaningPage)
    window.nav.setCurrentRow(window.pages.index(cleaning))
    qtbot.waitUntil(lambda: len(cleaning.plan) > 0, timeout=30000)  # type: ignore[attr-defined]
    for row in range(window.nav.count()):  # the lists of a page are filled when it is shown
        window.nav.setCurrentRow(row)
        qtbot.waitUntil(lambda: not window.state.tasks.busy, timeout=30000)
    operation = cleaning.plan.operations[0]  # type: ignore[attr-defined]
    dialogs: list[QDialog] = [
        AddOperationDialog(window.state, window),
        AddOperationDialog(window.state, window, operation),
        RuleDialog(window.state, None, window),
    ]
    shown = {spec.label for spec in available_operations().values()}
    shown |= {"Copy chart", "Save chart as…", "Copy selected rows with column names"}  # menus
    shown |= {"Add rules", "Your own formula"}
    for root in (window, *dialogs):
        for widget in root.findChildren(QWidget):
            if isinstance(widget, (QAbstractButton, QLabel)):
                shown.add(widget.text())
            elif isinstance(widget, QComboBox):
                shown |= {widget.itemText(i) for i in range(widget.count())}
            elif isinstance(widget, QTabWidget):
                shown |= {widget.tabText(i) for i in range(widget.count())}
            elif isinstance(widget, QTableWidget):
                heads = (widget.horizontalHeaderItem(i) for i in range(widget.columnCount()))
                shown |= {head.text() for head in heads if head is not None}
    for topic in TOPICS:
        for name in re.findall(r"\*\*(.+?)\*\*", texts_of(topic)):
            assert name in shown, f"{topic.key}: {name}"


def test_marks_become_markup_and_text_stays_text() -> None:
    assert "&lt;b&gt;" in marked("<b>") and "<b>" not in marked("<b>")
    assert 'href="topic:clean"' in marked("[[clean]]") and "Clean your data" in marked("[[clean]]")
    assert 'href="page:HomePage"' in marked("{HomePage}") and "Import" in marked("{HomePage}")


def test_topics_can_be_read_one_after_the_other(window: MainWindow) -> None:
    page = guide(window)
    assert page.topic is TOPICS[0] and page.previous_button is None
    for topic in TOPICS[1:]:
        assert page.following_button is not None
        assert page.following_button.title.text() == topic.title
        page.following_button.click()
        assert page.topic is topic and page.contents.current() == topic.key
        shown = texts_on(page)
        assert topic.title in shown and topic.tasks[-1].title in shown
        assert "**" not in shown and "[[" not in shown and "{HomePage}" not in shown
    assert page.following_button is None and page.previous_button is not None
    page.previous_button.click()
    assert page.topic is TOPICS[-2]


def test_no_text_of_the_guide_is_cut_off(window: MainWindow) -> None:
    """Every topic fits the width of the page, and every text has the height it needs."""
    page = guide(window)
    app = QApplication.instance()
    assert app is not None
    for width in (1280, 1700):
        window.resize(width, 820)
        for topic in TOPICS:
            page.show_topic(topic.key)
            app.processEvents()
            content = page.view.widget()
            assert content is not None
            assert content.width() <= page.view.viewport().width(), topic.key
            for text in content.findChildren(QLabel):
                if text.wordWrap():
                    assert text.height() >= text.heightForWidth(text.width()), topic.key


def test_the_outline_leads_to_the_sections(window: MainWindow) -> None:
    page = guide(window)
    window.resize(1600, 820)
    page.show_topic("clean")
    app = QApplication.instance()
    assert app is not None
    app.processEvents()
    titles = [task.title for task in BY_KEY["clean"].tasks]
    assert [jump.label.text() for jump in page.jumps] == [*titles, "See also"]
    assert page.width() >= OUTLINE_FROM and page.outline.isVisible()
    for i in (2, 0, len(titles)):
        page.jumps[i].click()
        assert [jump.isChecked() for jump in page.jumps].index(True) == i
        assert sum(jump.isChecked() for jump in page.jumps) == 1
    window.resize(1000, 820)  # on a narrow window the text needs the room
    app.processEvents()
    assert not page.outline.isVisible()


def test_the_search_looks_through_the_whole_text(window: MainWindow) -> None:
    page = guide(window)
    page.contents.search.setText("semicolon")  # in the text of topics, in no title
    assert "csv-options" in page.contents.visible() and "export" not in page.contents.visible()
    page._open_first()
    assert page.topic.key == page.contents.visible()[0]
    page.contents.search.setText("qwertz")
    assert page.contents.visible() == [] and not page.no_match.isHidden()
    link(page, "topic:clean")  # a link leaves the search
    assert page.topic.key == "clean" and page.no_match.isHidden()
    assert page.contents.search.text() == ""


def test_the_guide_opens_the_page_it_describes(qtbot, window: MainWindow) -> None:  # type: ignore[no-untyped-def]
    page = guide(window)
    page.go_to("clean")
    assert page.open_button is not None
    assert not page.open_button.isEnabled()  # there is no data to clean yet
    link(page, "page:CleaningPage")
    assert window.stack.currentWidget() is page and window.notice.message
    window.state.set_engine(BABA(data=pd.DataFrame({"a": [1, 2]})))
    app = QApplication.instance()
    assert app is not None
    app.processEvents()
    assert page.open_button.isEnabled() and page.open_button.text() == "Open Cleaning"
    page.open_button.click()
    assert isinstance(window.stack.currentWidget(), CleaningPage)
