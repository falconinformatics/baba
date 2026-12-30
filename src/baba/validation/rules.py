"""User-defined validation rules, checked against the actual data.

A rule states an expectation ("`age` is between 0 and 120", "`end` is on or after
`start`"). Baba has no built-in assumptions about a domain: rules come from the user, from
a saved JSON file, or from :func:`suggest_rules`, whose proposals describe the current data
and must be accepted explicitly.

Outcome of a rule:

* ``PASS``: no violation;
* ``WARNING``: violations within the rule's tolerance, or any violation of a rule whose
  severity is ``warning``;
* ``FAIL``: more violations than the tolerance of an ``error`` rule;
* ``ERROR``: the rule could not be checked (for example its column no longer exists).
"""

from __future__ import annotations

import itertools
import json
import math
import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
from pandas.api import types as ptypes

from baba import _json
from baba._dates import typed_date
from baba._numbers import shown_value, significant
from baba.config import DEFAULT_CONFIG, BABAConfig
from baba.eda.inference import (
    BOOLEAN,
    CATEGORICAL,
    DATETIME,
    EMPTY,
    NUMERIC,
    ColumnTypeInfo,
    infer_types,
)
from baba.eda.overview import duplicate_mask
from baba.eda.profiling import DatasetProfile
from baba.exceptions import BABAError, ColumnNotFoundError, safe_error_text
from baba.expressions import evaluate_condition, referenced_columns

PASS, WARN, FAIL, NOT_CHECKED = "PASS", "WARNING", "FAIL", "ERROR"
SEVERITIES = ("error", "warning")
DATA_TYPES = (NUMERIC, "text", BOOLEAN, DATETIME)
COMPARISONS = ("<", "<=", "==", "!=", ">=", ">")
_ids = itertools.count(1)


class RuleError(BABAError, ValueError):
    """A validation rule is incomplete or invalid."""


@dataclass(frozen=True)
class RuleKind:
    """What one kind of rule checks and which parameters it takes."""

    name: str
    label: str
    description: str
    check: Callable[..., tuple[int, pd.Series | None, str]]
    #: Fewest and most columns; ``(0, 0)`` = the rule is about the whole dataset.
    columns: tuple[int, int | None] = (1, None)
    defaults: dict[str, Any] = field(default_factory=dict)
    required: tuple[str, ...] = ()
    choices: dict[str, tuple[Any, ...]] = field(default_factory=dict)


RULE_KINDS: dict[str, RuleKind] = {}


def _rule(name: str, label: str, description: str, **options: Any) -> Callable[..., Any]:
    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        RULE_KINDS[name] = RuleKind(name, label, description, func, **options)
        return func

    return decorator


