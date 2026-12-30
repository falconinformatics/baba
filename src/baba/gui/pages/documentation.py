"""Documentation: the user guide, with a contents list, a search and one article per topic."""

from __future__ import annotations

import re
from html import escape
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QResizeEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from baba._brand import LOGO_SVG
from baba.gui.guide import BY_KEY, GROUPS, TOPICS, Task, Topic
from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets import article, hint_label
from baba.gui.widgets.article import CardButton, IconTile, Jump, Text
from baba.gui.widgets.brand import svg_pixmap
from baba.gui.widgets.forms import OperationList
from baba.gui.widgets.motion import crossfade, scroll_to
from baba.theme import TOKENS

#: Lines longer than this (logical pixels) are tiring to read.
READING_WIDTH = 780
CONTENTS_WIDTH, OUTLINE_WIDTH = 296, 204
#: On a page narrower than this the contents list is slimmer, and the banner has no logo.
SLIM_BELOW, SLIM_CONTENTS_WIDTH = 860, 216
LOGO_FROM = 560
#: Characters; a button with a longer text would not fit beside the icon on a small window.
LONG_BUTTON = 25
#: Below this page width the outline of the topic gives its room to the text.
OUTLINE_FROM = 1080
#: Size of a page icon within the text.
ICON_SIZE = 14
#: A section counts as being read when its heading is at most this far below the top.
READING_LINE = 90
_MARK = re.compile(
    r"\*\*(?P<control>.+?)\*\*|`(?P<code>[^`]+)`|\{(?P<page>\w+)\}|\[\[(?P<topic>.+?)\]\]"
)


def page_classes() -> dict[str, type[Page]]:
    """Every page of the application by its class name."""
    return {cls.__name__: cls for cls in Page.__subclasses__()}


def page_name(name: str) -> str:
    """What a page is called in the sidebar."""
    cls = page_classes()[name]
    return cls.nav_title or cls.title


def page_icon(name: str) -> str:
    return page_classes()[name].nav_icon


def marked(text: str) -> str:
    """The marks of :mod:`baba.gui.guide` as markup; everything else is shown literally."""
    link = f'style="color:{TOKENS["link"]};text-decoration:none"'

    def markup(found: re.Match[str]) -> str:
        if control := found["control"]:
            return f'<span style="font-weight:600">{escape(control)}</span>'
        if code := found["code"]:
            return f'<span style="background-color:{TOKENS["bg_header"]}">`{escape(code)}`</span>'
        if page := found["page"]:
            icon = (
                f'<img src="{article.icon_uri(page_icon(page), ICON_SIZE, "link")}" '
                f'width="{ICON_SIZE}" height="{ICON_SIZE}" style="vertical-align:middle">'
            )
            return f'{icon}&nbsp;<a href="page:{page}" {link}>{escape(page_name(page))}</a>'
        key = found["topic"]
        return f'<a href="topic:{key}" {link}>{escape(BY_KEY[key].title)}</a>'

    parts, position = [], 0
    for found in _MARK.finditer(text):
        parts += [escape(text[position : found.start()]), markup(found)]
        position = found.end()
    return "".join([*parts, escape(text[position:])])


def topic_icon(topic: Topic) -> str:
    return page_icon(topic.page or GROUPS[topic.group][0])


#: Space to the left and right of the text, where there is room for it.
WIDE_MARGIN = 36


