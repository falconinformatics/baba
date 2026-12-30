"""Chart canvas: hover values, clickable marks, background drawing and 3-D interaction."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QHideEvent, QPaintEvent, QWheelEvent
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from baba.eda._hover import hit, is_clickable
from baba.gui.widgets import motion
from baba.gui.workers import Worker, start_worker
from baba.theme import TOKENS

HINT_3D = "Drag to rotate, scroll to zoom, point at a mark for its values."
ZOOM_RANGE = (0.5, 4.0)
#: Below this ratio of width to height a 3-D chart is drawn smaller, so that the name of its
#: vertical axis, which stands beside the box, is not cut off.
ROOM_FOR_3D = 1.25


class _Canvas(FigureCanvasQTAgg):
    """A canvas that draws its chart when it is painted, and only if something has changed.

    Matplotlib draws after every change of size, also of charts on views that are not open;
    drawing takes a tenth of a second or more and holds up the whole window. The mouse wheel is
    left to the page unless the chart is 3-D.
    """

    _outdated = True
    _drawn_size: tuple[float, float] | None = None

    def _size(self) -> tuple[float, float]:
        width, height = self.figure.bbox.size
        return float(width), float(height)

    def draw_idle(self) -> None:
        if not getattr(self, "_in_resize_event", False):  # a new size is noticed below
            self._outdated = True
        self.update()

    def draw(self) -> None:
        super().draw()
        self._outdated, self._drawn_size = False, self._size()

    def paintEvent(self, event: QPaintEvent) -> None:
        if self._outdated or self._drawn_size != self._size():
            self._outdated = False
            super().draw_idle()  # carried out by the next line
        super().paintEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if any(ax.name == "3d" for ax in self.figure.axes):
            super().wheelEvent(event)
        else:
            event.ignore()


class ChartQueue(QObject):
    """Builds charts in the background, one after the other.

    Only the newest request of a :class:`FigureWidget` is kept, so moving quickly through a
    list of columns never piles up work. Separate from the page tasks: a chart that is being
    drawn does not disable the navigation.
    """

    def __init__(self) -> None:
        super().__init__()
        self._waiting: deque[tuple[FigureWidget, int, Callable[[], Figure]]] = deque()
        self._worker: Worker | None = None

    @property
    def busy(self) -> bool:
        return self._worker is not None or bool(self._waiting)

    def add(self, widget: FigureWidget, token: int, func: Callable[[], Figure]) -> None:
        self._waiting = deque(job for job in self._waiting if job[0] is not widget)
        self._waiting.append((widget, token, func))
        if self._worker is None:
            self._next()

    def _next(self) -> None:
        self._worker = None
        while self._waiting and not isValid(self._waiting[0][0]):
            self._waiting.popleft()  # its page was closed meanwhile
        if not self._waiting:
            return
        widget, token, func = self._waiting.popleft()
        worker = Worker(lambda: (token, func()))
        worker.signals.finished.connect(widget._built)
        worker.signals.failed.connect(widget._build_failed)
        worker.signals.done.connect(self._next)
        self._worker = worker
        start_worker(worker)


_queue: ChartQueue | None = None


def chart_queue() -> ChartQueue:
    global _queue  # noqa: PLW0603  (one queue per process, created with the first chart)
    if _queue is None:
        _queue = ChartQueue()
    return _queue


class FigureWidget(QWidget):
    """Hosts one matplotlib Figure and can swap it.

    Charts whose marks carry texts (see :mod:`baba.eda._hover`) show them under the mouse;
    a click on a mark with a key emits :attr:`mark_clicked`.
    """

    mark_clicked = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("chartCard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(10, 10, 10, 10)
        self._canvas: FigureCanvasQTAgg | None = None
        self._veil: motion.Veil | None = None
        self._token = 0
        self._zoom = 1.0
        self._views: list[tuple[float, float, float]] = []
        self._pressed: tuple[float, float] | None = None
        self.setMinimumHeight(260)
        self.placeholder = QLabel()
        self.placeholder.setObjectName("hint")
        self.placeholder.setTextFormat(Qt.TextFormat.PlainText)
        self.placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.placeholder.setWordWrap(True)
        self.placeholder.hide()
        self._layout.addWidget(self.placeholder, 1)
        self.view_bar = QWidget()
        bar = QHBoxLayout(self.view_bar)
        bar.setContentsMargins(0, 0, 0, 0)
        self.reset_button = QPushButton("Reset view")
        self.reset_button.setToolTip(HINT_3D)
        self.reset_button.clicked.connect(self.reset_view)
        bar.addStretch(1)
        bar.addWidget(self.reset_button)
        self.view_bar.hide()
        self._layout.addWidget(self.view_bar)
        self.tip = QLabel(self)
        self.tip.setObjectName("chartTip")
        self.tip.setTextFormat(Qt.TextFormat.PlainText)
        self.tip.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.tip.hide()

    # -- content ------------------------------------------------------------
    def _drop_canvas(self) -> None:
        self.tip.hide()
        self.view_bar.hide()
        self.placeholder.hide()
        if self._canvas is not None:
            self._layout.removeWidget(self._canvas)
            # hidden at once: deleteLater alone leaves the old chart painted until the
            # event loop gets to it, so two charts could show on top of each other
            self._canvas.hide()
            self._canvas.deleteLater()
            self._canvas = None

    @property
    def figure(self) -> Figure | None:
        return self._canvas.figure if self._canvas is not None else None

    def set_figure(self, figure: Figure) -> None:
        self._token += 1  # a chart still being built in the background is out of date now
        self._show_figure(figure)

    def _inner(self) -> QRect:
        return self.rect().adjusted(6, 6, -6, -6)  # the rounded border stays

    def _appear(self, _event: object = None) -> None:
        """The new chart is painted: what covers it fades out."""
        veil, self._veil = self._veil, None
        if veil is not None and isValid(veil):
            veil.fade()

    def _show_figure(self, figure: Figure) -> None:
        self._drop_canvas()
        if self._veil is None or not isValid(self._veil) or self._veil.fading:
            self._veil = motion.reveal(self, self._inner(), TOKENS["bg_surface"])
        canvas = _Canvas(figure)
        self._canvas = canvas
        canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._layout.insertWidget(0, canvas, 1)
        canvas.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        canvas.customContextMenuRequested.connect(self._menu)
        canvas.mpl_connect("motion_notify_event", self._hover)
        canvas.mpl_connect("axes_leave_event", lambda _e: self.tip.hide())
        canvas.mpl_connect("figure_leave_event", lambda _e: self.tip.hide())
        canvas.mpl_connect("draw_event", self._appear)
        canvas.mpl_connect("button_press_event", self._press)
        canvas.mpl_connect("button_release_event", self._release)
        spatial: list[Any] = [ax for ax in figure.axes if ax.name == "3d"]
        if spatial:
            self._zoom = 1.0
            self._views = [(ax.elev, ax.azim, ax.roll) for ax in spatial]
            for ax in spatial:
                # the right button opens the menu, the wheel zooms
                ax.mouse_init(rotate_btn=1, pan_btn=[], zoom_btn=[])
            canvas.mpl_connect("scroll_event", self._scroll)
            canvas.mpl_connect("resize_event", lambda _e: self._apply_zoom())
            self._apply_zoom()
            self.view_bar.show()
        canvas.draw_idle()

    def load(self, func: Callable[[], Figure]) -> None:
        """Build the chart with ``func`` in the background and show it when it is ready.

        A newer call replaces an older one, whichever finishes first."""
        self._token += 1
        if self._canvas is not None:  # the old chart stays in view until the new one is ready
            self._veil = motion.hold(self, self._inner())
        self._drop_canvas()
        self.placeholder.setText("Drawing the chart…")
        self.placeholder.show()
        chart_queue().add(self, self._token, func)

    def _built(self, result: Any) -> None:
        token, figure = result
        if token == self._token:
            self._show_figure(figure)

    def _build_failed(self, message: str) -> None:
        if self._canvas is None:
            self.show_text(message)

    def show_text(self, text: str) -> None:
        """Show a message instead of a chart."""
        self._token += 1
        self._drop_canvas()
        self._appear()
        self.placeholder.setText(text)
        self.placeholder.show()

    def clear(self) -> None:
        self._token += 1
        self._drop_canvas()

    def hideEvent(self, event: QHideEvent) -> None:
        self.tip.hide()
        super().hideEvent(event)

    # -- mouse --------------------------------------------------------------
    def _hover(self, event: Any) -> None:
        if self._canvas is None or event.button is not None:
            self.tip.hide()
            return
        found = hit(self._canvas.figure, event)
        if found is None:
            self.tip.hide()
            self._canvas.unsetCursor()
            return
        self.tip.setText(found.text)
        self.tip.adjustSize()
        ratio = self._canvas.device_pixel_ratio
        x = found.x / ratio + self._canvas.x()
        y = self._canvas.height() - found.y / ratio + self._canvas.y()
        left = x + 12 if x + 12 + self.tip.width() < self.width() else x - 12 - self.tip.width()
        top = y - 10 - self.tip.height()
        self.tip.move(round(max(2, left)), round(top if top > 2 else y + 14))
        self.tip.show()
        self.tip.raise_()
        if found.key is not None:
            self._canvas.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self._canvas.unsetCursor()

    def _press(self, event: Any) -> None:
        self._pressed = (event.x, event.y) if event.button == 1 else None

    def _release(self, event: Any) -> None:
        start, self._pressed = self._pressed, None
        if start is None or self._canvas is None:
            return
        if abs(event.x - start[0]) + abs(event.y - start[1]) > 6 or not is_clickable(
            self._canvas.figure
        ):
            return
        found = hit(self._canvas.figure, event)
        if found is not None and found.key is not None:
            # after this event handler: the receiver may replace the chart being clicked
            QTimer.singleShot(0, self, lambda key=found.key: self.mark_clicked.emit(key))

    def _scroll(self, event: Any) -> None:
        self.zoom_by(1.12**event.step)

    def zoom_by(self, factor: float) -> None:
        """Zoom a 3-D chart in (``factor`` > 1) or out."""
        self._zoom = min(max(self._zoom * factor, ZOOM_RANGE[0]), ZOOM_RANGE[1])
        self._apply_zoom()

    def _apply_zoom(self) -> None:
        if self._canvas is None:
            return
        width, height = self._canvas.width(), max(self._canvas.height(), 1)
        zoom = self._zoom * min(max(width / height / ROOM_FOR_3D, 0.5), 1.0)
        self._each_3d(lambda ax, _view: ax.set_box_aspect(None, zoom=zoom))

    def reset_view(self) -> None:
        self._zoom = 1.0

        self._apply_zoom()
        self._each_3d(lambda ax, view: ax.view_init(elev=view[0], azim=view[1], roll=view[2]))

    def _each_3d(self, action: Callable[[Any, tuple[float, float, float]], None]) -> None:
        if self._canvas is None:
            return
        spatial = [ax for ax in self._canvas.figure.axes if ax.name == "3d"]
        for ax, view in zip(spatial, self._views, strict=True):
            action(ax, view)
        self.tip.hide()
        self._canvas.draw_idle()

    # -- copy and save --------------------------------------------------------
    def _menu(self, position: QPoint) -> None:
        if self._canvas is None:
            return
        menu = QMenu(self)
        copy, save = QAction("Copy chart", menu), QAction("Save chart as…", menu)
        copy.triggered.connect(self.copy_chart)
        save.triggered.connect(self.save_chart)
        menu.addActions([copy, save])
        menu.exec(self._canvas.mapToGlobal(position))

    def copy_chart(self) -> None:
        if self._canvas is not None:
            QApplication.clipboard().setPixmap(self._canvas.grab())

    def save_chart(self) -> None:
        if self._canvas is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save chart", str(Path.home() / "chart.png"), "PNG image (*.png);;SVG (*.svg)"
        )
        if not path:
            return
        target = Path(path)
        if target.suffix.lower() not in (".png", ".svg"):
            target = target.with_name(target.name + ".png")
        try:
            self._canvas.figure.savefig(target, dpi=200, facecolor="white")
        except OSError as exc:
            box = QMessageBox(QMessageBox.Icon.Warning, "Save chart", "", parent=self)
            box.setTextFormat(Qt.TextFormat.PlainText)
            box.setText(f"The chart could not be saved: {exc.strerror or type(exc).__name__}.")
            box.exec()
        finally:
            self._canvas.draw_idle()  # savefig drew at another resolution
