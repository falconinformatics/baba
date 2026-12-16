"""Brand constants and packaged brand assets, shared by the GUI and the HTML report.

The logo and icon artwork are the official Baba files (see ``branding/`` in the
source repository). They are used unchanged: same geometry, proportions and
colour (:data:`baba.theme.LOGO_INK`).
"""

from __future__ import annotations

import base64
from importlib import resources

NAME = "Baba"
#: How the product name is written in running text: the window title bar and the About page.
TITLE_NAME = "Baba"
#: Official tagline. Use it verbatim.
TAGLINE = "Make Data Trustworthy."
#: Secondary line shown under the tagline where there is room.
SUBLINE = "Understand. Clean. Analyze."
#: Second line of the desktop sidebar's logo box, under :data:`TAGLINE`.
RELIABLE_LINE = "Make Data Reliable."
#: The complete official tagline on one line (About page, README). Use it verbatim.
FULL_TAGLINE = "Make Data Trustworthy, Understand. Clean. Analyze."

LOGO_SVG = "baba-logo.svg"  # horizontal logo: symbol + wordmark
LOGO_PNG = "baba-logo.png"
ICON_SVG = "baba-icon.svg"  # geometric symbol only
ICON_PNG = "baba-icon.png"


def asset_text(name: str) -> str:
    """Text of a packaged brand asset (SVG) from ``baba.assets``."""
    return resources.files("baba.assets").joinpath(name).read_text(encoding="utf-8")


def asset_bytes(name: str) -> bytes:
    """Bytes of a packaged brand asset (PNG or SVG) from ``baba.assets``."""
    return resources.files("baba.assets").joinpath(name).read_bytes()


def asset_data_uri(name: str) -> str:
    """A ``data:`` URI for a packaged asset, for self-contained HTML."""
    mime = "image/svg+xml" if name.endswith(".svg") else "image/png"
    return f"data:{mime};base64,{base64.b64encode(asset_bytes(name)).decode('ascii')}"
