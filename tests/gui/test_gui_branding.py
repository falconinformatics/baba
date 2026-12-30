"""GUI resources, branding and presentation details (offscreen Qt)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import QApplication, QLabel, QSizePolicy, QWidget

from baba import theme
from baba._brand import RELIABLE_LINE, SUBLINE, TAGLINE
from baba.gui.pages import (
    CleaningPage,
    EDAPage,
    ExplorerPage,
    HomePage,
    OverviewPage,
    QualityPage,
    ValidationPage,
)
from baba.gui.pages.eda import column_detail_html
from baba.gui.pages.home import file_details_html
from baba.gui.pages.quality import HEADERS
from baba.gui.widgets import DataFrameModel, SummaryCard, set_tone, status_label
from baba.gui.window import (
    BRAND_LOGO_WIDTH,
    NAV_ICON_SIZE,
    NAV_ROW_MAX,
    NAV_ROW_MIN,
    MainWindow,
    app_icon,
    apply_style,
    resource_url,
    stylesheet,
)

pytestmark = pytest.mark.gui


@pytest.fixture
def window(qtbot):  # type: ignore[no-untyped-def]
    win = MainWindow()
    qtbot.addWidget(win)
    win.show()
    errors: list[str] = []
    win.state.error.disconnect()
    win.state.error.connect(errors.append)
    win.errors = errors  # type: ignore[attr-defined]
    yield win
    win.state.tasks.wait()


def _idle(qtbot, win: MainWindow) -> None:  # type: ignore[no-untyped-def]
    qtbot.waitUntil(lambda: not win.state.tasks.busy, timeout=60000)


def _load(qtbot, win: MainWindow, path: Path) -> None:  # type: ignore[no-untyped-def]
    win.open_path(str(path))
    qtbot.waitUntil(lambda: win.state.engine is not None, timeout=60000)
    _idle(qtbot, win)


def _show(qtbot, win: MainWindow, cls: type) -> object:  # type: ignore[no-untyped-def]
    page = win.page(cls)
    win.nav.setCurrentRow(win.pages.index(page))
    _idle(qtbot, win)
    return page


def test_stylesheet_renders_with_tokens_and_icons(qtbot) -> None:  # type: ignore[no-untyped-def]
    qss = stylesheet()
    assert "${" not in qss
    assert theme.NAVY in qss and theme.BLUE in qss and theme.ORANGE in qss
    for name in ("chevron-down.svg", "chevron-up.svg", "check.svg", "dash.svg"):
        assert Path(resource_url(name)).is_file()
    app = QApplication.instance()
    assert app is not None
    apply_style(app)  # type: ignore[arg-type]
    assert app.styleSheet() == qss  # type: ignore[union-attr]


def test_application_icon_and_logo_load(window: MainWindow) -> None:
    icon = app_icon()
    assert not icon.isNull()
    assert not window.windowIcon().isNull()
    pixmap = window.brand_logo.pixmap()
    assert not pixmap.isNull()
    # rendered at the SVG's own aspect ratio (no distortion)
    ratio = pixmap.width() / pixmap.height()
    assert 2.4 < ratio < 2.7
    labels = {label.text() for label in window.findChildren(QLabel)}
    # logo box: "Make Data Trustworthy." over "Make Data Reliable."
    assert TAGLINE in labels and RELIABLE_LINE in labels
    assert SUBLINE not in labels
    assert window.windowTitle() == "Baba - Falcon Informatics"


def test_logo_box_hugs_its_content_and_is_centred(window: MainWindow) -> None:
    box = window.brand_logo.parentWidget()
    sidebar = box.parentWidget()
    assert window.brand_logo.pixmap().width() / window.brand_logo.pixmap().devicePixelRatio() == (
        BRAND_LOGO_WIDTH
    )
    # Only as wide as the logo and tagline need (about 178 px with Segoe UI on Windows),
    # never wider than the sidebar. The offscreen test platform has no real fonts, so the
    # pixel width itself is checked on the native platform, not here.
    assert box.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Maximum
    assert box.width() <= box.sizeHint().width()
    assert box.width() <= sidebar.width() - 32
    left = box.x()
    right = sidebar.width() - box.geometry().right() - 1
    assert abs(left - right) <= 1


@pytest.mark.parametrize(("height", "fills"), [(820, True), (620, False)])
def test_sidebar_rows_grow_to_fill_the_sidebar(
    qtbot,
    window: MainWindow,
    height: int,
    fills: bool,  # type: ignore[no-untyped-def]
) -> None:
    window.resize(1280, height)
    qtbot.wait(100)
    viewport = window.nav.viewport().height()
    rows = [window.nav.item(i).sizeHint().height() for i in range(window.nav.count())]
    assert len(set(rows)) == 1 and NAV_ROW_MIN <= rows[0] <= NAV_ROW_MAX
    assert not window.nav.verticalScrollBar().isVisible()
    assert sum(rows) <= viewport
    if fills:
        # the list covers the sidebar, unless the rows already reached their maximum height
        assert rows[0] == NAV_ROW_MAX or sum(rows) >= viewport - window.nav.count()
        assert rows[0] > NAV_ROW_MIN


def test_sidebar_labels_and_keyboard_focus(window: MainWindow) -> None:
    assert [window.nav.item(i).text() for i in range(window.nav.count())] == [
        "Import",
        "Overview",
        "Explorer",
        "Analyze",
        "Quality Inspection",
        "Cleaning",
        "Quality Assurance & Validation",
        "Feature Engineering",
        "Results",
        "Report",
        "Export",
        "Documentation",
        "About",
    ]
    assert window.nav.focusPolicy() != Qt.FocusPolicy.NoFocus
    assert window.page_names()[0] == "Import dataset"  # full titles stay on the pages


def test_every_sidebar_item_has_a_state_tinted_icon(window: MainWindow) -> None:
    assert window.nav.iconSize() == NAV_ICON_SIZE
    for row, page in enumerate(window.pages):
        assert Path(resource_url(page.nav_icon)).is_file(), page.nav_icon
        icon = window.nav.item(row).icon()
        assert not icon.isNull(), page.nav_icon
        normal = icon.pixmap(NAV_ICON_SIZE, QIcon.Mode.Normal).toImage()
        selected = icon.pixmap(NAV_ICON_SIZE, QIcon.Mode.Selected).toImage()
        assert normal != selected  # navy on the pale selection pill, light grey otherwise
    assert len({page.nav_icon for page in window.pages}) == len(window.pages)


def test_import_page_texts_and_csv_options_row(window: MainWindow) -> None:
    home = window.page(HomePage)
    assert isinstance(home, HomePage)
    texts = [label.text() for label in home.findChildren(QLabel)]
    assert home.subtitle == "Open a CSV or Excel file."
    assert home.subtitle in texts
    # the privacy note sits at the top right of the header, in small grey text
    assert home.header_note == (
        "All processing happens locally. Your data never leaves this device."
    )
    assert home.note_label.text() == home.header_note
    assert home.note_label.objectName() == "pageNote"
    title = home.findChild(QLabel, "pageTitle")
    assert (
        home.note_label.mapTo(home, home.note_label.rect().topLeft()).x()
        > title.mapTo(home, title.rect().topRight()).x()
    )
    assert home.file_types.text() == "csv, xlsx, xlsm, txt, tsv"
    joined = " ".join(texts)
    for old in (
        "Everything runs locally",
        "drag a file",
        "never modified",
        "several worksheets",
        "multiple worksheets",  # the worksheet hint was removed
    ):
        assert old not in joined
    assert home.acceptDrops()  # dropping a file still works; only the hint text was removed
    qss = stylesheet()
    assert "QLabel#fileTypes" in qss and "font-size: 8.5pt" in qss
    # encoding and delimiter sit side by side, each with its label as buddy
    labels = {label.text(): label for label in home.findChildren(QLabel) if label.buddy()}
    assert labels["Encoding"].buddy() is home.encoding
    assert labels["Delimiter"].buddy() is home.delimiter
    encoding_y = home.encoding.mapTo(home, home.encoding.rect().center()).y()
    delimiter_y = home.delimiter.mapTo(home, home.delimiter.rect().center()).y()
    assert encoding_y == delimiter_y
    assert (
        home.delimiter.mapTo(home, home.delimiter.rect().topLeft()).x()
        > home.encoding.mapTo(home, home.encoding.rect().topRight()).x()
    )


def test_import_status_and_file_details(
    qtbot,
    window: MainWindow,
    tmp_path: Path,  # type: ignore[no-untyped-def]
) -> None:
    csv = tmp_path / "R&D data.csv"
    pd.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "z"]}).to_csv(csv, index=False)
    _load(qtbot, window, csv)
    home = window.page(HomePage)
    assert isinstance(home, HomePage)
    assert home.status.text() == "Loaded: R&D data.csv\nshape: (3 rows × 2 columns)"
    text = home.info.toPlainText()
    for expected in ("File:", str(csv), "Format:", "CSV", "Size:", "Rows × columns:", "3 × 2"):
        assert expected in text
    document = home.info.document()
    names, values = [], []
    block = document.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            fragment = it.fragment()
            if fragment.text().strip():
                assert fragment.charFormat().fontWeight() < 600, fragment.text()  # no bold wall
                muted = fragment.charFormat().foreground().color().name().upper()
                quiet = muted == theme.TOKENS["text_secondary"].upper()
                (names if quiet else values).append(fragment.text())
            it += 1
        block = block.next()
    assert "File:" in names and "Format:" in names  # names step back, values stand out
    assert str(csv) in values and "CSV" in values


def test_file_details_html_escapes_values_and_notes() -> None:
    html = file_details_html([("Sheet", "<b>s</b> & co")], ["<img src=x>"])
    assert "<b>s</b>" not in html and "&lt;b&gt;s&lt;/b&gt; &amp; co" in html
    assert "<img" not in html and "&lt;img src=x&gt;" in html
    assert "Import notes:" in html
    assert "Import notes:" not in file_details_html([("Format", "CSV")], [])


def test_status_tone_property(qtbot) -> None:  # type: ignore[no-untyped-def]
    label = status_label("x")
    qtbot.addWidget(label)
    for tone in ("success", "warning", "error"):
        set_tone(label, tone)
        assert label.property("tone") == tone
    set_tone(label, None)
    assert label.property("tone") == ""


def test_missing_highlight_only_for_raw_data() -> None:
    frame = pd.DataFrame({"a": [1.0, None], "b": ["x", None]})
    raw = DataFrameModel(frame, highlight_missing=True)
    derived = DataFrameModel(frame)
    idx = raw.index(1, 0)
    color = raw.data(idx, Qt.ItemDataRole.BackgroundRole)
    assert isinstance(color, QColor) and color.name().upper() == theme.TOKENS["missing_cell"]
    assert raw.data(idx, Qt.ItemDataRole.ToolTipRole) == "Missing value"
    assert derived.data(derived.index(1, 0), Qt.ItemDataRole.BackgroundRole) is None
    align = raw.data(raw.index(0, 0), Qt.ItemDataRole.TextAlignmentRole)
    assert align & int(Qt.AlignmentFlag.AlignRight)


def test_pages_present_brand_states(
    qtbot,
    window: MainWindow,
    messy_csv: Path,  # type: ignore[no-untyped-def]
) -> None:
    _load(qtbot, window, messy_csv)
    home = window.pages[0]
    assert home.status.property("tone") in {"success", "warning"}

    quality = _show(qtbot, window, QualityPage)
    assert [quality.table.horizontalHeaderItem(i).text() for i in range(len(HEADERS))] == HEADERS
    report = window.state.engine.check_quality()
    first = report.issues[0]
    assert quality.table.item(0, 0).text() == first.severity.capitalize()
    assert quality.table.item(0, 4).text() == first.recommendation
    assert quality.table.item(0, 5).text() in {
        "Safe, runs automatically",
        "Requires your approval",
        "Review only",
    }
    # orange only for what is urgent
    urgent = any(issue.severity == "high" for issue in report.issues)
    assert (quality.summary.property("tone") == "warning") == urgent
    assert "Recommended correction" in quality.detail.toPlainText()

    explorer = _show(qtbot, window, ExplorerPage)
    assert explorer.table.model().highlight_missing is True

    eda = _show(qtbot, window, EDAPage)
    assert eda.stats_table.model().highlight_missing is False
    eda.column_combo.setCurrentText("age")
    text = eda.column_text.toPlainText()
    assert "Statistics" in text and "Median" in text and "{" not in text

    cleaning = _show(qtbot, window, CleaningPage)
    cleaning.run(include_approval=False)
    _idle(qtbot, window)
    assert cleaning.result_label.property("tone") == "success"

    validation = _show(qtbot, window, ValidationPage)
    validation.refresh()
    _idle(qtbot, window)
    assert validation.status.property("tone") in {"success", "warning"}
    assert window.errors == []  # type: ignore[attr-defined]


def test_summary_tile_shows_name_left_and_value_right(qtbot) -> None:  # type: ignore[no-untyped-def]
    # A visible tile: Qt delivers resize events to hidden widgets only once they are shown.
    holder = QWidget()
    qtbot.addWidget(holder)
    card = SummaryCard("Rows", "1,000", holder)
    holder.resize(600, 200)
    holder.show()
    card.resize(300, 60)
    card.layout().activate()
    assert card.title_label.text() == "Rows"
    assert card.title_label.geometry().right() < card.value_label.geometry().left()
    assert (
        abs(card.title_label.geometry().center().y() - card.value_label.geometry().center().y())
        <= 2
    )
    assert card.value_label.alignment() & Qt.AlignmentFlag.AlignRight
    assert card.one_line
    # too narrow for one line: the name goes above the value instead of being cut off
    card.resize(60, 120)
    assert not card.one_line
    assert card.value_label.alignment() & Qt.AlignmentFlag.AlignLeft
    card.resize(400, 60)
    assert card.one_line
    card.set_value("1,000,000,000 (100.0%)")  # a long value is re-checked too
    card.resize(card._one_line_width() - 10, 60)
    assert not card.one_line


def test_overview_has_no_subtitle_line_but_keeps_the_tooltip(window: MainWindow) -> None:
    overview = window.page(OverviewPage)
    texts = [label.text() for label in overview.findChildren(QLabel)]
    assert overview.subtitle not in texts  # no line under the page title
    assert overview.findChild(QLabel, "pageSubtitle") is None
    # still explained in the sidebar tooltip (once a dataset is loaded)
    row = window.pages.index(overview)
    assert window.nav.item(row).toolTip() in {overview.subtitle, "Load a dataset first"}
    # only Import and About keep the line; the other pages explain themselves in the tooltip
    shown = [type(p).__name__ for p in window.pages if p.findChild(QLabel, "pageSubtitle")]
    assert shown == ["HomePage", "AboutPage"]
    assert all(page.subtitle for page in window.pages)


def test_tiles_tabs_and_chart_picker_styles() -> None:
    qss = stylesheet()
    card = qss.split("QFrame#card {", 1)[1].split("}", 1)[0]
    assert f"background: {theme.WHITE}" in card  # white tiles
    value = qss.split("QLabel#cardValue {", 1)[1].split("}", 1)[0]
    assert "font-size: 13pt" in value and "font-weight: 600" in value
    title = qss.split("QLabel#cardTitle {", 1)[1].split("}", 1)[0]
    assert "font-size: 9.5pt" in title and "font-weight: 400" in title
    tab = qss.split("QTabBar::tab {", 1)[1].split("}", 1)[0]
    assert f"border: 1px solid {theme.TOKENS['accent_border']}" in tab  # every tab is a box
    assert f"background: {theme.TOKENS['accent_bg']}" in tab  # that is not overlooked
    selected = qss.split("QTabBar::tab:selected {", 1)[1].split("}", 1)[0]
    assert f"border: 1px solid {theme.BLUE}" in selected
    assert f"background: {theme.BLUE}" in selected
    chart = qss.split('QComboBox#chartKind, QComboBox[variant="picker"] {', 1)[1].split("}", 1)[0]
    assert f"border: 1px solid {theme.BLUE}" in chart and theme.TOKENS["selected_soft"] in chart


def test_column_detail_shows_quiet_names_and_clear_values(
    qtbot,
    window: MainWindow,
    messy_csv: Path,  # type: ignore[no-untyped-def]
) -> None:
    _load(qtbot, window, messy_csv)
    eda = _show(qtbot, window, EDAPage)
    assert eda.chart_kind.objectName() == "chartKind"
    eda.column_combo.setCurrentText("age")
    document = eda.column_text.document()
    strong, quiet, muted = [], [], theme.TOKENS["text_secondary"].upper()
    block = document.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            fragment = it.fragment()
            if fragment.text().strip():
                form = fragment.charFormat()
                if form.fontWeight() >= 600:
                    strong.append(fragment.text())
                    assert form.fontWeight() < 700, fragment.text()  # no heavy bold
                elif form.foreground().color().name().upper() == muted:
                    quiet.append(fragment.text())
            it += 1
        block = block.next()
    assert {"age", "Statistics"} <= set(strong)  # headings and values
    assert {"Missing", "Mean", "Median"} <= set(quiet) and not set(quiet) & set(strong)
    frames = [document.rootFrame(), *document.rootFrame().childFrames()]
    tables = [f.frameFormat() for f in frames if f.frameFormat().isTableFormat()]
    assert len(tables) >= 4 and sum(t.border() > 0 for t in tables) >= 2  # boxed headings


def test_column_detail_html_escapes_values() -> None:
    from baba import BABA

    profile = BABA(data=pd.DataFrame({"c": ["<b>x</b>", "y", "y"]})).profile()["c"]
    html = column_detail_html(profile.to_dict())
    assert "<b>x</b>" not in html and "&lt;b&gt;x&lt;/b&gt;" in html


def test_sidebar_logo_and_tagline_are_white_without_a_plate(window: MainWindow) -> None:
    image = window.brand_logo.pixmap().toImage()
    inked = [
        image.pixelColor(x, y)
        for y in range(0, image.height(), 2)
        for x in range(0, image.width(), 2)
        if image.pixelColor(x, y).alpha() > 200
    ]
    assert inked, "the logo draws something"
    assert all(min(c.red(), c.green(), c.blue()) >= 240 for c in inked)  # white artwork
    qss = stylesheet()
    assert "QWidget#brandBox { background: transparent; }" in qss
    tagline_rule = qss[qss.index("QLabel#brandTagline {") :].split("}")[0]
    assert f"color: {theme.TOKENS['brand_on_sidebar']}" in tagline_rule
    assert theme.TOKENS["brand_on_sidebar"] == theme.WHITE


def test_svg_pixmap_recolours_only_when_asked(qtbot) -> None:  # type: ignore[no-untyped-def]
    from baba._brand import LOGO_SVG
    from baba.gui.widgets.brand import svg_pixmap

    def inks(pixmap) -> set[tuple[int, int, int]]:  # type: ignore[no-untyped-def]
        image = pixmap.toImage()
        return {
            (c.red(), c.green(), c.blue())
            for y in range(0, image.height(), 3)
            for x in range(0, image.width(), 3)
            if (c := image.pixelColor(x, y)).alpha() == 255
        }

    original = inks(svg_pixmap(LOGO_SVG, 120))
    assert QColor(theme.LOGO_INK).getRgb()[:3] in original  # default: the original ink
    assert inks(svg_pixmap(LOGO_SVG, 120, color="#ffffff")) == {(255, 255, 255)}


def test_analyze_tabs_are_organized(
    qtbot,
    window: MainWindow,
    messy_csv: Path,  # type: ignore[no-untyped-def]
) -> None:
    from baba.gui.pages.eda import (
        CORR_CHART_MIN_WIDTH,
        CORR_TABLE_MIN_WIDTH,
        MISSING_CHART_MIN_WIDTH,
    )

    _load(qtbot, window, messy_csv)
    eda = _show(qtbot, window, EDAPage)
    qtbot.waitUntil(lambda: eda.result is not None, timeout=60000)
    # Missing values: a coloured summary banner, the chart never squeezed to a sliver
    missing = eda.result.missing
    assert eda.missing_summary.objectName() == "statusText"
    assert eda.missing_summary.property("tone") == (
        "warning" if missing.total_missing else "success"
    )
    assert eda.missing_chart.minimumWidth() == MISSING_CHART_MIN_WIDTH
    # Correlation and Outliers: highlighted method pickers with buddy labels
    for combo in (eda.corr_method, eda.outlier_method):
        assert combo.property("variant") == "picker"
        assert any(lb.buddy() is combo for lb in eda.findChildren(QLabel, "pickerLabel"))
    # the strong-pairs list only shows when there are strong pairs
    result = eda.result.correlations[eda.corr_method.currentData()]
    result.strong_pairs = []
    eda.show_correlation()
    assert eda.corr_table.isHidden()
    assert eda.corr_status.text().startswith("No strong correlations")
    assert "Strongest: " in eda.corr_status.text()
    assert not eda.corr_status.property("tone")  # neither good nor bad
    result.strong_pairs = [("a<b>", "c", 0.912345)]
    eda.show_correlation()
    assert not eda.corr_table.isHidden()
    assert eda.corr_table.minimumWidth() == CORR_TABLE_MIN_WIDTH
    assert eda.corr_chart.minimumWidth() == CORR_CHART_MIN_WIDTH
    assert eda.corr_status.text().startswith("1 strong correlation")
    model = eda.corr_table.model()
    assert model.data(model.index(0, 0)) == "a<b>"  # shown as plain text
    # Scatter: sky-blue pickers with X / Y buddies, and Plot is an action button
    for combo in (eda.scatter_x, eda.scatter_y):
        assert combo.property("variant") == "sky"
        assert any(lb.buddy() is combo for lb in eda.findChildren(QLabel, "pickerLabel"))
    assert eda.plot_button.objectName() == "primary"
    qss = stylesheet()
    sky = qss[qss.index('QComboBox[variant="sky"] {') :].split("}")[0]
    assert theme.TOKENS["picker_bg"] in sky
    assert 'QComboBox[variant="picker"]' in qss and "QLabel#pickerLabel" in qss
    assert window.errors == []  # type: ignore[attr-defined]


def test_figure_widget_hides_the_replaced_chart_at_once(qtbot) -> None:  # type: ignore[no-untyped-def]
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
    from matplotlib.figure import Figure

    from baba.gui.widgets import FigureWidget

    widget = FigureWidget()
    qtbot.addWidget(widget)
    widget.show()
    widget.set_figure(Figure())
    first = widget.findChild(FigureCanvasQTAgg)
    widget.set_figure(Figure())
    assert first is not None and first.isHidden()  # no second chart painted behind
    # the layout shows the new chart on the next event-loop pass: one chart, never two
    qtbot.waitUntil(
        lambda: len([c for c in widget.findChildren(FigureCanvasQTAgg) if not c.isHidden()]) == 1,
        timeout=3000,
    )
    widget.clear()
    assert not [c for c in widget.findChildren(FigureCanvasQTAgg) if not c.isHidden()]


def test_action_buttons_look_like_the_passed_message(window: MainWindow) -> None:
    from baba.gui.pages import CleaningPage, ExportPage

    buttons = {
        "Run validation": window.page(ValidationPage).run_button,
        "Plot": window.page(EDAPage).plot_button,
        "Run safe operations": window.page(CleaningPage).run_safe_button,
        "Run safe + approved operations": window.page(CleaningPage).run_all_button,
        "Export everything to a folder…": window.page(ExportPage).all_button,
    }
    for text, button in buttons.items():
        assert button.text() == text
        assert button.objectName() == "primary", text
    qss = stylesheet()
    rule = qss[qss.index("QPushButton#primary {") :].split("}")[0]
    tokens = theme.TOKENS
    assert f"background: {tokens['action_bg']}" in rule
    assert f"color: {tokens['action_text']}" in rule
    assert "border-left" not in rule  # no darker accent edge
    # the same pale green and green edge as the "Validation passed" message
    assert tokens["action_bg"] == tokens["success_soft"]
    assert tokens["action_edge"] == tokens["success"]
    assert "QPushButton#navy" not in qss and "navy_button" not in tokens


def test_table_headings_are_readable_but_never_change_the_users_columns(qtbot) -> None:  # type: ignore[no-untyped-def]
    from baba.gui.widgets import make_table_view, set_frame

    view = make_table_view(empty="Nothing here.")
    qtbot.addWidget(view)
    frame = pd.DataFrame({"rows_before": [1, 2], "my_note": ["a", "b"]})
    horizontal, display = Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole
    align = Qt.ItemDataRole.TextAlignmentRole

    set_frame(view, frame)  # one of Baba's own tables
    head = [view.model().headerData(i, horizontal, display) for i in range(2)]
    assert head == ["Rows before", "My note"]
    # numbers have their heading on the right, text on the left
    assert view.model().headerData(0, horizontal, align) & int(Qt.AlignmentFlag.AlignRight)
    assert view.model().headerData(1, horizontal, align) & int(Qt.AlignmentFlag.AlignLeft)

    set_frame(view, frame, highlight_missing=True)  # the user's data
    head = [view.model().headerData(i, horizontal, display) for i in range(2)]
    assert head == ["rows_before", "my_note"]

    set_frame(view, frame.iloc[:0])
    view.resize(300, 200)
    assert not view.grab().isNull()  # the message for an empty table is painted


def test_a_table_on_screen_uses_the_full_width_when_it_is_filled(qtbot) -> None:  # type: ignore[no-untyped-def]
    from baba.gui.widgets import make_table_view, set_frame

    view = make_table_view()
    qtbot.addWidget(view)
    view.resize(900, 300)
    view.show()
    frame = pd.DataFrame({"count": [1, 2], "message": ["a", "b"]})
    for _ in range(2):  # filled for the first time, and again
        set_frame(view, frame)
        assert view.horizontalHeader().length() == view.viewport().width()
    # a number is not stretched away from its neighbours; the text beside it takes the room
    set_frame(view, frame[["message", "count"]])
    header = view.horizontalHeader()
    assert header.length() == view.viewport().width()
    assert header.sectionSize(1) < header.sectionSize(0)


def test_the_tiles_of_a_grid_share_one_arrangement(qtbot) -> None:  # type: ignore[no-untyped-def]
    from baba.gui.widgets import CardGrid

    grid = CardGrid(["Rows", "Missing cells"], columns=2)
    qtbot.addWidget(grid)
    grid.resize(900, 80)
    grid.show()
    grid.set_values({"Rows": "5", "Missing cells": "1"})
    assert {card.arrangement for card in grid.cards.values()} == {"full"}
    grid.set_values({"Missing cells": "1,000,000,000,000,000,000,000,000,000,000 (100.0%)"})
    assert {card.arrangement for card in grid.cards.values()} == {"stacked"}
