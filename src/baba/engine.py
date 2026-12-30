"""The Baba engine: one object that drives the whole workflow.

Both the Python API and the desktop GUI use this class; no analysis or
cleaning logic lives anywhere else.
"""

from __future__ import annotations

import os
import re
import threading
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, TypeVar, cast, get_args

import pandas as pd

from baba import _json
from baba.cleaning import (
    CleaningOperation,
    CleaningPlan,
    CleaningResult,
    execute_plan,
    recommend_cleaning,
)
from baba.cleaning.preview import CleaningPreview, preview_operations
from baba.config import BABAConfig, check_config
from baba.dataset import DatasetState, RowFilter, filter_rows, search_rows, sort_rows
from baba.eda import EDAResult
from baba.eda.correlation import (
    CORRELATION_METHODS,
    CorrelationMethod,
    CorrelationResult,
    correlation_analysis,
)
from baba.eda.inference import ColumnTypeInfo, infer_types
from baba.eda.missing import MissingValueReport, missing_value_analysis
from baba.eda.outliers import OutlierMethod, OutlierReport, detect_outliers
from baba.eda.overview import DatasetOverview, dataset_overview
from baba.eda.profiling import DatasetProfile, profile_dataset
from baba.eda.projection import ProjectionResult, principal_components
from baba.eda.temporal import as_dates, trend
from baba.exceptions import BABAError, ColumnNotFoundError, ConfigurationError, ExportError
from baba.expressions import referenced_columns
from baba.features.base import (
    FEATURE_LOG_COLUMNS,
    FeatureError,
    FeatureOutcome,
    FeatureRecord,
    FeatureStep,
    labels,
    run_step,
)
from baba.features.selection import SelectionReport, advise
from baba.history.operations import CleaningHistory
from baba.io.exporter import ExportResult, export_dataframe, export_text
from baba.io.reader import SourceInfo, load_dataset
from baba.quality.checks import CheckContext, QualityIssue, QualityReport, run_quality_checks
from baba.quality.keys import candidate_keys
from baba.quality.score import QualityScore, affected_rows, quality_score
from baba.results import SessionResults, compare_issues, observe
from baba.validation.checks import ValidationReport, dataset_metrics, validate_cleaning
from baba.validation.rules import (
    RuleReport,
    ValidationRule,
    check_rules,
    rules_to_json,
    suggest_rules,
)

if TYPE_CHECKING:
    from matplotlib.figure import Figure

# Matplotlib (charts and the HTML report) is imported on first use, not by
# ``import baba``: it is the slowest import in the package.

Which = Literal["current", "original"]
PlotKind = Literal[
    "histogram",
    "boxplot",
    "bar",
    "scatter",
    "correlation",
    "missing",
    "missing_matrix",
    "density",
    "violin",
    "ecdf",
    "qq",
    "treemap",
]
T = TypeVar("T")

#: How many steps can be undone, and how much memory the earlier versions may take together.
MAX_UNDO = 10
MAX_UNDO_BYTES = 1_000_000_000


@dataclass
class _Snapshot:
    """The working data before a step, with the length of both histories at that moment."""

    label: str
    data: pd.DataFrame
    operations: int
    features: int
    last_result: CleaningResult | None


