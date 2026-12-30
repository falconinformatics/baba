"""Write cleaned datasets and logs to disk safely.

Files are written to a temporary file in the target directory and moved into
place only after a successful write, so a failure never leaves a truncated
output. The dataset's own source file is protected from being overwritten.

Spreadsheet formula injection: text that a spreadsheet program would run as a
formula (it starts with ``=``, ``+``, ``-`` or ``@``, or with a tab or carriage
return) is neutralised on export. CSV text gets a leading apostrophe; in XLSX the
value is stored unchanged as an explicit string with the "quote prefix" cell
style. Numbers (including negative ones) and dates are never touched. Disable
this with ``protect_formulas=False`` only for data you trust.

NUL characters cannot be stored portably in CSV (Python 3.10's csv module refuses them,
and spreadsheet programs truncate or mangle them), so CSV exports remove them from text
cells, column headers and row labels before formula protection runs, and report how many
were changed. XLSX cannot store NUL either; there the export stops with a clear error.
"""

from __future__ import annotations

import math
import os
import re
import stat
import tempfile
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pandas.api.types as ptypes

from baba._numbers import plain_float
from baba._series import is_finite
from baba.exceptions import BABAError, ExportError

EXCEL_MAX_ROWS = 1_048_576
EXCEL_MAX_COLUMNS = 16_384


def _read_umask() -> int:
    # os.umask can only be read by setting it; done once, at import, so no
    # other thread can create a file while it is temporarily changed.
    current = os.umask(0o022)
    os.umask(current)
    return current


_UMASK = _read_umask()


@dataclass
class ExportResult:
    path: str
    format: str
    rows: int
    columns: int
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


def resolve_output_path(
    path: str | os.PathLike[str],
    *,
    protected: list[str] | None = None,
    overwrite: bool = True,
) -> Path:
    """Validate an output path: parent exists, not a directory, not a protected file."""
    if not isinstance(path, (str, os.PathLike)) or str(path).strip() == "":
        raise ExportError("An output file path is required.")
    target = Path(path).expanduser()
    if target.exists() and target.is_dir():
        raise ExportError(f"Output path is a directory: {target}")
    parent = target.parent if str(target.parent) else Path(".")
    if not parent.exists():
        raise ExportError(f"Output directory does not exist: {parent}")
    resolved = target.resolve()
    for item in protected or []:
        if item and _same_file(Path(item), target, resolved):
            raise ExportError(
                f"Refusing to overwrite the source dataset {target.name}. Choose another file name."
            )
    if target.exists() and not overwrite:
        raise ExportError(f"File already exists: {target}")
    return target


def _same_file(source: Path, target: Path, resolved: Path) -> bool:
    """Whether ``target`` is ``source`` (also through a link or a different spelling)."""
    if source.resolve() == resolved:
        return True
    try:
        return target.exists() and source.exists() and os.path.samefile(source, target)
    except OSError:
        return False


def _file_mode(target: Path) -> int:
    """Permissions for a new output: the existing file's, else the default for new files."""
    try:
        return target.stat().st_mode & 0o7777
    except OSError:
        return 0o666 & ~_UMASK


def _remove_temp(tmp: Path) -> None:
    """Delete the temporary file, even when it inherited a read-only mode from the target.

    A read-only target gives the temporary file the same mode, and Windows refuses to
    delete a read-only file. Cleaning up must never replace the real error with another.
    """
    try:
        tmp.unlink(missing_ok=True)
    except PermissionError:
        try:
            os.chmod(tmp, stat.S_IREAD | stat.S_IWRITE)
            tmp.unlink(missing_ok=True)
        except OSError:  # pragma: no cover - nothing more can be done
            pass
    except OSError:  # pragma: no cover
        pass


def _atomic_write(target: Path, writer: Callable[[Path], object]) -> None:
    suffix = target.suffix
    try:
        fd, tmp_name = tempfile.mkstemp(prefix=".baba-", suffix=suffix, dir=target.parent)
    except OSError as exc:
        raise ExportError(f"Cannot write to {target.parent}: {exc.strerror or exc}") from exc
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        writer(tmp)
        # mkstemp creates the file readable by its owner only; give the output the
        # permissions an ordinary new (or the replaced) file would have.
        os.chmod(tmp, _file_mode(target))
        os.replace(tmp, target)
    except BABAError:
        raise
    except PermissionError as exc:
        raise ExportError(
            f"Permission denied writing {target}. Is the file open in another program?"
        ) from exc
    except OSError as exc:
        raise ExportError(f"Could not write {target}: {exc}") from exc
    except Exception as exc:  # e.g. openpyxl rejecting a value; never leak cell contents
        raise ExportError(
            f"Could not write {target.name}: {type(exc).__name__}. The data may contain "
            "control characters that the format cannot store; run the 'Remove invisible "
            "characters' cleaning operation first."
        ) from exc
    finally:
        _remove_temp(tmp)


