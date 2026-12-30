"""Short messages and task progress in a small box over the page, so no strip of the window
is reserved for them."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QWidget

from baba.gui.widgets.motion import SLIDE, animate, enabled

#: How long a message stays, in milliseconds.
MESSAGE_TIME = 6000
#: A task shorter than this (milliseconds) shows no progress: it would only flicker.
BUSY_DELAY = 250
#: Distance from the top right corner of the page area.
MARGIN_TOP, MARGIN_RIGHT = 14, 28


class Notice(QFrame):
    """Lies over the top right corner of ``area``, where pages have no controls, and lets every
    click through to the page below."""

    def __init__(self, area: QWidget) -> None:
        super().__init__(area)
        self.setObjectName("notice")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 7, 12, 7)
        layout.setSpacing(10)
        self.label = QLabel()
        self.label.setObjectName("noticeText")
        self.label.setTextFormat(Qt.TextFormat.PlainText)  # file names are never markup
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setFixedWidth(90)
        self.progress.setTextVisible(False)
        layout.addWidget(self.label)
        layout.addWidget(self.progress)
        self._message, self._task = "", ""
        self._expired = QTimer(self, singleShot=True, interval=MESSAGE_TIME)
        self._expired.timeout.connect(lambda: self.show_message(""))
        self._slow = QTimer(self, singleShot=True, interval=BUSY_DELAY)
        self._slow.timeout.connect(self._update)
        self.hide()
        area.installEventFilter(self)

    @property
    def message(self) -> str:
        """The message on display (empty when there is none)."""
        return self._message

    def show_message(self, text: str) -> None:
        self._message = text
        if text:
            self._expired.start()
        self._update()

    def set_task(self, label: str) -> None:
        """Name of the running task; empty when it has finished."""
        self._task = label
        if label:
            self._slow.start()
        else:
            self._slow.stop()
            self._update()

    def _update(self) -> None:
        working = bool(self._task) and not self._slow.isActive()
        text = f"{self._task}…" if working else self._message
        self.progress.setVisible(working)
        appears = bool(text) and self.isHidden()
        self.label.setText(text)
        self.setVisible(bool(text))
        self._place()
        if appears and enabled():
            home = self.pos()
            away = home.y() + self.height()

            def step(left: float) -> None:
                self.move(self.x(), home.y() - round(left))  # it may be placed anew meanwhile

            animate(self, (away, 0), SLIDE, step)

    def _place(self) -> None:
        area = self.parentWidget()
        if self.isHidden() or area is None:
            return
        room = max(120, area.width() - 2 * MARGIN_RIGHT)
        self.label.setWordWrap(False)
        self.adjustSize()
        if self.width() > room:  # a long path: over several lines
            self.label.setWordWrap(True)
            self.resize(room, self.heightForWidth(room))
        self.move(area.width() - self.width() - MARGIN_RIGHT, MARGIN_TOP)
        self.raise_()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Resize:
            self._place()
        return super().eventFilter(watched, event)
