"""The built-in feature operations."""

from __future__ import annotations

import itertools
import re
from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

from baba._numbers import shown_value, significant
from baba._series import is_finite
from baba.exceptions import ColumnNotFoundError
from baba.expressions import evaluate, evaluate_condition
from baba.features.base import (
    ANY,
    DATE,
    NAME,
    TEXT,
    FeatureError,
    NewColumns,
    Param,
    add_column,
    feature,
    labels,
    number,
    numbers,
)

Params = dict[str, Any]
OTHER_LABEL = "Other"
PARTS: tuple[str, ...] = (
    "year",
    "quarter",
    "month",
    "month name",
    "week",
    "day",
    "weekday",
    "weekday name",
    "hour",
    "minute",
    "is weekend",
    "is month start",
    "is month end",
)


# ---------------------------------------------------------------------------
# Numerical
# ---------------------------------------------------------------------------
def _finite(df: pd.DataFrame, column: str) -> pd.Series:
    values = numbers(df, column).dropna()
    if values.empty:
        raise FeatureError(f"Column {column!r} has no numbers to learn from.")
    return values


def _centre_scale(
    centre: Callable[[pd.Series], float], scale: Callable[[pd.Series], float], what: str
) -> Callable[[pd.DataFrame, list[str], Params], Params]:
    def fit(df: pd.DataFrame, columns: list[str], params: Params) -> Params:
        fitted = {}
        for column in columns:
            values = _finite(df, column)
            spread = float(scale(values))
            if not spread > 0:
                raise FeatureError(f"Column {column!r} cannot be scaled: its {what} is zero.")
            fitted[column] = {"centre": float(centre(values)), "scale": spread}
        return fitted

    return fit


def _scaled(df: pd.DataFrame, columns: list[str], fitted: Params, suffix: str) -> NewColumns:
    return {
        f"{c}_{suffix}": (numbers(df, c) - fitted[c]["centre"]) / fitted[c]["scale"]
        for c in columns
    }