@dataclass
class ValidationRule:
    """One expectation about the data."""

    kind: str
    columns: list[str] = field(default_factory=list)
    params: dict[str, Any] = field(default_factory=dict)
    severity: str = "error"
    #: Share of checked records (percent) that may violate the rule before it fails.
    tolerance: float = 0.0
    description: str = ""
    rule_id: str = field(default_factory=lambda: f"R{next(_ids):03d}")

    def __post_init__(self) -> None:
        spec = RULE_KINDS.get(self.kind)
        if spec is None:
            raise RuleError(f"Unknown rule {self.kind!r}. Available: {', '.join(RULE_KINDS)}.")
        if isinstance(self.columns, str):
            self.columns = [self.columns]
        if not isinstance(self.columns, (list, tuple)) or not all(
            isinstance(c, str) for c in self.columns
        ):
            raise RuleError(f"{self.label}: columns must be a list of column names.")
        self.columns = list(self.columns)
        if not isinstance(self.params, dict):
            raise RuleError(f"{self.label}: params must be a dict.")
        unknown = sorted(set(self.params) - set(spec.defaults) - set(spec.required))
        if unknown:
            allowed = ", ".join([*spec.required, *spec.defaults]) or "none"
            raise RuleError(
                f"{self.label} has no parameter(s) {', '.join(unknown)}. Allowed: {allowed}."
            )
        self.params = {**spec.defaults, **self.params}
        absent = [p for p in spec.required if self.params.get(p) in (None, "", [])]
        if absent:
            raise RuleError(f"{self.label} needs a value for: {', '.join(absent)}.")
        for name, allowed_values in spec.choices.items():
            if self.params.get(name) not in allowed_values:
                raise RuleError(
                    f"{self.label}: {name} must be one of {', '.join(map(str, allowed_values))}."
                )
        low, high = spec.columns
        if len(self.columns) < low or (high is not None and len(self.columns) > high):
            wanted = f"{low}" if low == high else f"at least {low}" if high is None else "no"
            raise RuleError(f"{self.label} needs {wanted} column(s).")
        if self.severity not in SEVERITIES:
            raise RuleError(f"severity must be 'error' or 'warning', got {self.severity!r}.")
        if isinstance(self.tolerance, bool) or not isinstance(self.tolerance, (int, float)):
            raise RuleError("tolerance must be a percentage between 0 and 100.")
        if not 0 <= self.tolerance <= 100:
            raise RuleError("tolerance must be a percentage between 0 and 100.")

    @property
    def label(self) -> str:
        return RULE_KINDS[self.kind].label

    def describe(self) -> str:
        """The rule as one readable line (the user's own description when given)."""
        if self.description:
            return self.description
        target = " + ".join(self.columns)
        p = self.params
        text: str
        if self.kind in ("range", "date_range", "text_length", "row_count"):
            parts = [f"≥ {p['min']}" if p["min"] is not None else ""]
            parts.append(f"≤ {p['max']}" if p["max"] is not None else "")
            text = f"{target or 'Rows'}: {' and '.join(x for x in parts if x)}"
        elif self.kind == "not_missing":
            text = f"{target}: at most {significant(p['max_percent'])}% missing"
        elif self.kind == "unique":
            text = f"{target}: no repeated values"
        elif self.kind == "allowed_values":
            shown = ", ".join(map(str, p["values"][:6]))
            text = f"{target}: one of {shown}{', …' if len(p['values']) > 6 else ''}"
        elif self.kind == "pattern":
            text = f"{target}: matches {p['pattern']}"
        elif self.kind == "data_type":
            text = f"{target}: holds {p['type']} data"
        elif self.kind == "compare_columns":
            text = f"{self.columns[0]} {p['operator']} {self.columns[1]}"
        elif self.kind == "expression":
            text = str(p["expression"])
        elif self.kind == "reference":
            text = f"{target}: exists in the reference list"
        else:
            text = f"Columns: {', '.join(p.get('expected', [])[:8])}"
        return text

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "kind": self.kind,
            "columns": list(self.columns),
            "params": _json.to_jsonable(self.params),
            "severity": self.severity,
            "tolerance": self.tolerance,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: Any) -> ValidationRule:
        if not isinstance(data, dict) or not isinstance(data.get("kind"), str):
            raise RuleError("A rule must be a dict with a 'kind'.")
        allowed = {"kind", "columns", "params", "severity", "tolerance", "description", "rule_id"}
        unknown = sorted(set(data) - allowed)
        if unknown:
            raise RuleError(f"Unknown rule field(s): {', '.join(unknown)}.")
        return cls(**data)


@dataclass
class RuleResult:
    """Outcome of one rule on the actual data."""

    rule: ValidationRule
    status: str
    checked: int
    violations: int
    message: str
    #: Labels of the first violating rows.
    rows: list[Any] = field(default_factory=list)
    #: True for every violating row (``None`` for rules about the whole dataset).
    mask: pd.Series | None = field(default=None, repr=False)

    @property
    def percent(self) -> float:
        return 100.0 * self.violations / self.checked if self.checked else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule.rule_id,
            "rule": self.rule.describe(),
            "type": self.rule.label,
            "columns": ", ".join(self.rule.columns),
            "severity": self.rule.severity,
            "status": self.status,
            "checked": self.checked,
            "violations": self.violations,
            "violations_%": round(self.percent, 4),
            "tolerance_%": self.rule.tolerance,
            "message": self.message,
        }


@dataclass
class RuleReport:
    results: list[RuleResult] = field(default_factory=list)

    def __iter__(self) -> Iterator[RuleResult]:
        return iter(self.results)

    def __len__(self) -> int:
        return len(self.results)

    def counts(self) -> dict[str, int]:
        return {
            s: sum(r.status == s for r in self.results) for s in (PASS, WARN, FAIL, NOT_CHECKED)
        }

    @property
    def status(self) -> str:
        """``PASS``, ``WARNING`` or ``FAIL`` for all rules together."""
        counts = self.counts()
        if counts[FAIL] or counts[NOT_CHECKED]:
            return FAIL
        return WARN if counts[WARN] else PASS

    @property
    def passed(self) -> bool:
        return self.status != FAIL

    def to_frame(self) -> pd.DataFrame:
        columns = list(RuleResult(_EMPTY_RULE, PASS, 0, 0, "").to_dict())
        return pd.DataFrame.from_records([r.to_dict() for r in self.results], columns=columns)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "counts": self.counts(),
            "results": [r.to_dict() for r in self.results],
        }


