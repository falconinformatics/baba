"""A taller window title bar for Windows, with native window behaviour kept.

The native Windows caption cannot be made taller with Qt styling, so on
Windows the main window draws its own title bar (:class:`TitleBar`) and
:class:`WindowsFrame` keeps the operating system's behaviour:

* the window keeps its native resize borders, Aero Snap, the minimise and
  maximise animations and the system menu (``WS_THICKFRAME``/``WS_CAPTION``);
* the native caption area is removed (``WM_NCCALCSIZE``), and a maximised
  window is kept inside the monitor's work area, so the taskbar stays visible;
* ``WM_NCHITTEST`` reports the resize edges and marks the custom title bar as
  the caption, so dragging, double-click to maximise/restore and snapping are
  handled by Windows itself.

Other platforms keep their native title bar.
"""

from __future__ import annotations

import ctypes
import sys
from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QEnterEvent, QMouseEvent, QPainter, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QWidget

from baba import theme

if TYPE_CHECKING:
    # ``WinDLL`` is intentionally absent from ctypes' non-Windows stubs. CDLL
    # exposes the interface used below, so it is the portable type-checking view.
    from ctypes import CDLL as _WindowsDLL

    from PySide6.QtCore import QEvent
elif sys.platform == "win32":
    from ctypes import WinDLL as _WindowsDLL
else:
    # Keep importing this module safe on Linux and macOS. WindowsFrame is only
    # constructed when native_frame_supported() confirms the Windows Qt platform.
    from ctypes import CDLL as _WindowsDLL

#: Size of the application icon in the title bar, and its gap to the title text.
TITLE_BAR_ICON = 28
TITLE_BAR_ICON_GAP = 6
#: Height of the custom title bar in device-independent pixels.
TITLE_BAR_HEIGHT = 44
_BUTTON_WIDTH = 46


class TitleButton(QAbstractButton):
    """Minimise, maximise/restore or close: a flat button with a drawn glyph."""

    def __init__(self, kind: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.kind = kind
        self.restored_glyph = False
        self._hover = False
        self.setObjectName(f"titleButton_{kind}")
        self.setFixedSize(_BUTTON_WIDTH, TITLE_BAR_HEIGHT)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        label = {"minimize": "Minimize", "maximize": "Maximize", "close": "Close"}[kind]
        self.setAccessibleName(label)
        self.setToolTip(label)

    def sizeHint(self) -> QSize:
        return QSize(_BUTTON_WIDTH, TITLE_BAR_HEIGHT)

    def set_restored(self, restored: bool) -> None:
        """Show the restore glyph (window maximised) or the maximise glyph."""
        self.restored_glyph = restored
        label = "Restore" if restored else "Maximize"
        if self.kind == "maximize":
            self.setAccessibleName(label)
            self.setToolTip(label)
        self.update()

    def enterEvent(self, event: QEnterEvent) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        glyph = QColor(theme.TOKENS["title_bar_glyph"])
        if self._hover or self.isDown():
            if self.kind == "close":
                back = QColor(theme.TOKENS["window_close_hover"])
                if self.isDown():
                    back = back.darker(115)
                glyph = QColor(theme.WHITE)
            else:
                back = QColor(theme.TOKENS["title_bar_hover"])
                if self.isDown():
                    back = back.darker(108)
                glyph = QColor(theme.TOKENS["title_bar_text"])
            painter.fillRect(self.rect(), back)
        pen = QPen(glyph)
        pen.setWidthF(1.0)
        painter.setPen(pen)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, self.kind == "close")
        cx, cy = self.width() / 2, self.height() / 2
        s = 10.0
        if self.kind == "minimize":
            y = round(cy)
            painter.drawLine(QPoint(round(cx - s / 2), y), QPoint(round(cx + s / 2), y))
        elif self.kind == "maximize" and not self.restored_glyph:
            painter.drawRect(QRectF(cx - s / 2, cy - s / 2, s, s))
        elif self.kind == "maximize":
            inner = s - 2
            painter.drawRect(QRectF(cx - s / 2, cy - s / 2 + 2, inner, inner))
            # the window "behind": only its visible top and right edges
            left, top, right = cx - s / 2 + 2, cy - s / 2, cx + s / 2
            painter.drawLine(QPoint(round(left), round(top)), QPoint(round(right), round(top)))
            painter.drawLine(
                QPoint(round(right), round(top)), QPoint(round(right), round(top + inner))
            )
        else:
            painter.drawLine(
                QPoint(round(cx - s / 2), round(cy - s / 2)),
                QPoint(round(cx + s / 2), round(cy + s / 2)),
            )
            painter.drawLine(
                QPoint(round(cx + s / 2), round(cy - s / 2)),
                QPoint(round(cx - s / 2), round(cy + s / 2)),
            )
        painter.end()


