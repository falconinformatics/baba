"""Brand constants shared by the GUI and the HTML report."""

from __future__ import annotations

from importlib import resources

NAME = "BABA"
TAGLINE = "Understand. Clean. Analyze."


def asset_text(name: str) -> str:
    """Text of a packaged brand asset (SVG) from ``baba.assets``."""
    return resources.files("baba.assets").joinpath(name).read_text(encoding="utf-8")
