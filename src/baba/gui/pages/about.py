"""About Baba: product, company, authors and licence.

Every value shown here comes from :mod:`baba._about`; this module only lays it out.
"""

from __future__ import annotations

from html import escape

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPaintEvent, QPen, QResizeEvent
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
#: Below this page width the About page uses its compact arrangement: product details in
#: one column and the copyright on its own line, so nothing is cut off on the right.
COMPACT_BELOW = 940
#: The Baba icon is square and fills the logo column's width.
PRODUCT_ICON_SIZE = LOGO_WIDTH
#: Card padding and the gap between cards: roomy enough that the three cards fill the
#: page at the default window size instead of leaving a wide empty band below them.
CARD_MARGINS = (22, 14, 22, 14)
CARD_GAP = 12
#: Line height of the product description, in percent of the font size.
DESCRIPTION_LINE_HEIGHT = 120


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


def card(title: str, heading: bool = True) -> tuple[QFrame, QVBoxLayout]:
    """A white card; ``heading=False`` names it for screen readers only (no heading band)."""
    frame = QFrame()
    frame.setObjectName("aboutCard")
    frame.setAccessibleName(title)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(*CARD_MARGINS)
    layout.setSpacing(10)
    if heading:
        label = QLabel(title)
        label.setObjectName("aboutCardTitle")
        layout.addWidget(label)
    return frame, layout


def detail_pairs(rows: list[tuple[str, QWidget]]) -> list[tuple[QLabel, QWidget]]:
    """``(name label, value widget)`` pairs for :func:`place_pairs`."""
    pairs = []
    for name, value in rows:
        label = QLabel(name)
        label.setObjectName("aboutLabel")
        pairs.append((label, value))
    return pairs


def place_pairs(grid: QGridLayout, pairs: list[tuple[QLabel, QWidget]], columns: int) -> None:
    """(Re)place ``name  value`` pairs into ``grid``, row by row, in ``columns`` columns."""
    for label, value in pairs:
        grid.removeWidget(label)
        grid.removeWidget(value)
    for col in range(4):
        grid.setColumnStretch(col, 0)
    top_left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
    for i, (label, value) in enumerate(pairs):
        row, col = divmod(i, columns)
        grid.addWidget(label, row, 2 * col, top_left)
        grid.addWidget(value, row, 2 * col + 1, top_left)
    for col in range(columns):
        grid.setColumnStretch(2 * col + 1, 1)


def details_grid(rows: list[tuple[str, QWidget]], columns: int = 1) -> QGridLayout:
    """``name  value`` pairs, filled row by row into ``columns`` side-by-side columns."""
    grid = QGridLayout()
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(28)
    grid.setVerticalSpacing(8)
    place_pairs(grid, detail_pairs(rows), columns)
    return grid


def paragraphs_html(paragraphs: tuple[str, ...], justify: bool = False) -> str:
    """Escaped paragraphs with a small gap between them (instead of a blank line).

    ``justify=True`` sets the text flush with both margins (the last line of each paragraph
    stays left-aligned, so short lines are never stretched) with a comfortable line height.
    """
    align = ' align="justify"' if justify else ""
    height = f" line-height:{DESCRIPTION_LINE_HEIGHT}%;" if justify else ""
    return "".join(
        f'<p{align} style="margin-top:0; margin-bottom:{8 if i < len(paragraphs) - 1 else 0}px;'
        f'{height}">{escape(text)}</p>'
        for i, text in enumerate(paragraphs)
    )


def value_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("aboutValue")
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