@feature(
    "standard_scale",
    "Numerical",
    "Standardise (z-score)",
    "Subtract the mean and divide by the standard deviation.",
    "The shape of the distribution does not change. Mean and standard deviation react to outliers.",
    fit=_centre_scale(lambda s: float(s.mean()), lambda s: float(s.std(ddof=0)), "deviation"),
    params=(NAME,),
)
def _standard(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    return _scaled(df, columns, fitted, "standardized")


@feature(
    "minmax_scale",
    "Numerical",
    "Min-max scale (0 to 1)",
    "Map the smallest value to 0 and the largest to 1.",
    "One extreme value squeezes all others together. New data can fall outside 0 to 1.",
    fit=_centre_scale(lambda s: float(s.min()), lambda s: float(s.max()) - float(s.min()), "range"),
    params=(NAME,),
)
def _minmax(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    return _scaled(df, columns, fitted, "scaled")


@feature(
    "robust_scale",
    "Numerical",
    "Robust scale (median and IQR)",
    "Subtract the median and divide by the interquartile range.",
    "Outliers hardly influence the scaling, but they stay outliers.",
    fit=_centre_scale(
        lambda s: float(s.median()),
        lambda s: float(s.quantile(0.75)) - float(s.quantile(0.25)),
        "interquartile range",
    ),
    params=(NAME,),
)
def _robust(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    return _scaled(df, columns, fitted, "robust")


LOGS: dict[str, Callable[[Any], Any]] = {
    "natural log": np.log,
    "log10": np.log10,
    "log2": np.log2,
    "log(1 + x)": np.log1p,
}


def _undefined_to_missing(values: pd.Series) -> pd.Series:
    return values.where(is_finite(values))


@feature(
    "log_transform",
    "Numerical",
    "Logarithm",
    "Take the logarithm, which compresses a long right tail.",
    "Undefined for zero and negative numbers (log(1 + x): below -1); those rows become "
    "missing in the new column and are counted.",
    params=(Param("base", "Logarithm", "natural log", tuple(LOGS)), NAME),
)
def _log(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    with np.errstate(all="ignore"):
        return {
            f"{c}_log": _undefined_to_missing(LOGS[params["base"]](numbers(df, c))) for c in columns
        }


@feature(
    "sqrt_transform",
    "Numerical",
    "Square root",
    "Take the square root, a milder compression than the logarithm.",
    "Undefined for negative numbers; those rows become missing and are counted.",
    params=(NAME,),
)
def _sqrt(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    with np.errstate(all="ignore"):
        return {f"{c}_sqrt": _undefined_to_missing(np.sqrt(numbers(df, c))) for c in columns}


@feature(
    "power",
    "Numerical",
    "Power",
    "Raise the values to a power, such as 2 or 0.5.",
    "Large powers magnify outliers. A fractional power of a negative number is undefined.",
    params=(Param("exponent", "Exponent", 2, required=True), NAME),
)
def _power(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    exponent = number(params["exponent"], "Exponent")
    suffix = f"pow{significant(exponent)}"
    with np.errstate(all="ignore"):
        return {f"{c}_{suffix}": _undefined_to_missing(numbers(df, c) ** exponent) for c in columns}


def yeo_johnson(values: np.ndarray, power: float) -> np.ndarray:
    """Yeo-Johnson power transformation (defined for negative numbers too)."""
    out = np.empty_like(values)
    positive = values >= 0
    x = values[positive]
    out[positive] = np.log1p(x) if abs(power) < 1e-12 else (np.power(x + 1, power) - 1) / power
    y = -values[~positive]
    rest = 2 - power
    out[~positive] = -np.log1p(y) if abs(rest) < 1e-12 else -(np.power(y + 1, rest) - 1) / rest
    return out


def _fit_yeo_johnson(df: pd.DataFrame, columns: list[str], params: Params) -> Params:
    """Most likely power per column, by golden-section search of the log-likelihood."""
    fitted = {}
    for column in columns:
        values = _finite(df, column).to_numpy()
        if np.ptp(values) == 0:
            raise FeatureError(f"Column {column!r} is constant and cannot be transformed.")
        jacobian = float((np.sign(values) * np.log1p(np.abs(values))).sum())

        def loss(power: float, v: np.ndarray = values, j: float = jacobian) -> float:
            with np.errstate(all="ignore"):
                variance = float(yeo_johnson(v, power).var())
            if not np.isfinite(variance) or variance <= 0:
                return float("inf")
            return v.size / 2 * float(np.log(variance)) - (power - 1) * j

        low, high, ratio = -3.0, 5.0, (5**0.5 - 1) / 2
        a, b = high - ratio * (high - low), low + ratio * (high - low)
        while high - low > 1e-4:
            if loss(a) <= loss(b):
                high = b
            else:
                low = a
            a, b = high - ratio * (high - low), low + ratio * (high - low)
        fitted[column] = {"power": round((low + high) / 2, 4)}
    return fitted


@feature(
    "yeo_johnson",
    "Numerical",
    "Yeo-Johnson (towards normal)",
    "Find the power that makes the distribution most like a normal distribution.",
    "Works with zero and negative numbers. The new values have no direct unit, so they are "
    "harder to interpret.",
    fit=_fit_yeo_johnson,
    params=(NAME,),
)
def _yeo(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    out = {}
    for column in columns:
        values = numbers(df, column)
        present = values.notna()
        result = pd.Series(np.nan, index=df.index)
        with np.errstate(all="ignore"):
            result[present] = yeo_johnson(values[present].to_numpy(), fitted[column]["power"])
        out[f"{column}_yeojohnson"] = _undefined_to_missing(result)
    return out


def _bin_count(params: Params) -> int:
    count = int(number(params["bins"], "Number of bins", whole=True))
    if not 2 <= count <= 100:
        raise FeatureError("Number of bins must be between 2 and 100.")
    return count


def _fit_width(df: pd.DataFrame, columns: list[str], params: Params) -> Params:
    fitted = {}
    for column in columns:
        values = _finite(df, column)
        if values.min() == values.max():
            raise FeatureError(f"Column {column!r} is constant and cannot be binned.")
        edges = np.linspace(values.min(), values.max(), _bin_count(params) + 1)
        fitted[column] = {"edges": edges.tolist()}
    return fitted


def _fit_quantiles(df: pd.DataFrame, columns: list[str], params: Params) -> Params:
    fitted = {}
    for column in columns:
        values = _finite(df, column)
        edges = np.unique(np.quantile(values, np.linspace(0, 1, _bin_count(params) + 1)))
        if edges.size < 3:
            raise FeatureError(
                f"Column {column!r} has too many equal values for quantile bins; use bins of "
                "equal width or your own limits."
            )
        fitted[column] = {"edges": edges.tolist()}
    return fitted


def _cut(values: pd.Series, edges: list[float], style: str, *, closed_ends: bool) -> pd.Series:
    """Bin numbers by ``edges``; values beyond the outer edges join the outer bins unless
    the limits are the user's own (``closed_ends=False``: they stay without a bin)."""
    inner = np.asarray(edges[1:-1])
    codes = pd.Series(np.searchsorted(inner, values.to_numpy(), side="left"), index=values.index)
    known = values.notna()
    if not closed_ends:
        known &= (values >= edges[0]) & (values <= edges[-1])
    if style == "number":
        return (codes + 1).where(known).astype("Int64")
    shown = next(  # as short as possible, but no two limits may look the same
        (
            t
            for t in ([significant(e, d) for e in edges] for d in range(4, 17))
            if len(set(t)) == len(t)
        ),
        [shown_value(float(e)) for e in edges],
    )
    names = [
        f"{'[' if i == 0 else '('}{a}, {b}]" for i, (a, b) in enumerate(itertools.pairwise(shown))
    ]
    return codes.map(dict(enumerate(names))).where(known).astype(object)


_BINS = Param("bins", "Number of bins", 5, required=True)
_STYLE = Param("labels", "Show bins as", "range", ("range", "number"))


@feature(
    "bin_width",
    "Numerical",
    "Bins of equal width",
    "Split the range into intervals of the same width.",
    "Detail inside a bin is lost, and outliers can leave some bins nearly empty.",
    fit=_fit_width,
    params=(_BINS, _STYLE, NAME),
)
def _bin_width(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    return {
        f"{c}_bin": _cut(numbers(df, c), fitted[c]["edges"], params["labels"], closed_ends=True)
        for c in columns
    }


@feature(
    "bin_quantile",
    "Numerical",
    "Bins of equal size (quantiles)",
    "Split so that every bin holds about the same number of rows.",
    "Detail inside a bin is lost, and the bins have different widths. Columns with many equal "
    "values get fewer bins.",
    fit=_fit_quantiles,
    params=(_BINS, _STYLE, NAME),
)
def _bin_quantile(
    df: pd.DataFrame, columns: list[str], params: Params, fitted: Params
) -> NewColumns:
    return {
        f"{c}_quantile": _cut(
            numbers(df, c), fitted[c]["edges"], params["labels"], closed_ends=True
        )
        for c in columns
    }


@feature(
    "bin_custom",
    "Numerical",
    "Bins with your own limits",
    "Split at the limits you give, e.g. 0, 18, 65, 120.",
    "Values outside the first and last limit get no bin and are counted as missing.",
    params=(Param("edges", "Limits (comma separated)", required=True), _STYLE, NAME),
)
def _bin_custom(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    raw = params["edges"]
    parts = raw.split(",") if isinstance(raw, str) else list(raw)
    edges = [number(p, "Every limit") for p in parts]
    if len(edges) < 2 or any(b <= a for a, b in itertools.pairwise(edges)):
        raise FeatureError("Give at least two limits in increasing order.")
    return {
        f"{c}_bin": _cut(numbers(df, c), edges, params["labels"], closed_ends=False)
        for c in columns
    }


# ---------------------------------------------------------------------------
# Categorical
# ---------------------------------------------------------------------------
def _unknown_note(outputs: NewColumns, notes: list[str]) -> NewColumns:
    if notes:
        outputs["__warnings__"] = pd.Series(notes, dtype=object)
    return outputs


def _fit_categories(df: pd.DataFrame, columns: list[str], params: Params) -> Params:
    limit = int(number(params["max_categories"], "Most categories", whole=True))
    if not 1 <= limit <= 200:
        raise FeatureError("Most categories must be between 1 and 200.")
    fitted = {}
    for column in columns:
        counts = labels(df, column).value_counts()
        if counts.empty:
            raise FeatureError(f"Column {column!r} has no values to encode.")
        ordered = sorted(counts.index, key=lambda v: (-counts[v], v))
        kept = ordered[:limit]
        fitted[column] = {"categories": kept, "grouped": len(ordered) - len(kept)}
    return fitted


@feature(
    "one_hot",
    "Categorical",
    "One-hot encoding",
    "One 0/1 column per category.",
    "Treats categories as unordered. Many categories mean many columns; the rarest beyond the "
    "limit share one column. Dropping the first column avoids redundancy in linear models.",
    accepts=ANY,
    fit=_fit_categories,
    params=(
        Param("max_categories", "Most categories", 20, required=True),
        Param("drop_first", "Leave out the most frequent", default=False, choices=(False, True)),
    ),
)
def _one_hot(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    out: NewColumns = {}
    notes = []
    for column in columns:
        values = labels(df, column)
        kept = fitted[column]["categories"]
        for category in kept[1:] if params["drop_first"] else kept:
            add_column(out, f"{column}_{category}", (values == category).astype("int8"))
        rest = values.notna() & ~values.isin(kept)
        if fitted[column]["grouped"] or rest.any():
            # a category may itself be called "Other"; it keeps its own column
            name = f"{column}_{OTHER_LABEL}"
            if name in out or OTHER_LABEL in kept:
                name = f"{column}_{OTHER_LABEL} categories"
            add_column(out, name, rest.astype("int8"))
            notes.append(
                f"{column}: {int(rest.sum()):,} row(s) with other categories share the column "
                f"{name}."
            )
        if values.isna().any():
            notes.append(f"{column}: rows with a missing value have 0 in every new column.")
    return _unknown_note(out, notes)


@feature(
    "ordinal_encode",
    "Categorical",
    "Ordinal encoding (your order)",
    "Replace categories by 1, 2, 3, … in the order you give.",
    "Only use it when the categories really have an order, such as low, medium, high. "
    "Categories you do not list become missing and are counted.",
    accepts=ANY,
    columns=(1, 1),
    params=(Param("order", "Order, lowest first (comma separated)", required=True), NAME),
)
def _ordinal(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    raw = params["order"]
    order = [p.strip() for p in raw.split(",")] if isinstance(raw, str) else [str(p) for p in raw]
    order = [p for p in order if p]
    if len(set(order)) != len(order) or len(order) < 2:
        raise FeatureError("Give at least two different categories in their order.")
    codes = {category: i for i, category in enumerate(order, start=1)}
    values = labels(df, columns[0])
    unknown = sorted(set(values.dropna().unique()) - set(order))
    out = {f"{columns[0]}_ordinal": values.map(codes).astype("Int64")}
    return _unknown_note(
        out, [f"Not in your order, now missing: {', '.join(unknown[:10])}."] if unknown else []
    )


def _fit_labels(df: pd.DataFrame, columns: list[str], params: Params) -> Params:
    return {c: {"categories": sorted(labels(df, c).dropna().unique())} for c in columns}


@feature(
    "label_encode",
    "Categorical",
    "Label encoding",
    "Replace every category by a number, in alphabetical order.",
    "The numbers are arbitrary. Linear and distance-based models would read an order into "
    "them that does not exist; prefer one-hot encoding there.",
    accepts=ANY,
    fit=_fit_labels,
    params=(NAME,),
)
def _label(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    return {
        f"{c}_label": labels(df, c)
        .map({v: i for i, v in enumerate(fitted[c]["categories"])})
        .astype("Int64")
        for c in columns
    }


def _fit_frequency(df: pd.DataFrame, columns: list[str], params: Params) -> Params:
    fitted = {}
    for column in columns:
        shares = labels(df, column).value_counts(normalize=params["as"] == "share")
        fitted[column] = {"values": {str(k): float(v) for k, v in shares.items()}}
    return fitted


@feature(
    "frequency_encode",
    "Categorical",
    "Frequency encoding",
    "Replace every category by how often it occurs.",
    "Categories that are equally frequent get the same number and can no longer be told apart.",
    accepts=ANY,
    fit=_fit_frequency,
    params=(Param("as", "Show as", "share", ("share", "count")), NAME),
)
def _frequency(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    out = {}
    for c in columns:
        values = labels(df, c)
        known = values.map(fitted[c]["values"]).astype("float64")
        out[f"{c}_frequency"] = known.mask(values.notna() & known.isna(), 0.0)
    return out


def _fit_rare(df: pd.DataFrame, columns: list[str], params: Params) -> Params:
    limit = number(params["min_percent"], "Smallest share")
    if not 0 < limit < 100:
        raise FeatureError("Smallest share must be between 0 and 100 percent.")
    fitted = {}
    for column in columns:
        shares = labels(df, column).value_counts(normalize=True) * 100
        fitted[column] = {"kept": sorted(map(str, shares.index[shares >= limit]))}
    return fitted


@feature(
    "group_rare",
    "Categorical",
    "Group rare categories",
    "Put categories below a minimum share together under one label.",
    "Differences between the grouped categories are lost in the new column.",
    accepts=ANY,
    fit=_fit_rare,
    params=(
        Param("min_percent", "Smallest share to keep (%)", 1, required=True),
        Param("label", "Label for the group", OTHER_LABEL, required=True),
        NAME,
    ),
)
def _rare(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    out = {}
    for c in columns:
        values = labels(df, c)
        keep = values.isna() | values.isin(fitted[c]["kept"])
        out[f"{c}_grouped"] = values.where(keep, str(params["label"]))
    return out


@feature(
    "consolidate",
    "Categorical",
    "Combine categories",
    "Map categories to broader ones, e.g. {'Rome': 'Italy', 'Milan': 'Italy'}.",
    "Categories you do not list keep their name.",
    accepts=ANY,
    columns=(1, 1),
    params=(Param("mapping", "Old category: new category", required=True), NAME),
)
def _consolidate(
    df: pd.DataFrame, columns: list[str], params: Params, fitted: Params
) -> NewColumns:
    if not isinstance(params["mapping"], dict):
        raise FeatureError("The mapping must be a dict of old: new.")
    mapping = {str(k): str(v) for k, v in params["mapping"].items()}
    values = labels(df, columns[0])
    return {f"{columns[0]}_combined": values.map(lambda v: mapping.get(v, v), na_action="ignore")}


# ---------------------------------------------------------------------------
# Date and time
# ---------------------------------------------------------------------------
def dates(df: pd.DataFrame, column: str) -> pd.Series:
    """A date column, or text whose date format can be detected without doubt."""
    from baba.eda.inference import infer_column_type  # noqa: PLC0415
    from baba.eda.temporal import as_dates  # noqa: PLC0415

    return as_dates(df[column], infer_column_type(df[column], name=column))


def _date_part(values: pd.Series, part: str) -> pd.Series:
    dt = values.dt
    known = values.notna()
    if part == "month name":
        return dt.month_name().astype(object)
    if part == "weekday name":
        return dt.day_name().astype(object)
    if part.startswith("is "):
        flag = {
            "is weekend": dt.day_of_week >= 5,
            "is month start": dt.is_month_start,
            "is month end": dt.is_month_end,
        }[part]
        return flag.astype("boolean").where(known)
    if part == "week":
        return dt.isocalendar().week.astype("Int64")
    if part == "weekday":
        return (dt.day_of_week + 1).astype("Int64")  # 1 = Monday, as in ISO 8601
    return getattr(dt, part).astype("Int64")


@feature(
    "date_parts",
    "Date and time",
    "Date parts",
    "Year, quarter, month, week, day, weekday (1 = Monday), hour, weekend and more.",
    "Parts such as the month repeat: 12 and 1 are neighbours, but not as numbers. Use the "
    "cyclical encoding when that matters.",
    accepts=DATE,
    params=(
        Param(
            "parts",
            "Parts (comma separated)",
            "year, month, weekday",
            required=True,
            help=", ".join(PARTS),
        ),
    ),
)
def _parts(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    raw = params["parts"]
    parts = [p.strip().lower() for p in (raw.split(",") if isinstance(raw, str) else raw)]
    unknown = [p for p in parts if p and p not in PARTS]
    if unknown or not any(parts):
        raise FeatureError(f"Parts must be among: {', '.join(PARTS)}.")
    out: NewColumns = {}
    for column in columns:
        values = dates(df, column)
        for part in dict.fromkeys(p for p in parts if p):
            add_column(out, f"{column}_{part.replace(' ', '_')}", _date_part(values, part))
    return out


CYCLES: dict[str, tuple[Callable[[Any], Any], float]] = {
    "month": (lambda dt: dt.month - 1, 12.0),
    "weekday": (lambda dt: dt.day_of_week, 7.0),
    "hour": (lambda dt: dt.hour + dt.minute / 60, 24.0),
    "day of year": (lambda dt: dt.day_of_year - 1, 365.25),
}


@feature(
    "cyclical",
    "Date and time",
    "Cyclical encoding (sine and cosine)",
    "Two columns that place a month, weekday or hour on a circle.",
    "December and January, or 23:00 and 00:00, become neighbours. The two columns only make "
    "sense together.",
    accepts=DATE,
    columns=(1, 1),
    params=(Param("part", "Part", "month", tuple(CYCLES)),),
)
def _cyclical(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    get, period = CYCLES[params["part"]]
    values = dates(df, columns[0])
    angle = 2 * np.pi * get(values.dt).astype("float64") / period
    stem = f"{columns[0]}_{params['part'].replace(' ', '_')}"
    return {f"{stem}_sin": np.sin(angle), f"{stem}_cos": np.cos(angle)}


UNITS = {"days": 86400.0, "weeks": 604800.0, "hours": 3600.0, "minutes": 60.0}


@feature(
    "time_since",
    "Date and time",
    "Time since a date",
    "Elapsed time from a fixed date to every date in the column.",
    "Negative when the date lies before the reference date.",
    accepts=DATE,
    params=(
        Param("reference", "Reference date (YYYY-MM-DD)", required=True),
        Param("unit", "Unit", "days", tuple(UNITS)),
        NAME,
    ),
)
def _since(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    try:
        start = pd.Timestamp(str(params["reference"]))
    except (TypeError, ValueError):
        raise FeatureError("The reference date must look like 2024-01-31.") from None
    size = UNITS[params["unit"]]
    return {
        f"{c}_{params['unit']}_since": (dates(df, c) - start).dt.total_seconds() / size
        for c in columns
    }


@feature(
    "date_difference",
    "Date and time",
    "Time between two dates",
    "The second date minus the first.",
    "Negative when the second date is earlier, which often points to an entry error.",
    accepts=DATE,
    columns=(2, 2),
    params=(Param("unit", "Unit", "days", tuple(UNITS)), NAME),
)
def _between(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    first, second = columns
    gap = (dates(df, second) - dates(df, first)).dt.total_seconds() / UNITS[params["unit"]]
    return {f"{first}_to_{second}_{params['unit']}": gap}


# ---------------------------------------------------------------------------
# Text
# ---------------------------------------------------------------------------
TEXT_MEASURES: dict[str, Callable[[str], int]] = {
    "characters": len,
    "words": lambda t: len(t.split()),
    "digits": lambda t: sum(ch.isdigit() for ch in t),
    "letters": lambda t: sum(ch.isalpha() for ch in t),
    "upper case letters": lambda t: sum(ch.isupper() for ch in t),
    "spaces": lambda t: sum(ch.isspace() for ch in t),
    "punctuation": lambda t: sum(not ch.isalnum() and not ch.isspace() for ch in t),
}


def _per_text(series: pd.Series, func: Callable[[str], Any]) -> pd.Series:
    """Apply ``func`` once per distinct present value."""
    known = {v: func(str(v)) for v in series.dropna().unique()}
    return series.astype(object).map(lambda v: known.get(v) if not pd.isna(v) else None)


@feature(
    "text_counts",
    "Text",
    "Text length and counts",
    "Number of characters, words, digits, letters, spaces or punctuation marks.",
    "Counts say nothing about the meaning of the text.",
    accepts=TEXT,
    params=(
        Param(
            "measures",
            "Measures (comma separated)",
            "characters, words",
            required=True,
            help=", ".join(TEXT_MEASURES),
        ),
    ),
)
def _counts(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    raw = params["measures"]
    measures = [m.strip().lower() for m in (raw.split(",") if isinstance(raw, str) else raw)]
    unknown = [m for m in measures if m and m not in TEXT_MEASURES]
    if unknown or not any(measures):
        raise FeatureError(f"Measures must be among: {', '.join(TEXT_MEASURES)}.")
    out: NewColumns = {}
    for c in columns:
        for m in dict.fromkeys(x for x in measures if x):
            counts = _per_text(df[c], TEXT_MEASURES[m]).astype("Int64")
            add_column(out, f"{c}_{m.replace(' ', '_')}", counts)
    return out


@feature(
    "text_normalize",
    "Text",
    "Normalise text",
    "A copy with single spaces, no surrounding spaces and one letter case.",
    "Useful for comparing texts. The original spelling stays in its own column.",
    accepts=TEXT,
    params=(Param("case", "Letter case", "lower", ("lower", "upper", "keep")), NAME),
)
def _normalise(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    cases: dict[str, Callable[[str], str]] = {"lower": str.lower, "upper": str.upper, "keep": str}
    change = cases[params["case"]]
    return {
        f"{c}_normalized": _per_text(df[c], lambda t: change(" ".join(t.split()))) for c in columns
    }


def _regex(pattern: Any) -> re.Pattern[str]:
    try:
        return re.compile(str(pattern))
    except re.error as exc:
        raise FeatureError(f"The pattern is not a valid regular expression: {exc}.") from None


@feature(
    "text_extract",
    "Text",
    "Extract by pattern",
    "The first part of the text that matches a regular expression, e.g. @(.+)$ for a mail domain.",
    "Rows without a match become missing and are counted.",
    accepts=TEXT,
    params=(Param("pattern", "Regular expression", required=True), NAME),
)
def _extract(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    regex = _regex(params["pattern"])

    def first(text: str) -> str | None:
        found = regex.search(text)
        if found is None:
            return None
        return found.group(1) if regex.groups else found.group(0)

    return {f"{c}_extracted": _per_text(df[c], first) for c in columns}


@feature(
    "text_contains",
    "Text",
    "Contains a pattern",
    "True where the text contains a word or pattern.",
    "The search distinguishes upper and lower case unless you choose otherwise.",
    accepts=TEXT,
    params=(
        Param("pattern", "Text or regular expression", required=True),
        Param("ignore_case", "Ignore case", default=True, choices=(True, False)),
        NAME,
    ),
)
def _contains(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    regex = _regex(params["pattern"])
    if params["ignore_case"]:
        regex = re.compile(regex.pattern, re.I)
    return {
        f"{c}_matches": _per_text(df[c], lambda t: regex.search(t) is not None).astype("boolean")
        for c in columns
    }


# ---------------------------------------------------------------------------
# Derived
# ---------------------------------------------------------------------------
ARITHMETIC = {
    "add": ("+", "plus"),
    "subtract": ("-", "minus"),
    "multiply": ("*", "times"),
    "divide": ("/", "per"),
}


@feature(
    "arithmetic",
    "Derived",
    "Combine two columns",
    "Sum, difference, product or ratio of two numeric columns.",
    "A division by zero has no result: the row becomes missing and is counted.",
    columns=(2, 2),
    params=(Param("operation", "Operation", "subtract", tuple(ARITHMETIC)), NAME),
)
def _arithmetic(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    sign, word = ARITHMETIC[params["operation"]]
    a, b = columns
    frame = pd.DataFrame({"a": numbers(df, a), "b": numbers(df, b)})
    return {f"{a}_{word}_{b}": evaluate(frame, f"a {sign} b")}


ROW_STATISTICS = ("sum", "mean", "median", "min", "max", "std", "missing")


@feature(
    "row_statistic",
    "Derived",
    "Summary across columns",
    "Sum, mean, median, smallest, largest or spread of several columns in the same row.",
    "Missing values are left out, so a sum over fewer values is smaller. The columns should "
    "share a unit.",
    columns=(2, None),
    params=(Param("statistic", "Statistic", "mean", ROW_STATISTICS), NAME),
)
def _row(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    frame = pd.DataFrame({c: numbers(df, c) for c in columns})
    kind = params["statistic"]
    name = f"row_{kind}_{len(columns)}_columns"
    if kind == "missing":
        return {name: df[columns].isna().sum(axis=1).astype("int64")}
    options = {"min_count": 1} if kind == "sum" else {}
    return {name: getattr(frame, kind)(axis=1, **options)}


def _fit_group(df: pd.DataFrame, columns: list[str], params: Params) -> Params:
    by = str(params["group_by"])
    if by not in df.columns:
        raise ColumnNotFoundError([by])
    groups = labels(df, by)
    fitted: Params = {}
    for column in columns:
        grouped = numbers(df, column).groupby(groups)
        values = grouped.agg(params["statistic"])  # "count": rows that have a value
        fitted[column] = {"values": {str(k): float(v) for k, v in values.dropna().items()}}
    return fitted


@feature(
    "group_statistic",
    "Derived",
    "Summary of the group",
    "For every row the mean, median, sum, … of a column within the row's group.",
    "Every row carries information about other rows. Never summarise the column you want to "
    "predict: that leaks the answer.",
    fit=_fit_group,
    params=(
        Param("group_by", "Group by column", required=True),
        Param(
            "statistic",
            "Statistic",
            "mean",
            ("mean", "median", "sum", "min", "max", "std", "count"),
        ),
        NAME,
    ),
)
def _group(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    by = str(params["group_by"])
    if by not in df.columns:
        raise ColumnNotFoundError([by])
    groups = labels(df, by)
    return {
        f"{c}_{params['statistic']}_by_{by}": groups.map(fitted[c]["values"]).astype("float64")
        for c in columns
    }


def _literal(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return float(value) if value.strip() else None
        except ValueError:
            return value
    return value


@feature(
    "conditional",
    "Derived",
    "If … then … otherwise",
    "One value where a condition holds and another where it does not, e.g. `age` >= 18.",
    "Rows in which the condition cannot be decided (a missing value) stay missing.",
    accepts=ANY,
    columns=(0, 0),
    params=(
        Param("condition", "Condition", required=True, help="Column names in backticks: `age`"),
        Param("then", "Value when true", 1, required=True),
        Param("otherwise", "Value when false", 0),
        NAME,
    ),
)
def _conditional(
    df: pd.DataFrame, columns: list[str], params: Params, fitted: Params
) -> NewColumns:
    test = evaluate_condition(df, params["condition"])
    yes, no = _literal(params["then"]), _literal(params["otherwise"])
    if isinstance(yes, str) or isinstance(no, str):
        yes, no = (
            v if v is None else str(params[k]) for v, k in ((yes, "then"), (no, "otherwise"))
        )
    result = test.astype(object).map({True: yes, False: no})
    if not isinstance(yes, str) and not isinstance(no, str):
        result = result.astype("float64")
        present = result.dropna()
        if (present == present.round()).all():
            result = result.astype("Int64")
    return {"condition": result.where(test.notna())}


@feature(
    "expression",
    "Derived",
    "Your own formula",
    "A formula over columns, e.g. `price` * `quantity` or log(`income`).",
    "Undefined results (division by zero, logarithm of a negative number) become missing and "
    "are counted.",
    accepts=ANY,
    columns=(0, 0),
    params=(
        Param(
            "formula", "Formula", required=True, help="Column names in backticks: `unit price` * 2"
        ),
        NAME,
    ),
)
def _expression(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    return {"formula": evaluate(df, params["formula"])}


# ---------------------------------------------------------------------------
# Missing-value preparation
# ---------------------------------------------------------------------------
@feature(
    "missing_indicator",
    "Missing values",
    "Missing-value indicator",
    "1 where the value is missing, 0 where it is present.",
    "Keeps the information that a value was absent, which can matter in itself.",
    accepts=ANY,
)
def _indicator(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    return {f"{c}_missing": df[c].isna().astype("int8") for c in columns}


def _fit_fill(df: pd.DataFrame, columns: list[str], params: Params) -> Params:
    fitted: Params = {}
    for column in columns:
        if params["statistic"] == "most frequent":
            counts = df[column].value_counts()
            if counts.empty:
                raise FeatureError(f"Column {column!r} has no values to learn from.")
            value = counts.index[0]
            fitted[column] = {"value": value.item() if isinstance(value, np.generic) else value}
        else:
            fitted[column] = {"value": float(getattr(_finite(df, column), params["statistic"])())}
    return fitted


def _fill(series: pd.Series, value: Any) -> pd.Series:
    if ptypes.is_integer_dtype(series.dtype) and float(value) != int(value):
        series = series.astype("float64")
    if isinstance(series.dtype, pd.CategoricalDtype):
        series = series.astype(object)
    if ptypes.is_datetime64_any_dtype(series.dtype):
        value = pd.Timestamp(value)  # a saved pipeline holds the date as text
    return series.fillna(value)


_FILL_NOTE = (
    "The original column keeps its gaps; only the new column is filled. Filled values are not "
    "observations and make the column look less variable than it is."
)


@feature(
    "fill_statistic",
    "Missing values",
    "Fill with mean, median or mode",
    "A copy of the column with gaps filled by one learned value.",
    _FILL_NOTE,
    accepts=ANY,
    fit=_fit_fill,
    params=(
        Param("statistic", "Fill with", "median", ("mean", "median", "most frequent")),
        NAME,
    ),
)
def _fill_statistic(
    df: pd.DataFrame, columns: list[str], params: Params, fitted: Params
) -> NewColumns:
    return {f"{c}_filled": _fill(df[c], fitted[c]["value"]) for c in columns}


@feature(
    "fill_constant",
    "Missing values",
    "Fill with a constant",
    "A copy of the column with gaps filled by a value you choose.",
    _FILL_NOTE,
    accepts=ANY,
    params=(Param("value", "Value", required=True), NAME),
)
def _fill_constant(
    df: pd.DataFrame, columns: list[str], params: Params, fitted: Params
) -> NewColumns:
    out = {}
    for c in columns:
        value: Any = params["value"]
        if ptypes.is_bool_dtype(df[c].dtype):
            value = {"true": True, "yes": True, "1": True, "false": False, "no": False}.get(
                str(value).strip().lower(), False if str(value).strip() == "0" else None
            )
            if value is None:
                raise FeatureError(f"The value for {c!r} must be true or false.")
        elif ptypes.is_numeric_dtype(df[c].dtype):
            value = number(value, f"The value for {c!r}")
        elif ptypes.is_datetime64_any_dtype(df[c].dtype):
            try:
                value = pd.Timestamp(str(value))
            except (TypeError, ValueError):
                raise FeatureError(f"The value for {c!r} must be a date.") from None
        else:
            value = str(value)
        out[f"{c}_filled"] = _fill(df[c], value)
    return out


def _fit_group_fill(df: pd.DataFrame, columns: list[str], params: Params) -> Params:
    fitted = _fit_group(df, columns, params)
    for column in columns:
        fitted[column]["overall"] = float(getattr(_finite(df, column), params["statistic"])())
    return fitted


@feature(
    "fill_group",
    "Missing values",
    "Fill by group",
    "A copy of the column with gaps filled by the mean or median of the row's group.",
    _FILL_NOTE + " Rows of an unknown group get the overall value.",
    fit=_fit_group_fill,
    params=(
        Param("group_by", "Group by column", required=True),
        Param("statistic", "Fill with", "median", ("median", "mean")),
        NAME,
    ),
)
def _fill_group(df: pd.DataFrame, columns: list[str], params: Params, fitted: Params) -> NewColumns:
    by = str(params["group_by"])
    if by not in df.columns:
        raise ColumnNotFoundError([by])
    groups = labels(df, by)
    return {
        f"{c}_filled": numbers(df, c)
        .fillna(groups.map(fitted[c]["values"]).astype("float64"))
        .fillna(fitted[c]["overall"])
        for c in columns
    }
