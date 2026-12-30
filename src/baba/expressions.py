"""Small, safe expression language for row-wise formulas over columns.

Used by validation rules (``` `end` >= `start` ```) and feature engineering
(``` `price` * `quantity` ```). An expression is parsed with :mod:`ast` and only the node
types and functions listed here are evaluated: there is no access to Python names,
attributes, imports or files, so a formula loaded from a JSON file cannot run code.

Column names go in backticks; simple names (letters, digits, underscore) may be written
without them. A missing operand gives a missing result, and so does an undefined operation
(division by zero, the logarithm of a negative number). Comparisons ignore the tiny
rounding differences of decimal arithmetic.
"""

from __future__ import annotations

import ast
import operator
import re
from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

from baba._series import is_finite
from baba.exceptions import BABAError, ColumnNotFoundError

_BACKTICK = re.compile(r"`([^`]+)`")
_MAX_LENGTH = 2000


class ExpressionError(BABAError, ValueError):
    """An expression is not valid or uses something that is not allowed."""


def _number(value: Any) -> Any:
    """Numeric operand: a float Series (or a plain number) with missing values as NaN."""
    if isinstance(value, pd.Series):
        if ptypes.is_bool_dtype(value.dtype) or ptypes.is_numeric_dtype(value.dtype):
            return value.astype("float64")
        raise ExpressionError(
            f"{value.name!r} is not numeric." if value.name else "A numeric operand is needed."
        )
    if isinstance(value, (bool, int, float)):
        return float(value)
    raise ExpressionError("A numeric operand is needed.")


def _finite(value: Any) -> Any:
    """Undefined results (infinity from finite operands) become missing."""
    if isinstance(value, pd.Series):
        return value.where(is_finite(value))
    return value if np.isfinite(value) else float("nan")


def _arithmetic(func: Callable[[Any, Any], Any]) -> Callable[[Any, Any], Any]:
    def run(left: Any, right: Any) -> Any:
        a, b = _number(left), _number(right)
        with np.errstate(all="ignore"):
            if not isinstance(a, pd.Series) and not isinstance(b, pd.Series):
                a, b = np.float64(a), np.float64(b)
            return _finite(func(a, b))

    return run


def _add(left: Any, right: Any) -> Any:
    if _is_text(left) or _is_text(right):  # joining text
        a, b = _text(left), _text(right)
        return a + b
    return _arithmetic(operator.add)(left, right)


def _subtract(left: Any, right: Any) -> Any:
    if _is_date(left) or _is_date(right):  # days between two dates
        gap = _date(left) - _date(right)
        seconds = gap.dt.total_seconds() if isinstance(gap, pd.Series) else gap.total_seconds()
        return seconds / 86400
    return _arithmetic(operator.sub)(left, right)


def _is_text(value: Any) -> bool:
    if isinstance(value, pd.Series):
        return not (
            ptypes.is_numeric_dtype(value.dtype)
            or ptypes.is_bool_dtype(value.dtype)
            or ptypes.is_datetime64_any_dtype(value.dtype)
        )
    return isinstance(value, str)


def _is_date(value: Any) -> bool:
    if isinstance(value, pd.Series):
        return bool(ptypes.is_datetime64_any_dtype(value.dtype))
    return isinstance(value, pd.Timestamp)


def _date(value: Any) -> Any:
    if isinstance(value, pd.Timestamp):
        return value
    if isinstance(value, pd.Series) and _is_date(value):
        return value.dt.tz_localize(None) if value.dt.tz is not None else value
    raise ExpressionError("Both sides must be date columns or date('YYYY-MM-DD').")


def _text(value: Any) -> Any:
    if not isinstance(value, pd.Series):
        return str(value)
    return value.astype(object).map(lambda v: v if pd.isna(v) else str(v), na_action=None)


def _missing(value: Any) -> Any:
    return value.isna() if isinstance(value, pd.Series) else pd.isna(value)


_COMPARE: dict[type[ast.cmpop], Callable[[Any, Any], Any]] = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}


#: Two decimal results that differ by less than this share are the same number.
EQUAL_WITHIN = 1e-12


def _nearly_equal(left: Any, right: Any) -> Any:
    """Where two numbers differ only by the rounding of decimal arithmetic, or ``None``.

    Decimals such as 19.99 have no exact binary form, so 19.99 * 3 is stored as
    59.97 minus a hair. Without this, `total` == `price` * `quantity` would report correct
    rows. Whole numbers are exact and are always compared exactly.
    """
    sides = []
    for side in (left, right):
        if isinstance(side, pd.Series):
            if not ptypes.is_numeric_dtype(side.dtype) or ptypes.is_bool_dtype(side.dtype):
                return None
            sides.append(side.astype("float64").to_numpy())
        elif isinstance(side, (int, float)) and not isinstance(side, bool):
            sides.append(np.float64(side))
        else:
            return None
    a, b = sides
    with np.errstate(all="ignore"):
        exact = (a == np.floor(a)) & (b == np.floor(b))
        scale = np.maximum(np.maximum(np.abs(a), np.abs(b)), 1.0)
        close = ~exact & (np.abs(a - b) <= EQUAL_WITHIN * scale)
    index = next((s.index for s in (left, right) if isinstance(s, pd.Series)), None)
    return bool(close) if index is None else pd.Series(close, index=index)