class AboutPage(Page):
    title = "About"
    nav_title = "About"
    nav_icon = "nav-about.svg"
    subtitle = _about.PRODUCT_TAGLINE
    show_subtitle = True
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
        column.setSpacing(CARD_GAP)
        column.addWidget(self._product_and_company_card())
        column.addWidget(self._authors_card())
        column.addWidget(self._licence_card())  # below the authors
        column.addStretch(1)
        scroll.setWidget(content)
        self.layout_.addWidget(scroll, 1)
        self.compact: bool | None = None
        self._arrange()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._arrange()

    def _arrange(self) -> None:
        """Two-column product details and the copyright beside the contacts when the page is
        wide; one column and the copyright below the contacts when it is narrow."""
        compact = self.width() < COMPACT_BELOW
        if compact == self.compact:
            return
        self.compact = compact
        place_pairs(self._product_grid, self._product_pairs, 1 if compact else 2)
        grid, last = self._company_grid, self._company_last_row
        grid.removeWidget(self.copyright_label)
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        if compact:
            grid.addWidget(self.copyright_label, last + 1, 0, 1, 2, right)
            grid.setColumnStretch(1, 1)
            grid.setColumnStretch(2, 0)
        else:
            grid.addWidget(self.copyright_label, last, 2, right)
            grid.setColumnStretch(1, 0)
            grid.setColumnStretch(2, 1)
        for details in (grid, self._product_grid):
            details.setHorizontalSpacing(18 if compact else 28)

    def heading_icon(self) -> QWidget | None:
        return InfoIcon()

    # -- cards ---------------------------------------------------------------
    def _product_and_company_card(self) -> QFrame:
        """Product and company in one card, with no heading bands between them."""
        frame, layout = card("Product and company", heading=False)
        layout.addLayout(self._product_row())
        layout.addSpacing(4)
        layout.addWidget(rule())
        layout.addSpacing(4)
        layout.addLayout(self._company_row())
        return frame

    def _product_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(20)
        # The official Baba icon, centred in the logo column (over the same span as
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
        text.setSpacing(8)
        name = QLabel(_about.PRODUCT_NAME)
        name.setObjectName("aboutName")
        description = QLabel(paragraphs_html(_about.PRODUCT_DESCRIPTION_PARAGRAPHS, justify=True))
        description.setObjectName("aboutText")
        description.setTextFormat(Qt.TextFormat.RichText)
        description.setWordWrap(True)
        description.setAccessibleDescription(_about.PRODUCT_DESCRIPTION)
        self.description_label = description
        text.addWidget(name)
        text.addWidget(description)
        text.addSpacing(4)
        text.addWidget(rule())
        text.addSpacing(4)
        self.version_value = value_label(_about.version())
        # two columns when there is room: version and licence, then the two dates
        self._product_pairs = detail_pairs(
            [
                ("Version", self.version_value),
                ("Licence", value_label(_about.LICENSE_NAME)),
                ("Initial release", value_label(_about.INITIAL_RELEASE)),
                ("Updated on", value_label(_about.LATEST_UPDATE)),
            ]
        )
        self._product_grid = QGridLayout()
        self._product_grid.setContentsMargins(0, 0, 0, 0)
        self._product_grid.setHorizontalSpacing(28)
        self._product_grid.setVerticalSpacing(8)
        text.addLayout(self._product_grid)  # filled by _arrange
        row.addLayout(text, 1)
        return row

    def _company_row(self) -> QHBoxLayout:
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
        # "Company" heads the logo column, on the same line as the company name.
        cell = QWidget()
        cell.setFixedWidth(LOGO_COLUMN)
        cell_layout = QVBoxLayout(cell)
        cell_layout.setContentsMargins(0, 0, 0, 0)
        cell_layout.setSpacing(10)
        heading = QLabel("Company")
        heading.setObjectName("aboutSectionLabel")
        cell_layout.addWidget(heading)
        # the logo sits in the middle of the space below the heading
        cell_layout.addStretch(1)
        cell_layout.addWidget(self.company_logo, 0, Qt.AlignmentFlag.AlignLeft)
        cell_layout.addStretch(1)
        row.addWidget(cell)
        text = QVBoxLayout()
        text.setSpacing(8)
        name = QLabel(_about.COMPANY_NAME)
        name.setObjectName("aboutName")
        text.addWidget(name)
        rows: list[tuple[str, QWidget]] = [
            ("Website", link_label(_about.COMPANY_WEBSITE)),
        ]
        for i, email in enumerate(_about.COMPANY_EMAILS):
            rows.append(("Email" if i == 0 else "", link_label(f"mailto:{email}", email)))
        rows.append(("LinkedIn", link_label(_about.COMPANY_LINKEDIN)))
        grid = details_grid(rows)
        # Copyright at the bottom right (no rule below it): on the last contact line when
        # there is room, otherwise on its own line (placed by _arrange).
        self.copyright_label = QLabel(_about.COMPANY_COPYRIGHT)
        self.copyright_label.setObjectName("aboutFootnote")
        self.copyright_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self._company_grid = grid
        self._company_last_row = len(rows) - 1
        text.addLayout(grid)
        row.addLayout(text, 1)
        return row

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
