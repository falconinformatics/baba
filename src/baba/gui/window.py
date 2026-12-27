"""Main window: sidebar navigation, page stack, status bar."""

from __future__ import annotations

from importlib import resources
from string import Template

from PySide6.QtCore import (
    QByteArray,
    QEvent,
    QObject,
    QRect,
    QRectF,
    QSize,
    Qt,
)
from PySide6.QtGui import (
    QCloseEvent,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QIcon,
    QImage,
    QPainter,
    QPixmap,
    QShowEvent,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from baba._about import COMPANY_NAME, version
from baba._brand import (
    ICON_PNG,
    LOGO_SVG,
    NAME,
    RELIABLE_LINE,
    TAGLINE,
    TITLE_NAME,
    asset_bytes,
)
from baba.gui.pages import PAGE_CLASSES, HomePage
from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.titlebar import TITLE_BAR_ICON, TitleBar, WindowsFrame, native_frame_supported
from baba.gui.widgets import force_plain_text, show_message
from baba.gui.widgets.brand import png_pixmap, svg_pixmap
from baba.theme import FONT_STACK, TOKENS, qss_tokens

RESOURCES = "baba.gui.resources"
#: Point size of ordinary text (the same as in style.qss).
BASE_POINTS = 9.5
#: Sidebar icon glyph size (logical pixels) and the gap between the glyph and the label.
NAV_GLYPH = 20
NAV_GAP = 12
#: Height range of a sidebar row; rows grow within it to fill the sidebar.
NAV_ROW_MIN = 28
NAV_ROW_MAX = 46
#: From this row height on, a two-line label gets extra space.
NAV_ROW_ROOMY = 40
#: Width of the logo in the sidebar's logo box (logical pixels).
BRAND_LOGO_WIDTH = 128
#: Point sizes for sidebar labels: the largest at which a label fits its row is used, so
#: only a long label in a low window gets smaller text.
NAV_FONT_SIZES = (11.5, 11.0, 10.5, 10.0, 9.5, 9.0)
#: Width of the sidebar: the longest label fits on one line.
SIDEBAR_WIDTH = 288
#: Horizontal space of a row that is not text: margins, padding, icon (see style.qss).
NAV_ROW_CHROME = 2 * (4 + 8) + NAV_GLYPH + NAV_GAP + 14
NAV_ICON_SIZE = QSize(NAV_GLYPH + NAV_GAP, NAV_GLYPH)
#: Glyph colour per icon state, matching the sidebar label colours in style.qss.
NAV_ICON_TOKENS = (
    (QIcon.Mode.Normal, "sidebar_text"),
    (QIcon.Mode.Active, "text_on_primary"),
    (QIcon.Mode.Selected, "sidebar_active_text"),
    (QIcon.Mode.Disabled, "sidebar_text_muted"),
)


def resource_text(name: str) -> str:
    return resources.files(RESOURCES).joinpath(name).read_text(encoding="utf-8")


def resource_url(name: str) -> str:
    """A packaged GUI resource as a path usable in a Qt stylesheet ``url()``."""
    return str(resources.files(RESOURCES).joinpath(name)).replace("\\", "/")


def stylesheet() -> str:
    """The Qt stylesheet with every design token from :mod:`baba.theme` filled in."""
    icons = {
        "icon_chevron_down": resource_url("chevron-down.svg"),
        "icon_chevron_up": resource_url("chevron-up.svg"),
        "icon_check": resource_url("check.svg"),
        "icon_dash": resource_url("dash.svg"),
    }
    return Template(resource_text("style.qss")).substitute({**qss_tokens(), **icons})


def _nav_glyph(svg: str, scale: float) -> QPixmap:
    """One sidebar glyph, drawn at the left of a transparent ``NAV_ICON_SIZE`` pixmap."""
    image = QImage(
        round(NAV_ICON_SIZE.width() * scale),
        round(NAV_ICON_SIZE.height() * scale),
        QImage.Format.Format_ARGB32_Premultiplied,
    )
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(
        painter, QRectF(0, 0, NAV_GLYPH * scale, NAV_GLYPH * scale)
    )
    painter.end()
    pixmap = QPixmap.fromImage(image)
    pixmap.setDevicePixelRatio(scale)
    return pixmap


def nav_icon(name: str, scale: float = 1.0) -> QIcon:
    """A sidebar icon from a packaged outline SVG, tinted for each item state."""
    svg = resource_text(name)
    icon = QIcon()
    scales = sorted({1.0, 2.0, scale})
    for mode, token in NAV_ICON_TOKENS:
        tinted = svg.replace("currentColor", TOKENS[token])
        for factor in scales:
            icon.addPixmap(_nav_glyph(tinted, factor), mode)
    return icon


def app_icon() -> QIcon:
    """The official Baba icon (packaged PNG, transparent background)."""
    pixmap = QPixmap()
    pixmap.loadFromData(asset_bytes(ICON_PNG), "PNG")
    return QIcon(pixmap)


def pick_font_family() -> str | None:
    """The first family of the design font stack that is installed, else ``None``.

    Asking Qt for a family that is not installed (Segoe UI on Linux, for example) makes
    it print "missing font family" warnings; using the platform default avoids that.
    """
    installed = {name.casefold() for name in QFontDatabase.families()}
    for candidate in FONT_STACK.split(","):
        family = candidate.strip().strip('"')
        if family.casefold() in installed:
            return family
    return None


def apply_style(app: QApplication) -> None:
    family = pick_font_family()
    font = QFont(family) if family else QFont(app.font())
    font.setPointSizeF(BASE_POINTS)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    app.setFont(font)
    app.setStyleSheet(stylesheet())
    app.setWindowIcon(app_icon())


def window_title() -> str:
    """Product and company, joined by a single dash: "Baba - Falcon Informatics".

    The tagline is in the sidebar's logo box and the version below it.
    """
    return f"{TITLE_NAME} - {COMPANY_NAME}"


class PageStack(QStackedWidget):
    """The pages; its size limits are those of the page on display, not of the largest one."""

    def __init__(self) -> None:
        super().__init__()
        self.currentChanged.connect(lambda _index: self.updateGeometry())

    def sizeHint(self) -> QSize:
        page = self.currentWidget()
        return page.sizeHint() if page is not None else super().sizeHint()

    def minimumSizeHint(self) -> QSize:
        page = self.currentWidget()
        return page.minimumSizeHint() if page is not None else super().minimumSizeHint()

    def heightForWidth(self, _width: int) -> int:
        """Not used: a tab widget answers with the height its largest tab would like, and the
        page would scroll although everything fits."""
        return -1


class MainWindow(QMainWindow):
    def __init__(self, custom_title_bar: bool | None = None) -> None:
        """``custom_title_bar``: draw the taller Baba title bar (default: on Windows)."""
        super().__init__()
        self.setWindowTitle(window_title())
        self.setWindowIcon(app_icon())
        self.resize(1280, 820)
        self.setMinimumSize(960, 620)
        self.state = AppState(self)
        if custom_title_bar is None:
            custom_title_bar = native_frame_supported()
        self.title_bar: TitleBar | None = None
        self._native_frame: WindowsFrame | None = None

        central = QWidget()
        central.setObjectName("windowRoot")
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        if custom_title_bar:
            self.setWindowFlags(
                Qt.WindowType.Window
                | Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowSystemMenuHint
                | Qt.WindowType.WindowMinMaxButtonsHint
                | Qt.WindowType.WindowCloseButtonHint
            )
            icon = png_pixmap(ICON_PNG, TITLE_BAR_ICON, self.devicePixelRatioF())
            self.title_bar = TitleBar(self, icon)
            outer.addWidget(self.title_bar)
            if native_frame_supported():
                self._native_frame = WindowsFrame(self, self.title_bar)
        body = QWidget()
        outer.addWidget(body, 1)
        layout = QHBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sidebar.setFixedWidth(SIDEBAR_WIDTH)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(4, 14, 4, 12)
        side.setSpacing(0)
        # The logo (same artwork, repainted white) and tagline sit directly on the navy sidebar.
        brand_box = QWidget()
        brand_box.setObjectName("brandBox")
        brand_box.setMaximumWidth(SIDEBAR_WIDTH - 32)
        # Only as wide as its content (logo and tagline), centred.
        brand_box.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        brand_layout = QVBoxLayout(brand_box)
        brand_layout.setContentsMargins(14, 8, 14, 9)
        brand_layout.setSpacing(1)
        self.brand_logo = QLabel()
        self.brand_logo.setObjectName("brandMark")
        self.brand_logo.setPixmap(
            svg_pixmap(
                LOGO_SVG, BRAND_LOGO_WIDTH, self.devicePixelRatioF(), TOKENS["brand_on_sidebar"]
            )
        )
        self.brand_logo.setAccessibleName(NAME)
        self.brand_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_layout.addWidget(self.brand_logo)
        brand_layout.addSpacing(3)
        for line in (TAGLINE, RELIABLE_LINE):
            label = QLabel(line)
            label.setObjectName("brandTagline")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            brand_layout.addWidget(label)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav.setAccessibleName("Navigation")
        self.nav.setIconSize(NAV_ICON_SIZE)
        self.nav.setWordWrap(True)  # a long label takes two lines
        self.nav.setTextElideMode(Qt.TextElideMode.ElideRight)
        # Rows grow with the window so the list fills the sidebar (see _fit_nav_rows).
        self.nav.viewport().installEventFilter(self)
        side.addWidget(self.nav, 1)
        # Brand plate sits at the bottom of the sidebar, above the footer.
        side.addSpacing(10)
        side.addWidget(brand_box, 0, Qt.AlignmentFlag.AlignHCenter)
        side.addSpacing(12)
        rule = QFrame()
        rule.setObjectName("sidebarRule")
        rule.setFixedHeight(1)
        rule_row = QHBoxLayout()
        rule_row.setContentsMargins(10, 0, 10, 0)
        rule_row.addWidget(rule)
        side.addLayout(rule_row)
        side.addSpacing(10)
        footer = QLabel(f"v{version()}  ·  Falcon Informatics")
        footer.setObjectName("sidebarFooter")
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        side.addWidget(footer)
        self.stack = PageStack()
        self.stack.setObjectName("pages")
        # In a small window a page scrolls instead of being squeezed until its controls overlap
        self.page_scroll = QScrollArea()
        self.page_scroll.setObjectName("pageScroll")
        self.page_scroll.setWidgetResizable(True)
        self.page_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.page_scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.page_scroll.setWidget(self.stack)
        layout.addWidget(sidebar)
        layout.addWidget(self.page_scroll, 1)
        self.setCentralWidget(central)

        self.pages: list[Page] = []
        for cls in PAGE_CLASSES:
            page = cls(self.state)
            self.pages.append(page)
            self.stack.addWidget(page)
            item = QListWidgetItem(page.nav_title or page.title)
            if page.nav_icon:
                item.setIcon(nav_icon(page.nav_icon, self.devicePixelRatioF()))
            item.setToolTip(page.subtitle)
            self.nav.addItem(item)
        self._fit_nav_rows()
        self.nav.currentRowChanged.connect(self._navigate)
        force_plain_text(self)  # data-derived text is never interpreted as HTML

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setMaximumWidth(180)
        self.progress.setTextVisible(False)
        self.progress.setVisible(False)
        self.busy_label = QLabel()
        self.statusBar().addPermanentWidget(self.busy_label)
        self.statusBar().addPermanentWidget(self.progress)
        # No standing "load a dataset" hint: the Import page says what to do. The bar only
        # shows short-lived messages (loaded, saved, cleaning finished) and task progress.

        self.state.tasks.busy_changed.connect(self._busy)
        self.state.error.connect(self._error)
        self.state.open_page.connect(self._open_page)
        self.state.message.connect(lambda m: self.statusBar().showMessage(m, 8000))
        self.state.dataset_loaded.connect(self._update_nav)
        self.state.data_changed.connect(self._data_changed)
        self._update_nav()
        self.nav.setCurrentRow(0)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.nav.viewport() and event.type() == QEvent.Type.Resize:
            self._fit_nav_rows()
        return super().eventFilter(watched, event)

    def _fit_nav_rows(self) -> None:
        """Share the sidebar list's height between its rows, within comfortable limits.

        Tall windows get roomy rows that fill the sidebar; short windows keep compact rows
        (the list scrolls only below ``NAV_ROW_MIN`` per row).
        """
        count = self.nav.count()
        if not count:
            return
        viewport = self.nav.viewport()
        row = max(NAV_ROW_MIN, min(NAV_ROW_MAX, viewport.height() // count))
        size = QSize(viewport.width(), row)
        items = [self.nav.item(index) for index in range(count)]
        # A label that needs two lines gets the height for them; the others share the rest.
        heights = [self._fit_nav_font(item, size) for item in items]
        tall = [height for height in heights if height > row]
        if tall and len(tall) < count:
            shared = (viewport.height() - sum(tall)) // (count - len(tall))
            row = max(NAV_ROW_MIN, min(row, shared))
        for item, height in zip(items, heights, strict=True):
            wanted = QSize(viewport.width(), max(row, height) if height > size.height() else row)
            if item.sizeHint() != wanted:
                item.setSizeHint(wanted)

    def _fit_nav_font(self, item: QListWidgetItem, size: QSize) -> int:
        """Use the largest text at which the label fits its row, on at most two lines, and
        return the height the row needs for it."""
        self.nav.ensurePolished()
        width, height = size.width() - NAV_ROW_CHROME, size.height() - 6
        font = QFont(self.nav.font())
        for points in NAV_FONT_SIZES:
            font.setPointSizeF(points)
            bold = QFont(font)
            bold.setWeight(QFont.Weight.DemiBold)  # the selected row is bold
            metrics = QFontMetrics(bold)
            needed = metrics.boundingRect(
                QRect(0, 0, width, 1000), int(Qt.TextFlag.TextWordWrap), item.text()
            )
            if needed.width() <= width and needed.height() <= min(height, 2 * metrics.height()):
                break
        if item.font().pointSizeF() != font.pointSizeF():
            item.setFont(font)
        used = min(needed.height(), 2 * metrics.height())
        # two lines get air above and below them inside the highlight, if the window has room
        roomy = size.height() >= NAV_ROW_ROOMY and used > metrics.height()
        return used + (18 if roomy else 6)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._native_frame is not None and not self._native_frame.hwnd:
            self._native_frame.attach(int(self.winId()))

    def nativeEvent(
        self, event_type: QByteArray | bytes | bytearray | memoryview, message: int
    ) -> object:
        name = event_type.data() if isinstance(event_type, QByteArray) else bytes(event_type)
        if self._native_frame is not None and name == b"windows_generic_MSG":
            handled = self._native_frame.handle(int(message))
            if handled is not None:
                return handled
        return super().nativeEvent(event_type, message)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.WindowStateChange and self.title_bar is not None:
            self.title_bar.update_state()
        super().changeEvent(event)

    def page_names(self) -> list[str]:
        return [p.title for p in self.pages]

    def page(self, cls: type[Page]) -> Page:
        return next(p for p in self.pages if isinstance(p, cls))

    def open_path(self, path: str) -> None:
        self.nav.setCurrentRow(0)
        home = self.page(HomePage)
        assert isinstance(home, HomePage)
        home.open_path(path)

    def _update_nav(self) -> None:
        has_data = self.state.has_data
        for row, page in enumerate(self.pages):
            item = self.nav.item(row)
            enabled = has_data or not page.requires_data
            flags = item.flags()
            item.setFlags(
                flags | Qt.ItemFlag.ItemIsEnabled if enabled else flags & ~Qt.ItemFlag.ItemIsEnabled
            )
            item.setToolTip(page.subtitle if enabled else "Load a dataset first")

    def _navigate(self, row: int) -> None:
        if row < 0:
            return
        page = self.pages[row]
        if page.requires_data and not self.state.has_data:
            self.nav.setCurrentRow(0)
            return
        self.stack.setCurrentWidget(page)
        for bar in (self.page_scroll.verticalScrollBar(), self.page_scroll.horizontalScrollBar()):
            bar.setValue(0)
        page.on_show()
        if not self.state.tasks.busy:
            page.flush_target()

    def _open_page(self, name: str, target: dict[str, object]) -> None:
        """Show the page of class ``name`` and pass it what to show (see ``AppState.go``)."""
        for row, page in enumerate(self.pages):
            if type(page).__name__ == name:
                page.set_target(target)
                if self.nav.currentRow() != row:
                    self.nav.setCurrentRow(row)
                elif not self.state.tasks.busy:
                    page.flush_target()
                return

    def _data_changed(self) -> None:
        current = self.stack.currentWidget()
        if isinstance(current, Page) and not self.state.tasks.busy:
            current.on_show()

    def _busy(self, busy: bool, label: str) -> None:
        self.progress.setVisible(busy)
        self.busy_label.setText(f"{label}…" if busy else "")
        self.nav.setEnabled(not busy)
        if not busy:
            # A data change requested while busy is applied now.
            current = self.stack.currentWidget()
            if isinstance(current, Page):
                current.on_show()
                if not self.state.tasks.busy:
                    current.flush_target()

    def _error(self, message: str) -> None:
        show_message(self, QMessageBox.Icon.Critical, "Baba", message)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.state.tasks.busy:
            answer = QMessageBox.question(
                self, "Task running", "A task is still running. Quit anyway?"
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        event.accept()
