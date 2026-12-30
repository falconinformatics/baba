"""Short, quiet animations: a view fades into the next one instead of jumping.

They never delay anything: the new content is in place at once, and only a picture of the old
one fades out above it. Nothing moves when Windows is set to show no animations.
"""

from __future__ import annotations

import ctypes
import sys
import time
from collections.abc import Callable

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPaintEvent, QPixmap
from PySide6.QtWidgets import QScrollBar, QWidget

from baba.theme import TOKENS

#: Milliseconds: a view fades into the next one, a chart appears, something slides.
FADE, REVEAL, SLIDE = 170, 260, 240
#: A picture waits at most this long for what replaces it.
HOLD = 350
#: Between two frames.
FRAME = 16
_EASING = QEasingCurve(QEasingCurve.Type.OutCubic)
_SPI_GETCLIENTAREAANIMATION = 0x1042


def enabled() -> bool:
    """Whether to animate: only on a real screen, and not against the wish of the user."""
    if QGuiApplication.platformName() in ("offscreen", "minimal"):
        return False
    if sys.platform == "win32":
        wanted = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(
            _SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(wanted), 0
        )
        return bool(wanted.value)
    return True


class Run(QObject):
    """One animation: calls ``step`` with values along ``span``, fast at first, then slower.

    Time during which the program was busy with something else is not counted: the movement
    waits and then goes on, where an ordinary animation would jump to its end.
    """

    def __init__(
        self,
        owner: QWidget,
        span: tuple[float, float],
        duration: int,
        step: Callable[[float], None],
        done: Callable[[], None] | None,
    ) -> None:
        super().__init__(owner)
        self._span, self._duration, self._step, self._done = span, duration, step, done
        self._passed = 0.0
        self._last: float | None = None
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(FRAME)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def stop(self) -> None:
        """End it here, without ``done``."""
        self._timer.stop()
        self.deleteLater()

    def _tick(self) -> None:
        now = time.perf_counter() * 1000
        if self._last is not None:
            self._passed += min(now - self._last, 2 * FRAME)
        self._last = now
        share = _EASING.valueForProgress(min(1.0, self._passed / self._duration))
        start, end = self._span
        finished = self._passed >= self._duration
        if finished:
            self.stop()
        self._step(start + (end - start) * share)
        if finished and self._done is not None:
            self._done()


def animate(
    owner: QWidget,
    span: tuple[float, float],
    duration: int,
    step: Callable[[float], None],
    done: Callable[[], None] | None = None,
) -> Run:
    """Start a :class:`Run`; it belongs to ``owner`` and ends with it."""
    return Run(owner, span, duration, step, done)


class Veil(QWidget):
    """A picture (or a plain colour) above ``area`` that fades out and then goes away.

    Clicks go through to the content below, which is already the new one. With ``still`` the
    content is painted once, when the fading starts: painting a page full of tables and charts
    for every frame would make the movement stutter.
    """

    def __init__(
        self,
        area: QWidget,
        picture: QPixmap | QColor,
        duration: int,
        rect: QRect | None = None,
        still: bool = False,
    ) -> None:
        super().__init__(area)
        self._picture, self._duration, self._still = picture, duration, still
        self._below: QPixmap | None = None
        self._opacity, self.fading = 1.0, False
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        if still:  # nothing below needs to be painted while this picture covers it
            self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setGeometry(rect if rect is not None else area.rect())
        self._size = area.size()
        self.show()
        self.raise_()

    def fade_after(self, wait: int) -> None:
        """Start to fade out in ``wait`` milliseconds, unless it is gone by then."""
        timer = QTimer(self)  # singleShot() takes no owner before Qt for Python 6.7
        timer.setSingleShot(True)
        timer.timeout.connect(self.fade)
        timer.start(wait)

    def fade(self) -> None:
        """Start to fade out (once)."""
        area = self.parentWidget()
        if self.fading or area is None:
            return
        self.fading = True
        if self._still:
            self.hide()
            self._below = look_of(area)
            self.show()
        animate(self, (1.0, 0.0), self._duration, self._set_opacity, self.remove)

    def remove(self) -> None:
        self.hide()
        self.setParent(None)
        self.deleteLater()

    def _set_opacity(self, value: float) -> None:
        self._opacity = value
        area = self.parentWidget()
        if area is not None and area.size() != self._size:
            self.hide()  # the window was resized: the picture no longer fits
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        if self._below is not None:
            painter.drawPixmap(0, 0, self._below)
        painter.setOpacity(self._opacity)
        if isinstance(self._picture, QPixmap):
            painter.drawPixmap(0, 0, self._picture)
        else:
            painter.fillRect(self.rect(), self._picture)
        painter.end()


def look_of(area: QWidget) -> QPixmap:
    """What is on the screen where ``area`` is, with the background of the window."""
    window = area.window()
    return window.grab(QRect(area.mapTo(window, QPoint(0, 0)), area.size()))


def on_background(picture: QPixmap) -> QPixmap:
    """``picture`` of a transparent widget as it looks on a page."""
    whole = QPixmap(picture.size())
    whole.setDevicePixelRatio(picture.devicePixelRatio())
    whole.fill(QColor(TOKENS["bg_app"]))
    painter = QPainter(whole)
    painter.drawPixmap(0, 0, picture)
    painter.end()
    return whole


def _clear(area: QWidget) -> None:
    for old in area.findChildren(Veil, options=Qt.FindChildOption.FindDirectChildrenOnly):
        old.remove()


def fade_from(area: QWidget, picture: QPixmap) -> None:
    """Let ``picture``, how ``area`` looked before, fade out above what it shows now."""
    _clear(area)
    veil = Veil(area, picture, FADE, still=True)
    # a moment later every part of the new content has its place and size
    veil.fade_after(FRAME)


def crossfade(area: QWidget, change: Callable[[], None]) -> None:
    """Run ``change`` and fade from how ``area`` looked before to how it looks after."""
    picture = look_of(area) if enabled() and area.isVisible() else None
    change()
    if picture is not None:
        fade_from(area, picture)


def hold(area: QWidget, rect: QRect) -> Veil | None:
    """Keep the look of a part of ``area`` while it is rebuilt; call ``fade`` when it is."""
    if not enabled() or not area.isVisible():
        return None
    picture = area.grab(rect)
    _clear(area)
    veil = Veil(area, picture, FADE, rect)
    veil.fade_after(HOLD)
    return veil


def reveal(area: QWidget, rect: QRect, color: str) -> Veil | None:
    """Cover a part of ``area`` with ``color``; call ``fade`` once it has been painted."""
    if not enabled() or not area.isVisible():
        return None
    _clear(area)
    return Veil(area, QColor(color), REVEAL, rect)


def scroll_to(bar: QScrollBar, value: int) -> None:
    """Move a scroll bar smoothly; turning the wheel meanwhile takes over."""
    value = max(bar.minimum(), min(bar.maximum(), value))
    if not enabled() or not bar.isVisible():
        bar.setValue(value)
        return
    expected = [bar.value()]
    run: list[Run] = []

    def step(position: float) -> None:
        if bar.value() != expected[0]:
            run[0].stop()
            return
        bar.setValue(round(position))
        expected[0] = bar.value()

    run.append(animate(bar, (bar.value(), value), SLIDE + 80, step))
