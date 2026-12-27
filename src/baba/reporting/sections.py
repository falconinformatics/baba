"""The sections of the HTML report. Each builder returns the body of one section."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from baba import charts
from baba._numbers import significant
from baba.eda import visualization as viz
from baba.eda.correlation import CAUSATION_NOTE
from baba.eda.inference import CATEGORICAL, NUMERIC
from baba.eda.outliers import INTERPRETATION_NOTE
from baba.eda.overview import format_bytes
from baba.eda.profiling import ColumnProfile
from baba.reporting._html import Html, Raw, esc, span
from baba.results import REMAINING

if TYPE_CHECKING:
    from matplotlib.figure import Figure

    from baba.engine import BABA

#: Kendall's tau is added to the report up to this many numeric columns.
MAX_KENDALL_COLUMNS = 25


@dataclass
class Context:
    engine: BABA
    html: Html
    charts: bool = True

    def images(self, *figures: tuple[Callable[[], Figure], str], wide: bool = False) -> str:
        """Charts are only drawn when the report includes them."""
        if not self.charts:
            return ""
        return self.html.charts((self.html.image(draw(), alt) for draw, alt in figures), wide=wide)


def _dataset(c: Context) -> str:
    source, overview = c.engine.source_info, c.engine.overview("original")
    rows = [
        ("Dataset", Path(source.path).name if source.path else "(DataFrame)"),
        ("Source type", source.source_type),
        ("File", source.path or "(DataFrame)"),
        ("Rows as loaded", f"{overview.rows:,}"),
        ("Columns as loaded", overview.columns),
        ("Memory as loaded", format_bytes(overview.memory_bytes)),
    ]
    return c.html.facts(rows)


def _import(c: Context) -> str:
    source = c.engine.source_info
    rows: list[tuple[str, object]] = [("Source type", source.source_type)]
    if source.encoding:
        rows.append(("Encoding", source.encoding))
    if source.delimiter:
        rows.append(("Delimiter", repr(source.delimiter)))
    if source.sheet_name:
        rows.append(("Worksheet", source.sheet_name))
    body = c.html.facts(rows)
    if source.warnings:
        body += c.html.heading("Import notes") + c.html.items(source.warnings)
    return body


def _overview(c: Context) -> str:
    o, h = c.engine.overview(), c.html
    body = h.cards(
        [
            ("Rows", f"{o.rows:,}"),
            ("Columns", o.columns),
            ("Missing cells", f"{o.missing_cells:,} ({o.missing_percent:.1f}%)"),
            ("Completeness", f"{o.completeness_percent:.1f}%"),
            ("Duplicate rows", f"{o.duplicate_rows:,}"),
            ("Empty rows", o.empty_rows),
            ("Empty columns", len(o.empty_columns)),
            ("Memory", format_bytes(o.memory_bytes)),
        ]
    )
    if o.quality_indicators:
        body += h.items(o.quality_indicators)
    body += c.images(
        (lambda: charts.type_composition(o), "Column types"),
        (lambda: charts.data_shares(o), "Available, complete and unique data"),
    )
    body += h.heading("Data type distribution")
    body += h.table(["Semantic type", "Columns"], [(t, n) for t, n in o.type_counts.items() if n])
    return body + h.table(
        ["Column", "Semantic type", "Stored as"],
        [(name, o.column_types[name], o.storage_dtypes[name]) for name in o.column_types],
    )


def _readable(p: ColumnProfile, text: str | None) -> str | None:
    """A stored number without the digits of binary rounding (85160.3575, not
    85160.35750000001); every other value as it is."""
    if text is None or p.numeric is None or len(text) <= 13:
        return text
    try:
        number = float(text)
    except ValueError:
        return text
    return text if number.is_integer() else significant(number, 12)


def _profiling(c: Context) -> str:
    profile, h = c.engine.profile(), c.html
    body = h.table(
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
        [
            (
                p.name,
                p.semantic_type,
                p.non_null,
                p.missing,
                f"{p.missing_percent:.1f}%",
                p.distinct,
                p.unique,
                _readable(p, p.mode),
                ", ".join(str(_readable(p, v)) for v in p.representative_values[:3]),
                Raw(" ".join(span("tag", f) for f in p.flags)),
            )
            for p in profile
        ],
    )
    categorical = profile.categorical_frame()
    if len(categorical):
        body += h.heading("Categorical columns") + h.frame(categorical)
    shown = [p for p in profile if p.categorical is not None][: c.engine.config.max_plot_columns]
    for p in shown:
        assert p.categorical is not None
        stats = p.categorical
        if not stats.top_values or stats.top_values[0][1] < 2:
            continue  # every value occurs once: a list of them says nothing
        body += h.heading(f"{p.name} - top values ({stats.distinct} distinct)")
        body += h.table(
            ["Value", "Count", "Share of non-null"],
            [(v, n, f"{100 * s:.1f}%") for v, n, s in stats.top_values[:10]],
        )
        if stats.truncated:
            body += h.note(
                f"{stats.distinct - len(stats.top_values)} less frequent values not shown."
            )
    dates = profile.datetime_frame()
    if len(dates):
        body += h.heading("Date columns") + h.frame(dates)
    return body


def _statistics(c: Context) -> str:
    frame, h = c.engine.profile().numeric_frame(), c.html
    if frame.empty:
        return h.note("No numeric columns.")
    first = ["column", "count", "missing", "mean", "median", "mode", "std", "variance"]
    first += ["skewness", "kurtosis", "cv", "zeros", "negatives"]
    second = ["column", "min", "p1", "p5", "p10", "q1", "median", "q3", "p90", "p95", "p99", "max"]
    second += ["range", "iqr"]
    body = h.heading("Centre, spread and shape") + h.frame(frame[first])
    body += h.heading("Range and percentiles") + h.frame(frame[second])
    notes = [
        f"{p.name}: {'; '.join(p.numeric.notes)}"
        for p in c.engine.profile()
        if p.numeric is not None and p.numeric.notes
    ]
    if notes:
        body += h.items(notes)
    return body + h.note(
        "Std and variance use the sample estimator (n-1); skewness and kurtosis (excess) are "
        "bias-corrected; cv is std divided by the absolute mean. Statistics that need more "
        "observations than available are left blank."
    )


def _missing(c: Context) -> str:
    m, h = c.engine.missing_values(), c.html
    body = h.cards(
        [
            ("Missing cells", f"{m.total_missing:,}"),
            ("Missing %", f"{m.missing_percent:.2f}%"),
            ("Columns affected", m.affected_columns),
            ("Rows with missing", f"{m.rows_with_missing:,}"),
            ("Complete rows", f"{m.complete_rows:,}"),
        ]
    )
    if m.columns:
        body += h.table(
            ["Column", "Type", "Missing", "Missing %", "Non-null", "Suggestion"],
            [
                (
                    x.column,
                    x.semantic_type,
                    x.missing,
                    f"{x.missing_percent:.1f}%",
                    x.non_null,
                    x.suggestion,
                )
                for x in m.columns
            ],
        )
    if m.patterns:
        body += h.heading("Shared missing patterns") + h.table(
            ["Columns missing in the same rows", "Rows"],
            [(", ".join(p.columns), p.rows_affected) for p in m.patterns],
        )
    if m.correlated_pairs:
        body += h.heading("Correlated missingness") + h.table(
            ["Column A", "Column B", "Nullity correlation"], m.correlated_pairs
        )
    if m.total_missing:
        config = c.engine.config
        data = c.engine._frame("current")
        body += c.images(
            (lambda: viz.missing_values_chart(data, config), "Missing values"),
            (lambda: viz.missing_matrix(data, config), "Missing matrix"),
        )
    return body


def _correlation(c: Context) -> str:
    h, engine = c.html, c.engine
    results = [engine.correlations("pearson"), engine.correlations("spearman")]
    if len(results[0].matrix) <= MAX_KENDALL_COLUMNS:
        results.append(engine.correlations("kendall"))
    if results[0].matrix.empty:
        return h.note("At least two numeric columns that vary are needed for a correlation.")
    body = c.images(
        *(
            (
                lambda r=r: viz.correlation_heatmap(
                    r.matrix, f"{r.method.title()} correlation", engine.config
                ),
                f"{r.method.title()} heatmap",
            )
            for r in results
        ),
        wide=True,
    )
    for result in results:
        pairs = result.pairs_frame().head(15)
        if len(pairs):
            body += h.heading(f"Strongest {result.method.title()} correlations")
            body += h.table(
                ["Column A", "Column B", "r", "Direction", "Rows used"],
                [
                    (a, b, f"{r:.3f}", *others)
                    for a, b, r, *others in pairs.itertuples(index=False, name=None)
                ],
            )
    body += "".join(h.note(n) for n in dict.fromkeys(n for r in results for n in r.notes))
    if results[0].excluded:
        listed = "; ".join(f"{k} ({v})" for k, v in results[0].excluded.items())
        body += h.note(f"Left out of the correlation: {listed}")
    return body + ("" if CAUSATION_NOTE in results[0].notes else h.note(CAUSATION_NOTE))


def _outliers(c: Context) -> str:
    h = c.html
    iqr, zscore = c.engine.outliers("iqr"), c.engine.outliers("zscore")
    rows = []
    for name in iqr.columns:
        i, z = iqr.columns[name], zscore.columns[name]
        rows.append(
            (
                name,
                i.count if i.applicable else "n/a",
                f"{i.percent:.2f}%" if i.applicable else "",
                i.lower,
                i.upper,
                z.count if z.applicable else "n/a",
                z.lower,
                z.upper,
                "; ".join(dict.fromkeys(filter(None, [i.reason, z.reason, *i.notes, *z.notes]))),
            )
        )
    headers = ["Column", "IQR outliers", "IQR %", "IQR lower", "IQR upper"]
    headers += ["Z-score outliers", "Z lower", "Z upper", "Notes"]
    if not rows:
        return h.note("No numeric columns.")
    return h.table(headers, rows) + h.note(INTERPRETATION_NOTE)


def _visualizations(c: Context) -> str:
    h, engine = c.html, c.engine
    if not c.charts:
        return h.note("Charts were disabled for this report.")
    config, data, limit = engine.config, engine._frame("current"), engine.config.max_plot_columns
    profile = engine.profile()
    numeric = [p.name for p in profile if p.semantic_type == NUMERIC]
    categorical = [
        p.name
        for p in profile
        if p.semantic_type == CATEGORICAL
        and p.categorical is not None
        and not p.categorical.high_cardinality
        and not p.is_potential_identifier
    ]
    images = []
    for name in numeric[:limit]:
        images.append(h.image(viz.histogram(data[name], config), f"Histogram {name}"))
        images.append(h.image(viz.boxplot(data[name], config), f"Box plot {name}"))
    for name in categorical[:limit]:
        images.append(h.image(viz.bar_chart(data[name], config), f"Bar chart {name}"))
    for a, b, _ in engine.correlations("pearson").strong_pairs[:6]:
        images.append(h.image(viz.scatter_plot(data, a, b, config), f"Scatter {a} vs {b}"))
    note = (
        h.note(f"Charts are limited to the first {limit} columns of each type.")
        if max(len(numeric), len(categorical)) > limit
        else ""
    )
    return note + (h.charts(images) if images else "<p>No chartable columns.</p>")


def _quality(c: Context) -> str:
    h, engine = c.html, c.engine
    score, report, overview = engine.quality_score(), engine.check_quality(), engine.overview()
    original = engine.quality_score("original") if engine.history.records else None
    overall = "not assessed" if score.overall is None else f"{score.overall:.1f} / 100"
    body = h.cards(
        [
            ("Quality score", overall),
            *((s.title(), n) for s, n in report.severity_counts().items()),
        ]
    )
    body += h.frame(score.to_frame()) + h.note(score.method)
    body += c.images(
        (lambda: charts.score_breakdown(score), "Quality score by dimension"),
        (lambda: charts.score_radar(score, original), "Quality dimensions"),
        (lambda: charts.column_heatmap(score), "Quality by column"),
        (lambda: charts.issues_by_dimension(report), "Findings by dimension"),
    )
    body += h.heading("Duplicate analysis") + h.table(
        ["Exact duplicate rows", "Share of rows"],
        [(overview.duplicate_rows, f"{overview.duplicate_percent:.2f}%")],
    )
    body += h.heading("Findings")
    if not report.issues:
        return body + "<p>No data quality issues detected.</p>"
    return body + h.table(
        [
            "ID",
            "Severity",
            "Dimension",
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
                span(f"sev-{i.severity}", i.severity),
                i.dimension,
                i.title,
                ", ".join(i.columns),
                i.affected_count,
                i.description,
                i.recommendation,
                "safe (automatic)"
                if i.safe_to_automate
                else ("needs approval" if i.operation else "review only"),
            )
            for i in report.issues
        ],
    )


def _recommendations(c: Context) -> str:
    plan, h = c.engine.suggest_cleaning(), c.html
    if plan.operations:
        body = h.table(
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
    return body + (h.heading("Notes") + h.items(plan.notes) if plan.notes else "")


def _cleaning(c: Context) -> str:
    records = c.engine.history.records
    if not records:
        return "<p>No cleaning operations have been applied.</p>"
    headers = ["ID", "Operation", "Status", "Columns", "Rows before", "Rows after"]
    headers += ["Affected rows", "Affected cells", "Verified", "Warnings / errors"]
    return c.html.table(
        headers,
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
                "; ".join(filter(None, [*r.warnings, r.error])),
            )
            for r in records
        ],
    )


def _features(c: Context) -> str:
    records = c.engine.feature_history
    if not records:
        return "<p>No feature engineering steps have been applied.</p>"
    return c.html.table(
        ["ID", "Operation", "From", "New columns", "Types", "What it means", "Notes"],
        [
            (
                r.step.step_id,
                r.step.describe(),
                ", ".join(r.step.columns),
                ", ".join(r.outputs[:12]) + (", …" if len(r.outputs) > 12 else ""),
                ", ".join(dict.fromkeys(r.dtypes)),
                r.step.spec.implication,
                "; ".join(r.warnings),
            )
            for r in records
        ],
    )


def _comparison(c: Context) -> str:
    h, results = c.html, c.engine.results()
    if not results.operations and not results.features:
        return "<p>Available after cleaning or feature engineering.</p>"
    body = h.table(
        ["Metric", "Before", "After", "Change"],
        results.validation.comparison.itertuples(index=False, name=None),
    )
    body += h.heading("Quality score, before and after") + h.frame(results.scores_frame())
    before, after = c.engine._frame("original"), c.engine._frame("current")
    body += c.images(
        (lambda: charts.score_change(results.scores_frame()), "Quality score change"),
        (lambda: charts.missing_change(before, after, c.engine.config), "Missing values change"),
    )
    if results.validation.dtype_changes:
        body += h.heading("Data type changes") + h.table(
            ["Column", "Before", "After"],
            [(d["column"], d["before"], d["after"]) for d in results.validation.dtype_changes],
        )
    return body


_RESULT = {"PASS": "pass", "WARNING": "warn", "FAIL": "fail", "ERROR": "fail"}


def _validation(c: Context) -> str:
    h, results = c.html, c.engine.results()
    kind = _RESULT[results.status]
    text = {"PASS": "Validation passed.", "WARNING": "Validation passed with warnings."}.get(
        results.status, "Validation failed - see the checks below."
    )
    body = f'<p class="{kind}">{esc(text)}</p>' + h.heading("Integrity of the changes")
    body += h.table(
        ["Check", "Result", "Severity", "Details"],
        [
            (
                check.name.replace("_", " ").capitalize(),
                span("pass", "pass")
                if check.passed
                else span("fail" if check.severity == "error" else "warn", "fail"),
                check.severity,
                check.message,
            )
            for check in results.validation.checks
        ],
    )
    if results.validation.warnings:
        body += h.heading("Warnings") + h.items(results.validation.warnings)
    body += h.heading("Validation rules")
    if not len(results.rules):
        return body + h.note("No validation rules were defined.")
    headers = ["Rule", "Type", "Result", "Checked", "Violations", "Share", "Details"]
    return body + h.table(
        headers,
        [
            (
                r.rule.describe(),
                r.rule.label,
                span(_RESULT[r.status], r.status),
                r.checked,
                r.violations,
                f"{r.percent:.2f}%",
                r.message,
            )
            for r in results.rules
        ],
    )


def _observations(c: Context) -> str:
    return c.html.items(c.engine.results().observations)


def _remaining(c: Context) -> str:
    issues = [i for i in c.engine.results().issues if i.status != "resolved"]
    if not issues:
        return "<p>No findings remain in the current data.</p>"
    return c.html.table(
        ["Severity", "Finding", "Column", "Dimension", "Affected", "Since loading"],
        [
            (
                span(f"sev-{i.severity}", i.severity),
                i.title,
                i.column or "(whole dataset)",
                i.dimension,
                i.after,
                "still there" if i.status == REMAINING else "new",
            )
            for i in issues
        ],
    )


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    build: Callable[[Context], str]
    description: str = field(default="")


SECTIONS: tuple[Section, ...] = (
    Section("dataset", "Dataset information", _dataset, "Name, source and size as loaded"),
    Section("import", "Import information", _import, "Encoding, delimiter, worksheet, notes"),
    Section("overview", "Dataset overview", _overview, "Dimensions, completeness, types"),
    Section("profiling", "Column-level profiling", _profiling, "Every column, top values, dates"),
    Section("statistics", "Statistical summary", _statistics, "Numeric columns in detail"),
    Section("missing", "Missing-value analysis", _missing, "Counts, patterns, suggestions"),
    Section("correlation", "Correlation analysis", _correlation, "Pearson, Spearman, Kendall"),
    Section("outliers", "Outlier analysis", _outliers, "IQR and z-score method"),
    Section("visualizations", "Visualizations", _visualizations, "Charts of every column"),
    Section("quality", "Data quality findings", _quality, "Score, dimensions, findings"),
    Section("recommendations", "Cleaning recommendations", _recommendations, "What could be done"),
    Section("cleaning", "Cleaning operations performed", _cleaning, "The cleaning history"),
    Section("features", "Feature engineering", _features, "New columns and their meaning"),
    Section("validation", "Validation results", _validation, "Integrity checks and your rules"),
    Section("comparison", "Before-and-after comparison", _comparison, "Original and current data"),
    Section("observations", "Final observations", _observations, "The outcome in words"),
    Section("remaining", "Remaining issues", _remaining, "Findings still in the data"),
)
