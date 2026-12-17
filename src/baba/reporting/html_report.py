"""Self-contained HTML report (inline CSS, charts embedded as PNG data URIs)."""

from __future__ import annotations

import html
from collections.abc import Iterable, Sequence
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

import numpy as np

from baba._brand import LOGO_SVG, SUBLINE, TAGLINE, asset_text
from baba._numbers import format_statistic
from baba._version import __version__
from baba.eda import visualization as viz
from baba.eda.correlation import CAUSATION_NOTE
from baba.eda.inference import CATEGORICAL, NUMERIC
from baba.eda.outliers import INTERPRETATION_NOTE
from baba.eda.overview import format_bytes
from baba.theme import FONT_STACK, NAVY, SEVERITY_COLORS, TOKENS

if TYPE_CHECKING:
    from matplotlib.figure import Figure

    from baba.engine import BABA


def _logo_svg() -> str:
    """The official Baba logo (original artwork and colour), inlined so the report
    stays a single self-contained file with no external requests."""
    svg = asset_text(LOGO_SVG).strip()
    # Inline SVG in HTML needs no namespace; dropping it keeps the report URL-free.
    svg = svg.replace(' xmlns="http://www.w3.org/2000/svg"', "", 1)
    return svg.replace("<svg ", '<svg role="img" aria-label="Baba logo" ', 1)


def _css() -> str:
    """Report stylesheet built from the Baba design tokens (same colours as the GUI)."""
    t = TOKENS
    sev = SEVERITY_COLORS
    return f"""
*{{box-sizing:border-box}}
body{{font-family:{FONT_STACK};margin:0;color:{t["text"]};background:{t["bg_app"]};
line-height:1.45}}
.topbar{{height:4px;background:{NAVY}}}
header{{background:{t["bg_surface"]};border-bottom:1px solid {t["border"]};padding:20px 40px;
display:flex;align-items:center;gap:36px;flex-wrap:wrap}}
header .brand{{display:flex;flex-direction:column;gap:4px;padding-right:36px;
border-right:1px solid {t["border"]}}}
header .logo svg{{height:52px;width:auto;display:block}}
header .tagline{{font-size:12.5px;font-weight:600;color:{t["text"]};white-space:nowrap}}
header .subline{{font-size:11.5px;color:{t["text_secondary"]};white-space:nowrap}}
header h1{{margin:0 0 4px;font-size:22px;color:{t["text"]}}}
header p{{margin:0;color:{t["text_secondary"]};font-size:13px}}
nav{{background:{NAVY};padding:9px 40px;font-size:13px;position:sticky;top:0;z-index:2}}
nav a{{margin-right:16px;color:{t["sidebar_text"]};text-decoration:none;white-space:nowrap}}
nav a:hover{{color:{t["bg_surface"]};text-decoration:underline}}
main{{padding:24px 40px;max-width:1400px}}
section{{background:{t["bg_surface"]};border:1px solid {t["border"]};border-radius:8px;
padding:18px 22px;margin-bottom:20px}}
h2{{margin-top:0;font-size:19px;color:{t["text"]};padding-bottom:8px;
border-bottom:2px solid {t["selected"]}}}
h3{{font-size:15px;margin:18px 0 8px;color:{t["text"]}}}
a{{color:{t["link"]}}}
.cards{{display:flex;flex-wrap:wrap;gap:12px}}
.card{{flex:1 1 150px;border:1px solid {t["border"]};border-top:3px solid {t["primary"]};
border-radius:8px;padding:10px 14px;background:{t["bg_surface"]}}}
.card .v{{font-size:20px;font-weight:600;color:{t["text"]}}}
.card .k{{font-size:12px;color:{t["text_secondary"]}}}
table{{border-collapse:collapse;width:100%;font-size:12.5px;margin:6px 0 10px}}
th,td{{border:1px solid {t["border"]};padding:5px 7px;text-align:left;vertical-align:top}}
th{{background:{t["bg_header"]};color:{t["text"]};position:sticky;top:0;z-index:1}}
tr:nth-child(even) td{{background:{t["bg_subtle"]}}}
.scroll{{overflow-x:auto;max-height:600px;overflow-y:auto}}
.note{{font-size:12.5px;color:{t["text_secondary"]};margin:6px 0}}
.sev-high{{color:{sev["high"]};font-weight:600}}
.sev-medium{{color:{sev["medium"]};font-weight:600}}
.sev-low{{color:{sev["low"]}}}.sev-info{{color:{sev["info"]}}}
.pass{{color:{t["success"]};font-weight:600}}.fail{{color:{t["error"]};font-weight:600}}
.warn{{color:{t["warning_text"]};font-weight:600}}
.charts{{display:flex;flex-wrap:wrap;gap:12px}}
.charts img{{max-width:100%;border:1px solid {t["border"]};border-radius:6px;
background:{t["bg_surface"]}}}
.chart{{flex:1 1 420px;max-width:640px}}
.tag{{display:inline-block;font-size:11px;padding:1px 7px;border-radius:10px;
background:{t["selected_soft"]};color:{t["text"]};margin:1px}}
footer{{padding:16px 40px;font-size:12px;color:{t["text_secondary"]};
border-top:1px solid {t["border"]}}}
@media print{{
body{{background:{t["bg_surface"]};font-size:11px}}
nav{{display:none}}
header{{padding:10px 0}}
main{{padding:0;max-width:none}}
section{{border:none;padding:0;margin-bottom:14px;break-inside:avoid-page}}
th{{position:static}}
.scroll{{max-height:none;overflow:visible}}
.chart{{break-inside:avoid}}
a{{color:inherit;text-decoration:none}}
}}
"""