@dataclass
class ModelingContext:
    """What Baba should know about later modelling, to warn about data leakage.

    Baba trains no models. ``target`` is the column to be predicted and ``train_values`` are
    the values of ``split_column`` that mark training rows; learned feature parameters then
    come from those rows only.
    """

    target: str | None = None
    split_column: str | None = None
    train_values: tuple[str, ...] = ()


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
        self._features: list[FeatureRecord] = []
        self._undo: list[_Snapshot] = []
        self._rules: list[ValidationRule] = []
        self._rules_version = 0
        self._modeling = ModelingContext()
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

    @property
    def rules_version(self) -> int:
        """Counter that increases whenever the validation rules change."""
        return self._rules_version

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
        """Pearson, Spearman or Kendall correlation between numeric columns."""
        self._check_choice("method", method, CORRELATION_METHODS)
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
            # Operations that found nothing to change leave nothing to undo.
            if result.succeeded and result.data is not self._state.working:
                ran = [r.method for r in result.succeeded]
                label = ran[0] if len(ran) == 1 else f"{len(ran)} cleaning operations"
                self._replace(
                    result.data, label, operations=len(self._history) - len(result.records)
                )
            self._last_result = result
        return result

    def preview_cleaning(
        self, plan: CleaningPlan | CleaningOperation, examples: int = 50
    ) -> CleaningPreview:
        """What a plan or a single operation would change. Runs on a copy: neither the data,
        the history nor the approval state of the operations changes."""
        operations = [plan] if isinstance(plan, CleaningOperation) else list(plan.operations)
        return preview_operations(self._state.working, operations, self.config, examples)

    def _replace(
        self, data: pd.DataFrame, label: str, operations: int, features: int | None = None
    ) -> None:
        """Make ``data`` the working data and remember the previous state for :meth:`undo`."""
        self._undo.append(
            _Snapshot(
                label,
                self._state.working,
                operations,
                len(self._features) if features is None else features,
                self._last_result,
            )
        )
        sizes = [int(s.data.memory_usage(deep=False).sum()) for s in self._undo]
        while len(self._undo) > MAX_UNDO or (len(self._undo) > 1 and sum(sizes) > MAX_UNDO_BYTES):
            del self._undo[0], sizes[0]
        self._state.replace_working(data)
        self._invalidate()

    @property
    def undo_label(self) -> str | None:
        """Name of the step :meth:`undo` would take back, or ``None`` if there is none."""
        return self._undo[-1].label if self._undo else None

    @property
    def undo_kind(self) -> str | None:
        """What :meth:`undo` would take back: ``"feature"``, ``"cleaning"`` or ``None``."""
        if not self._undo:
            return None
        return "feature" if len(self._features) > self._undo[-1].features else "cleaning"

    def undo(self) -> str:
        """Take back the last cleaning run or feature step; returns its name.

        The data and both histories return to the state before that step. Up to
        ``MAX_UNDO`` steps can be undone (fewer for very large data).
        """
        with self._lock:
            if not self._undo:
                raise BABAError("There is nothing to undo.")
            snapshot = self._undo.pop()
            self._state.replace_working(snapshot.data)
            self._history.truncate(snapshot.operations)
            del self._features[snapshot.features :]
            self._last_result = snapshot.last_result
            self._invalidate()
            return snapshot.label

    def reset(self) -> None:
        """Discard all cleaning and feature engineering: the working data returns to the
        original and both histories are cleared. Validation rules are kept."""
        with self._lock:
            self._state.reset()
            self._history.clear()
            self._features.clear()
            self._undo.clear()
            self._last_result = None
            self._invalidate()

    def validate(self) -> ValidationReport:
        """Compare the original and current data and check the history explains every change."""
        return self._cached(
            ("validation", len(self._history), len(self._features)),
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
                features=self._features,
            ),
        )

    # ------------------------------------------------------------------
    # Rows
    # ------------------------------------------------------------------
    def query_rows(
        self,
        *,
        search: str = "",
        columns: Sequence[str] | None = None,
        filters: Iterable[RowFilter] = (),
        sort_by: str | None = None,
        ascending: bool = True,
        which: Which = "current",
    ) -> pd.DataFrame:
        """Rows that match every filter and contain ``search`` (in ``columns`` or anywhere),
        optionally sorted. The dataset itself is not changed."""
        frame = search_rows(filter_rows(self._frame(which), filters), search, columns)
        if sort_by is not None:
            frame = sort_rows(frame, sort_by, ascending=ascending)
        return frame.copy() if frame is self._frame(which) else frame

    def value_counts(
        self, column: str, limit: int | None = 1000, which: Which = "current"
    ) -> pd.DataFrame:
        """Distinct values of a column with count and share, most frequent first; missing
        cells are the row ``None``."""
        frame = self._frame(which)
        if column not in frame.columns:
            raise ColumnNotFoundError([column])
        series = frame[column]
        counts = series.value_counts(dropna=True)
        shown = counts if limit is None else counts.head(limit)
        table = pd.DataFrame(
            {
                "value": pd.Series(shown.index.to_numpy(), dtype=object),
                "count": shown.to_numpy(dtype="int64"),
            }
        )
        missing = int(series.isna().sum())
        if missing:
            gap = pd.DataFrame({"value": [None], "count": [missing]}, dtype=object)
            table = pd.concat([table.astype(object), gap], ignore_index=True)
        table["share_%"] = (table["count"].astype(float) * 100 / max(len(series), 1)).round(4)
        return table

    # ------------------------------------------------------------------
    # Quality score and findings
    # ------------------------------------------------------------------
    def _context(self, which: Which) -> CheckContext:
        return CheckContext(
            self._frame(which), self.profile(which), self.column_types(which), self.config
        )

    def quality_score(self, which: Which = "current") -> QualityScore:
        """Quality score per dimension, from the cells and records behind the findings."""
        return self._cached(
            ("score", self._rules_version),
            which,
            lambda: quality_score(
                self._context(which), self.check_quality(which), self.validate_rules(which)
            ),
        )

    def candidate_keys(self, which: Which = "current") -> pd.DataFrame:
        """Columns (or pairs of columns) that identify every record, or nearly do."""
        return self._cached(
            ("keys",), which, lambda: candidate_keys(self._frame(which), self.profile(which))
        )

    def issue_rows(self, issue: QualityIssue, which: Which = "current") -> pd.DataFrame | None:
        """The records behind a finding, or ``None`` if it is about a column as a whole."""
        mask = affected_rows(self._context(which), issue)
        return None if mask is None else self._frame(which)[mask.to_numpy(dtype=bool)]

    # ------------------------------------------------------------------
    # Validation rules
    # ------------------------------------------------------------------
    @property
    def rules(self) -> list[ValidationRule]:
        """The validation rules defined for this dataset."""
        return list(self._rules)

    def set_rules(self, rules: Iterable[ValidationRule]) -> None:
        """Replace the validation rules (see :mod:`baba.validation.rules`)."""
        new = list(rules)
        if not all(isinstance(r, ValidationRule) for r in new):
            raise BABAError("rules must be a list of ValidationRule objects.")
        with self._lock:
            self._rules = new
            self._rules_version += 1
            self._cache = {
                k: v for k, v in self._cache.items() if k[0] not in ("rules", "score", "results")
            }

    def suggest_rules(self) -> list[ValidationRule]:
        """Rules describing the current data, to review; none is active until it is passed to
        :meth:`set_rules`."""
        return suggest_rules(self._state.working, self.profile(), self.column_types())

    def validate_rules(self, which: Which = "current") -> RuleReport:
        """Check every validation rule against the actual data."""
        return self._cached(
            ("rules", self._rules_version),
            which,
            lambda: check_rules(
                self._frame(which), self._rules, self.config, self.column_types(which)
            ),
        )

    # ------------------------------------------------------------------
    # Feature engineering
    # ------------------------------------------------------------------
    @property
    def feature_history(self) -> list[FeatureRecord]:
        return list(self._features)

    def feature_log(self) -> pd.DataFrame:
        return pd.DataFrame([r.to_row() for r in self._features], columns=FEATURE_LOG_COLUMNS)

    @property
    def modeling(self) -> ModelingContext:
        return self._modeling

    def set_modeling(
        self,
        target: str | None = None,
        split_column: str | None = None,
        train_values: Iterable[Any] = (),
    ) -> None:
        """Declare the target column and the training rows (see :class:`ModelingContext`)."""
        absent = [c for c in (target, split_column) if c is not None and c not in self.columns]
        if absent:
            raise ColumnNotFoundError(absent)
        values = tuple(str(v) for v in train_values)
        if split_column is not None:
            found = labels(self._state.working, split_column).isin(values)
            if not found.any():
                raise FeatureError(f"No row of {split_column!r} has one of the training values.")
        self._modeling = ModelingContext(target, split_column, values if split_column else ())

    def _train_rows(self, df: pd.DataFrame) -> pd.Series | None:
        context = self._modeling
        if context.split_column is None:
            return None
        if context.split_column not in df.columns:
            raise FeatureError(
                f"The column {context.split_column!r} that marks the training rows no longer "
                "exists. Set the training rows again."
            )
        return labels(df, context.split_column).isin(context.train_values)

    def _run_feature(self, df: pd.DataFrame, step: FeatureStep) -> FeatureOutcome:
        train = self._train_rows(df)
        reused = step.fitted is not None
        outcome = run_step(df, step, train, reserved=map(str, self._state.original.columns))
        outcome.warnings[:0] = self._leakage_notes(step, train, reused=reused)
        return outcome

    def _leakage_notes(
        self, step: FeatureStep, train: pd.Series | None, *, reused: bool
    ) -> list[str]:
        notes = []
        used = list(step.columns)
        for name in ("condition", "formula"):
            if step.params.get(name):
                used += referenced_columns(str(step.params[name]))
        used += [str(step.params["group_by"])] if step.params.get("group_by") else []
        target = self._modeling.target
        if target is not None and target in used:
            notes.append(
                f"Leakage: this feature is computed from the target {target!r}. A model could "
                "read the answer from it."
            )
        if step.spec.learns and reused:
            notes.append("Uses the parameters saved with the step; nothing was learned again.")
        elif step.spec.learns and train is None:
            notes.append(
                "Its parameters are learned from all rows. If you will split the data to test a "
                "model, set the training rows first."
            )
        elif step.spec.learns and train is not None:
            notes.append(f"Its parameters are learned from {int(train.sum()):,} training rows.")
        return notes

    def preview_feature(self, step: FeatureStep) -> FeatureOutcome:
        """The new columns a step would add. Nothing is changed."""
        return self._run_feature(self._state.working, step)

    def add_feature(
        self, feature: str | FeatureStep, columns: Sequence[str] | str = (), **params: Any
    ) -> FeatureRecord:
        """Apply a feature operation: its new columns are added to the working data.

        ``baba.add_feature("log_transform", ["income"])``. Existing columns are never changed.
        The learned parameters are kept in the returned record.
        """
        step = (
            feature
            if isinstance(feature, FeatureStep)
            else FeatureStep(
                feature, [columns] if isinstance(columns, str) else list(columns), params
            )
        )
        return self.apply_features([step])[0]

    def apply_features(self, steps: Iterable[FeatureStep]) -> list[FeatureRecord]:
        """Apply several steps in order, as one undoable change: all of them or none.

        Steps that carry fitted parameters (from :meth:`feature_pipeline`) reuse them.
        """
        with self._lock:
            data = self._state.working
            records = []
            for step in steps:
                outcome = self._run_feature(data, step)
                data = pd.concat([data, outcome.data], axis=1)
                records.append(
                    FeatureRecord(
                        step=outcome.step,
                        outputs=[str(c) for c in outcome.data.columns],
                        dtypes=[str(t) for t in outcome.data.dtypes],
                        rows=len(data),
                        warnings=outcome.warnings,
                    )
                )
            if not records:
                raise FeatureError("There are no feature steps to apply.")
            label = (
                records[0].step.spec.label if len(records) == 1 else f"{len(records)} feature steps"
            )
            self._replace(data, label, operations=len(self._history))
            self._features.extend(records)
        return records

    def feature_pipeline(self) -> str:
        """The applied feature steps with their learned parameters, as JSON. Read it back
        with :func:`baba.features.pipeline_from_json` and :meth:`apply_features`."""
        steps = [r.step.to_dict() for r in self._features]
        return _json.dumps({"baba_features": 1, "steps": steps}, indent=2)

    def suggest_feature_selection(self, correlation: float = 0.9) -> SelectionReport:
        """Which columns look uninformative or redundant, with reasons. Removes nothing."""
        target = self._modeling.target
        if target is not None and target not in self.columns:
            target = None
        return self._cached(
            ("selection", target, correlation),
            "current",
            lambda: advise(self._context("current"), target, correlation),
        )

    # ------------------------------------------------------------------
    # Further analysis
    # ------------------------------------------------------------------
    def projection(
        self,
        columns: Sequence[str] | None = None,
        components: int = 3,
        which: Which = "current",
    ) -> ProjectionResult:
        """Principal component analysis of the numeric columns."""
        chosen = tuple(columns) if columns else None
        profile = self.profile(which)
        skip = {p.name for p in profile if p.is_potential_identifier}
        return self._cached(
            ("projection", chosen, components),
            which,
            lambda: principal_components(
                self._frame(which),
                list(chosen) if chosen else None,
                components,
                config=self.config,
                types=self.column_types(which),
                skip=skip,
            ),
        )

    def trend(
        self,
        date_column: str,
        value_column: str,
        period: str = "month",
        aggregation: str = "mean",
        which: Which = "current",
    ) -> pd.DataFrame:
        """A numeric column summarised per calendar period of a date column."""
        frame = self._frame(which)
        absent = [c for c in (date_column, value_column) if c not in frame.columns]
        if absent:
            raise ColumnNotFoundError(absent)
        dates = as_dates(frame[date_column], self.column_types(which)[date_column])
        return trend(dates, frame[value_column], period, aggregation)

    def results(self) -> SessionResults:
        """Before/after summary of the whole session, computed from the actual data."""

        def compute() -> SessionResults:
            found, left = self.check_quality("original"), self.check_quality()
            results = SessionResults(
                before=self.overview("original"),
                after=self.overview(),
                validation=self.validate(),
                rules=self.validate_rules(),
                score_before=self.quality_score("original"),
                score_after=self.quality_score(),
                issues=compare_issues(found, left),
                operations=self._history.records,
                features=self.feature_history,
                observations=[],
                findings_before=len(found),
                findings_after=len(left),
            )
            results.observations = observe(results)
            return results

        key = ("results", self._rules_version, len(self._history), len(self._features))
        return self._cached(key, "current", compute)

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
        """Create a matplotlib Figure: histogram, boxplot, density, violin, ecdf, qq, bar,
        treemap, scatter, correlation, missing or missing_matrix. More charts (by group,
        over time, before/after, 3-D) are in :mod:`baba.charts`."""
        self._check_choice("kind", kind, get_args(PlotKind))
        from baba.eda import visualization as viz  # noqa: PLC0415  (matplotlib on demand)

        df = self._frame(which)
        if kind not in ("correlation", "missing", "missing_matrix"):
            needed = [c for c in (column, y if kind == "scatter" else None) if c is not None]
            if not needed or (kind == "scatter" and len(needed) < 2):
                raise BABAError(
                    f"Plot {kind!r} needs column=..." + (" and y=..." if kind == "scatter" else "")
                )
            missing = [c for c in needed if c not in df.columns]
            if missing:
                raise ColumnNotFoundError(missing)
        if kind in ("density", "violin", "ecdf", "qq", "treemap"):
            from baba import charts  # noqa: PLC0415  (matplotlib on demand)

            if kind == "violin":
                return charts.violin(df, str(column), config=self.config)
            draw = {
                "density": charts.density,
                "ecdf": charts.ecdf,
                "qq": charts.qq_plot,
                "treemap": charts.treemap,
            }[kind]
            return draw(df[column], self.config)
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
        sections: Iterable[str] | None = None,
        notes: str = "",
    ) -> str:
        """Write a self-contained HTML report and return its path.

        ``sections`` limits the report to some sections, see
        :func:`baba.reporting.html_report.section_keys`; ``notes`` is shown below the title.
        """
        html = self.render_report(
            title=title, include_charts=include_charts, sections=sections, notes=notes
        )
        return export_text(html, path, protected=self._protected(), overwrite=overwrite)

    def render_report(
        self,
        *,
        title: str | None = None,
        include_charts: bool = True,
        sections: Iterable[str] | None = None,
        notes: str = "",
        simple: bool = False,
    ) -> str:
        """The report as HTML text (``simple``: basic markup for Qt's rich text)."""
        from baba.reporting.html_report import build_report  # noqa: PLC0415  (matplotlib)

        return build_report(
            self,
            title=title or self.report_title(),
            include_charts=include_charts,
            sections=sections,
            notes=notes,
            simple=simple,
        )

    def report_title(self) -> str:
        """The title used when none is given: the name of the file, then "Report"."""
        path = self._state.source.path
        return f"{Path(path).stem} Report" if path else "Data analysis report"

    def export_validation_report(
        self,
        path: str | os.PathLike[str] = "validation_report.csv",
        *,
        overwrite: bool = True,
        protect_formulas: bool = True,
    ) -> ExportResult:
        """Write the validation result: the integrity checks of the changes and every
        validation rule, one per row. The extension chooses ``.csv``, ``.xlsx``, ``.json``
        or ``.html``."""
        report, rules = self.validate(), self.validate_rules()
        suffix = Path(path).suffix.lower()
        if suffix in (".json", ".html"):
            text = (
                _json.dumps({"changes": report.to_dict(), "rules": rules.to_dict()}, indent=2)
                if suffix == ".json"
                else self.render_report(
                    title="Validation report", sections=["validation"], include_charts=False
                )
            )
            target = export_text(text, path, protected=self._protected(), overwrite=overwrite)
            return ExportResult(target, suffix[1:], len(report.checks) + len(rules), 0, [])
        rows: list[dict[str, Any]] = [
            {
                "source": "changes",
                "check": c.name,
                "columns": "",
                "severity": c.severity,
                "status": "PASS" if c.passed else "FAIL" if c.severity == "error" else "WARNING",
                "checked": None,
                "violations": None,
                "message": c.message,
            }
            for c in report.checks
        ]
        rows += [
            {
                "source": "rule",
                "check": r.rule.describe(),
                "columns": ", ".join(r.rule.columns),
                "severity": r.rule.severity,
                "status": r.status,
                "checked": r.checked,
                "violations": r.violations,
                "message": r.message,
            }
            for r in rules
        ]
        frame = pd.DataFrame(rows).astype({"checked": "Int64", "violations": "Int64"})
        return export_dataframe(
            frame,
            path,
            protected=self._protected(),
            overwrite=overwrite,
            sheet_name="validation",
            protect_formulas=protect_formulas,
        )

    def export_feature_log(
        self,
        path: str | os.PathLike[str] = "feature_log.csv",
        *,
        overwrite: bool = True,
        protect_formulas: bool = True,
    ) -> ExportResult:
        """Write the feature engineering history as CSV."""
        return export_dataframe(
            self.feature_log(),
            path,
            file_format="csv",
            protected=self._protected(),
            overwrite=overwrite,
            protect_formulas=protect_formulas,
        )

    def export_feature_pipeline(
        self, path: str | os.PathLike[str] = "feature_pipeline.json", *, overwrite: bool = True
    ) -> str:
        """Write :meth:`feature_pipeline` to a file, to repeat the steps on other data."""
        return self._write_text(self.feature_pipeline(), Path(path), overwrite=overwrite)

    def _write_text(self, text: str, path: Path, *, overwrite: bool) -> str:
        return export_text(text, path, protected=self._protected(), overwrite=overwrite)

    def project_files(
        self, outputs: Iterable[str] | None = None, name: str | None = None
    ) -> dict[str, str]:
        """File name of every requested output of :meth:`export_project`. ``name`` replaces
        the default name of the data files (``<source>_cleaned``)."""
        source = self._state.source.path
        if name is not None and (
            not name.strip()
            or name.strip(". ") != name
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
        ):
            raise ConfigurationError(
                f"{name!r} is not a file name. Give a plain name without folders, such as "
                "'sales_2024'."
            )
        stem = name or (f"{Path(source).stem}_cleaned" if source else "cleaned_dataset")
        available = {
            "csv": f"{stem}.csv",
            "xlsx": f"{stem}.xlsx",
            "report": "eda_report.html",
            "cleaning_log": "cleaning_log.csv",
            "validation": "validation_report.csv",
            "feature_log": "feature_log.csv",
            "feature_pipeline": "feature_pipeline.json",
            "rules": "validation_rules.json",
            "summary": "project_summary.json",
        }
        if outputs is None:
            return available
        wanted = list(outputs)
        unknown = [o for o in wanted if o not in available]
        if unknown or not wanted:
            raise ConfigurationError(
                f"Unknown output(s): {', '.join(map(str, unknown)) or '(none given)'}. "
                f"Available: {', '.join(available)}."
            )
        return {k: v for k, v in available.items() if k in wanted}

    def export_project(
        self,
        folder: str | os.PathLike[str],
        outputs: Iterable[str] | None = None,
        *,
        name: str | None = None,
        overwrite: bool = False,
        include_charts: bool = True,
        progress: Callable[[str], None] | None = None,
    ) -> dict[str, str]:
        """Write the current data with everything that documents it into ``folder``.

        ``outputs`` selects among the keys of :meth:`project_files` (all by default). With
        ``overwrite=False`` nothing at all is written if one of the files already exists.
        ``progress`` is called with the name of every file before it is written. Returns the
        path of every written output.
        """
        files = {k: Path(folder) / v for k, v in self.project_files(outputs, name).items()}
        taken = [p.name for p in files.values() if p.exists()]
        if taken and not overwrite:
            raise ExportError(
                f"Already in this folder: {', '.join(taken)}. Nothing was written. Choose "
                "another folder or allow replacing."
            )
        writers: dict[str, Callable[[Path], str]] = {
            "csv": lambda p: self.export(p, overwrite=overwrite).path,
            "xlsx": lambda p: self.export(p, overwrite=overwrite).path,
            "report": lambda p: self.generate_report(
                p, include_charts=include_charts, overwrite=overwrite
            ),
            "cleaning_log": lambda p: self.export_cleaning_log(p, overwrite=overwrite).path,
            "validation": lambda p: self.export_validation_report(p, overwrite=overwrite).path,
            "feature_log": lambda p: self.export_feature_log(p, overwrite=overwrite).path,
            "feature_pipeline": lambda p: self.export_feature_pipeline(p, overwrite=overwrite),
            "rules": lambda p: self._write_text(rules_to_json(self._rules), p, overwrite=overwrite),
            "summary": lambda p: self._write_text(
                _json.dumps(self._summary(), indent=2), p, overwrite=overwrite
            ),
        }
        written = {}
        for key, path in files.items():
            if progress is not None:
                progress(path.name)
            written[key] = writers[key](path)
        return written

    def _summary(self) -> dict[str, Any]:
        results = self.results()
        return {
            "source": self.metadata(),
            "status": results.status,
            "quality_score": {
                "original": results.score_before.overall,
                "current": results.score_after.overall,
            },
            "dimensions": {"original": list(self._state.original.shape), "current": self.shape},
            "findings": {s: len(results.by_status(s)) for s in ("resolved", "remaining", "new")},
            "cleaning_operations": len(results.operations),
            "feature_steps": len(results.features),
            "observations": results.observations,
        }

    def __repr__(self) -> str:
        rows, cols = self.shape
        src = self._state.source
        name = Path(src.path).name if src.path else src.source_type
        return f"<BABA {name}: {rows} rows x {cols} columns, {len(self._history)} operation(s)>"