def _compare(op: ast.cmpop, left: Any, right: Any) -> Any:
    if isinstance(op, (ast.In, ast.NotIn)):
        if not isinstance(right, list) or not isinstance(left, pd.Series):
            raise ExpressionError("'in' needs a column on the left and a list on the right.")
        result: Any = left.isin(right)
        missing = _missing(left)
        if isinstance(op, ast.NotIn):
            result = ~result
    else:
        if isinstance(left, list) or isinstance(right, list):
            raise ExpressionError("A list can only be used with 'in' or 'not in'.")
        missing = _missing(left) | _missing(right)
        if _is_date(left) and isinstance(right, str):
            right = _timestamp(right)
        elif _is_date(right) and isinstance(left, str):
            left = _timestamp(left)
        try:
            result = _COMPARE[type(op)](left, right)
            close = _nearly_equal(left, right)
            if close is not None:
                if isinstance(op, (ast.Eq, ast.LtE, ast.GtE)):
                    result = result | close
                else:
                    result = result & ~close
        except (TypeError, ValueError):
            raise ExpressionError(
                "Cannot compare these two types (for example text with a number)."
            ) from None
        except KeyError:
            raise ExpressionError("This comparison is not supported.") from None
    if not isinstance(result, pd.Series):
        return bool(result)
    return result.astype("boolean").mask(np.asarray(missing, dtype=bool))


def _timestamp(text: Any) -> pd.Timestamp:
    try:
        stamp = pd.Timestamp(text)
    except (TypeError, ValueError):
        raise ExpressionError("Dates are written as 'YYYY-MM-DD'.") from None
    if stamp is pd.NaT:
        raise ExpressionError("Dates are written as 'YYYY-MM-DD'.")
    return stamp


def _boolean(value: Any) -> Any:
    if isinstance(value, pd.Series):
        if not ptypes.is_bool_dtype(value.dtype):
            raise ExpressionError("and/or/not need true/false conditions.")
        return value.astype("boolean")
    if isinstance(value, bool):
        return value
    raise ExpressionError("and/or/not need true/false conditions.")


def _numeric_function(func: Callable[[Any], Any]) -> Callable[..., Any]:
    def run(value: Any) -> Any:
        with np.errstate(all="ignore"):
            return _finite(func(_number(value)))

    return run


def _extreme(name: str) -> Callable[..., Any]:
    def run(*values: Any) -> Any:
        series = [_number(v) for v in values]
        if len(series) < 2:
            raise ExpressionError(f"{name}() compares two or more values of the same row.")
        combine = np.minimum if name == "min" else np.maximum
        result = series[0]
        for other in series[1:]:
            result = combine(result, other)
        return result

    return run


def _round(value: Any, digits: Any = 0) -> Any:
    number = _number(value)
    return number.round(int(digits)) if isinstance(number, pd.Series) else round(number, digits)


def _where(condition: Any, yes: Any, no: Any) -> Any:
    test = _boolean(condition)
    if not isinstance(test, pd.Series):
        return yes if test else no
    known = test.notna()
    chosen = test.fillna(False).astype(bool)

    def column(value: Any) -> pd.Series:
        return value if isinstance(value, pd.Series) else pd.Series(value, index=test.index)

    a, b = column(yes), column(no)
    if _is_text(a) != _is_text(b):
        raise ExpressionError("where() needs two results of the same type.")
    result = a.where(chosen, b)
    return result.where(known) if not known.all() else result


def _text_function(func: Callable[[pd.Series], pd.Series]) -> Callable[..., Any]:
    def run(value: Any) -> Any:
        if not isinstance(value, pd.Series):
            raise ExpressionError("Text functions need a column.")
        present = value.notna()
        texts = _text(value)[present].astype(str)
        return func(texts).reindex(value.index)

    return run


def _contains(value: Any, needle: Any) -> Any:
    if not isinstance(value, pd.Series) or not isinstance(needle, str):
        raise ExpressionError("contains() needs a column and a text.")
    found = _text_function(lambda s: s.str.contains(needle, regex=False))(value)
    return found.astype("boolean")


def _date_part(part: str) -> Callable[..., Any]:
    def run(value: Any) -> Any:
        dates = _date(value)
        if isinstance(dates, pd.Timestamp):
            return float(getattr(dates, part))
        return getattr(dates.dt, part).astype("float64")

    return run


FUNCTIONS: dict[str, Callable[..., Any]] = {
    "abs": _numeric_function(np.abs),
    "sqrt": _numeric_function(np.sqrt),
    "log": _numeric_function(np.log),
    "log10": _numeric_function(np.log10),
    "log1p": _numeric_function(np.log1p),
    "exp": _numeric_function(np.exp),
    "floor": _numeric_function(np.floor),
    "ceil": _numeric_function(np.ceil),
    "round": _round,
    "min": _extreme("min"),
    "max": _extreme("max"),
    "where": _where,
    "ismissing": lambda v: v.isna() if isinstance(v, pd.Series) else bool(pd.isna(v)),
    "length": _text_function(lambda s: s.str.len().astype("float64")),
    "lower": _text_function(lambda s: s.str.lower()),
    "upper": _text_function(lambda s: s.str.upper()),
    "strip": _text_function(lambda s: s.str.strip()),
    "contains": _contains,
    "year": _date_part("year"),
    "month": _date_part("month"),
    "day": _date_part("day"),
    "date": _timestamp,
}