SECTIONS = [
    ("overview", "Dataset overview"),
    ("types", "Data types"),
    ("profiling", "Column profiling"),
    ("statistics", "Statistical summary"),
    ("missing", "Missing values"),
    ("duplicates", "Duplicates"),
    ("quality", "Data quality"),
    ("visualizations", "Visualizations"),
    ("outliers", "Outliers"),
    ("recommendations", "Cleaning recommendations"),
    ("cleaning", "Cleaning performed"),
    ("comparison", "Before / after"),
    ("validation", "Validation"),
]


def esc(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (float, np.floating)):
        # the same plain-decimal policy as the GUI statistics: never 1.2e+06
        return html.escape(format_statistic(value))
    return html.escape(str(value))


def table(
    headers: Sequence[str], rows: Iterable[Sequence[Any]], raw_cols: set[int] | None = None
) -> str:
    raw = raw_cols or set()
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join(
        "<tr>"
        + "".join(f"<td>{cell if i in raw else esc(cell)}</td>" for i, cell in enumerate(row))
        + "</tr>"
        for row in rows
    )
    return (
        f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody>'
        "</table></div>"
    )


def cards(items: Iterable[tuple[str, Any]]) -> str:
    return (
        '<div class="cards">'
        + "".join(
            f'<div class="card"><div class="v">{esc(v)}</div><div class="k">{esc(k)}</div></div>'
            for k, v in items
        )
        + "</div>"
    )


def img(fig: Figure, alt: str) -> str:
    return (
        f'<div class="chart"><img alt="{esc(alt)}" '
        f'src="data:image/png;base64,{viz.figure_to_base64(fig)}"></div>'
    )


def _section(key: str, title: str, body: str) -> str:
    return f'<section id="{key}"><h2>{esc(title)}</h2>{body}</section>'