# ---------------------------------------------------------------------------
# Spreadsheet formula protection
# ---------------------------------------------------------------------------

_FORMULA_STARTS = "=+-@"
#: Characters that may precede a formula without stopping it from being one are
#: skipped by Unicode category rather than from a fixed list: whitespace and
#: separators (Z*), and control, format (zero-width, bidi, byte-order mark) and other
#: invisible characters (C*). This is deliberately wider than what spreadsheets
#: ignore, so a lookalike prefix can not slip a formula past the check.
_PLAIN_NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
QUOTE_PREFIX = "'"


def _skip_invisible_prefix(value: str) -> str:
    """``value`` without its leading whitespace, separator and invisible characters."""
    for position, char in enumerate(value):
        if not (char.isspace() or unicodedata.category(char)[0] in "CZ"):
            return value[position:]
    return ""


def is_formula_risk(value: object) -> bool:
    """Whether a spreadsheet could run ``value`` as a formula.

    Only text can be a formula. A plain number written as text (``"-5"``,
    ``"+3.2"``, ``"-1e5"``) is not treated as a risk, so legitimate negative
    values are not altered.
    """
    if not isinstance(value, str) or not value:
        return False
    if value[0] in "\t\r":
        return True
    stripped = _skip_invisible_prefix(value)
    if not stripped or stripped[0] not in _FORMULA_STARTS:
        return False
    return _PLAIN_NUMBER.fullmatch(stripped.rstrip()) is None


def _may_start_formula(char: object) -> bool:
    """Whether a value starting with ``char`` can be a formula risk (see is_formula_risk).

    A risky value starts with a formula character, or with whitespace or an invisible
    (category C or Z) character that :func:`is_formula_risk` looks past.
    """
    return (
        isinstance(char, str)
        and char != ""
        and (char in _FORMULA_STARTS or char.isspace() or unicodedata.category(char)[0] in "CZ")
    )


def _risky_mask(series: pd.Series) -> pd.Series:
    if not (
        series.dtype == object
        or isinstance(series.dtype, (pd.StringDtype, pd.CategoricalDtype))
        or pd.api.types.is_string_dtype(series.dtype)
    ):
        return pd.Series(False, index=series.index)
    values = series.astype(object)
    mask = np.zeros(len(values), dtype=bool)
    # Only text can be a formula; a list in a cell is not looked at.
    first = [v[:1] if isinstance(v, str) else "" for v in values.tolist()]
    # Only values whose first character could begin a formula need the exact check; there
    # are few distinct first characters, so they are classified once each. A Python set
    # finds them: pandas' unique() would treat "\x00" as "" (it compares text only up to
    # the first NUL character) and miss a NUL-prefixed formula.
    starts = {c for c in set(first) if _may_start_formula(c)}
    if starts:
        candidates = np.fromiter((c in starts for c in first), dtype=bool, count=len(first))
        mask[candidates] = values[candidates].map(is_formula_risk).to_numpy(dtype=bool)
    return pd.Series(mask, index=series.index)


def _protect_frame(df: pd.DataFrame, index: bool) -> tuple[pd.DataFrame, int, int]:
    """Prefix risky text cells, headers and (optionally) index labels with an apostrophe.

    Returns the frame to write (``df`` itself when nothing needed to change), the
    number of cells changed and the number of headers/labels changed.
    """
    out = df
    cells = 0
    for position in range(df.shape[1]):
        series = df.iloc[:, position]
        mask = _risky_mask(series)
        count = int(mask.sum())
        if not count:
            continue
        if out is df:
            out = df.copy()
        fixed = series.astype(object).copy()
        fixed[mask.to_numpy()] = fixed[mask.to_numpy()].map(lambda v: QUOTE_PREFIX + v)
        out.isetitem(position, fixed)
        cells += count
    labels = 0
    names = [QUOTE_PREFIX + c if is_formula_risk(c) else c for c in df.columns]
    changed = sum(1 for a, b in zip(df.columns, names, strict=True) if a != b)
    if changed:
        if out is df:
            out = df.copy()
        out.columns = pd.Index(names)
        labels += changed
    if index and not isinstance(df.index, pd.MultiIndex):
        flags = [is_formula_risk(v) for v in df.index]
        if any(flags):
            if out is df:
                out = df.copy()
            out.index = pd.Index(
                [QUOTE_PREFIX + v if m else v for v, m in zip(df.index, flags, strict=True)]
            )
            labels += sum(flags)
    return out, cells, labels


