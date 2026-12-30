"""HTML building blocks of the report: styles, tables, cards and embedded charts.

All text goes through :func:`esc`, so column names and cell values are always shown as text
and can never add markup or scripts to the report.
"""

from __future__ import annotations

import base64
import html
import re
import struct
from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd

from baba._numbers import format_statistic
from baba.eda import visualization as viz
from baba.theme import BLUE, FONT_STACK, NAVY, SEVERITY_COLORS, TOKENS

if TYPE_CHECKING:
    from matplotlib.figure import Figure


#: Texts that are numbers, also with a sign, separators, a percent sign or a share behind them.
_NUMBER = re.compile(r"[-+]?[\d,]*\.?\d+ ?%?( \([\d.,]+%\))?|n/a")
#: Space below a table in the basic markup, where tables have no margin of their own.
_GAP = '<p style="font-size:5pt;margin:0">&nbsp;</p>'
#: The line under a section heading in the basic markup.
_RULE = (
    f'<table width="100%" cellspacing="0"><tr><td style="padding:0;border-bottom:1px solid '
    f'{TOKENS["border_strong"]}"><p style="font-size:2pt;margin:0">&nbsp;</p></td></tr></table>'
    f"{_GAP}"
)
#: The basic markup splits tables with more columns than this, so they fit an A4 page.
MAX_SIMPLE_COLUMNS = 8
#: Tables with more columns than this are set in smaller text.
MAX_ROOMY_COLUMNS = 11