# ---------------------------------------------------------------------------
# Rule checks: each returns (records checked, violating rows or None, message)
# ---------------------------------------------------------------------------
Outcome = tuple[int, "pd.Series | None", str]


def _numbers(series: pd.Series) -> pd.Series:
    if ptypes.is_bool_dtype(series.dtype) or not ptypes.is_numeric_dtype(series.dtype):
        raise RuleError(f"Column {series.name!r} is not numeric (stored as {series.dtype}).")
    return series.astype("float64")


def _records(df: pd.DataFrame, columns: list[str]) -> int:
    """Records with something to check in ``columns``: the total its violations are part of."""
    return int(df[columns].notna().any(axis=1).sum())


def _limit(value: Any, what: str) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise RuleError(f"{what} must be a number.")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise RuleError(f"{what} must be a number.") from None
    if not math.isfinite(number):  # a limit of "nan" would let every value pass
        raise RuleError(f"{what} must be a number.")
    return number


def _limits(low: Any, high: Any, what: str) -> tuple[float | None, float | None]:
    """The limits of a rule; one that no value can keep is refused."""
    lowest, highest = _limit(low, "min"), _limit(high, "max")
    if lowest is None and highest is None:
        raise RuleError(f"{what} needs a minimum, a maximum or both.")
    if lowest is not None and highest is not None and lowest > highest:
        raise RuleError(f"{what}: the minimum is greater than the maximum.")
    return lowest, highest


@_rule(
    "not_missing",
    "Missing values",
    "The columns hold a value in (almost) every row.",
    defaults={"max_percent": 0.0},
)
def _not_missing(df: pd.DataFrame, columns: list[str], *, max_percent: float) -> Outcome:
    limit = _limit(max_percent, "max_percent") or 0.0
    mask = pd.Series(False, index=df.index)
    details = []
    for column in columns:
        missing = df[column].isna()
        percent = 100.0 * float(missing.mean()) if len(df) else 0.0
        if percent > limit:
            mask |= missing
            details.append(f"{column} {percent:.2f}%")
    message = f"Missing: {', '.join(details)}" if details else "Within the allowed share."
    return len(df), mask, message


@_rule(
    "unique",
    "Uniqueness",
    "No value (or combination of values) occurs twice. Missing values are not compared.",
)
def _unique(df: pd.DataFrame, columns: list[str]) -> Outcome:
    present = df[columns].notna().all(axis=1)
    repeated = pd.Series(False, index=df.index)
    repeated[present] = duplicate_mask(df.loc[present, columns]).to_numpy()
    return int(present.sum()), repeated, f"{int(repeated.sum()):,} repeated value(s)."


@_rule(
    "range",
    "Numeric range",
    "Every present number lies between the limits (inclusive).",
    columns=(1, 1),
    defaults={"min": None, "max": None},
)
def _range(df: pd.DataFrame, columns: list[str], *, min: Any, max: Any) -> Outcome:
    low, high = _limits(min, max, "Numeric range")
    values = _numbers(df[columns[0]])
    below = values < low if low is not None else pd.Series(False, index=df.index)
    above = values > high if high is not None else pd.Series(False, index=df.index)
    message = f"{int(below.sum()):,} below the minimum, {int(above.sum()):,} above the maximum."
    return int(values.notna().sum()), below | above, message


def _dates(df: pd.DataFrame, column: str, types: dict[str, ColumnTypeInfo]) -> pd.Series:
    from baba.eda.temporal import as_dates  # noqa: PLC0415 (only for date rules)

    return as_dates(df[column], types[column])