class TitleBar(QWidget):
    """Application icon, window title and the three window buttons."""

    def __init__(self, window: QWidget, icon: QPixmap) -> None:
        super().__init__(window)
        self._window = window
        self.setObjectName("titleBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(TITLE_BAR_HEIGHT)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 0, 0)
        layout.setSpacing(0)
        # The official icon in its original dark artwork, directly on the light bar.
        self.icon = QLabel()
        self.icon.setObjectName("titleBarIcon")
        self.icon.setFixedSize(TITLE_BAR_ICON + 2, TITLE_BAR_ICON + 2)
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon.setPixmap(icon)
        self.title = QLabel(window.windowTitle())
        self.title.setObjectName("titleBarText")
        self.title.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        self.title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addSpacing(TITLE_BAR_ICON_GAP)
        layout.addWidget(self.title, 1)
        self.minimize_button = TitleButton("minimize")
        self.maximize_button = TitleButton("maximize")
        self.close_button = TitleButton("close")
        for button in (self.minimize_button, self.maximize_button, self.close_button):
            layout.addWidget(button, 0, Qt.AlignmentFlag.AlignTop)
        self.minimize_button.clicked.connect(window.showMinimized)
        self.maximize_button.clicked.connect(self.toggle_maximized)
        self.close_button.clicked.connect(window.close)
        window.windowTitleChanged.connect(self.title.setText)

    def toggle_maximized(self) -> None:
        if self._window.isMaximized():
            self._window.showNormal()
        else:
            self._window.showMaximized()

    def update_state(self) -> None:
        self.maximize_button.set_restored(self._window.isMaximized())

    def is_caption_point(self, pos: QPoint) -> bool:
        """Whether ``pos`` (title-bar coordinates) drags the window, i.e. is not a button."""
        if not self.rect().contains(pos):
            return False
        return not isinstance(self.childAt(pos), TitleButton)

    # Fallback for platforms without the native hit-test (Windows handles these itself).
    def mousePressEvent(self, event: QMouseEvent) -> None:
        handle = self._window.windowHandle()
        if event.button() == Qt.MouseButton.LeftButton and handle is not None:
            handle.startSystemMove()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_maximized()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


# ---------------------------------------------------------------------------
# Windows integration
# ---------------------------------------------------------------------------
WM_NCCALCSIZE = 0x0083
WM_NCHITTEST = 0x0084
HTCLIENT, HTCAPTION = 1, 2
HTLEFT, HTRIGHT, HTTOP, HTTOPLEFT, HTTOPRIGHT = 10, 11, 12, 13, 14
HTBOTTOM, HTBOTTOMLEFT, HTBOTTOMRIGHT = 15, 16, 17


class WindowsFrame:
    """Native frame behaviour for a frameless top-level window on Windows."""

    def __init__(self, window: QWidget, title_bar: TitleBar) -> None:
        from ctypes import wintypes  # noqa: PLC0415  (Windows only)

        self.window = window
        self.title_bar = title_bar
        self.wintypes = wintypes
        self.user32 = _WindowsDLL("user32", use_last_error=True)
        u = self.user32
        u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        u.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
        u.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        u.SetWindowPos.argtypes = [
            wintypes.HWND,
            wintypes.HWND,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint,
        ]
        u.IsZoomed.argtypes = [wintypes.HWND]
        u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        u.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        u.MonitorFromWindow.restype = wintypes.HMONITOR
        u.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
        u.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.c_void_p]
        self.hwnd = 0

    class _MonitorInfo(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.c_ulong),
            ("rcMonitor", ctypes.c_long * 4),
            ("rcWork", ctypes.c_long * 4),
            ("dwFlags", ctypes.c_ulong),
        ]

    def attach(self, hwnd: int) -> None:
        """Give the frameless window its native resize frame, caption styles and animations."""
        self.hwnd = hwnd
        gwl_style = -16
        ws_caption, ws_sysmenu, ws_thickframe = 0x00C00000, 0x00080000, 0x00040000
        ws_minimizebox, ws_maximizebox = 0x00020000, 0x00010000
        style = self.user32.GetWindowLongPtrW(hwnd, gwl_style)
        style |= ws_caption | ws_sysmenu | ws_thickframe | ws_minimizebox | ws_maximizebox
        self.user32.SetWindowLongPtrW(hwnd, gwl_style, style)
        # SWP_FRAMECHANGED | SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE
        self.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0020 | 0x0002 | 0x0001 | 0x0004 | 0x0010)

    def _border(self) -> int:
        """Width of the resize border in physical pixels for the window's DPI."""
        u = self.user32
        try:
            dpi = u.GetDpiForWindow(self.wintypes.HWND(self.hwnd))
            frame = u.GetSystemMetricsForDpi(32, dpi) + u.GetSystemMetricsForDpi(92, dpi)
        except AttributeError:  # Windows before 10 1607
            frame = u.GetSystemMetrics(32) + u.GetSystemMetrics(92)
        return max(int(frame), 4)

    def _work_area(self) -> tuple[int, int, int, int] | None:
        monitor = self.user32.MonitorFromWindow(self.hwnd, 2)  # MONITOR_DEFAULTTONEAREST
        info = self._MonitorInfo()
        info.cbSize = ctypes.sizeof(info)
        if not self.user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            return None
        left, top, right, bottom = info.rcWork
        return left, top, right, bottom

    def handle(self, message: int) -> tuple[bool, int] | None:
        """Handle one native message; ``None`` lets Qt process it as usual."""
        if not self.hwnd:
            return None
        msg = self.wintypes.MSG.from_address(message)
        if msg.message == WM_NCCALCSIZE:
            return self._calc_size(msg)
        if msg.message == WM_NCHITTEST:
            return True, self._hit_test(msg)
        return None

    def _calc_size(self, msg: object) -> tuple[bool, int]:
        # The whole window is client area: no native caption or visible frame.
        if getattr(msg, "wParam", 0) and self.user32.IsZoomed(self.hwnd):
            # A maximised window is larger than the monitor by its frame; keep the
            # client area inside the work area so nothing is cut off and the
            # taskbar stays visible.
            rect = self.wintypes.RECT.from_address(getattr(msg, "lParam", 0))
            work = self._work_area()
            if work is not None:
                rect.left = max(rect.left, work[0])
                rect.top = max(rect.top, work[1])
                rect.right = min(rect.right, work[2])
                rect.bottom = min(rect.bottom, work[3])
        return True, 0

    def _hit_test(self, msg: object) -> int:
        lparam = int(getattr(msg, "lParam", 0))
        x = ctypes.c_short(lparam & 0xFFFF).value
        y = ctypes.c_short((lparam >> 16) & 0xFFFF).value
        if not self.user32.IsZoomed(self.hwnd):
            rect = self.wintypes.RECT()
            self.user32.GetWindowRect(self.hwnd, ctypes.byref(rect))
            b = self._border()
            left, right = x < rect.left + b, x >= rect.right - b
            top, bottom = y < rect.top + b, y >= rect.bottom - b
            if top and left:
                return HTTOPLEFT
            if top and right:
                return HTTOPRIGHT
            if bottom and left:
                return HTBOTTOMLEFT
            if bottom and right:
                return HTBOTTOMRIGHT
            if left:
                return HTLEFT
            if right:
                return HTRIGHT
            if bottom:
                return HTBOTTOM
            if top and not self._on_button(x, y):
                return HTTOP
        return HTCAPTION if self._on_caption(x, y) else HTCLIENT

    def _local(self, x: int, y: int) -> QPoint:
        """Physical screen coordinates to title-bar coordinates."""
        origin = self.wintypes.POINT(0, 0)
        self.user32.ClientToScreen(self.hwnd, ctypes.byref(origin))
        ratio = self.window.devicePixelRatioF() or 1.0
        window_pos = QPoint(round((x - origin.x) / ratio), round((y - origin.y) / ratio))
        return self.title_bar.mapFrom(self.window, window_pos)

    def _on_caption(self, x: int, y: int) -> bool:
        return self.title_bar.is_caption_point(self._local(x, y))

    def _on_button(self, x: int, y: int) -> bool:
        local = self._local(x, y)
        return self.title_bar.rect().contains(local) and not self.title_bar.is_caption_point(local)


def native_frame_supported() -> bool:
    """Whether the custom title bar can keep native window behaviour here."""
    from PySide6.QtGui import QGuiApplication  # noqa: PLC0415

    return sys.platform == "win32" and QGuiApplication.platformName() == "windows"