def _risky_positions(df: pd.DataFrame, index: bool) -> list[tuple[int, int]]:
    """Zero-based (row, column) positions of risky cells; row 0 is the header row."""
    offset = 1 if index and not isinstance(df.index, pd.MultiIndex) else 0
    found: list[tuple[int, int]] = []
    for position, col in enumerate(df.columns):
        if is_formula_risk(col):
            found.append((0, position + offset))
        mask = _risky_mask(df.iloc[:, position]).to_numpy()
        found.extend((int(row) + 1, position + offset) for row in mask.nonzero()[0])
    if offset:
        found.extend((row + 1, 0) for row, v in enumerate(df.index) if is_formula_risk(v))
    return found


NUL = "\x00"


def _without_nul(value: object) -> object:
    return value.replace(NUL, "") if isinstance(value, str) and NUL in value else value


def _strip_nul(df: pd.DataFrame, index: bool) -> tuple[pd.DataFrame, int, int]:
    """Remove NUL characters from text cells, headers and (optionally) index labels.

    Returns the frame to write (``df`` itself when nothing needed to change), the number
    of cells changed and the number of headers/labels changed. ``df`` is never modified.
    """
    out = df
    cells = 0
    for position in range(df.shape[1]):
        series = df.iloc[:, position]
        if not (
            series.dtype == object
            or isinstance(series.dtype, (pd.StringDtype, pd.CategoricalDtype))
            or pd.api.types.is_string_dtype(series.dtype)
        ):
            continue
        values = series.astype(object).tolist()
        # A plain Python check: pandas' C string routines compare text only up to a NUL.
        hits = [i for i, v in enumerate(values) if isinstance(v, str) and NUL in v]
        if not hits:
            continue
        if out is df:
            out = df.copy()
        fixed = series.astype(object).copy()
        for i in hits:
            fixed.iat[i] = values[i].replace(NUL, "")
        out.isetitem(position, fixed)
        cells += len(hits)
    labels = 0
    names = [_without_nul(c) for c in df.columns]
    # Compared by content: pandas 3 returns a new string object on every iteration.
    changed = sum(1 for c in df.columns if isinstance(c, str) and NUL in c)
    if changed:
        if out is df:
            out = df.copy()
        out.columns = pd.Index(names)
        labels += changed
    if index and not isinstance(df.index, pd.MultiIndex):
        new_index = [_without_nul(v) for v in df.index]
        flagged = sum(1 for v in df.index if isinstance(v, str) and NUL in v)
        if flagged:
            if out is df:
                out = df.copy()
            out.index = pd.Index(new_index, name=df.index.name)
            labels += flagged
    return out, cells, labels


def _nul_note(cells: int, labels: int) -> str:
    parts = []
    if cells:
        parts.append(f"{cells} text cell(s)")
    if labels:
        parts.append(f"{labels} column header(s)/row label(s)")
    return (
        " and ".join(parts)
        + " contained NUL characters, which CSV cannot store; they were removed in the "
        "exported file (the data in Baba is unchanged)."
    )


def _protection_note(cells: int, labels: int) -> str:
    parts = []
    if cells:
        parts.append(f"{cells} text cell(s)")
    if labels:
        parts.append(f"{labels} column header(s)/row label(s)")
    return (
        " and ".join(parts)
        + " started with =, +, - or @ (or a tab or carriage return) and were protected so "
        "spreadsheet programs treat them as text. Pass protect_formulas=False to disable."
    )


def _excel_ready(df: pd.DataFrame, warnings: list[str]) -> pd.DataFrame:
    if len(df) > EXCEL_MAX_ROWS - 1 or df.shape[1] > EXCEL_MAX_COLUMNS:
        raise ExportError(
            f"The dataset ({len(df)} rows x {df.shape[1]} columns) exceeds Excel's limits; "
            "export to CSV instead."
        )
    out = df
    for col in df.columns:
        dtype = df[col].dtype
        if isinstance(dtype, pd.DatetimeTZDtype):
            if out is df:
                out = df.copy()
            out[col] = df[col].dt.tz_convert("UTC").dt.tz_localize(None)
            warnings.append(f"{col!r}: time zone removed for Excel (values converted to UTC).")
        elif ptypes.is_integer_dtype(dtype) and _too_long_for_excel(df[col]):
            if out is df:
                out = df.copy()
            out[col] = df[col].astype(object).map(lambda v: v if pd.isna(v) else str(v))
            warnings.append(
                f"{col!r}: written as text, because Excel keeps only {EXCEL_DIGITS} digits of a "
                "number and would change these."
            )
    return out