class ArticleView(QScrollArea):
    """One topic in lines of a comfortable length."""

    def __init__(self, page: DocumentationPage) -> None:
        super().__init__()
        self.setObjectName("guideScroll")
        self.setAccessibleName("Guide")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self._page = page
        #: The headings of the sections, in order.
        self.headings: list[QLabel] = []
        self.logo: QLabel | None = None
        self._column: QWidget | None = None
        self._outer: QHBoxLayout | None = None

    def show_topic(self, topic: Topic) -> None:
        self.headings, self.logo = [], None
        column = QWidget()
        column.setObjectName("guideColumn")
        column.setMaximumWidth(READING_WIDTH)
        body = QVBoxLayout(column)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        first = topic is TOPICS[0]
        body.addWidget(self._hero(topic) if first else self._header(topic))
        for task in topic.tasks:
            self._section(body, task)
        if first:
            self._heading(body, "Browse the guide")
            body.addWidget(article.CardGrid([self._group_card(group) for group in GROUPS]))
        elif topic.related:
            self._heading(body, "See also")
            body.addWidget(article.CardGrid([self._topic_card(key) for key in topic.related]))
        body.addSpacing(30)
        rule = QFrame()
        rule.setObjectName("guideRule")
        rule.setFixedHeight(1)
        body.addWidget(rule)
        body.addSpacing(18)
        body.addLayout(self._page.step_cards())
        body.addStretch(1)
        content = QWidget()
        content.setObjectName("guidePaper")
        outer = QHBoxLayout(content)
        outer.addWidget(column, 1)
        outer.addStretch(0)
        self._column, self._outer = column, outer
        for text in column.findChildren(Text):
            text.linkActivated.connect(self._page.follow)
        old = self.takeWidget()
        if old is not None:
            old.deleteLater()  # not at once: the click that led here may come from within it
        self.setWidget(content)
        self._fit_margins()
        self.verticalScrollBar().setValue(0)

    def _fit_margins(self) -> None:
        """Narrow margins where a button or a word would not fit beside the wide ones."""
        if self._column is None or self._outer is None:
            return
        for widget in (self._column, *self._column.findChildren(QPushButton)):
            widget.ensurePolished()  # the style decides how wide a button is
        needed = self._column.minimumSizeHint().width()
        side = WIDE_MARGIN if needed + 2 * WIDE_MARGIN <= self.viewport().width() else 14
        self._outer.setContentsMargins(side, 30, side, 30)

    # -- parts -----------------------------------------------------------------
    def _hero(self, topic: Topic) -> QFrame:
        frame = QFrame()
        frame.setObjectName("guideHero")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(30, 26, 34, 28)
        layout.setSpacing(26)
        words = QVBoxLayout()
        words.setSpacing(0)
        above = QLabel("User guide")
        above.setObjectName("guideHeroAbove")
        title = Text(escape(topic.title), "guideHeroTitle", 108)
        start = BY_KEY["first-session"]
        button = QPushButton("Take the first tour  \u203a")
        button.setObjectName("guideHeroButton")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolTip(start.title)
        button.clicked.connect(lambda: self._page.go_to(start.key))
        words.addWidget(above)
        words.addSpacing(4)
        words.addWidget(title)
        words.addSpacing(8)
        words.addWidget(Text(marked(topic.intro), "guideHeroText"))
        words.addSpacing(18)
        words.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addLayout(words, 1)
        self.logo = logo = QLabel()
        logo.setPixmap(svg_pixmap(LOGO_SVG, 150, self.devicePixelRatioF(), TOKENS["bg_surface"]))
        logo.setAccessibleName("Baba")
        logo.setVisible(self.width() >= LOGO_FROM)
        layout.addWidget(logo, 0, Qt.AlignmentFlag.AlignVCenter)
        return frame

    def _header(self, topic: Topic) -> QFrame:
        frame = QFrame()
        frame.setObjectName("guideHeader")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(24, 22, 26, 24)
        layout.setSpacing(20)
        icon = IconTile(topic_icon(topic), 52, "primary", "text_on_primary")
        layout.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)
        words = QVBoxLayout()
        words.setSpacing(0)
        above = QLabel(topic.group)
        above.setObjectName("guideAbove")
        title = Text(escape(topic.title), "guideTitle", 108)
        words.addWidget(above)
        words.addWidget(title)
        words.addSpacing(6)
        words.addWidget(Text(marked(topic.intro), "guideLead"))
        if topic.page:
            words.addSpacing(14)
            words.addWidget(self._page.make_open_button(), 0, Qt.AlignmentFlag.AlignLeft)
        layout.addLayout(words, 1)
        return frame

    def _heading(self, body: QVBoxLayout, title: str) -> None:
        heading = QLabel(title)
        heading.setObjectName("guideHeading")
        heading.setTextFormat(Qt.TextFormat.PlainText)
        heading.setWordWrap(True)
        body.addSpacing(32)
        body.addWidget(heading)
        body.addSpacing(8)
        self.headings.append(heading)

    def _section(self, body: QVBoxLayout, task: Task) -> None:
        self._heading(body, task.title)
        parts: list[QWidget] = []
        if task.intro:
            parts.append(Text(marked(task.intro)))
        if task.tiles:
            tiles = [article.tile(page_icon(p), n, marked(t)) for p, n, t in task.tiles]
            parts.append(article.CardGrid(tiles))
        if task.steps:
            parts.append(article.steps([marked(line) for line in task.steps]))
        if task.points:
            parts.append(article.bullets([marked(line) for line in task.points]))
        if task.terms:
            parts.append(article.terms([(marked(a), marked(b)) for a, b in task.terms]))
        if task.note:
            parts.append(article.note(marked(task.note)))
        for i, part in enumerate(parts):
            if i:
                body.addSpacing(14)
            body.addWidget(part)

    def _group_card(self, group: str) -> QFrame:
        page, about = GROUPS[group]
        links = [marked(f"[[{t.key}]]") for t in TOPICS if t.group == group]
        return article.tile(page_icon(page), group, escape(about), links)

    def _topic_card(self, key: str) -> CardButton:
        card = CardButton()
        for label in (card.above, card.title):
            label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        card.set_text(BY_KEY[key].group, BY_KEY[key].title)
        card.clicked.connect(lambda: self._page.go_to(key))
        return card

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if self.logo is not None:
            self.logo.setVisible(self.width() >= LOGO_FROM)
        self._fit_margins()

    # -- sections ----------------------------------------------------------------
    def _top_of(self, index: int) -> int:
        heading, content = self.headings[index], self.widget()
        assert content is not None
        return heading.mapTo(content, heading.rect().topLeft()).y()

    def go_to_section(self, index: int) -> None:
        scroll_to(self.verticalScrollBar(), self._top_of(index) - 22)

    def section_in_view(self) -> int:
        """The section that is being read (the last one at the end of the topic)."""
        bar = self.verticalScrollBar()
        if bar.maximum() and bar.value() >= bar.maximum() - 2:
            return len(self.headings) - 1
        above = [
            i for i in range(len(self.headings)) if self._top_of(i) <= bar.value() + READING_LINE
        ]
        return above[-1] if above else 0


