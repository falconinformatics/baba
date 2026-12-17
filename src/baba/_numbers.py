"""Number formatting shared by the GUI, the HTML report and exports.

Baba never shows or writes numbers in scientific notation (``1.2e+06``, ``1e-07``):
every number is an ordinary decimal. These helpers are the one place that decides how.
They only format; values are never changed.
"""

from __future__ import annotations

import math
import re
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

import numpy as np

#: Statistics display policy (display only; the computed values are never changed):
#: never scientific notation; integers in full with thousands separators; floats of
#: magnitude 1 or more with every integer digit and at most 4 decimal places; floats
#: below 1 with 6 significant digits; trailing zeros removed. Floats are read through
#: their shortest round-trip form, so no digits beyond the stored value are invented.
STAT_DECIMALS = 4
STAT_SMALL_SIGNIFICANT = 6


def format_statistic(value: Any) -> str:
    """A statistic as an ordinary grouped decimal number, e.g. ``4,993,100,000``.

    ``None`` and missing values give ``""``; infinities give ``"inf"``/``"-inf"``;
    anything that is not a number is returned as ``str(value)``.
    """
    if value is None or isinstance(value, (bool, np.bool_)):
        return "" if value is None else str(value)
    if isinstance(value, (int, np.integer)):
        return f"{int(value):,}"
    if not isinstance(value, (float, np.floating)):
        return str(value)
    number = float(value)
    if math.isnan(number):
        return ""
    if math.isinf(number):
        return "inf" if number > 0 else "-inf"
    if number == 0:
        return "0"
    if abs(number) >= 1:
        exact = Decimal(repr(number))
        if abs(number) < 1e15:  # beyond that a float has no fractional digits to keep
            exact = exact.quantize(Decimal(1).scaleb(-STAT_DECIMALS), rounding=ROUND_HALF_EVEN)
    else:
        exact = Decimal(f"{number:.{STAT_SMALL_SIGNIFICANT}g}")
    text = f"{exact:,f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def format_cell(value: float | np.floating) -> str:
    """A data value exactly as stored: the shortest decimal that reads back as the same
    number, written out in full (``1234567.891``, ``0.0000001``), never rounded and never
    in scientific notation."""
    if math.isnan(value):
        return ""
    if math.isinf(value):
        return "inf" if value > 0 else "-inf"
    return np.format_float_positional(value, unique=True, trim="-")


def plain_float(value: float | np.floating, *, keep_point: bool = False) -> str:
    """The shortest text that reads back as exactly ``value``, never with an exponent
    (``0.0000001``, ``12345678901234567000``). NaN gives ``"nan"``.

    ``keep_point=True`` writes whole numbers with ``.0`` (``15000000000000000.0``) so a
    file reader still sees a float, as pandas does for ``1000.0``.
    """
    if math.isnan(value):
        return "nan"
    if math.isinf(value):
        return "inf" if value > 0 else "-inf"
    return np.format_float_positional(value, unique=True, trim="0" if keep_point else "-")


def significant(value: float | int | np.number | None, digits: int = 4) -> str:
    """``value`` rounded to ``digits`` significant digits as a plain decimal, like the
    ``g`` format but never with an exponent (``1235000``, ``0.00001235``). ``None``
    gives ``""``."""
    if value is None:
        return ""
    number = float(value)
    if math.isnan(number):
        return "nan"
    if math.isinf(number):
        return "inf" if number > 0 else "-inf"
    text = format(Decimal(f"{number:.{digits}g}"), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


_JSON_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|-?\d+(?:\.\d+)?[eE][+-]?\d+')


def plain_json_numbers(text: str) -> str:
    """Rewrite exponent numbers in JSON ``text`` (``1e-05``) as plain decimals
    (``0.00001``). Strings are left alone; the parsed values are identical."""

    def fix(match: re.Match[str]) -> str:
        token = match.group(0)
        if token.startswith('"'):
            return token
        plain = format(Decimal(token), "f")
        return plain if "." in plain else plain + ".0"  # still a float when read back

    return _JSON_TOKEN.sub(fix, text)