#: Significant digits Excel keeps of a number that is edited or typed in.
EXCEL_DIGITS = 15


def _too_long_for_excel(series: pd.Series) -> bool:
    values = series.dropna()
    limit = 10**EXCEL_DIGITS
    return bool(((values >= limit) | (values <= -limit)).any()) if len(values) else False


def _write_exact_floats(worksheet: Any, df: pd.DataFrame, offset: int) -> None:
    """Store floats with every digit they need.

    openpyxl writes numbers with 16 significant digits, but some floats need 17, so
    0.16757427151615736 would come back as 0.1675742715161574. A cell that already holds
    the text of its number is written as it is.
    """
    for position in range(df.shape[1]):
        series = df.iloc[:, position]
        if not ptypes.is_float_dtype(series.dtype):
            continue
        for row, value in enumerate(series.astype("float64").tolist(), start=2):
            if math.isfinite(value) and float(f"{value:.16g}") != value:
                worksheet.cell(row=row, column=position + 1 + offset)._value = repr(value)


#: Python writes floats outside this range with an exponent (``1e-07``, ``1e+16``).
_PLAIN_FLOAT_MIN = 1e-4
_PLAIN_FLOAT_MAX = 1e16


def _integral(values: pd.Series) -> bool:
    finite = values[is_finite(values)]
    return len(finite) == len(values) and bool((finite == np.floor(finite)).all())


def _written_form(
    series: pd.Series, spec: Mapping[str, Any] | None
) -> tuple[pd.Series | None, int | None]:
    """How a column should be written: a replacement series (or ``None`` to keep it)
    and, for Excel, the number of decimal places to display.

    Only the written form changes. A recorded format is applied only when it is exact
    for every value (a cleaned column whose values no longer fit it is written as is).
    """
    kind = spec.get("kind") if spec else None
    dtype = series.dtype
    if kind == "boolean" and (ptypes.is_bool_dtype(dtype) or ptypes.is_object_dtype(dtype)):
        words = {True: spec.get("true"), False: spec.get("false")}  # type: ignore[union-attr]
        values = series.dropna()
        if values.map(lambda v: isinstance(v, (bool, np.bool_))).all() and all(
            words[bool(v)] for v in values.unique()
        ):
            return series.map(
                lambda v: words[bool(v)] if isinstance(v, (bool, np.bool_)) else v
            ), None
        return None, None
    if not ptypes.is_float_dtype(dtype):
        return None, None
    values = series.dropna()
    if kind == "integer" and _integral(values) and (values.abs() < 2**53).all():
        return series.astype("Int64"), None
    if kind == "decimal":
        places = int(spec.get("places", 0))  # type: ignore[union-attr]
        finite = values[is_finite(values)]
        texts = finite.map(lambda v: f"{v:.{places}f}")
        if len(finite) == len(values) and (texts.astype(float) == finite).all():
            out = series.astype(object)
            out[texts.index] = texts
            return out, places
    return None, None


def _plain_floats(series: pd.Series) -> pd.Series | None:
    """``series`` with exponent-formatted floats written out in full, or ``None``."""
    if not ptypes.is_float_dtype(series.dtype):
        return None
    magnitude = series.abs()
    needs = series.notna() & is_finite(series) & (series != 0)
    needs &= (magnitude < _PLAIN_FLOAT_MIN) | (magnitude >= _PLAIN_FLOAT_MAX)
    if not needs.any():
        return None
    out = series.astype(object)
    out[needs] = series[needs].map(lambda v: plain_float(v, keep_point=True))
    return out


def _apply_written_forms(
    df: pd.DataFrame, formats: Mapping[str, Mapping[str, Any]] | None, *, text: bool
) -> tuple[pd.DataFrame, dict[int, int]]:
    """Apply recorded source formats (and, for CSV, plain float notation)."""
    out = df
    places: dict[int, int] = {}
    for position in range(df.shape[1]):
        series = df.iloc[:, position]
        spec = (formats or {}).get(str(df.columns[position]))
        replacement, decimals = _written_form(series, spec)
        if replacement is not None and not text and decimals is not None:
            places[position] = decimals  # Excel keeps the number and shows the decimals
            replacement = None
        if replacement is not None and not text and spec and spec.get("kind") == "boolean":
            replacement = None  # Excel has real TRUE/FALSE cells
        if replacement is None and text:
            replacement = _plain_floats(series)
        if replacement is not None:
            if out is df:
                out = df.copy()
            out.isetitem(position, replacement)  # type: ignore[arg-type]
    return out, places


