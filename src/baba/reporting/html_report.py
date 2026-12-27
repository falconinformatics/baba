"""Self-contained HTML report (inline CSS, charts embedded as PNG data URIs)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from baba.exceptions import ConfigurationError
from baba.reporting._html import Html, css, esc, simple_css
from baba.reporting.sections import SECTIONS, Context, Section

if TYPE_CHECKING:
    from baba.engine import BABA


def section_keys() -> list[str]:
    """Keys of every available section, in report order."""
    return [s.key for s in SECTIONS]


def _chosen(keys: Iterable[str] | None) -> list[Section]:
    if keys is None:
        return list(SECTIONS)
    wanted = [keys] if isinstance(keys, str) else list(keys)
    unknown = [k for k in wanted if k not in section_keys()]
    if unknown or not wanted:
        raise ConfigurationError(
            f"Unknown report section(s): {', '.join(map(str, unknown)) or '(none given)'}. "
            f"Available: {', '.join(section_keys())}."
        )
    return [s for s in SECTIONS if s.key in wanted]


def build_report(
    engine: BABA,
    *,
    title: str,
    include_charts: bool = True,
    sections: Iterable[str] | None = None,
    notes: str = "",
    simple: bool = False,
) -> str:
    """Render the report for the engine's current data.

    ``sections`` selects sections by key (all by default; the order is fixed). ``notes`` is
    shown as text below the title. ``simple`` uses the basic markup Qt's rich text can show
    (the preview in the desktop application and its PDF export).
    """
    chosen = _chosen(sections)
    html = Html(simple=simple)
    context = Context(engine, html, include_charts)
    rows, columns = engine.shape
    generated = datetime.now(timezone.utc).strftime("%d %B %Y, %H:%M UTC").lstrip("0")
    facts = [("Generated", generated), ("Rows", f"{rows:,}"), ("Columns", f"{columns:,}")]
    remark = "".join(f"<p>{esc(line)}</p>" for line in notes.splitlines() if line.strip())
    top = html.title(title, facts)
    parts = "".join(
        html.section(number, section.key, section.title, section.build(context))
        for number, section in enumerate(chosen, start=1)
    )
    if simple:
        return (
            f"<html><head><title>{esc(title)}</title><style>{simple_css()}</style></head>"
            f"<body>{top}{remark}{parts}</body></html>"
        )
    nav = "".join(f'<a href="#{s.key}">{esc(s.title)}</a>' for s in chosen)
    intro = f"<section>{remark}</section>" if remark else ""
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{esc(title)}</title><style>{css()}</style></head><body>{top}"
        f'<div class="page"><nav><strong>Contents</strong>{nav}</nav>'
        f"<main>{intro}{parts}</main></div></body></html>"
    )


__all__ = ["SECTIONS", "build_report", "section_keys"]
