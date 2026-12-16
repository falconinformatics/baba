"""Baba design tokens: the single source of every colour used by Baba.

The Qt stylesheet (``baba/gui/resources/style.qss``), the matplotlib charts
(:mod:`baba.eda.visualization`) and the HTML report all read their colours
from here, so the desktop GUI, the charts and the report always match.

The official palette has five colours. They are used with restraint:

* primary - :data:`NAVY` (structure, sidebar, text) and :data:`BLUE`
  (primary actions, active states, links, chart accents);
* secondary - :data:`SKY`, :data:`GREY` and white (surfaces and highlights);
* accent - :data:`ORANGE`, kept for warnings and meaningful emphasis.

Every other value below is a tint or shade mixed from those colours, except
the semantic success/error colours, which must stay recognisable as such.
This module has no dependencies and is safe to import without the GUI.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Official palette (do not change)
# ---------------------------------------------------------------------------
NAVY = "#012050"  # deep navy
BLUE = "#105FB6"  # classic blue
SKY = "#B1D6F0"  # pale sky blue
GREY = "#DFE2E8"  # cool light grey
ORANGE = "#D14726"  # burnt orange
WHITE = "#FFFFFF"
#: Colour of the logo artwork itself (very dark navy-purple). Logo only.
LOGO_INK = "#0F013C"

PALETTE: dict[str, str] = {
    "deep_navy": NAVY,
    "classic_blue": BLUE,
    "pale_sky_blue": SKY,
    "cool_light_grey": GREY,
    "burnt_orange": ORANGE,
}


def mix(color: str, other: str, amount: float) -> str:
    """``color`` moved ``amount`` (0..1) of the way towards ``other``."""
    a = [int(color[i : i + 2], 16) for i in (1, 3, 5)]
    b = [int(other[i : i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * amount):02X}" for x, y in zip(a, b, strict=True))


def _luminance(color: str) -> float:
    def channel(value: int) -> float:
        c = value / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(int(color[i : i + 2], 16)) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(foreground: str, background: str) -> float:
    """WCAG 2 contrast ratio between two ``#RRGGBB`` colours."""
    hi, lo = sorted((_luminance(foreground), _luminance(background)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# ---------------------------------------------------------------------------
# Design tokens
# ---------------------------------------------------------------------------
#: Status green (success messages and action buttons) and its pale background.
SUCCESS = "#1E7A4C"
SUCCESS_SOFT = "#E5F2EB"

TOKENS: dict[str, str] = {
    # Surfaces
    "bg_app": mix(GREY, WHITE, 0.62),  # window canvas
    "bg_surface": WHITE,  # cards, tables, panels
    "bg_subtle": mix(GREY, WHITE, 0.78),  # alternating rows, quiet sections
    "bg_header": mix(GREY, WHITE, 0.45),  # table headers
    "border": GREY,
    "border_strong": mix(GREY, NAVY, 0.14),
    # Text
    "text": NAVY,
    "text_secondary": mix(NAVY, WHITE, 0.36),
    "text_disabled": mix(NAVY, WHITE, 0.62),
    "text_on_primary": WHITE,
    # Primary action and selection
    "primary": BLUE,
    "primary_hover": mix(BLUE, NAVY, 0.25),
    "primary_pressed": mix(BLUE, NAVY, 0.45),
    "primary_disabled": mix(BLUE, WHITE, 0.6),
    "focus": BLUE,
    "selected": SKY,
    "selected_soft": mix(SKY, WHITE, 0.55),
    "hover": mix(SKY, WHITE, 0.72),
    "link": BLUE,
    # Column / method pickers (sky blue, Analyze > Scatter)
    "picker_bg": mix(SKY, WHITE, 0.45),
    "picker_border": BLUE,
    # Window title bar (Windows): light grey with a soft top-to-bottom sheen
    "title_bar_top": mix(GREY, WHITE, 0.72),
    "title_bar_bottom": mix(GREY, WHITE, 0.2),
    "title_bar_text": NAVY,
    "title_bar_glyph": mix(NAVY, WHITE, 0.2),
    "title_bar_hover": mix(GREY, NAVY, 0.1),
    "title_bar_border": mix(GREY, NAVY, 0.08),
    # the standard Windows close-button red on hover
    "window_close_hover": "#C42B1C",
    # Sidebar
    "sidebar": NAVY,
    "sidebar_text": mix(GREY, WHITE, 0.4),
    "sidebar_text_muted": mix(NAVY, WHITE, 0.55),
    "sidebar_hover": mix(NAVY, WHITE, 0.09),
    # selected item: a pale sky-blue pill with navy text and icon
    "sidebar_active": mix(SKY, WHITE, 0.62),
    "sidebar_active_text": NAVY,
    "brand_on_sidebar": WHITE,  # logo and tagline directly on the navy sidebar
    "sidebar_rule": mix(NAVY, WHITE, 0.16),
    # Status
    "warning": ORANGE,
    "warning_text": mix(ORANGE, NAVY, 0.18),
    "warning_soft": mix(ORANGE, WHITE, 0.88),
    "success": SUCCESS,
    "success_soft": SUCCESS_SOFT,
    # Action buttons (Open a file, Run validation, Plot, Run ... operations, Export
    # everything): drawn like the green "passed" message, with slightly deeper text
    "action_bg": SUCCESS_SOFT,
    "action_text": mix(SUCCESS, NAVY, 0.3),
    "action_border": mix(SUCCESS, WHITE, 0.55),
    "action_edge": SUCCESS,
    "action_hover": mix(SUCCESS, WHITE, 0.8),
    "action_pressed": mix(SUCCESS, WHITE, 0.72),
    "error": "#B3261E",
    "error_soft": "#F8E4E2",
    "info": BLUE,
    "info_soft": mix(SKY, WHITE, 0.6),
    # Data cells
    "missing_cell": mix(ORANGE, WHITE, 0.9),
}

#: Severity of data quality findings.
SEVERITY_COLORS: dict[str, str] = {
    "high": TOKENS["error"],
    "medium": TOKENS["warning_text"],
    "low": BLUE,
    "info": TOKENS["text_secondary"],
}

# ---------------------------------------------------------------------------
# Chart palette
# ---------------------------------------------------------------------------
#: Categorical series, in a fixed order (blue/orange first: distinguishable
#: with the common forms of colour-vision deficiency). Never cycle by rank.
CHART_CATEGORICAL: tuple[str, ...] = (
    BLUE,
    ORANGE,
    NAVY,
    mix(BLUE, SKY, 0.5),
    mix(NAVY, GREY, 0.6),
    mix(ORANGE, WHITE, 0.45),
)
CHART: dict[str, str] = {
    "primary": BLUE,  # single-series bars, histograms, points
    "accent": ORANGE,  # outliers, values above a warning threshold
    "fill": SKY,  # box bodies, soft areas
    "edge": NAVY,  # box outlines, medians
    "ink": NAVY,  # titles
    "subtle": TOKENS["text_secondary"],  # axis labels and ticks
    "muted": mix(NAVY, GREY, 0.75),  # de-emphasised data
    "grid": mix(GREY, WHITE, 0.4),
    "spine": GREY,
    "background": WHITE,
}
#: Each detected column type keeps one colour wherever it appears.
TYPE_COLORS: dict[str, str] = {
    "numeric": BLUE,
    "categorical": NAVY,
    "boolean": mix(BLUE, SKY, 0.5),
    "datetime": mix(NAVY, GREY, 0.6),
    "mixed": ORANGE,
    "other": mix(ORANGE, WHITE, 0.45),
    "empty": mix(GREY, NAVY, 0.14),
}
#: Diverging scale for correlations: blue (negative) - neutral - orange (positive).
DIVERGING: tuple[str, ...] = (
    mix(BLUE, NAVY, 0.3),
    mix(BLUE, WHITE, 0.45),
    mix(GREY, WHITE, 0.5),
    mix(ORANGE, WHITE, 0.45),
    mix(ORANGE, NAVY, 0.2),
)
#: Brand shade ramp for single-series charts: light sky -> classic blue -> deep navy.
#: Bars and points take a shade from this ramp by value, so charts read as
#: blue-family tones rather than one flat colour.
CHART_SHADES: tuple[str, ...] = (
    mix(SKY, BLUE, 0.35),
    mix(SKY, BLUE, 0.7),
    BLUE,
    mix(BLUE, NAVY, 0.45),
    NAVY,
)

#: Sequential scale for the missing-value matrix (darker = missing).
SEQUENTIAL: tuple[str, ...] = (mix(GREY, WHITE, 0.6), NAVY)

FONT_STACK = '"Segoe UI", -apple-system, "Helvetica Neue", Roboto, Arial, sans-serif'


def qss_tokens() -> dict[str, str]:
    """Tokens for ``string.Template`` substitution in the Qt stylesheet."""
    return {**TOKENS, **{f"palette_{k}": v for k, v in PALETTE.items()}}