def export_dataframe(
    df: pd.DataFrame,
    path: str | os.PathLike[str],
    *,
    file_format: str | None = None,
    protected: list[str] | None = None,
    overwrite: bool = True,
    index: bool = False,
    sheet_name: str = "cleaned_data",
    protect_formulas: bool = True,
    column_formats: Mapping[str, Mapping[str, Any]] | None = None,
) -> ExportResult:
    """Export ``df`` to CSV or XLSX (chosen by ``file_format`` or the extension).

    With ``protect_formulas=True`` (the default) text that a spreadsheet program
    could run as a formula is neutralised, see the module documentation. Numbers
    and dates keep their values. ``column_formats`` (see
    :attr:`baba.io.reader.SourceInfo.column_formats`) writes columns the way the source
    wrote them: whole numbers without ``.0``, fixed decimals such as ``1.10``, and the
    source's spelling of booleans. Floats in CSV are never written with an exponent.
    """
    target = resolve_output_path(path, protected=protected, overwrite=overwrite)
    fmt = (file_format or target.suffix.lstrip(".")).lower()
    warnings: list[str] = []
    if fmt == "csv":
        # Sanitise first, so formula protection checks exactly the text that is written.
        frame, nul_cells, nul_labels = _strip_nul(df, index)
        if nul_cells or nul_labels:
            warnings.append(_nul_note(nul_cells, nul_labels))
        if protect_formulas:
            frame, cells, labels = _protect_frame(frame, index)
            if cells or labels:
                warnings.append(_protection_note(cells, labels))
        # After protection: numbers written as text (e.g. "-0.0000001") are not formulas.
        frame, _ = _apply_written_forms(frame, column_formats, text=True)
        _atomic_write(target, lambda p: frame.to_csv(p, index=index, encoding="utf-8"))
    elif fmt in ("xlsx", "excel"):
        fmt = "xlsx"
        if not isinstance(sheet_name, str) or not sheet_name.strip():
            raise ExportError("sheet_name must be a non-empty string.")
        if re.search(r"[\[\]:*?/\\]", sheet_name):
            raise ExportError("sheet_name must not contain any of these characters: [ ] : * ? / \\")
        ready = _excel_ready(df, warnings)
        ready, decimals = _apply_written_forms(ready, column_formats, text=False)
        positions = _risky_positions(ready, index) if protect_formulas else []
        if positions:
            cells = sum(1 for row, _ in positions if row)
            warnings.append(_protection_note(cells, len(positions) - cells))
        sheet = sheet_name[:31]

        def write(p: Path) -> None:
            with pd.ExcelWriter(p, engine="openpyxl") as writer:
                ready.to_excel(writer, index=index, sheet_name=sheet)
                worksheet = writer.sheets[sheet]
                offset = df.index.nlevels if index else 0
                _write_exact_floats(worksheet, ready, offset)
                for column, places in decimals.items():
                    number_format = "0." + "0" * places if places else "0"
                    for (cell,) in worksheet.iter_rows(
                        min_row=2, min_col=column + 1 + offset, max_col=column + 1 + offset
                    ):
                        cell.number_format = number_format
                for row, column in positions:
                    # Store the value unchanged as a string (never a formula) and show it
                    # as text in Excel via the quote-prefix style.
                    cell = worksheet.cell(row=row + 1, column=column + 1)
                    cell.data_type = "s"
                    cell.quotePrefix = True

        _atomic_write(target, write)
    else:
        raise ExportError(f"Unsupported export format {fmt!r}; use .csv or .xlsx.")
    return ExportResult(str(target), fmt, len(df), df.shape[1], warnings)


def export_text(
    text: str,
    path: str | os.PathLike[str],
    *,
    protected: list[str] | None = None,
    overwrite: bool = True,
) -> str:
    """Write UTF-8 text (e.g. an HTML report) atomically and return the path."""
    target = resolve_output_path(path, protected=protected, overwrite=overwrite)
    _atomic_write(target, lambda p: p.write_text(text, encoding="utf-8"))
    return str(target)
