"""Date and time analysis: distribution over calendar periods and trends.

Text columns are read with the format detected by type inference. A column whose format is
ambiguous (day/month order unknown) is refused rather than guessed.
"""

from __future__ import annotations

import pandas as pd
from pandas.api import types as ptypes

from baba._series import is_finite
from baba.eda.inference import ColumnTypeInfo
from baba.exceptions import BABAError

PERIODS: dict[str, str] = {
    "year": "Y",
    "quarter": "Q",
    "month": "M",
    "week": "W",
    "day": "D",
    "hour": "h",
}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
CALENDAR_PARTS: tuple[str, ...] = ("month of year", "day of week", "day of month", "hour of day")
AGGREGATIONS: tuple[str, ...] = ("mean", "sum", "median", "min", "max", "count")
#: More periods than this would not be readable on one axis.
MAX_PERIODS = 400


def is_date_column(info: ColumnTypeInfo) -> bool:
    """Date/time columns, and text columns whose date format is known."""
    return info.semantic_type == "datetime" or (
        info.date_info is not None and info.date_info.format is not None
    )


def as_dates(series: pd.Series, info: ColumnTypeInfo) -> pd.Series:
    """The column as time-zone-free timestamps; unreadable values become missing."""
    if ptypes.is_datetime64_any_dtype(series.dtype):
        dates = series
    elif info.date_info is not None and info.date_info.format is not None:
        text = series.astype(object).map(lambda v: v.strip() if isinstance(v, str) else v)
        dates = pd.to_datetime(text, format=info.date_info.format, errors="coerce")
    elif info.semantic_type == "datetime":
        dates = pd.to_datetime(series, errors="coerce")
    else:
        reason = (
            "its date format is ambiguous (day/month order); parse it on the Cleaning page first"
            if info.date_info is not None
            else "it does not hold dates"
        )
        raise BABAError(f"Column {info.name!r} cannot be used as a date column: {reason}.")
    if isinstance(dates.dtype, pd.DatetimeTZDtype):
        dates = dates.dt.tz_localize(None)
    return dates


def has_times(dates: pd.Series) -> bool:
    """Whether any date carries a time of day (otherwise hours say nothing)."""
    valid = dates.dropna()
    return bool((valid != valid.dt.normalize()).any())


def suggest_period(dates: pd.Series) -> str:
    """The calendar period that gives a readable number of points for this range."""
    valid = dates.dropna()
    if valid.empty:
        return "day"
    days = (valid.max() - valid.min()).total_seconds() / 86400
    for limit, period in ((3, "hour"), (92, "day"), (366, "week"), (366 * 8, "month")):
        if days <= limit and (period != "hour" or has_times(valid)):
            return period
    return "quarter" if days <= 366 * 20 else "year"


def period_counts(dates: pd.Series, period: str = "month") -> pd.Series:
    """Records per calendar period, including empty periods inside the range as 0."""
    valid = dates.dropna()
    if valid.empty:
        return pd.Series(dtype="int64")
    keys = valid.dt.to_period(PERIODS[period])
    counts = keys.value_counts().sort_index()
    full = pd.period_range(counts.index[0], counts.index[-1], freq=counts.index.freq)
    return counts.reindex(full, fill_value=0) if len(full) <= MAX_PERIODS * 5 else counts


def calendar_counts(dates: pd.Series, part: str = "day of week") -> pd.Series:
    """Records per month of the year, weekday, day of the month or hour of the day."""
    valid = dates.dropna()
    if part == "month of year":
        counts = valid.dt.month.value_counts().reindex(range(1, 13), fill_value=0)
        counts.index = pd.Index(MONTHS)
    elif part == "day of week":
        counts = valid.dt.day_of_week.value_counts().reindex(range(7), fill_value=0)
        counts.index = pd.Index(WEEKDAYS)
    elif part == "day of month":
        counts = valid.dt.day.value_counts().reindex(range(1, 32), fill_value=0)
        counts.index = pd.Index([str(d) for d in range(1, 32)])
    elif part == "hour of day":
        counts = valid.dt.hour.value_counts().reindex(range(24), fill_value=0)
        counts.index = pd.Index([str(h) for h in range(24)])
    else:
        raise BABAError(f"Unknown calendar part {part!r}; use {', '.join(CALENDAR_PARTS)}.")
    return counts


def trend(
    dates: pd.Series, values: pd.Series, period: str = "month", aggregation: str = "mean"
) -> pd.DataFrame:
    """One row per period with the aggregated value and the number of values behind it.

    Periods without any value stay in the result as missing, so a gap in the data is a gap
    in the line and is never bridged.
    """
    if period not in PERIODS:
        raise BABAError(f"Unknown period {period!r}; use {', '.join(PERIODS)}.")
    if aggregation not in AGGREGATIONS:
        raise BABAError(f"Unknown aggregation {aggregation!r}; use {', '.join(AGGREGATIONS)}.")
    numbers = pd.to_numeric(values, errors="coerce").astype("float64")
    keep = dates.notna() & numbers.notna() & is_finite(numbers)
    empty = pd.DataFrame({"value": [], "observations": []}, dtype=float)
    if not keep.any():
        return empty
    keys = dates[keep].dt.to_period(PERIODS[period])
    grouped = numbers[keep].groupby(keys.to_numpy())
    result = pd.DataFrame({"value": grouped.agg(aggregation), "observations": grouped.size()})
    result = result.sort_index()
    full = pd.period_range(result.index[0], result.index[-1], freq=keys.dt.freq)
    if len(full) <= MAX_PERIODS * 5:
        result = result.reindex(full)
        result["observations"] = result["observations"].fillna(0)
    return result
