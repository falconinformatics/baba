"""The Baba engine: one object that drives the whole workflow.

Both the Python API and the desktop GUI use this class; no analysis or
cleaning logic lives anywhere else.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, TypeVar, cast

import pandas as pd

from baba.cleaning import CleaningPlan, CleaningResult, execute_plan, recommend_cleaning
from baba.config import BABAConfig, check_config
from baba.dataset import DatasetState
from baba.eda import EDAResult
from baba.eda.correlation import CorrelationMethod, CorrelationResult, correlation_analysis
from baba.eda.inference import ColumnTypeInfo, infer_types
from baba.eda.missing import MissingValueReport, missing_value_analysis
from baba.eda.outliers import OutlierMethod, OutlierReport, detect_outliers
from baba.eda.overview import DatasetOverview, dataset_overview
from baba.eda.profiling import DatasetProfile, profile_dataset
from baba.exceptions import BABAError, ColumnNotFoundError, ConfigurationError
from baba.history.operations import CleaningHistory
from baba.io.exporter import ExportResult, export_dataframe, export_text
from baba.io.reader import SourceInfo, load_dataset
from baba.quality.checks import QualityReport, run_quality_checks
from baba.validation.checks import ValidationReport, dataset_metrics, validate_cleaning

if TYPE_CHECKING:
    from matplotlib.figure import Figure

# Matplotlib (charts and the HTML report) is imported on first use, not by
# ``import baba``: it is the slowest import in the package.

Which = Literal["current", "original"]
PlotKind = Literal[
    "histogram", "boxplot", "bar", "scatter", "correlation", "missing", "missing_matrix"
]
T = TypeVar("T")


class BABA:
    """Automated EDA, profiling, data quality and cleaning for one dataset.

    Parameters
    ----------
    source:
        Path to a CSV/XLSX file, or a pandas DataFrame.
    data:
        A pandas DataFrame (alternative to ``source``). It is copied; your
        object is never modified.
    config:
        Thresholds and limits, see :class:`~baba.config.BABAConfig`.
    **read_options:
        Passed to the reader, e.g. ``encoding``, ``delimiter``, ``sheet``,
        ``na_values``, ``header`` or ``on_bad_lines``.

    Analysis methods accept ``which="current"`` (the working data, including
    any cleaning applied so far) or ``which="original"`` (the data as loaded).
    """

    def __init__(
        self,
        source: str | os.PathLike[str] | pd.DataFrame | None = None,
        *,
        data: pd.DataFrame | None = None,
        config: BABAConfig | None = None,
        **read_options: Any,
    ) -> None:
        self.config = check_config(config)
        if source is not None and data is not None:
            raise BABAError("Pass either a source path or data=..., not both.")
        if source is None and data is None:
            raise BABAError("A dataset is required: BABA('file.csv') or BABA(data=df).")
        frame, info = load_dataset(source if source is not None else data, **read_options)  # type: ignore[arg-type]
        self._state = DatasetState.create(frame, info)
        self._history = CleaningHistory()
        self._last_result: CleaningResult | None = None
        self._cache: dict[tuple[Any, ...], Any] = {}
        self._lock = threading.RLock()

    # ------------------------------------------------------------------
    # Data access
    # ------------------------------------------------------------------
    @property
    def original(self) -> pd.DataFrame:
        """A copy of the dataset as loaded."""
        return self._state.original.copy()

    @property
    def data(self) -> pd.DataFrame:
        """A copy of the current working (possibly cleaned) dataset."""
        return self._state.working.copy()

    cleaned = data

    @property
    def source_info(self) -> SourceInfo:
        return self._state.source

    @property
    def shape(self) -> tuple[int, int]:
        rows, cols = self._state.working.shape
        return int(rows), int(cols)

    @property
    def columns(self) -> list[str]:
        return [str(c) for c in self._state.working.columns]

    @property
    def history(self) -> CleaningHistory:
        return self._history

    @property
    def last_cleaning_result(self) -> CleaningResult | None:
        return self._last_result

    @property
    def version(self) -> int:
        """Increments every time the working data changes."""
        return self._state.version

    def metadata(self) -> dict[str, Any]:
        return self._state.metadata()

    def preview(self, rows: int = 10, which: Which = "current") -> pd.DataFrame:
        return self._frame(which).head(rows).copy()

    def _frame(self, which: Which) -> pd.DataFrame:
        if which == "current":
            return self._state.working
        if which == "original":
            return self._state.original
        raise BABAError("which must be 'current' or 'original'")

    def _cached(self, key: tuple[Any, ...], which: Which, compute: Callable[[], T]) -> T:
        full_key = (*key, which, self._state.version if which == "current" else -1)
        with self._lock:
            if full_key not in self._cache:
                self._cache[full_key] = compute()
            return cast(T, self._cache[full_key])

    def _invalidate(self) -> None:
        with self._lock:
            self._cache = {k: v for k, v in self._cache.items() if k[-1] == -1}

    # ------------------------------------------------------------------
    # Analysis
    # ------------------------------------------------------------------
    @staticmethod
    def _check_choice(name: str, value: object, allowed: tuple[str, ...]) -> None:
        if value not in allowed:
            raise ConfigurationError(
                f"{name} must be one of {', '.join(map(repr, allowed))}, got {value!r}."
            )

    def column_types(self, which: Which = "current") -> dict[str, ColumnTypeInfo]:
        return self._cached(("types",), which, lambda: infer_types(self._frame(which), self.config))

    def overview(self, which: Which = "current") -> DatasetOverview:
        """Dataset dimensions, type composition, completeness, duplicates and memory."""
        return self._cached(
            ("overview",),
            which,
            lambda: dataset_overview(self._frame(which), self.config, self.column_types(which)),
        )

    def profile(self, which: Which = "current") -> DatasetProfile:
        """Column-level profiles (statistics depend on each column's type)."""
        return self._cached(
            ("profile",),
            which,
            lambda: profile_dataset(self._frame(which), self.config, self.column_types(which)),
        )

    def missing_values(self, which: Which = "current") -> MissingValueReport:
        """Missing-value counts, patterns and treatment suggestions."""
        return self._cached(
            ("missing",),
            which,
            lambda: missing_value_analysis(self._frame(which), self.profile(which), self.config),
        )

    def correlations(
        self, method: CorrelationMethod = "pearson", which: Which = "current"
    ) -> CorrelationResult:
        """Pearson or Spearman correlation between numeric columns."""
        self._check_choice("method", method, ("pearson", "spearman"))
        return self._cached(
            ("correlation", method),
            which,
            lambda: correlation_analysis(
                self._frame(which), method, self.config, self.column_types(which)
            ),
        )

    def outliers(self, method: OutlierMethod = "iqr", which: Which = "current") -> OutlierReport:
        """IQR or z-score outlier report. Nothing is removed."""
        self._check_choice("method", method, ("iqr", "zscore"))
        return self._cached(
            ("outliers", method),
            which,
            lambda: detect_outliers(
                self._frame(which), method, self.config, self.column_types(which)
            ),
        )

    def analyze(self, which: Which = "current") -> EDAResult:
        """Run the full exploratory analysis."""
        return EDAResult(
            overview=self.overview(which),
            profile=self.profile(which),
            missing=self.missing_values(which),
            correlations={m: self.correlations(m, which) for m in ("pearson", "spearman")},
            outliers={m: self.outliers(m, which) for m in ("iqr", "zscore")},
        )

    def check_quality(self, which: Which = "current") -> QualityReport:
        """Run every data quality check."""
        return self._cached(
            ("quality",),
            which,
            lambda: run_quality_checks(
                self._frame(which), self.config, self.profile(which), self.column_types(which)
            ),
        )

    # ------------------------------------------------------------------
    # Cleaning
    # ------------------------------------------------------------------
    def suggest_cleaning(self) -> CleaningPlan:
        """A new cleaning plan for the current data.

        Safe operations are pre-approved; all others must be approved
        explicitly (``plan.approve(op_id)``) before :meth:`clean` runs them.
        """
        plan = recommend_cleaning(
            self.check_quality(),
            self.missing_values(),
            self.profile(),
            self.outliers("iqr"),
            self.config,
        )
        return self._keep_formula_columns(plan)

    def _keep_formula_columns(self, plan: CleaningPlan) -> CleaningPlan:
        """Never let the safe clean delete an Excel column that only looks empty
        because its formulas have no stored results."""
        formula = set(self._state.source.uncached_formula_columns)
        if not formula:
            return plan
        kept = []
        for op in plan.operations:
            if op.operation == "drop_empty_columns" and formula & set(op.columns):
                op.columns = [c for c in op.columns if c not in formula]
                if not op.columns:
                    continue  # an empty column list would mean "every empty column"
            kept.append(op)
        plan.operations = kept
        for name in sorted(formula & set(self._state.working.columns)):
            plan.notes.append(
                f"{name}: its formula cells have no stored results, so it was loaded as "
                "missing and is not removed automatically. Save the workbook in Excel and "
                "load it again."
            )
        return plan

    def clean(
        self, plan: CleaningPlan | None = None, *, stop_on_error: bool = False
    ) -> CleaningResult:
        """Apply cleaning to the working copy.

        Without a plan, only the *safe* recommended operations run (trimming,
        blank-to-missing, empty rows/columns, exact duplicates, invisible
        characters). With a plan, every approved operation runs in order and
        unapproved ones are skipped. The original data is never modified.
        """
        if plan is None:
            plan = self.suggest_cleaning().safe_only()
        elif not isinstance(plan, CleaningPlan):
            raise BABAError(
                f"plan must be a CleaningPlan (from suggest_cleaning()), got {type(plan).__name__}."
            )
        with self._lock:
            # Nothing runs if an approved operation is misconfigured or names a column
            # that does not exist: the whole plan is checked first.
            plan.validate(self._state.working.columns)
            result = execute_plan(
                self._state.working,
                plan,
                self._history,
                stop_on_error=stop_on_error,
                config=self.config,
            )
            if result.data is not self._state.working:
                self._state.replace_working(result.data)
                self._invalidate()
            self._last_result = result
        return result

    def reset(self) -> None:
        """Discard all cleaning: working data returns to the original, history is cleared."""
        with self._lock:
            self._state.reset()
            self._history.clear()
            self._last_result = None
            self._invalidate()

    def validate(self) -> ValidationReport:
        """Compare the original and current data and check the history explains every change."""
        return self._cached(
            ("validation", len(self._history)),
            "current",
            lambda: validate_cleaning(
                self._state.original,
                self._state.working,
                self._history.records,
                original_intact=self._state.original_intact(),
                config=self.config,
                original_types=self.column_types("original"),
                cleaned_types=self.column_types("current"),
                original_metrics=self._cached(
                    ("validation_metrics",),
                    "original",
                    lambda: dataset_metrics(
                        self._state.original, self.config, self.column_types("original")
                    ),
                ),
            ),
        )

    # ------------------------------------------------------------------
    # Charts
    # ------------------------------------------------------------------
    def plot(
        self,
        kind: PlotKind,
        column: str | None = None,
        *,
        y: str | None = None,
        method: CorrelationMethod = "pearson",
        which: Which = "current",
    ) -> Figure:
        """Create a matplotlib Figure: histogram, boxplot, bar, scatter, correlation,
        missing or missing_matrix."""
        self._check_choice(
            "kind",
            kind,
            ("histogram", "boxplot", "bar", "scatter", "correlation", "missing", "missing_matrix"),
        )
        from baba.eda import visualization as viz  # noqa: PLC0415  (matplotlib on demand)

        df = self._frame(which)
        if kind in ("histogram", "boxplot", "bar", "scatter"):
            needed = [c for c in (column, y if kind == "scatter" else None) if c is not None]
            if not needed or (kind == "scatter" and len(needed) < 2):
                raise BABAError(
                    f"Plot {kind!r} needs column=..." + (" and y=..." if kind == "scatter" else "")
                )
            missing = [c for c in needed if c not in df.columns]
            if missing:
                raise ColumnNotFoundError(missing)
        if kind == "histogram":
            return viz.histogram(df[column], self.config)
        if kind == "boxplot":
            return viz.boxplot(df[column], self.config)
        if kind == "bar":
            return viz.bar_chart(df[column], self.config)
        if kind == "scatter":
            return viz.scatter_plot(df, str(column), str(y), self.config)
        if kind == "correlation":
            result = self.correlations(method, which)
            return viz.correlation_heatmap(
                result.matrix, f"{method.title()} correlation", self.config
            )
        if kind == "missing":
            return viz.missing_values_chart(df, self.config)
        if kind == "missing_matrix":
            return viz.missing_matrix(df, self.config)
        raise BABAError(f"Unknown plot kind {kind!r}")  # pragma: no cover

    # ------------------------------------------------------------------
    # Output
    # ------------------------------------------------------------------
    def _protected(self) -> list[str]:
        return [self._state.source.path] if self._state.source.path else []

    def export(
        self,
        path: str | os.PathLike[str],
        *,
        file_format: str | None = None,
        overwrite: bool = True,
        protect_formulas: bool = True,
    ) -> ExportResult:
        """Write the current data to CSV or XLSX. The source file is never overwritten.

        With ``protect_formulas=True`` (the default) text that a spreadsheet program
        would run as a formula (it starts with ``=``, ``+``, ``-`` or ``@``) is written
        as plain text; numbers are never changed. Set it to ``False`` only for data you
        trust.
        """
        return export_dataframe(
            self._state.working,
            path,
            file_format=file_format,
            protected=self._protected(),
            overwrite=overwrite,
            protect_formulas=protect_formulas,
            column_formats=self._state.source.column_formats,
        )

    def export_cleaning_log(
        self,
        path: str | os.PathLike[str] = "cleaning_log.csv",
        *,
        overwrite: bool = True,
        protect_formulas: bool = True,
    ) -> ExportResult:
        """Write the cleaning history as CSV."""
        log = self._history.to_frame()
        return export_dataframe(
            log,
            path,
            file_format="csv",
            protected=self._protected(),
            overwrite=overwrite,
            protect_formulas=protect_formulas,
        )

    def generate_report(
        self,
        path: str | os.PathLike[str] = "eda_report.html",
        *,
        title: str | None = None,
        include_charts: bool = True,
        overwrite: bool = True,
    ) -> str:
        """Write a self-contained HTML report and return its path."""
        report_title = title or (
            f"Baba report - {Path(self._state.source.path).name}"
            if self._state.source.path
            else "Baba report"
        )
        from baba.reporting.html_report import build_report  # noqa: PLC0415  (matplotlib)

        html = build_report(self, title=report_title, include_charts=include_charts)
        return export_text(html, path, protected=self._protected(), overwrite=overwrite)

    def __repr__(self) -> str:
        rows, cols = self.shape
        src = self._state.source
        name = Path(src.path).name if src.path else src.source_type
        return f"<BABA {name}: {rows} rows x {cols} columns, {len(self._history)} operation(s)>"