def css() -> str:
    """Report stylesheet built from the design tokens (same colours as the application)."""
    t = TOKENS
    sev = SEVERITY_COLORS
    return f"""
*{{box-sizing:border-box}}
html{{scroll-behavior:smooth}}
body{{font-family:{FONT_STACK};margin:0;color:{t["text"]};background:{t["bg_app"]};
font-size:14px;line-height:1.55;-webkit-print-color-adjust:exact;print-color-adjust:exact}}
header{{background:linear-gradient(115deg,{NAVY} 35%,{BLUE});color:{t["bg_surface"]};
padding:36px 28px}}
header .band{{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;
gap:10px 32px;max-width:1362px;margin:0 auto}}
header h1{{margin:0;font-size:30px;font-weight:600;line-height:1.25;max-width:900px;
overflow-wrap:anywhere}}
header .facts{{margin:0;font-size:13.5px;color:{t["sidebar_text"]}}}
header .facts b{{color:{t["bg_surface"]};font-weight:600}}
.page{{display:grid;grid-template-columns:230px minmax(0,1100px);gap:32px;
justify-content:center;padding:32px 28px}}
nav{{position:sticky;top:24px;align-self:start;max-height:calc(100vh - 48px);overflow-y:auto;
font-size:13px}}
nav strong{{display:block;margin:0 0 8px 12px;font-size:12px;font-weight:600;
color:{t["text_secondary"]}}}
nav a{{display:block;padding:5px 12px;border-left:2px solid {t["border"]};
color:{t["text_secondary"]};text-decoration:none}}
nav a:hover{{color:{t["text"]};border-left-color:{BLUE};background:{t["selected_soft"]}}}
section{{background:{t["bg_surface"]};border:1px solid {t["border"]};border-radius:12px;
padding:26px 30px;margin-bottom:24px;scroll-margin-top:16px}}
h2{{margin:0 0 18px;font-size:20px;font-weight:600;color:{t["text"]};padding-bottom:12px;
border-bottom:1px solid {t["border"]}}}
h2 .number{{color:{BLUE};margin-right:10px}}
h3{{font-size:15px;font-weight:600;margin:26px 0 10px;color:{t["text"]}}}
a{{color:{t["link"]}}}
.cards{{display:grid;grid-template-columns:repeat(var(--columns),1fr);gap:12px;
margin:0 0 16px}}
.card{{border-radius:10px;padding:14px 16px;background:{t["selected_soft"]};text-align:center}}
.card .v{{font-size:21px;font-weight:600;color:{t["text"]}}}
.card .k{{font-size:12.5px;color:{t["text_secondary"]}}}
table{{border-collapse:collapse;width:100%;font-size:13px}}
th,td{{padding:8px 10px;text-align:left;vertical-align:top;
border-bottom:1px solid {t["border"]}}}
th{{background:{t["bg_header"]};color:{t["text"]};font-weight:600;position:sticky;top:0;
z-index:1;vertical-align:bottom}}
table.dense{{font-size:12px}}
.dense th,.dense td{{padding:7px 6px}}
.num{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}
tbody tr:hover td{{background:{t["bg_subtle"]}}}
tbody tr:last-child td{{border-bottom:none}}
.scroll{{overflow:auto;max-height:600px;margin:8px 0 16px;border:1px solid {t["border"]};
border-radius:8px}}
.facts-table td:first-child{{width:220px;color:{t["text_secondary"]}}}
.facts-table td{{overflow-wrap:anywhere}}
ul{{margin:8px 0 14px;padding-left:22px}}
li{{margin-bottom:4px}}
.note{{font-size:12.5px;color:{t["text_secondary"]};margin:8px 0}}
.sev-high,.sev-medium,.sev-low,.sev-info,.pass,.fail,.warn{{font-weight:600;white-space:nowrap}}
.sev-high{{color:{sev["high"]}}}.sev-medium{{color:{sev["medium"]}}}
.sev-low{{color:{sev["low"]}}}.sev-info{{color:{sev["info"]}}}
.pass{{color:{t["success"]}}}.fail{{color:{t["error"]}}}.warn{{color:{t["warning_text"]}}}
.charts{{display:flex;flex-wrap:wrap;justify-content:center;align-items:center;gap:20px;
margin:20px 0}}
.chart{{flex:0 1 calc(50% - 10px);min-width:min(340px,100%);margin:0;text-align:center}}
.chart img{{display:block;margin:0 auto;max-width:100%;height:auto}}
.charts.wide .chart,.chart:only-child{{flex-basis:min(720px,100%)}}
.tag{{display:inline-block;font-size:11.5px;padding:1px 8px;border-radius:10px;
background:{t["selected_soft"]};color:{t["text"]};margin:1px;white-space:nowrap}}
@media (max-width:960px){{
.page{{grid-template-columns:minmax(0,1fr);padding:20px 14px}}
nav{{position:static;max-height:none;columns:2}}
.cards{{grid-template-columns:repeat(auto-fit,minmax(140px,1fr))}}
section{{padding:20px 16px}}
}}
@media print{{
@page{{margin:14mm}}
body{{background:{t["bg_surface"]};font-size:11px}}
header{{padding:26px 20px;border-radius:8px}}
nav{{display:none}}
.page{{display:block;padding:16px 0}}
section{{border:none;padding:0;margin-bottom:22px}}
h2,h3{{break-after:avoid}}
table{{font-size:9.5px}}
th,td{{padding:4px 6px;overflow-wrap:anywhere}}
th{{position:static;white-space:normal}}
tr,.chart,.card{{break-inside:avoid}}
.scroll{{max-height:none;overflow:visible}}
a{{color:inherit;text-decoration:none}}
}}
"""


def simple_css() -> str:
    """Styles for Qt's rich text (preview and PDF), which knows only basic CSS."""
    t = TOKENS
    return f"""
body{{font-family:{FONT_STACK};color:{t["text"]};font-size:9pt}}
h1{{font-size:18pt;font-weight:600;color:{t["bg_surface"]};margin:0}}
h2{{font-size:14pt;font-weight:600;margin-top:26px;margin-bottom:4px;color:{t["text"]}}}
h3{{font-size:10.5pt;font-weight:600;margin-top:16px;margin-bottom:6px;color:{t["text"]}}}
.number{{color:{BLUE}}}
.facts{{color:{t["sidebar_text"]};font-size:9pt;margin:0}}
th{{background-color:{t["bg_header"]};text-align:left;font-size:8pt;font-weight:600;
padding:5px 6px}}
td{{font-size:8pt;padding:5px 6px;border-bottom:1px solid {t["border"]}}}
td.plain{{border:none}}
td.band{{border:none;padding:22px 16px}}
td.card{{border:none;padding:10px 6px}}
.v{{font-size:14pt;font-weight:600}}
.k,.note{{color:{t["text_secondary"]};font-size:8pt}}
.sev-high,.fail{{color:{t["error"]};font-weight:600}}
.sev-medium,.warn{{color:{t["warning_text"]};font-weight:600}}
.sev-low{{color:{t["link"]};font-weight:600}}
.sev-info{{color:{t["text_secondary"]};font-weight:600}}
.pass{{color:{t["success"]};font-weight:600}}
"""


