"""Main window: sidebar navigation, page stack, status bar."""

from __future__ import annotations

from importlib import resources

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QCloseEvent, QFont, QIcon, QImage, QPainter, QPixmap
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
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from baba._brand import NAME, TAGLINE, asset_text
from baba._version import __version__
from baba.gui.pages import PAGE_CLASSES, HomePage
from baba.gui.pages.base import Page
from baba.gui.state import AppState

RESOURCES = "baba.gui.resources"


def resource_text(name: str) -> str:
    return resources.files(RESOURCES).joinpath(name).read_text(encoding="utf-8")


def svg_pixmap(name: str, width: int, scale: float = 1.0) -> QPixmap:
    """Render a packaged brand SVG to a crisp pixmap ``width`` logical pixels wide."""
    renderer = QSvgRenderer(QByteArray(asset_text(name).encode("utf-8")))
    box = renderer.viewBoxF()
    height = round(width * box.height() / box.width()) if box.width() else width
    image = QImage(round(width * scale), round(height * scale), QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()
    pixmap = QPixmap.fromImage(image)
    pixmap.setDevicePixelRatio(scale)
    return pixmap


def apply_style(app: QApplication) -> None:
    font = QFont("Segoe UI", 10)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    app.setFont(font)
    app.setStyleSheet(resource_text("style.qss"))
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(svg_pixmap("icon.svg", size))
    app.setWindowIcon(icon)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{NAME} {__version__} — {TAGLINE}")
        self.resize(1280, 820)
        self.state = AppState(self)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sidebar.setFixedWidth(248)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(0, 0, 0, 16)
        side.setSpacing(0)
        brand_box = QWidget()
        brand_box.setObjectName("brandBox")
        brand_box.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        brand_layout = QVBoxLayout(brand_box)
        brand_layout.setContentsMargins(24, 28, 16, 22)
        brand_layout.setSpacing(10)
        brand = QLabel()
        brand.setObjectName("brandMark")
        brand.setPixmap(svg_pixmap("baba-logo-white.svg", 168, self.screen().devicePixelRatio()))
        brand.setAccessibleName(NAME)
        tagline = QLabel(TAGLINE)
        tagline.setObjectName("brandSub")
        brand_layout.addWidget(brand)
        brand_layout.addWidget(tagline)
        side.addWidget(brand_box)
        rule = QFrame()
        rule.setObjectName("sidebarRule")
        rule.setFixedHeight(1)
        side.addWidget(rule)
        side.addSpacing(14)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        side.addWidget(self.nav, 1)
        footer = QLabel(f"v{__version__} · runs locally")
        footer.setObjectName("sidebarFooter")
        footer.setContentsMargins(26, 0, 16, 0)
        side.addWidget(footer)
        self.stack = QStackedWidget()
        layout.addWidget(sidebar)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.pages: list[Page] = []
        for cls in PAGE_CLASSES:
            page = cls(self.state)
            self.pages.append(page)
            self.stack.addWidget(page)
            self.nav.addItem(QListWidgetItem(page.title))
        self.nav.currentRowChanged.connect(self._navigate)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setMaximumWidth(180)
        self.progress.setTextVisible(False)
        self.progress.setVisible(False)
        self.busy_label = QLabel()
        self.statusBar().addPermanentWidget(self.busy_label)
        self.statusBar().addPermanentWidget(self.progress)
        self.statusBar().showMessage("Load a dataset to begin.")

        self.state.tasks.busy_changed.connect(self._busy)
        self.state.error.connect(self._error)
        self.state.message.connect(lambda m: self.statusBar().showMessage(m, 8000))
        self.state.dataset_loaded.connect(self._update_nav)
        self.state.data_changed.connect(self._data_changed)
        self._update_nav()
        self.nav.setCurrentRow(0)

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
            item.setToolTip("" if enabled else "Load a dataset first")

    def _navigate(self, row: int) -> None:
        if row < 0:
            return
        page = self.pages[row]
        if page.requires_data and not self.state.has_data:
            self.nav.setCurrentRow(0)
            return
        self.stack.setCurrentWidget(page)
        page.on_show()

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

    def _error(self, message: str) -> None:
        QMessageBox.critical(self, "BABA", message)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.state.tasks.busy:
            answer = QMessageBox.question(
                self, "Task running", "A task is still running. Quit anyway?"
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        event.accept()