@_rule(
    "date_range",
    "Date range",
    "Every present date lies between the limits (inclusive); unreadable dates are violations.",
    columns=(1, 1),
    defaults={"min": None, "max": None},
)
def _date_range(
    df: pd.DataFrame, columns: list[str], *, min: Any, max: Any, types: dict[str, ColumnTypeInfo]
) -> Outcome:
    if min in (None, "") and max in (None, ""):
        raise RuleError("Date range needs an earliest date, a latest date or both.")
    dates = _dates(df, columns[0], types)
    present = df[columns[0]].notna()
    unreadable = present & dates.isna()
    bad = unreadable.copy()
    first, reversed_limits = None, False
    try:
        if min not in (None, ""):
            first = typed_date(min)[0]
            bad |= dates < first
        if max not in (None, ""):
            last, after = typed_date(max)  # a limit without a time includes that whole day
            bad |= dates >= after if after > last else dates > last
            reversed_limits = first is not None and first > last
    except (TypeError, ValueError):
        raise RuleError("Limits must be dates such as 2024-01-31.") from None
    if reversed_limits:
        raise RuleError("Date range: the earliest date is after the latest date.")
    message = f"{int((bad & ~unreadable).sum()):,} outside the range, "
    return int(present.sum()), bad, message + f"{int(unreadable.sum()):,} not a readable date."


@_rule(
    "allowed_values",
    "Allowed values",
    "Every present value is in the list.",
    required=("values",),
    defaults={"case_sensitive": True},
)
def _allowed(df: pd.DataFrame, columns: list[str], *, values: Any, case_sensitive: Any) -> Outcome:
    if not isinstance(values, (list, tuple)):
        raise RuleError("Allowed values must be a list.")

    def key(value: Any) -> str:
        text = shown_value(value)  # spaces around a value are part of it
        return text if case_sensitive else text.casefold()

    bad = pd.Series(False, index=df.index)
    for column in columns:
        series = df[column]
        accepted = {key(v) for v in values}
        if ptypes.is_numeric_dtype(series.dtype) and not ptypes.is_bool_dtype(series.dtype):
            accepted |= {key(n) for n in map(_as_number, values) if n is not None}
        bad |= series.isin([v for v in series.dropna().unique() if key(v) not in accepted])
    return (
        _records(df, columns),
        bad,
        f"{int(bad.sum()):,} record(s) hold a value outside the list.",
    )


def _as_number(value: Any) -> int | float | None:
    """The number an entry of a list stands for: "1.50" allows 1.5 in a numeric column."""
    text = str(value).strip()
    try:
        return int(text) if re.fullmatch(r"[+-]?\d+", text) else float(text)
    except ValueError:
        return None


@_rule(
    "pattern",
    "Text pattern",
    "Every present value matches a regular expression from start to end.",
    required=("pattern",),
)
def _pattern(df: pd.DataFrame, columns: list[str], *, pattern: str) -> Outcome:
    try:
        regex = re.compile(str(pattern))
    except re.error as exc:
        raise RuleError(f"The pattern is not a valid regular expression: {exc}.") from None
    bad = pd.Series(False, index=df.index)
    for column in columns:
        series = df[column]
        values = series.dropna().unique()
        bad |= series.isin([v for v in values if regex.fullmatch(shown_value(v)) is None])
    return _records(df, columns), bad, f"{int(bad.sum()):,} record(s) do not match the pattern."


@_rule(
    "data_type",
    "Data type",
    "The column is stored as numbers, text, true/false or dates.",
    required=("type",),
    choices={"type": DATA_TYPES},
)
def _data_type(
    df: pd.DataFrame, columns: list[str], *, type: str, types: dict[str, ColumnTypeInfo]
) -> Outcome:
    wrong = []
    for column in columns:
        found = types[column].semantic_type
        found = "text" if found == CATEGORICAL else found
        if found not in (type, EMPTY):
            wrong.append(f"{column} holds {found} data")
    return len(columns), None, "; ".join(wrong)


@_rule(
    "text_length",
    "Text length",
    "The number of characters of every present value lies between the limits.",
    defaults={"min": None, "max": None},
)
def _text_length(df: pd.DataFrame, columns: list[str], *, min: Any, max: Any) -> Outcome:
    low, high = _limits(min, max, "Text length")
    bad = pd.Series(False, index=df.index)
    for column in columns:
        series = df[column]
        lengths = series.dropna().map(lambda v: len(shown_value(v))).reindex(df.index)
        if low is not None:
            bad |= lengths < low
        if high is not None:
            bad |= lengths > high
    return _records(df, columns), bad, f"{int(bad.sum()):,} record(s) have an unexpected length."