class DocumentationPage(Page):
    title = "Documentation"
    nav_icon = "nav-documentation.svg"
    subtitle = "How to use Baba, step by step."
    requires_data = False

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.topic: Topic = TOPICS[0]
        self.contents = OperationList(
            [(t.group, t.key, t.title, "") for t in TOPICS],
            find="Search the guide…",
            name="Topics of the guide",
            words={t.key: t.text() for t in TOPICS},
        )
        self.contents.list.setObjectName("guideContents")
        self.contents.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.contents.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.contents.chosen.connect(self.show_topic)
        self.contents.search.textChanged.connect(self._searched)
        self.contents.search.returnPressed.connect(self._open_first)
        self.no_match = hint_label()
        self.left = left = QWidget()
        left.setFixedWidth(CONTENTS_WIDTH)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(self.contents, 1)
        left_layout.addWidget(self.no_match)

        self.view = ArticleView(self)
        bar = self.view.verticalScrollBar()
        bar.valueChanged.connect(lambda _: self._mark_section())
        bar.rangeChanged.connect(lambda _low, _high: self._mark_section())
        self.outline = QWidget()
        self.outline.setFixedWidth(OUTLINE_WIDTH)
        outline_layout = QVBoxLayout(self.outline)
        outline_layout.setContentsMargins(16, 30, 14, 24)
        outline_layout.setSpacing(2)
        label = QLabel("On this page")
        label.setObjectName("guideOutlineTitle")
        self.jumps_box = QVBoxLayout()
        self.jumps_box.setSpacing(2)
        self.jumps: list[QPushButton] = []
        outline_layout.addWidget(label)
        outline_layout.addSpacing(6)
        outline_layout.addLayout(self.jumps_box)
        outline_layout.addStretch(1)
        self.paper = QFrame()
        self.paper.setObjectName("panel")
        paper = QHBoxLayout(self.paper)
        paper.setContentsMargins(1, 1, 1, 1)
        paper.setSpacing(0)
        paper.addWidget(self.view, 1)
        paper.addWidget(self.outline)
        body = QHBoxLayout()
        body.setSpacing(14)
        body.addWidget(left)
        body.addWidget(self.paper, 1)
        self.layout_.addLayout(body, 1)
        #: Of the topic on display: the button to its page, and the cards to its neighbours.
        self.open_button: QPushButton | None = None
        self.previous_button: CardButton | None = None
        self.following_button: CardButton | None = None
        state.dataset_loaded.connect(self._show_open_button)
        self.contents.choose(TOPICS[0].key)

    # -- topics ------------------------------------------------------------------
    def show_topic(self, key: str) -> None:
        self.topic = BY_KEY[key]
        crossfade(self.paper, self._rebuild)

    def _rebuild(self) -> None:
        self.open_button = None
        self.view.show_topic(self.topic)
        for old in self.jumps:
            self.jumps_box.removeWidget(old)
            old.hide()
            old.deleteLater()
        self.jumps = []
        for i, heading in enumerate(self.view.headings):
            jump = Jump(heading.text())
            jump.clicked.connect(lambda _=False, at=i: self.view.go_to_section(at))
            self.jumps_box.addWidget(jump)
            self.jumps.append(jump)
        self._mark_section()

    def step_cards(self) -> QHBoxLayout:
        """The topics before and after this one, at the end of the text."""
        place = TOPICS.index(self.topic)
        row = QHBoxLayout()
        row.setSpacing(12)
        cards: list[CardButton | None] = []
        for other, above in ((place - 1, "Previous"), (place + 1, "Next")):
            if not 0 <= other < len(TOPICS):
                cards.append(None)
                row.addStretch(1)
                continue
            card = CardButton(forward=above == "Next")
            card.set_text(above, TOPICS[other].title)
            card.clicked.connect(lambda _=False, key=TOPICS[other].key: self.go_to(key))
            row.addWidget(card, 1)
            cards.append(card)
        self.previous_button, self.following_button = cards
        return row

    def make_open_button(self) -> QPushButton:
        """A button to the page the topic is about."""
        name = self.topic.page
        text = f"Open {page_name(name)}"
        self.open_button = QPushButton(text if len(text) <= LONG_BUTTON else "Open the page")
        self.open_button.setAccessibleName(text)
        self.open_button.setObjectName("accent")
        self.open_button.clicked.connect(lambda: self._open_page(name))
        self._show_open_button()
        return self.open_button

    def _mark_section(self) -> None:
        if self.jumps:
            now = self.view.section_in_view()
            for i, jump in enumerate(self.jumps):
                jump.setChecked(i == now)

    def _show_open_button(self) -> None:
        """The button works once its page can be used."""
        name = self.topic.page
        if self.open_button is not None and name:
            usable = self.state.has_data or not page_classes()[name].requires_data
            token = "accent_text" if usable else "text_disabled"
            icon = article.icon_pixmap(page_icon(name), 16, token, self.devicePixelRatioF())
            self.open_button.setIcon(QIcon(icon))
            self.open_button.setEnabled(usable)
            self.open_button.setToolTip("" if usable else "Load a dataset first")

    def go_to(self, key: str) -> None:
        self.contents.search.clear()  # the topic is visible in the list
        self.contents.choose(key)

    def follow(self, address: str) -> None:
        """Open what a link in a text leads to."""
        kind, _, name = address.partition(":")
        if kind == "topic":
            self.go_to(name)
        elif kind == "page":
            self._open_page(name)

    def _open_page(self, name: str) -> None:
        if page_classes()[name].requires_data and not self.state.has_data:
            self.state.message.emit("Load a dataset first.")
        else:
            self.state.go(name)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.outline.setVisible(self.width() >= OUTLINE_FROM)
        slim = self.width() < SLIM_BELOW
        self.left.setFixedWidth(SLIM_CONTENTS_WIDTH if slim else CONTENTS_WIDTH)
        # At once: until the next round of events the text would keep the width from before.
        for owner in (self, self.paper):
            if (layout := owner.layout()) is not None:
                layout.activate()

    # -- search --------------------------------------------------------------------
    def _searched(self, _text: str) -> None:
        self.no_match.setText("" if self.contents.visible() else "Nothing found. Try another word.")

    def _open_first(self) -> None:
        if found := self.contents.visible():
            self.contents.choose(found[0])

    def open_target(self, target: dict[str, Any]) -> None:
        if target.get("topic") in BY_KEY:
            self.go_to(str(target["topic"]))