def esc(value: Any) -> str:
    if value is None or value is pd.NA or value is pd.NaT:
        return ""
    if isinstance(value, (float, np.floating)):
        # the same plain-decimal policy as the GUI statistics: never 1.2e+06
        return html.escape(format_statistic(value))
    return html.escape(str(value))


class Raw(str):
    """Markup built by this package; :class:`Html` inserts it without escaping."""


def span(kind: str, text: Any) -> Raw:
    return Raw(f'<span class="{kind}">{esc(text)}</span>')


def _is_numeric(values: Iterable[Any]) -> bool:
    """Whether a table column holds numbers only (gaps allowed), so it is aligned right."""
    present = [v for v in values if v is not None and v is not pd.NA and v != ""]
    return bool(present) and all(
        not isinstance(v, (bool, np.bool_, Raw))
        and (
            isinstance(v, (int, float, np.integer, np.floating))
            or _NUMBER.fullmatch(str(v)) is not None
        )
        for v in present
    )


def _heading(name: str) -> str:
    """``missing_percent`` as "Missing percent"; short statistics in capitals."""
    if name in {"cv", "iqr"}:
        return name.upper()
    return name[:1].upper() + name[1:].replace("_", " ")


def _sized(image: str, width: int) -> str:
    """An embedded PNG with its size on the page; the pixel size stands in its first bytes."""
    data = image.split("base64,", 1)[1]
    pixels = struct.unpack(">II", base64.b64decode(data[:32])[16:24])
    height = round(width * pixels[1] / pixels[0])
    return image.replace("<img ", f'<img width="{width}" height="{height}" ', 1)