@_rule(
    "compare_columns",
    "Compare two columns",
    "The first column compared with the second holds in every row where both are present.",
    columns=(2, 2),
    defaults={"operator": "<="},
    choices={"operator": COMPARISONS},
)
def _compare_columns(
    df: pd.DataFrame, columns: list[str], *, operator: str, types: dict[str, ColumnTypeInfo]
) -> Outcome:
    a, b = columns
    frame = df[[a, b]]
    if types[a].date_info is not None or types[b].date_info is not None:
        frame = pd.DataFrame({a: _dates(df, a, types), b: _dates(df, b, types)})
    left, right = "`first`", "`second`"
    frame = frame.set_axis(["first", "second"], axis=1)
    holds = evaluate_condition(frame, f"{left} {operator} {right}")
    bad = ~holds.fillna(True).astype(bool)
    return int(holds.notna().sum()), bad, f"{int(bad.sum()):,} record(s) break the comparison."


@_rule(
    "expression",
    "Business rule",
    "A condition over one or more columns that must be true, such as `total` == `price` * `qty`.",
    columns=(0, None),
    required=("expression",),
)
def _expression(df: pd.DataFrame, columns: list[str], *, expression: str) -> Outcome:
    holds = evaluate_condition(df, expression)
    bad = ~holds.fillna(True).astype(bool)
    return int(holds.notna().sum()), bad, f"{int(bad.sum()):,} record(s) do not satisfy it."


@_rule(
    "reference",
    "Reference check",
    "Every present value exists in a reference list or in a column of another file.",
    columns=(1, 1),
    defaults={"values": None, "file": None, "file_column": None},
)
def _reference(
    df: pd.DataFrame, columns: list[str], *, values: Any, file: Any, file_column: Any
) -> Outcome:
    if file:
        from baba.io.reader import load_dataset  # noqa: PLC0415 (only for this rule)

        reference, _ = load_dataset(str(file))
        name = str(file_column or columns[0])
        if name not in reference.columns:
            raise ColumnNotFoundError([name])
        values = reference[name].dropna().unique().tolist()
    if not values:
        raise RuleError("Reference check needs a list of values or a file.")
    checked, bad, _ = _allowed(df, columns, values=list(values), case_sensitive=True)
    return checked, bad, f"{int(bad.sum()):,} value(s) do not exist in the reference."


@_rule(
    "row_count",
    "Number of rows",
    "The dataset has an expected number of rows.",
    columns=(0, 0),
    defaults={"min": None, "max": None},
)
def _row_count(df: pd.DataFrame, columns: list[str], *, min: Any, max: Any) -> Outcome:
    low, high = _limits(min, max, "Number of rows")
    wrong = (low is not None and len(df) < low) or (high is not None and len(df) > high)
    return 1, None, f"The dataset has {len(df):,} rows." if wrong else ""


@_rule(
    "schema",
    "Columns present",
    "The dataset has the expected columns.",
    columns=(0, 0),
    required=("expected",),
    defaults={"allow_extra": True, "same_order": False},
)
def _schema(
    df: pd.DataFrame, columns: list[str], *, expected: Any, allow_extra: Any, same_order: Any
) -> Outcome:
    if not isinstance(expected, (list, tuple)):
        raise RuleError("Expected columns must be a list.")
    names = [str(c) for c in df.columns]
    wanted = [str(c) for c in expected]
    problems = []
    absent = [c for c in wanted if c not in names]
    extra = [c for c in names if c not in wanted]
    if absent:
        problems.append(f"missing: {', '.join(absent)}")
    if extra and not allow_extra:
        problems.append(f"not expected: {', '.join(extra)}")
    if same_order and not absent and [c for c in names if c in wanted] != wanted:
        problems.append("the columns are in a different order")
    return len(wanted), None, "; ".join(problems)


_EMPTY_RULE = ValidationRule("schema", params={"expected": ["-"]}, rule_id="R000")
_MAX_ROWS_LISTED = 100