def build_report(engine: BABA, *, title: str, include_charts: bool = True) -> str:
    """Render the complete report for the engine's current data."""
    config = engine.config
    cleaned = len(engine.history) > 0
    overview = engine.overview()
    profile = engine.profile()
    missing = engine.missing_values()
    quality = engine.check_quality()
    pearson = engine.correlations("pearson")
    spearman = engine.correlations("spearman")
    iqr = engine.outliers("iqr")
    zscore = engine.outliers("zscore")
    plan = engine.suggest_cleaning()
    source = engine.source_info
    parts: list[str] = []

    state_note = (
        "Analysis below describes the <b>cleaned</b> data; the before/after section compares it "
        "with the data as loaded."
        if cleaned
        else "Analysis below describes the data as loaded (no cleaning applied)."
    )

    # 1-2. Overview and dimensions
    body = cards(
        [
            ("Rows", f"{overview.rows:,}"),
            ("Columns", overview.columns),
            ("Missing cells", f"{overview.missing_cells:,} ({overview.missing_percent:.1f}%)"),
            ("Completeness", f"{overview.completeness_percent:.1f}%"),
            ("Duplicate rows", f"{overview.duplicate_rows:,}"),
            ("Empty rows", overview.empty_rows),
            ("Empty columns", len(overview.empty_columns)),
            ("Memory", format_bytes(overview.memory_bytes)),
        ]
    )
    body += f'<p class="note">{state_note}</p>'
    src_rows = [("Source type", source.source_type), ("File", source.path or "(DataFrame)")]
    if source.encoding:
        src_rows.append(("Encoding", source.encoding))
    if source.delimiter:
        src_rows.append(("Delimiter", repr(source.delimiter)))
    if source.sheet_name:
        src_rows.append(("Sheet", source.sheet_name))
    body += table(["Property", "Value"], src_rows)
    if source.warnings:
        body += (
            "<h3>Import notes</h3><ul>"
            + "".join(f"<li>{esc(w)}</li>" for w in source.warnings)
            + "</ul>"
        )
    if overview.quality_indicators:
        body += (
            "<h3>Quality indicators</h3><ul>"
            + "".join(f"<li>{esc(i)}</li>" for i in overview.quality_indicators)
            + "</ul>"
        )
    parts.append(_section("overview", "1. Dataset overview & dimensions", body))

    # 3. Data types
    body = table(
        ["Semantic type", "Columns"], [(t, n) for t, n in overview.type_counts.items() if n]
    )
    body += table(
        ["Column", "Semantic type", "Storage dtype"],
        [(c, overview.column_types[c], overview.storage_dtypes[c]) for c in overview.column_types],
    )
    parts.append(_section("types", "2. Data type distribution", body))

    # 4. Column profiling
    rows = []
    for p in profile:
        rows.append(
            (
                p.name,
                p.semantic_type,
                p.non_null,
                p.missing,
                f"{p.missing_percent:.1f}%",
                p.distinct,
                p.unique,
                p.mode,
                ", ".join(p.representative_values[:3]),
                " ".join(f'<span class="tag">{esc(f)}</span>' for f in p.flags),
            )
        )
    body = table(
        [
            "Column",
            "Type",
            "Non-null",
            "Missing",
            "Missing %",
            "Distinct",
            "Unique",
            "Mode",
            "Examples",
            "Flags",
        ],
        rows,
        raw_cols={9},
    )
    cat_profiles = [p for p in profile if p.categorical is not None]
    for p in cat_profiles[: config.max_plot_columns]:
        assert p.categorical is not None
        stats = p.categorical
        body += f"<h3>{esc(p.name)} - top values ({stats.distinct} distinct)</h3>"
        body += table(
            ["Value", "Count", "Share of non-null"],
            [(v, c, f"{100 * s:.1f}%") for v, c, s in stats.top_values[:10]],
        )
        if stats.truncated:
            body += (
                f'<p class="note">{stats.distinct - len(stats.top_values)} less frequent '
                "values not shown.</p>"
            )
    date_profiles = [p for p in profile if p.datetime is not None]
    if date_profiles:
        body += "<h3>Date columns</h3>" + table(
            ["Column", "Valid", "Invalid", "Min", "Max", "Range (days)", "Format", "Notes"],
            [
                (
                    p.name,
                    p.datetime.valid_count,
                    p.datetime.invalid_count,
                    p.datetime.min,
                    p.datetime.max,
                    p.datetime.range_days,
                    p.datetime.format,
                    "; ".join(p.datetime.notes),
                )
                for p in date_profiles
                if p.datetime is not None
            ],
        )
    parts.append(_section("profiling", "3. Column-level profiling", body))

    # 8. Statistical summaries
    numeric = [p for p in profile if p.numeric is not None]
    if numeric:
        body = table(
            [
                "Column",
                "Count",
                "Mean",
                "Median",
                "Std",
                "Variance",
                "Min",
                "Q1",
                "Q3",
                "Max",
                "Range",
                "IQR",
                "Skewness",
                "Kurtosis",
                "Mode",
                "Notes",
            ],
            [
                (
                    p.name,
                    n.count,
                    n.mean,
                    n.median,
                    n.std,
                    n.variance,
                    n.min,
                    n.q1,
                    n.q3,
                    n.max,
                    n.range,
                    n.iqr,
                    n.skewness,
                    n.kurtosis,
                    n.mode,
                    "; ".join(n.notes),
                )
                for p in numeric
                if (n := p.numeric) is not None
            ],
        )
        body += (
            '<p class="note">Std/variance use the sample estimator (n-1); skewness and '
            "kurtosis (excess) are bias-corrected. Statistics needing more observations "
            "than available are left blank.</p>"
        )
    else:
        body = '<p class="note">No numeric columns.</p>'
    parts.append(_section("statistics", "4. Statistical summary (numeric columns)", body))

    # 5. Missing values
    body = cards(
        [
            ("Missing cells", f"{missing.total_missing:,}"),
            ("Missing %", f"{missing.missing_percent:.2f}%"),
            ("Columns affected", missing.affected_columns),
            ("Rows with missing", f"{missing.rows_with_missing:,}"),
            ("Complete rows", f"{missing.complete_rows:,}"),
        ]
    )
    if missing.columns:
        body += table(
            ["Column", "Type", "Missing", "Missing %", "Non-null", "Suggestion"],
            [
                (
                    c.column,
                    c.semantic_type,
                    c.missing,
                    f"{c.missing_percent:.1f}%",
                    c.non_null,
                    c.suggestion,
                )
                for c in missing.columns
            ],
        )
    if missing.patterns:
        body += "<h3>Shared missing patterns</h3>" + table(
            ["Columns missing in the same rows", "Rows"],
            [(", ".join(p.columns), p.rows_affected) for p in missing.patterns],
        )
    if missing.correlated_pairs:
        body += "<h3>Correlated missingness</h3>" + table(
            ["Column A", "Column B", "Nullity correlation"], missing.correlated_pairs
        )
    body += (
        '<p class="note">Missing values are not necessarily errors; treatments are '
        "suggestions to review.</p>"
    )
    if include_charts and missing.total_missing:
        body += (
            '<div class="charts">'
            + img(viz.missing_values_chart(engine.data, config), "Missing values")
            + img(viz.missing_matrix(engine.data, config), "Missing matrix")
            + "</div>"
        )
    parts.append(_section("missing", "5. Missing-value analysis", body))

    # 6. Duplicates
    body = cards(
        [
            ("Exact duplicate rows", overview.duplicate_rows),
            ("Share of rows", f"{overview.duplicate_percent:.2f}%"),
        ]
    )
    body += (
        '<p class="note">Exact duplicates repeat every column of an earlier row. '
        "Duplicates by key columns can be removed with an approved operation.</p>"
    )
    parts.append(_section("duplicates", "6. Duplicate analysis", body))

    # 7. Quality
    if quality.issues:
        body = cards([(s.title(), n) for s, n in quality.severity_counts().items()])
        body += table(
            [
                "ID",
                "Severity",
                "Issue",
                "Columns",
                "Affected",
                "Description",
                "Recommendation",
                "Automation",
            ],
            [
                (
                    i.issue_id,
                    f'<span class="sev-{i.severity}">{esc(i.severity)}</span>',
                    i.title,
                    ", ".join(i.columns),
                    i.affected_count,
                    i.description,
                    i.recommendation,
                    "safe (automatic)"
                    if i.safe_to_automate
                    else ("needs approval" if i.operation else "review only"),
                )
                for i in quality.issues
            ],
            raw_cols={1},
        )
    else:
        body = "<p>No data quality issues detected.</p>"
    parts.append(_section("quality", "7. Data quality findings", body))

    # 9. Visualizations
    body = ""
    if include_charts:
        data = engine.data
        numeric_cols = [c for c, t in overview.column_types.items() if t == NUMERIC]
        cat_cols = [
            p.name
            for p in profile
            if p.semantic_type == CATEGORICAL
            and p.categorical is not None
            and not p.categorical.high_cardinality
            and not p.is_potential_identifier
        ]
        charts: list[str] = []
        for col in numeric_cols[: config.max_plot_columns]:
            charts.append(img(viz.histogram(data[col], config), f"Histogram {col}"))
            charts.append(img(viz.boxplot(data[col], config), f"Box plot {col}"))
        for col in cat_cols[: config.max_plot_columns]:
            charts.append(img(viz.bar_chart(data[col], config), f"Bar chart {col}"))
        if not pearson.matrix.empty:
            charts.append(
                img(
                    viz.correlation_heatmap(pearson.matrix, "Pearson correlation", config),
                    "Pearson heatmap",
                )
            )
            charts.append(
                img(
                    viz.correlation_heatmap(spearman.matrix, "Spearman correlation", config),
                    "Spearman heatmap",
                )
            )
        for a, b, _ in pearson.strong_pairs[:6]:
            charts.append(img(viz.scatter_plot(data, a, b, config), f"Scatter {a} vs {b}"))
        if len(numeric_cols) > config.max_plot_columns or len(cat_cols) > config.max_plot_columns:
            body += (
                f'<p class="note">Charts are limited to the first {config.max_plot_columns} '
                "columns of each type.</p>"
            )
        body += (
            '<div class="charts">' + "".join(charts) + "</div>"
            if charts
            else "<p>No chartable columns.</p>"
        )
    else:
        body = '<p class="note">Charts were disabled for this report.</p>'
    corr_body = ""
    for result in (pearson, spearman):
        if result.strong_pairs:
            corr_body += (
                f"<h3>Strong {result.method} correlations (|r| &ge; "
                f"{config.strong_correlation})</h3>"
                + table(["Column A", "Column B", "r"], result.strong_pairs)
            )
    if pearson.excluded:
        corr_body += (
            '<p class="note">Excluded from correlation: '
            + esc("; ".join(f"{k} ({v})" for k, v in pearson.excluded.items()))
            + "</p>"
        )
    corr_body += f'<p class="note">{esc(CAUSATION_NOTE)}</p>'
    parts.append(_section("visualizations", "8. Visualizations & correlation", body + corr_body))

    # 10. Outliers
    body = f'<p class="note">{esc(INTERPRETATION_NOTE)}</p>'
    out_rows = []
    for name in iqr.columns:
        iq, zs = iqr.columns[name], zscore.columns[name]
        out_rows.append(
            (
                name,
                iq.count if iq.applicable else "n/a",
                f"{iq.percent:.2f}%" if iq.applicable else "",
                iq.lower,
                iq.upper,
                zs.count if zs.applicable else "n/a",
                zs.lower,
                zs.upper,
                "; ".join(filter(None, [iq.reason, zs.reason, *iq.notes, *zs.notes])),
            )
        )
    body += (
        table(
            [
                "Column",
                "IQR outliers",
                "IQR %",
                "IQR lower",
                "IQR upper",
                "Z-score outliers",
                "Z lower",
                "Z upper",
                "Notes",
            ],
            out_rows,
        )
        if out_rows
        else "<p>No numeric columns.</p>"
    )
    parts.append(_section("outliers", "9. Outlier analysis", body))

    # 11. Recommendations
    if plan.operations:
        body = table(
            ["ID", "Operation", "Category", "Columns", "Why", "Risks"],
            [
                (
                    op.op_id,
                    op.label,
                    "safe" if op.is_safe else "needs approval",
                    ", ".join(op.columns) or "all",
                    op.rationale,
                    op.risks,
                )
                for op in plan
            ],
        )
    else:
        body = "<p>No cleaning operations recommended for the current data.</p>"
    if plan.notes:
        body += "<h3>Notes</h3><ul>" + "".join(f"<li>{esc(n)}</li>" for n in plan.notes) + "</ul>"
    parts.append(_section("recommendations", "10. Cleaning recommendations", body))

    # 12. Cleaning performed
    records = engine.history.records
    if records:
        body = table(
            [
                "ID",
                "Operation",
                "Status",
                "Columns",
                "Rows before",
                "Rows after",
                "Affected rows",
                "Affected cells",
                "Verified",
                "Warnings / errors",
            ],
            [
                (
                    r.operation_id,
                    r.method,
                    r.status,
                    ", ".join(r.columns) or "all",
                    r.rows_before,
                    r.rows_after,
                    r.affected_rows,
                    r.affected_cells,
                    "" if r.verified is None else ("yes" if r.verified else "no"),
                    "; ".join([*r.warnings, r.error or ""]).strip("; "),
                )
                for r in records
            ],
        )
    else:
        body = "<p>No cleaning operations have been applied.</p>"
    parts.append(_section("cleaning", "11. Cleaning operations performed", body))

    # 13-14. Comparison and validation
    if records:
        validation = engine.validate()
        body = table(
            ["Metric", "Before", "After", "Change"],
            validation.comparison.itertuples(index=False, name=None),
        )
        if validation.dtype_changes:
            body += "<h3>Data type changes</h3>" + table(
                ["Column", "Before", "After"],
                [(d["column"], d["before"], d["after"]) for d in validation.dtype_changes],
            )
        parts.append(_section("comparison", "12. Before-and-after comparison", body))
        status = (
            '<p class="pass">Validation passed.</p>'
            if validation.passed
            else '<p class="fail">Validation failed - see checks below.</p>'
        )
        body = status + table(
            ["Check", "Result", "Severity", "Details"],
            [
                (
                    c.name,
                    '<span class="pass">pass</span>'
                    if c.passed
                    else f'<span class="{"fail" if c.severity == "error" else "warn"}">fail</span>',
                    c.severity,
                    c.message,
                )
                for c in validation.checks
            ],
            raw_cols={1},
        )
        if validation.warnings:
            body += (
                "<h3>Warnings</h3><ul>"
                + "".join(f"<li>{esc(w)}</li>" for w in validation.warnings)
                + "</ul>"
            )
        parts.append(_section("validation", "13. Validation results", body))
    else:
        parts.append(
            _section(
                "comparison", "12. Before-and-after comparison", "<p>Available after cleaning.</p>"
            )
        )
        parts.append(
            _section("validation", "13. Validation results", "<p>Available after cleaning.</p>")
        )

    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    nav = "".join(f'<a href="#{k}">{esc(t)}</a>' for k, t in SECTIONS)
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{esc(title)}</title><style>{_css()}</style></head><body>"
        '<div class="topbar"></div>'
        f'<header><div class="brand"><div class="logo">{_logo_svg()}</div>'
        f'<div class="tagline">{esc(TAGLINE)}</div>'
        f'<div class="subline">{esc(SUBLINE)}</div></div>'
        f"<div><h1>{esc(title)}</h1><p>Generated {generated} by Baba {__version__}. "
        f"{overview.rows:,} rows x {overview.columns} columns.</p></div></header>"
        f"<nav>{nav}</nav><main>{''.join(parts)}</main>"
        f"<footer>{esc(TAGLINE)} Generated locally by Baba {__version__}; "
        "no data left this computer. This report is self-contained and works offline.</footer>"
        "</body></html>"
    )