_BINARY: dict[type[ast.operator], Callable[[Any, Any], Any]] = {
    ast.Add: _add,
    ast.Sub: _subtract,
    ast.Mult: _arithmetic(operator.mul),
    ast.Div: _arithmetic(np.divide),
    ast.FloorDiv: _arithmetic(np.floor_divide),
    ast.Mod: _arithmetic(np.mod),
    ast.Pow: _arithmetic(np.power),
}


class _Evaluator:
    def __init__(self, df: pd.DataFrame, names: dict[str, str]) -> None:
        self.df = df
        self.names = names

    def run(self, node: ast.AST) -> Any:
        if isinstance(node, ast.Constant) and isinstance(node.value, (bool, int, float, str)):
            return node.value
        if isinstance(node, ast.Name):
            column = self.names.get(node.id, node.id)
            if column not in self.df.columns:
                raise ColumnNotFoundError([column])
            return self.df[column]
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            return _BINARY[type(node.op)](self.run(node.left), self.run(node.right))
        if isinstance(node, ast.UnaryOp):
            value = self.run(node.operand)
            if isinstance(node.op, ast.Not):
                test = _boolean(value)
                return ~test if isinstance(test, pd.Series) else not test
            if isinstance(node.op, ast.USub):
                return -_number(value)
            if isinstance(node.op, ast.UAdd):
                return _number(value)
        if isinstance(node, ast.BoolOp):
            result = _boolean(self.run(node.values[0]))
            for part in node.values[1:]:
                other = _boolean(self.run(part))
                result = result & other if isinstance(node.op, ast.And) else result | other
            return result
        if isinstance(node, ast.Compare):
            left = self.run(node.left)
            outcome: Any = None
            for op, part in zip(node.ops, node.comparators, strict=True):
                right = self.run(part)
                step = _compare(op, left, right)
                outcome = step if outcome is None else outcome & step
                left = right
            return outcome
        if isinstance(node, (ast.List, ast.Tuple)):
            return [self.run(item) for item in node.elts]
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            function = FUNCTIONS.get(node.func.id)
            if function is None:
                raise ExpressionError(
                    f"Unknown function {node.func.id!r}. Available: {', '.join(sorted(FUNCTIONS))}."
                )
            arguments = [self.run(a) for a in node.args]
            try:
                return function(*arguments)
            except BABAError:
                raise
            except (TypeError, ValueError, OverflowError):
                raise ExpressionError(f"Wrong arguments for {node.func.id}().") from None
        raise ExpressionError("The expression uses something that is not supported.")


def _parse(expression: str) -> tuple[ast.expr, dict[str, str]]:
    if not isinstance(expression, str) or not expression.strip():
        raise ExpressionError("The expression is empty.")
    if len(expression) > _MAX_LENGTH:
        raise ExpressionError(f"The expression is longer than {_MAX_LENGTH} characters.")
    names: dict[str, str] = {}

    def placeholder(match: re.Match[str]) -> str:
        key = f"_column_{len(names)}_"
        names[key] = match.group(1)
        return key

    source = _BACKTICK.sub(placeholder, expression.strip())
    try:
        return ast.parse(source, mode="eval").body, names
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        raise ExpressionError(
            "The expression could not be read. Write column names in backticks, for example "
            "`unit price` * `quantity`."
        ) from None


def referenced_columns(expression: str) -> list[str]:
    """Column names an expression refers to, in order of appearance."""
    body, names = _parse(expression)
    functions = {
        id(n.func) for n in ast.walk(body) if isinstance(n, ast.Call) and hasattr(n, "func")
    }
    found = [
        names.get(n.id, n.id)
        for n in ast.walk(body)
        if isinstance(n, ast.Name) and id(n) not in functions
    ]
    return list(dict.fromkeys(found))


def evaluate(df: pd.DataFrame, expression: str) -> pd.Series:
    """Evaluate ``expression`` for every row of ``df`` (which is never modified)."""
    body, names = _parse(expression)
    try:
        result = _Evaluator(df, names).run(body)
    except RecursionError:
        raise ExpressionError("The expression is nested too deeply.") from None
    if isinstance(result, list):
        raise ExpressionError("The expression must give one value per row.")
    if not isinstance(result, pd.Series):
        result = pd.Series(result, index=df.index)
    return result.rename(None)


def evaluate_condition(df: pd.DataFrame, expression: str) -> pd.Series:
    """Evaluate a true/false expression; the result is missing where an operand is."""
    result = evaluate(df, expression)
    if not ptypes.is_bool_dtype(result.dtype):
        raise ExpressionError(
            "The expression must be a condition that is true or false, such as `total` >= 0."
        )
    return result.astype("boolean")