# ---------------------------------------------------------------------------
def check_rule(
    df: pd.DataFrame, rule: ValidationRule, types: dict[str, ColumnTypeInfo]
) -> RuleResult:
    """Check one rule; a rule that cannot be checked is reported, never raised."""
    spec = RULE_KINDS[rule.kind]
    try:
        needed = list(rule.columns)
        if rule.kind == "expression":
            needed += referenced_columns(str(rule.params["expression"]))
        absent = [c for c in dict.fromkeys(needed) if c not in df.columns]
        if absent:
            raise ColumnNotFoundError(absent)
        kwargs = dict(rule.params)
        if rule.kind in ("date_range", "data_type", "compare_columns"):
            kwargs["types"] = types
        checked, mask, message = spec.check(df, rule.columns, **kwargs)
    except Exception as exc:  # reported as "could not be checked"
        text = str(exc) if isinstance(exc, BABAError) else safe_error_text(exc)
        return RuleResult(rule, NOT_CHECKED, 0, 0, f"Not checked: {text}")
    if mask is None:  # dataset-level: a message means it does not hold
        violations = len(message.split("; ")) if message else 0
        rows: list[Any] = []
    else:
        violations = int(mask.sum())
        rows = list(mask.index[mask][:_MAX_ROWS_LISTED])
    if not violations:
        text = "No violation." if checked else "Nothing to check: no present values."
        return RuleResult(rule, PASS, checked, 0, text, mask=mask)
    share = 100.0 * violations / checked if checked else 100.0
    tolerated = rule.kind != "not_missing" and share <= rule.tolerance
    status = WARN if tolerated or rule.severity == "warning" else FAIL
    if tolerated:
        message += f" Within the tolerance of {significant(rule.tolerance)}%."
    return RuleResult(rule, status, checked, violations, message, rows, mask)


def check_rules(
    df: pd.DataFrame,
    rules: Iterable[ValidationRule],
    config: BABAConfig = DEFAULT_CONFIG,
    types: dict[str, ColumnTypeInfo] | None = None,
) -> RuleReport:
    """Check every rule against ``df`` (which is not modified)."""
    types = types if types is not None else infer_types(df, config)
    return RuleReport([check_rule(df, rule, types) for rule in rules])


def rules_to_json(rules: Iterable[ValidationRule]) -> str:
    return _json.dumps({"baba_rules": 1, "rules": [r.to_dict() for r in rules]}, indent=2)


def rules_from_json(text: str) -> list[ValidationRule]:
    """Rules saved with :func:`rules_to_json`; every rule is checked while reading."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError) as exc:
        raise RuleError(f"The rules are not valid JSON: {exc}") from exc
    items = data.get("rules") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise RuleError("A rules file must contain a list of rules.")
    return [ValidationRule.from_dict(item) for item in items]


def load_rules(path: str | Path) -> list[ValidationRule]:
    try:
        return rules_from_json(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as exc:
        raise RuleError(f"The rules file could not be read: {type(exc).__name__}.") from exc


def suggest_rules(
    df: pd.DataFrame, profile: DatasetProfile, types: dict[str, ColumnTypeInfo]
) -> list[ValidationRule]:
    """Rules that describe the current data, as a starting point to review and accept.

    They pass on this dataset by construction, so they are useful for *later* versions of
    the data (after cleaning, or next month's file), not as proof that this one is right.
    """
    names = [str(c) for c in df.columns]
    found = [ValidationRule("schema", params={"expected": names})]
    complete = [p.name for p in profile if p.missing == 0 and p.non_null]
    if complete:
        found.append(ValidationRule("not_missing", complete))
    for p in profile:
        if p.is_potential_identifier:
            # an identifier that already repeats is a quality finding, not a rule that passes
            if p.distinct == p.non_null:
                found.append(ValidationRule("unique", [p.name]))
        elif p.numeric is not None and p.numeric.min is not None and not p.is_constant:
            low, high = p.numeric.min, p.numeric.max
            if low >= 0:
                found.append(ValidationRule("range", [p.name], {"min": 0}))
            else:
                found.append(ValidationRule("range", [p.name], {"min": low, "max": high}))
        elif p.categorical is not None and 1 < p.distinct <= 12 and types[p.name].date_info is None:
            values = [shown_value(v) for v in df[p.name].dropna().unique()]
            found.append(
                ValidationRule(
                    "allowed_values", [p.name], {"values": sorted(values)}, severity="warning"
                )
            )
    return found


__all__ = [
    "FAIL",
    "NOT_CHECKED",
    "PASS",
    "RULE_KINDS",
    "WARN",
    "RuleError",
    "RuleKind",
    "RuleReport",
    "RuleResult",
    "ValidationRule",
    "check_rule",
    "check_rules",
    "load_rules",
    "rules_from_json",
    "rules_to_json",
    "suggest_rules",
]
