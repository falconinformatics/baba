"""Brand identity: exact palette, tagline, packaged logo/icon and one theme for every output."""

from __future__ import annotations

import re
import struct
from importlib import resources
from pathlib import Path

import pytest

from baba import _brand, theme
from baba._brand import ICON_PNG, ICON_SVG, LOGO_PNG, LOGO_SVG, asset_bytes, asset_text

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "baba"
HEX = re.compile(r"#[0-9A-Fa-f]{6}\b")


def test_official_palette_is_exact() -> None:
    assert theme.PALETTE == {
        "deep_navy": "#012050",
        "classic_blue": "#105FB6",
        "pale_sky_blue": "#B1D6F0",
        "cool_light_grey": "#DFE2E8",
        "burnt_orange": "#D14726",
    }
    assert theme.LOGO_INK == "#0F013C"


def test_tagline_is_exact() -> None:
    assert _brand.TAGLINE == "Make Data Trustworthy."
    assert _brand.SUBLINE == "Understand. Clean. Analyze."
    assert _brand.RELIABLE_LINE == "Make Data Reliable."


def test_primary_roles_use_the_palette() -> None:
    t = theme.TOKENS
    assert t["sidebar"] == theme.NAVY
    assert t["text"] == theme.NAVY
    assert t["primary"] == theme.BLUE
    # selected sidebar item: pale sky-blue pill with navy text and icon
    assert t["sidebar_active"] == theme.mix(theme.SKY, theme.WHITE, 0.62)
    assert t["sidebar_active_text"] == theme.NAVY
    assert t["selected"] == theme.SKY
    assert t["border"] == theme.GREY
    assert t["warning"] == theme.ORANGE
    # charts are blue and cyan, with coral for what needs attention
    assert theme.CHART["primary"] == theme.CHART_BLUE
    assert theme.CHART["secondary"] == theme.CHART_CYAN
    assert theme.CHART["accent"] == theme.CHART_CORAL
    # the old bright brand blue is gone
    assert "#0082FB" not in {v.upper() for v in t.values()}


@pytest.mark.parametrize(
    ("fg", "bg"),
    [
        ("text", "bg_app"),
        ("text", "bg_surface"),
        ("text_secondary", "bg_surface"),
        ("text_secondary", "bg_app"),
        ("sidebar_text", "sidebar"),
        ("title_bar_text", "title_bar_top"),
        ("title_bar_text", "title_bar_bottom"),
        ("title_bar_glyph", "title_bar_bottom"),
        ("sidebar_text_muted", "sidebar"),
        ("sidebar_active_text", "sidebar_active"),
        ("primary", "sidebar_active"),  # highlighted chart picker, boxed headings
        ("brand_on_sidebar", "sidebar"),  # white logo and tagline on the navy sidebar
        ("text", "picker_bg"),  # Analyze > Scatter column pickers
        ("action_text", "action_bg"),  # action buttons (green, like "passed")
        ("action_text", "action_hover"),
        ("action_text", "action_pressed"),
        ("text_on_primary", "primary"),
        ("text_on_primary", "primary_hover"),
        ("accent_text", "accent_bg"),  # tabs and page tools
        ("accent_text", "accent_hover"),
        ("accent_text", "selected"),
        ("text", "selected"),
        ("text", "missing_cell"),
        ("warning_text", "bg_surface"),
        ("warning_text", "warning_soft"),
        ("warning_text", "warning_hover"),
        ("error", "error_soft"),
        ("success", "success_soft"),
    ],
)
def test_text_contrast_meets_wcag_aa(fg: str, bg: str) -> None:
    ratio = theme.contrast_ratio(theme.TOKENS[fg], theme.TOKENS[bg])
    assert ratio >= 4.5, f"{fg} on {bg}: {ratio:.2f}"


def test_mix_endpoints() -> None:
    assert theme.mix(theme.NAVY, theme.WHITE, 0) == theme.NAVY
    assert theme.mix(theme.NAVY, theme.WHITE, 1) == theme.WHITE


def test_colours_live_only_in_the_theme_module() -> None:
    """No hex colour literals in Python modules other than baba.theme."""
    offenders = [
        f"{path.relative_to(SRC)}: {match}"
        for path in SRC.rglob("*.py")
        if path.name != "theme.py"
        for match in HEX.findall(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_stylesheet_is_a_token_template() -> None:
    qss = resources.files("baba.gui.resources").joinpath("style.qss").read_text("utf-8")
    assert HEX.findall(qss) == [], "colours in style.qss must be ${token} placeholders"
    from string import Template

    placeholders = {m.group(1) for m in re.finditer(r"\$\{(\w+)\}", qss)}
    known = set(theme.qss_tokens()) | {
        "icon_chevron_down",
        "icon_chevron_up",
        "icon_check",
        "icon_dash",
    }
    assert placeholders <= known, placeholders - known
    rendered = Template(qss).substitute(
        {**theme.qss_tokens(), **dict.fromkeys(known - set(theme.qss_tokens()), "x.svg")}
    )
    assert "$" not in rendered


def _png_size(data: bytes) -> tuple[int, int]:
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def _viewbox_ratio(svg: str) -> float:
    match = re.search(r'viewBox="([-\d.]+) ([-\d.]+) ([\d.]+) ([\d.]+)"', svg)
    assert match
    return float(match.group(3)) / float(match.group(4))


def test_packaged_logo_matches_the_brand_masters() -> None:
    exported = ROOT / "branding" / "exported"
    if not exported.exists():
        pytest.skip("branding/ is only present in a source checkout")
    for name in (LOGO_SVG, ICON_SVG):
        assert asset_text(name) == (exported / name).read_text("utf-8")
    # the original dark navy-purple artwork, never recoloured
    assert 'fill="#0f013c"' in asset_text(LOGO_SVG)
    assert 'fill="#0f013c"' in asset_text(ICON_SVG)


def test_png_exports_keep_the_logo_proportions() -> None:
    width, height = _png_size(asset_bytes(LOGO_PNG))
    master = ROOT / "branding" / "exported" / "baba-logo.png"
    if master.exists():
        mw, mh = _png_size(master.read_bytes())
        assert abs(width / height - mw / mh) < 0.01
    # a horizontal logo, roughly 2.5:1 including its margin
    assert 2.2 < width / height < 2.9
    iw, ih = _png_size(asset_bytes(ICON_PNG))
    assert iw == ih  # padded to a square canvas, artwork not stretched


def test_source_artwork_is_kept() -> None:
    source = ROOT / "branding" / "source"
    if not source.exists():
        pytest.skip("branding/ is only present in a source checkout")
    for name in ("baba-logo.png", "baba-icon.png"):
        assert (source / name).stat().st_size > 100_000


def test_chart_palette_is_on_brand() -> None:
    from baba.eda import visualization as viz

    blue = theme.CHART_BLUE
    assert blue == viz.PRIMARY
    assert theme.CHART_CYAN == viz.SECONDARY
    assert theme.CHART_CORAL == viz.ACCENT
    assert viz.CATEGORICAL[:3] == (blue, theme.CHART_CYAN, theme.CHART_CORAL)
    assert len(set(viz.CATEGORICAL)) == len(viz.CATEGORICAL)
    assert viz.TYPE_COLORS["numeric"] == blue