class Html:
    """Writes report elements, either for browsers or in the simple markup Qt understands."""

    def __init__(self, *, simple: bool = False) -> None:
        self.simple = simple

    @staticmethod
    def _cell(value: Any) -> str:
        if isinstance(value, Raw):
            return value
        if isinstance(value, (int, np.integer)) and not isinstance(value, bool):
            return f"{value:,}"
        return esc(value)

    def title(self, title: str, name: str, value: str) -> str:
        """The band at the top of the report: its title on the left, one fact on the right."""
        if self.simple:
            return (
                f'<table width="100%" cellspacing="0"><tr>'
                f'<td class="band" valign="middle" bgcolor="{NAVY}"><h1>{esc(title)}</h1></td>'
                f'<td class="band" width="40%" align="right" valign="middle" bgcolor="{NAVY}">'
                f'<p class="facts" align="right">{esc(name)}: {esc(value)}</p></td></tr></table>'
            )
        return (
            f'<header><div class="band"><h1>{esc(title)}</h1>'
            f'<p class="facts">{esc(name)}: <b>{esc(value)}</b></p></div></header>'
        )

    def section(self, number: int, key: str, title: str, body: str) -> str:
        heading = f'<h2><span class="number">{number}</span> {esc(title)}</h2>'
        rule = _RULE if self.simple else ""
        return f'<section id="{key}">{heading}{rule}{body}</section>'

    def table(self, headers: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
        cells = [list(row) for row in rows]
        if self.simple and len(headers) > MAX_SIMPLE_COLUMNS:
            # the first column names the row and is repeated in every part
            parts = -(-(len(headers) - 1) // (MAX_SIMPLE_COLUMNS - 1))
            size = -(-(len(headers) - 1) // parts)
            return "".join(
                self.table(
                    [headers[0], *headers[i : i + size]],
                    [[row[0], *row[i : i + size]] for row in cells],
                )
                for i in range(1, len(headers), size)
            )
        right = [_is_numeric(row[i] for row in cells) for i in range(len(headers))]
        kind = ' align="right"' if self.simple else ' class="num"'
        marks = [kind if r else "" for r in right]
        head = "".join(f"<th{m}>{esc(h)}</th>" for h, m in zip(headers, marks, strict=True))
        body = "".join(
            "<tr>"
            + "".join(f"<td{m}>{self._cell(c)}</td>" for c, m in zip(row, marks, strict=True))
            + "</tr>"
            for row in cells
        )
        dense = ' class="dense"' if len(headers) > MAX_ROOMY_COLUMNS else ""
        if self.simple:
            return (
                '<table cellspacing="0" cellpadding="0" width="100%">'
                f"<thead><tr>{head}</tr></thead>{body}</table>{_GAP}"
            )
        return (
            f'<div class="scroll"><table{dense}><thead><tr>{head}</tr></thead><tbody>{body}</tbody>'
            "</table></div>"
        )

    def facts(self, rows: Iterable[tuple[str, Any]]) -> str:
        """Names and their values, without a heading row."""
        width = ' width="30%"' if self.simple else ""
        body = "".join(
            f"<tr><td{width}>{esc(k)}</td><td>{self._cell(v)}</td></tr>" for k, v in rows
        )
        if self.simple:
            return f'<table cellspacing="0" cellpadding="0" width="100%">{body}</table>{_GAP}'
        return f'<div class="scroll"><table class="facts-table"><tbody>{body}</tbody></table></div>'

    def frame(self, frame: pd.DataFrame, limit: int | None = None) -> str:
        """One of Baba's own result tables, its column names written out."""
        shown = frame if limit is None else frame.head(limit)
        text = self.table(
            [_heading(str(c)) for c in frame.columns], shown.itertuples(index=False, name=None)
        )
        if len(shown) < len(frame):
            text += self.note(f"The first {len(shown):,} of {len(frame):,} rows are shown.")
        return text

    def cards(self, items: Iterable[tuple[str, Any]]) -> str:
        pairs = [(self._cell(v), esc(k)) for k, v in items]
        columns = len(pairs) if len(pairs) <= 5 else -(-len(pairs) // 2)  # full rows
        if self.simple:
            color = TOKENS["selected_soft"]
            cells = [
                f'<td class="card" width="{100 // columns}%" align="center" bgcolor="{color}">'
                f'<span class="v">{v}</span><br><span class="k">{k}</span></td>'
                for v, k in pairs
            ]
            rows = [cells[i : i + columns] for i in range(0, len(cells), columns)]
            body = "".join("<tr>" + "".join(row) + "</tr>" for row in rows)
            return f'<table cellspacing="6" width="100%">{body}</table>{_GAP}'
        body = "".join(
            f'<div class="card"><div class="v">{v}</div><div class="k">{k}</div></div>'
            for v, k in pairs
        )
        return f'<div class="cards" style="--columns:{columns}">{body}</div>'

    @staticmethod
    def image(fig: Figure, alt: str) -> str:
        return f'<img alt="{esc(alt)}" src="data:image/png;base64,{viz.figure_to_base64(fig)}">'

    def charts(self, images: Iterable[str], *, wide: bool = False) -> str:
        """Charts in the middle of the page: two beside each other, or one per row."""
        shown = list(images)
        if not shown:
            return ""
        if not self.simple:
            body = "".join(f'<figure class="chart">{image}</figure>' for image in shown)
            return f'<div class="charts{" wide" if wide else ""}">{body}</div>'
        columns = 1 if wide or len(shown) == 1 else 2
        width = 470 if columns == 1 else 325
        shown = [_sized(image, width) for image in shown]
        rows = []
        for i in range(0, len(shown), columns):
            row = shown[i : i + columns]
            span_ = ' colspan="2"' if len(row) < columns else ""
            cells = "".join(
                f'<td class="plain" align="center" valign="middle"{span_}>{image}</td>'
                for image in row
            )
            # one table per row, so a new page can start between two rows
            rows.append(f'<table cellspacing="0" width="100%"><tr>{cells}</tr></table>')
        return "".join(rows)

    @staticmethod
    def heading(text: str) -> str:
        return f"<h3>{esc(text)}</h3>"

    @staticmethod
    def note(text: str) -> str:
        return f'<p class="note">{esc(text)}</p>'

    @staticmethod
    def items(texts: Iterable[Any]) -> str:
        return "<ul>" + "".join(f"<li>{esc(t)}</li>" for t in texts) + "</ul>"
