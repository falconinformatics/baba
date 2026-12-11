"""About BABA: product, company, authors and licence.

Every value shown here comes from :mod:`baba._about`; this module only lays it out.
"""

from __future__ import annotations

from html import escape

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from baba import _about, theme
from baba.gui.pages.base import Page
from baba.gui.state import AppState
from baba.gui.widgets.brand import png_pixmap, svg_pixmap

#: Width of the logo column in both cards, so the text columns line up.
LOGO_COLUMN = 168
#: Display width of the logos inside that column.
LOGO_WIDTH = 148
#: The BABA icon is square; this size balances it against the product details.
PRODUCT_ICON_SIZE = 116


class InfoIcon(QWidget):
    """A subtle circled "i", drawn in the secondary text colour."""

    def __init__(self, size: int = 20, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAccessibleName("Information")

    def sizeHint(self) -> QSize:
        return self.size()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(theme.TOKENS["text_secondary"])
        pen = QPen(color)
        pen.setWidthF(1.5)
        painter.setPen(pen)
        side = min(self.width(), self.height()) - 2
        painter.drawEllipse(QRectF(1, 1, side, side))
        font = QFont(self.font())
        font.setBold(True)
        font.setPixelSize(round(side * 0.62))
        painter.setFont(font)
        painter.drawText(QRectF(1, 1, side, side), Qt.AlignmentFlag.AlignCenter, "i")
        painter.end()


def link(url: str, text: str | None = None) -> str:
    """Rich-text link in the brand's classic blue."""
    return (
        f'<a href="{escape(url, quote=True)}" '
        f'style="color:{theme.BLUE}; text-decoration:none;">{escape(text or url)}</a>'
    )


def link_label(url: str, text: str | None = None) -> QLabel:
    label = QLabel(link(url, text))
    label.setObjectName("aboutValue")
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setOpenExternalLinks(True)  # browser for http(s), mail client for mailto:
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
    label.setCursor(Qt.CursorShape.PointingHandCursor)
    label.setToolTip(url)
    return label


def rule() -> QFrame:
    line = QFrame()
    line.setObjectName("aboutRule")
    line.setFixedHeight(1)
    return line


def card(title: str) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("aboutCard")
    frame.setAccessibleName(title)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(20, 16, 20, 18)
    layout.setSpacing(10)
    heading = QLabel(title)
    heading.setObjectName("aboutCardTitle")
    layout.addWidget(heading)
    return frame, layout


def details_grid(rows: list[tuple[str, QWidget]]) -> QGridLayout:
    grid = QGridLayout()
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(28)
    grid.setVerticalSpacing(6)
    for row, (name, value) in enumerate(rows):
        label = QLabel(name)
        label.setObjectName("aboutLabel")
        grid.addWidget(label, row, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        grid.addWidget(value, row, 1, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    grid.setColumnStretch(1, 1)
    return grid


def value_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("aboutValue")
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


class AboutPage(Page):
    title = "About"
    nav_title = "About"
    subtitle = _about.PRODUCT_TAGLINE
    requires_data = False

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        scroll = QScrollArea()
        scroll.setObjectName("aboutScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("aboutContent")
        column = QVBoxLayout(content)
        column.setContentsMargins(0, 4, 6, 4)
        column.setSpacing(14)
        column.addWidget(self._product_card())
        column.addWidget(self._company_card())
        column.addWidget(self._authors_card())
        column.addWidget(self._licence_card())
        column.addStretch(1)
        scroll.setWidget(content)
        self.layout_.addWidget(scroll, 1)

    def heading_icon(self) -> QWidget | None:
        return InfoIcon()

    # -- cards ---------------------------------------------------------------
    def _logo_cell(self, widget: QWidget) -> QWidget:
        cell = QWidget()
        cell.setFixedWidth(LOGO_COLUMN)
        layout = QVBoxLayout(cell)
        layout.setContentsMargins(0, 0, 0, 0)
        # vertically centred against the details beside it
        layout.addStretch(1)
        layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(1)
        return cell

    def _product_card(self) -> QFrame:
        frame, layout = card("Product")
        row = QHBoxLayout()
        row.setSpacing(20)
        # The official BABA icon, centred in the logo column (over the same span as
        # the company logo below) and vertically centred against the details.
        self.product_logo = QLabel()
        self.product_logo.setObjectName("aboutProductLogo")
        self.product_logo.setAccessibleName(f"{_about.PRODUCT_NAME} icon")
        self.product_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.product_logo.setPixmap(
            svg_pixmap(_about.PRODUCT_ICON_SVG, PRODUCT_ICON_SIZE, self.devicePixelRatioF())
        )
        cell = QWidget()
        cell.setFixedWidth(LOGO_COLUMN)
        cell_layout = QVBoxLayout(cell)
        cell_layout.setContentsMargins(0, 0, LOGO_COLUMN - LOGO_WIDTH, 0)
        cell_layout.addStretch(1)
        cell_layout.addWidget(self.product_logo, 0, Qt.AlignmentFlag.AlignHCenter)
        cell_layout.addStretch(1)
        row.addWidget(cell)
        text = QVBoxLayout()
        text.setSpacing(6)
        name = QLabel(_about.PRODUCT_NAME)
        name.setObjectName("aboutName")
        description = QLabel(_about.PRODUCT_DESCRIPTION)
        description.setObjectName("aboutText")
        description.setWordWrap(True)
        text.addWidget(name)
        text.addWidget(description)
        text.addSpacing(4)
        text.addWidget(rule())
        text.addSpacing(2)
        self.version_value = value_label(_about.version())
        text.addLayout(
            details_grid(
                [
                    ("Version", self.version_value),
                    ("Initial release", value_label(_about.INITIAL_RELEASE)),
                    ("Updated on", value_label(_about.LATEST_UPDATE)),
                    ("Licence", value_label(_about.LICENSE_NAME)),
                ]
            )
        )
        row.addLayout(text, 1)
        layout.addLayout(row)
        return frame

    def _company_card(self) -> QFrame:
        frame, layout = card("Company")
        row = QHBoxLayout()
        row.setSpacing(20)
        self.company_logo = QLabel()
        self.company_logo.setObjectName("aboutCompanyLogo")
        self.company_logo.setAccessibleName(f"{_about.COMPANY_NAME} logo")
        pixmap = (
            png_pixmap(_about.COMPANY_LOGO_PNG, LOGO_WIDTH, self.devicePixelRatioF())
            if _about.company_logo_available()
            else None
        )
        if pixmap is not None and not pixmap.isNull():
            self.company_logo.setPixmap(pixmap)
        else:  # placeholder until the official logo is packaged
            self.company_logo.setText(_about.COMPANY_NAME)
            self.company_logo.setProperty("placeholder", True)
            self.company_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.company_logo.setFixedSize(148, 44)
        row.addWidget(self._logo_cell(self.company_logo))
        text = QVBoxLayout()
        text.setSpacing(8)
        name = QLabel(_about.COMPANY_NAME)
        name.setObjectName("aboutName")
        text.addWidget(name)
        rows: list[tuple[str, QWidget]] = [
            ("Website", link_label(_about.COMPANY_WEBSITE)),
            ("LinkedIn", link_label(_about.COMPANY_LINKEDIN)),
        ]
        for i, email in enumerate(_about.COMPANY_EMAILS):
            rows.append(("Email" if i == 0 else "", link_label(f"mailto:{email}", email)))
        text.addLayout(details_grid(rows))
        row.addLayout(text, 1)
        layout.addLayout(row)
        layout.addSpacing(2)
        layout.addWidget(rule())
        copyright_label = QLabel(_about.COMPANY_COPYRIGHT)
        copyright_label.setObjectName("aboutFootnote")
        layout.addWidget(copyright_label)
        return frame

    def _authors_card(self) -> QFrame:
        frame, layout = card("Authors")
        self.authors_label = QLabel(", ".join(_about.AUTHORS))
        self.authors_label.setObjectName("aboutText")
        self.authors_label.setWordWrap(True)
        self.authors_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.authors_label)
        return frame

    def _licence_card(self) -> QFrame:
        frame, layout = card("Licences")
        name = QLabel(_about.LICENSE_NAME)
        name.setObjectName("aboutStrong")
        description = QLabel(_about.LICENSE_DESCRIPTION)
        description.setObjectName("aboutText")
        description.setWordWrap(True)
        layout.addWidget(name)
        layout.addWidget(description)
        return frame
