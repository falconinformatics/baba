"""Dataset loading for CSV, XLSX and in-memory DataFrames.

Nothing in this module discards rows or columns silently: malformed CSV rows
raise :class:`~baba.exceptions.DataLoadError` by default, and every
adjustment (renamed headers, encoding fallbacks, skipped lines when the
caller explicitly asked to skip them) is reported in
:attr:`SourceInfo.warnings`.
"""

from __future__ import annotations

import codecs
import csv
import io
import os
import re
import warnings
import zipfile
from collections.abc import Hashable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, NoReturn

import numpy as np
import pandas as pd
import pandas.api.types as ptypes

from baba._numbers import loses_digits
from baba._series import is_finite, is_infinite
from baba.exceptions import (
    BABAError,
    DataLoadError,
    EmptyDatasetError,
    UnsupportedFormatError,
    safe_error_text,
)

CSV_EXTENSIONS = (".csv", ".tsv", ".txt")
EXCEL_EXTENSIONS = (".xlsx", ".xlsm")
SUPPORTED_EXTENSIONS = CSV_EXTENSIONS + EXCEL_EXTENSIONS
_SAMPLE_BYTES = 1024 * 1024
_LARGE_FILE_BYTES = 500 * 1024 * 1024
_CANDIDATE_DELIMITERS = ",;\t|"
_SEP_DIRECTIVE = re.compile(r"sep=(.)", re.IGNORECASE)

# Guard rails against "ZIP bomb" workbooks: an XLSX file is a ZIP archive, and a tiny file
# can claim to unpack to many gigabytes. The sizes come from the archive's own index and
# are checked before anything is extracted. They are far above real workbooks (Excel's
# own limit of 1,048,576 rows produces a few hundred MB of XML) and can be raised by
# assigning new values to these module attributes.
MAX_XLSX_UNCOMPRESSED_BYTES = 4 * 1024**3
MAX_XLSX_MEMBERS = 10_000
_RATIO_CHECK_FROM_BYTES = 64 * 1024**2
MAX_XLSX_COMPRESSION_RATIO = 250

HeaderMode = Literal["auto", "first_row", "none"]
BadLines = Literal["error", "skip"]


@dataclass
class SourceInfo:
    """Where a dataset came from and how it was read."""

    source_type: str  # "csv", "excel" or "dataframe"
    path: str | None = None
    file_size_bytes: int | None = None
    encoding: str | None = None
    delimiter: str | None = None
    sheet_name: str | None = None
    available_sheets: list[str] = field(default_factory=list)
    hidden_sheets: list[str] = field(default_factory=list)
    has_header: bool = True
    skipped_lines: int = 0
    loaded_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    warnings: list[str] = field(default_factory=list)
    #: How values were written in the source, per column, so an export can write them
    #: the same way: ``{"kind": "integer"}`` (whole numbers stored as floats because of
    #: gaps), ``{"kind": "decimal", "places": 2}`` (fixed decimals such as ``1.10``) or
    #: ``{"kind": "boolean", "true": "TRUE", "false": "FALSE"}``. Only representation is
    #: recorded; values are never changed by it.
    column_formats: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: Excel columns with formula cells that have no stored result (loaded as missing).
    uncached_formula_columns: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_type": self.source_type,
            "path": self.path,
            "file_size_bytes": self.file_size_bytes,
            "encoding": self.encoding,
            "delimiter": self.delimiter,
            "sheet_name": self.sheet_name,
            "available_sheets": list(self.available_sheets),
            "hidden_sheets": list(self.hidden_sheets),
            "has_header": self.has_header,
            "skipped_lines": self.skipped_lines,
            "loaded_at": self.loaded_at,
            "warnings": list(self.warnings),
            "column_formats": {k: dict(v) for k, v in self.column_formats.items()},
            "uncached_formula_columns": list(self.uncached_formula_columns),
        }


# ---------------------------------------------------------------------------
# Column-name normalisation (shared by every loader)
# ---------------------------------------------------------------------------


def normalize_column_names(names: Sequence[Any]) -> tuple[list[str], list[str]]:
    """Return unique, non-empty string column names and the warnings raised.

    Blank names become ``unnamed_<position>`` and duplicates receive a numeric
    suffix (``name_2``, ``name_3`` ...), so no column is ever dropped.
    """
    warnings: list[str] = []
    cleaned: list[str] = []
    blanks: list[int] = []
    for position, original in enumerate(names, start=1):
        raw = original
        if isinstance(raw, tuple):  # flattened MultiIndex
            raw = "_".join(str(part) for part in raw if str(part) != "")
        if raw is None or (isinstance(raw, float) and pd.isna(raw)) or str(raw).strip() == "":
            cleaned.append(f"unnamed_{position}")
            blanks.append(position)
        else:
            cleaned.append(str(raw).strip())
    if blanks:
        warnings.append(
            f"{len(blanks)} column(s) had no header and were named unnamed_<position> "
            f"(positions {', '.join(map(str, blanks[:10]))}{'...' if len(blanks) > 10 else ''})."
        )
    seen: dict[str, int] = {}
    used = set(cleaned)
    result: list[str] = []
    renamed: list[str] = []
    for name in cleaned:
        if name not in seen:
            seen[name] = 1
            result.append(name)
            continue
        seen[name] += 1
        candidate = f"{name}_{seen[name]}"
        while candidate in used:
            seen[name] += 1
            candidate = f"{name}_{seen[name]}"
        used.add(candidate)
        result.append(candidate)
        renamed.append(f"{name!r} -> {candidate!r}")
    if renamed:
        warnings.append(
            "Duplicate column names were made unique: "
            + ", ".join(renamed[:10])
            + ("..." if len(renamed) > 10 else "")
        )
    return result, warnings


def prepare_dataframe(data: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Copy a user DataFrame into Baba's internal form.

    The caller's object is never modified. Column names are made unique
    strings and a non-unique index is replaced by a RangeIndex (with a
    warning) because row-level comparisons need unique labels.
    """
    if not isinstance(data, pd.DataFrame):
        raise DataLoadError(f"Expected a pandas DataFrame, got {type(data).__name__}.")
    df = data.copy(deep=True)
    warnings: list[str] = []
    raw_names: list[Hashable] = list(df.columns)
    names, name_warnings = normalize_column_names(raw_names)
    if names != raw_names:
        df.columns = pd.Index(names)
        warnings.extend(name_warnings)
        if not name_warnings:
            warnings.append("Non-string column names were converted to strings.")
    if not df.index.is_unique:
        df = df.reset_index(drop=True)
        warnings.append("The DataFrame index was not unique and was replaced by a 0..n-1 index.")
    return df, warnings


# ---------------------------------------------------------------------------
# CSV
# ---------------------------------------------------------------------------


def _read_sample(path: Path) -> bytes:
    with path.open("rb") as handle:
        return handle.read(_SAMPLE_BYTES)


#: A text file may hold a few stray control bytes; this many (or more than 1 % of the sample)
#: means the file is not text.
_MAX_STRAY_CONTROLS = 4
_NOT_TEXT = bytes(set(range(32)) - {9, 10, 13})


def _control_bytes(sample: bytes) -> int:
    """Number of C0 control bytes other than tab, line feed and carriage return."""
    return len(sample) - len(sample.translate(None, _NOT_TEXT))


def _utf16_without_bom(sample: bytes) -> str | None:
    """``utf-16-le`` / ``utf-16-be`` when NUL bytes sit in one byte position only.

    Mostly-ASCII text in UTF-16 has a NUL in every second byte. Anything else with
    NUL bytes (a binary file) is left alone and refused by the caller.
    """
    if len(sample) < 4 or b"\x00" not in sample:
        return None
    even, odd = sample[0::2].count(0), sample[1::2].count(0)
    pairs = len(sample) // 2
    if odd >= 0.3 * pairs and even <= 0.02 * pairs:
        return "utf-16-le"
    if even >= 0.3 * pairs and odd <= 0.02 * pairs:
        return "utf-16-be"
    return None


def detect_encoding(sample: bytes, complete: bool = True) -> str:
    """Detect a text encoding from a byte sample (BOM, UTF-8, then cp1252).

    ``complete`` says whether ``sample`` is the whole file; if not, a multi-byte
    character cut off at the end of the sample is not treated as an error.
    """
    if sample.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    if sample.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"
    utf16 = _utf16_without_bom(sample)
    if utf16:
        return utf16
    for encoding in ("utf-8", "cp1252"):
        decoder = codecs.getincrementaldecoder(encoding)()
        try:
            decoder.decode(sample, final=complete)
        except UnicodeDecodeError:
            continue
        return encoding
    return "latin-1"


def detect_delimiter(text_sample: str) -> str:
    """Guess the field delimiter from a text sample; defaults to a comma."""
    lines = [line for line in text_sample.splitlines() if line.strip()][:50]
    if not lines:
        return ","
    try:
        dialect = csv.Sniffer().sniff("\n".join(lines), delimiters=_CANDIDATE_DELIMITERS)
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ""
    if delimiter and delimiter in lines[0]:
        return delimiter
    # Fall back to the candidate appearing a consistent, non-zero number of times.
    best, best_score = ",", 0
    for candidate in _CANDIDATE_DELIMITERS:
        counts = [line.count(candidate) for line in lines[:20]]
        if counts[0] > 0 and len(set(counts)) == 1 and counts[0] > best_score:
            best, best_score = candidate, counts[0]
    return best


def _looks_numeric(value: str) -> bool:
    try:
        float(value.replace(",", ""))
    except ValueError:
        return False
    return True


def _first_rows(text_sample: str, delimiter: str, count: int = 2) -> list[list[str]]:
    reader = csv.reader(io.StringIO(text_sample), delimiter=delimiter)
    rows: list[list[str]] = []
    try:
        for row in reader:
            if not any(cell.strip() for cell in row):
                continue
            rows.append(row)
            if len(rows) >= count:
                break
    except csv.Error:
        pass
    return rows


def read_csv(
    path: str | os.PathLike[str],
    *,
    encoding: str | None = None,
    delimiter: str | None = None,
    header: HeaderMode = "auto",
    na_values: Iterable[str] | None = None,
    keep_default_na: bool = True,
    nrows: int | None = None,
    on_bad_lines: BadLines = "error",
) -> tuple[pd.DataFrame, SourceInfo]:
    """Read a delimited text file.

    Parameters
    ----------
    encoding:
        Text encoding. ``None`` detects it (BOM, UTF-8, cp1252, latin-1).
    delimiter:
        Field separator. ``None`` sniffs it from the first lines.
    header:
        ``"auto"`` treats the first row as data only when every value in it
        is numeric; ``"first_row"`` always uses it as header; ``"none"``
        generates ``column_1 ... column_n``.
    on_bad_lines:
        ``"error"`` (default) refuses malformed rows. ``"skip"`` drops them
        and records how many were skipped in the returned metadata.
    """
    file_path = _check_path(path)
    info = SourceInfo(source_type="csv", path=str(file_path))
    info.file_size_bytes = file_path.stat().st_size
    if info.file_size_bytes == 0:
        raise EmptyDatasetError(f"The file is empty: {file_path.name}")
    if info.file_size_bytes > _LARGE_FILE_BYTES:
        info.warnings.append(
            f"Large file ({info.file_size_bytes / 1024**2:.0f} MB): loading may take a while "
            "and use several times that amount of memory."
        )

    if encoding is not None:
        try:
            codecs.lookup(encoding)
        except (LookupError, TypeError) as exc:
            raise DataLoadError(f"Unknown encoding: {encoding!r}") from exc
    sample = _read_sample(file_path)
    detected = encoding or detect_encoding(sample, complete=len(sample) < _SAMPLE_BYTES)
    if encoding is None and not detected.startswith("utf-16"):
        controls = _control_bytes(sample)
        if controls > max(_MAX_STRAY_CONTROLS, len(sample) // 100):
            raise DataLoadError(
                f"{file_path.name} contains many control bytes ({controls} in the first "
                f"{len(sample):,} bytes), so it does not look like a text file (it may be "
                "binary or in an unusual encoding). Pass encoding=... if it is text."
            )
        nul_count = sample.count(b"\x00")
        if nul_count:
            info.warnings.append(
                f"The file contains {nul_count} NUL byte(s) in its first "
                f"{len(sample):,} bytes. They were kept in the values; run the 'Remove "
                "invisible characters' cleaning operation to remove them."
            )
    text_sample = sample.decode(detected, errors="replace").lstrip("\ufeff")
    # Excel writes "sep=;" as a first line to say which delimiter the file uses. It is an
    # instruction, not data, so it is applied and left out of the table.
    directive_skip = 0
    directive_sep: str | None = None
    first_line, _, remainder = text_sample.partition("\n")
    directive = _SEP_DIRECTIVE.fullmatch(first_line.rstrip("\r"))
    if directive:
        directive_sep = directive.group(1)
        directive_skip = 1
        text_sample = remainder
    if not text_sample.strip():
        raise EmptyDatasetError(f"The file contains no data: {file_path.name}")
    sep = delimiter or directive_sep or detect_delimiter(text_sample)
    info.delimiter = sep
    if directive_skip:
        if delimiter and delimiter != directive_sep:
            info.warnings.append(
                f"The file starts with 'sep={directive_sep}' but delimiter={delimiter!r} was "
                "requested; the requested delimiter was used."
            )
        else:
            info.warnings.append(
                f"The first line 'sep={directive_sep}' was read as the delimiter declaration "
                "and is not part of the data."
            )

    first_rows = _first_rows(text_sample, sep)
    if header == "auto":
        has_header = not (
            first_rows
            and len(first_rows[0]) > 0
            and all(cell.strip() and _looks_numeric(cell.strip()) for cell in first_rows[0])
        )
    else:
        has_header = header == "first_row"
    info.has_header = has_header
    if not has_header:
        info.warnings.append("No header row detected; columns were named column_1 ... column_n.")

    # index_col=False stops pandas from silently turning surplus fields into an index;
    # any truncation pandas reports instead is turned into an error below.
    read_kwargs: dict[str, Any] = {
        "sep": sep,
        "header": 0 if has_header else None,
        "na_values": list(na_values) if na_values is not None else None,
        "keep_default_na": keep_default_na,
        "nrows": nrows,
        "skiprows": directive_skip or None,
        "index_col": False,
        # Read every field as text; _infer_csv_types converts columns to numbers or
        # booleans only where that keeps the values (leading zeros, "+" signs and
        # very large integers stay text). pandas' own inference silently drops them.
        "dtype": str,
        "low_memory": False,
        "on_bad_lines": "warn" if on_bad_lines == "skip" else "error",
    }

    candidates = [detected] if encoding else [detected, "cp1252", "latin-1"]
    df: pd.DataFrame | None = None
    last_error: Exception | None = None
    skipped = 0
    skipped_lines: list[int] = []
    for candidate in dict.fromkeys(candidates):
        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always", pd.errors.ParserWarning)
                df = pd.read_csv(file_path, encoding=candidate, **read_kwargs)
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
        except pd.errors.EmptyDataError as exc:
            raise EmptyDatasetError(f"The file contains no data: {file_path.name}") from exc
        except pd.errors.ParserError as exc:
            message = _short_parser_message(exc)
            # An unclosed quote swallows the rest of the file; skipping rows cannot help.
            advice = (
                "A quoted value is never closed; fix the unbalanced quotation mark."
                if "EOF inside string" in message
                else "Check the delimiter/quoting, or pass on_bad_lines='skip' to skip "
                "malformed rows (they will be counted)."
            )
            raise DataLoadError(f"Malformed CSV in {file_path.name}: {message}. {advice}") from exc
        except LookupError as exc:
            raise DataLoadError(f"Unknown encoding: {candidate!r}") from exc
        except (OSError, ValueError) as exc:
            raise DataLoadError(f"Could not read {file_path.name}: {safe_error_text(exc)}") from exc
        messages = [str(w.message) for w in caught if issubclass(w.category, Warning)]
        if any("loss of data" in m for m in messages):
            raise DataLoadError(
                f"Malformed CSV in {file_path.name}: the first data row has more fields than "
                "the header, so values would be lost. Fix the header or the row."
            )
        skipped_lines = sorted(
            {int(n) for m in messages for n in re.findall(r"Skipping line (\d+)", m)}
        )
        skipped = len(skipped_lines)
        if candidate != detected:
            info.warnings.append(
                f"The file is not valid {detected}; it was decoded as {candidate}. "
                "Pass encoding=... if characters look wrong."
            )
        info.encoding = candidate
        if encoding is None and candidate == detected and candidate in ("cp1252", "latin-1"):
            info.warnings.append(
                f"The file is not valid UTF-8; it was decoded as {candidate}. "
                "Pass encoding=... if characters look wrong."
            )
        break
    if df is None:
        raise DataLoadError(f"Could not decode {file_path.name}: {last_error}")

    if skipped:
        info.skipped_lines = skipped
        shown = ", ".join(map(str, skipped_lines[:20])) + (", ..." if skipped > 20 else "")
        info.warnings.append(
            f"{skipped} malformed line(s) were skipped because on_bad_lines='skip' "
            f"(file line numbers: {shown}). Their content was not loaded."
        )

    if has_header:
        raw_header = first_rows[0] if first_rows else []
        if len(raw_header) == len(df.columns):
            names, name_warnings = normalize_column_names(raw_header)
        else:
            names, name_warnings = normalize_column_names(list(df.columns))
    else:
        names = [f"column_{i}" for i in range(1, len(df.columns) + 1)]
        name_warnings = []
    df.columns = pd.Index(names)
    info.warnings.extend(name_warnings)
    _ensure_not_empty(df, file_path.name)
    df = _infer_csv_types(df, info)
    return df, info


# ---------------------------------------------------------------------------
# CSV type inference that keeps the values as written
# ---------------------------------------------------------------------------

_TRUE_TOKENS = frozenset({"True", "TRUE", "true"})
_FALSE_TOKENS = frozenset({"False", "FALSE", "false"})
#: Integers beyond this magnitude cannot be held exactly in a float64.
MAX_EXACT_FLOAT_INT = 2**53
_PLAIN_NUMBER = r"-?\d+(?:\.\d+)?"


def _infer_csv_types(df: pd.DataFrame, info: SourceInfo) -> pd.DataFrame:
    """Convert text columns to numbers/booleans where no information is lost.

    A column becomes numeric only when every value parses as a number. It stays
    text when a number would silently change what was written: leading zeros
    (``00123``), a leading ``+`` (``+441234``) or integers too large for a float
    when the column has gaps. Trailing decimal zeros (``1.10``) and boolean spellings
    (``TRUE``) are recorded in ``info.column_formats`` so exports write them back.
    """
    out: dict[str, pd.Series] = {}
    notes: dict[str, list[str]] = {}
    for position, name in enumerate(df.columns):
        out[str(name)], note = _infer_column(df.iloc[:, position], str(name), info)
        notes.setdefault(note, []).append(str(name))
    result = pd.DataFrame(out, index=df.index)
    result.columns = df.columns
    _report_notes(notes, info)
    return result


def _report_notes(notes: dict[str, list[str]], info: SourceInfo) -> None:
    """Say which columns could not be taken over exactly as they were written."""

    def names(note: str) -> str:
        found = notes[note]
        return ", ".join(found[:10]) + (", ..." if len(found) > 10 else "")

    if "kept" in notes:
        info.warnings.append(
            "Kept as text so no characters are lost (leading zeros, a leading '+', or "
            f"integers too large to store exactly as numbers): {names('kept')}"
            ". Convert them on the Cleaning page if they are really numbers."
        )
    if "zeros" in notes:
        info.warnings.append(
            "Some numbers were written with trailing decimal zeros (for example 1.10) in "
            f"columns where the number of decimals varies: {names('zeros')}"
            ". The values are unchanged, but exports write them without those zeros."
        )
    if "precision" in notes:
        info.warnings.append(
            "Some numbers have more digits than a number can store (about 17): "
            f"{names('precision')}. The nearest storable value was loaded, and exports write "
            "that value."
        )
    if "exponent" in notes:
        info.warnings.append(
            f"Values such as 12E5 were read as numbers in scientific notation: "
            f"{names('exponent')}. If they are codes, they were changed: store them as text "
            "in a DataFrame or rewrite them in the file."
        )


def _infer_column(series: pd.Series, name: str, info: SourceInfo) -> tuple[pd.Series, str]:
    texts = series.dropna()
    if texts.empty:
        return pd.Series(np.nan, index=series.index, dtype=float), ""
    stripped = texts.str.strip()
    distinct = stripped.unique()
    if len(distinct) <= 6 and set(distinct) <= _TRUE_TOKENS | _FALSE_TOKENS:
        return _as_boolean(series, stripped, name, info), ""
    numbers = pd.to_numeric(stripped, errors="coerce")
    unread = stripped[numbers.isna()]
    if len(unread):  # not every value is a number: a text column
        # (pandas 2 does not read 1e400 at all, pandas 3 reads it as infinity)
        overflow = bool(unread.str.fullmatch(r"[+-]?(?:\d+\.?\d*|\.\d+)[eE]\+?\d+").all())
        return series, "kept" if overflow else ""
    if (stripped.str.match(r"[+-]?0\d") | stripped.str.startswith("+")).any():
        return series, "kept"
    integer_text = not stripped.str.contains(r"[.eEiInN]", regex=True).any()
    has_gaps = len(texts) < len(series)
    if integer_text:
        too_large = bool((numbers.abs() >= MAX_EXACT_FLOAT_INT).any())
        if too_large and (has_gaps or not ptypes.is_integer_dtype(numbers.dtype)):
            return series, "kept"  # a float64 would round these integers
        if has_gaps:
            info.column_formats[name] = {"kind": "integer"}
        return _place(numbers, series.index), ""
    if bool((is_infinite(numbers) & stripped.str.contains(r"\d", regex=True)).any()):
        return series, "kept"  # written as a number, but larger than any float
    note = ""
    plain = stripped.str.fullmatch(_PLAIN_NUMBER)
    if plain.all():
        places = stripped.str.extract(r"\.(\d+)$", expand=False).str.len().fillna(0)
        # zeros a float cannot write back: "1.10", "2.00" (but "52000.0" round-trips)
        trailing_zero = stripped.str.contains(r"\.(?:\d*[1-9]0+|00+)$", regex=True)
        if trailing_zero.any():
            if places.nunique() == 1:
                info.column_formats[name] = {"kind": "decimal", "places": int(places.iloc[0])}
            else:
                note = "zeros"
    floats = _exact_floats(stripped, numbers)
    if _loses_digits(stripped, floats):
        note = "precision"
    elif stripped.str.fullmatch(r"\d+[eE]\d+").any():
        note = "exponent"
    return _place(floats, series.index), note


def _loses_digits(texts: pd.Series, floats: pd.Series) -> bool:
    """Whether any number is written with more digits than its float can hold."""
    long = (texts.str.len() > 15).to_numpy(dtype=bool)
    pairs = zip(texts[long].tolist(), floats[long].tolist(), strict=True)
    return any(loses_digits(text, value) for text, value in pairs)


def _exact_floats(texts: pd.Series, numbers: pd.Series) -> pd.Series:
    """The float nearest to each number as written.

    ``pd.to_numeric`` parses decimals with a fast routine that can be off by one unit in
    the last place, so ``0.16757427151615736`` was loaded as ``0.1675742715161573`` and an
    export wrote a different number. Python's own conversion always rounds correctly.
    """
    try:
        values = np.array([float(t) for t in texts.tolist()], dtype=float)
    except ValueError:  # a form only pandas understands: keep its result
        return numbers.astype(float)
    return pd.Series(values, index=texts.index)


def _place(values: pd.Series, index: pd.Index) -> pd.Series:
    """``values`` (non-missing rows only) spread over ``index`` with gaps as NaN."""
    if len(values) == len(index):
        return values.set_axis(index)
    return values.astype(float).reindex(index)


def _as_boolean(series: pd.Series, stripped: pd.Series, name: str, info: SourceInfo) -> pd.Series:
    flags = stripped.isin(_TRUE_TOKENS)
    if len(stripped) == len(series):
        result = flags.set_axis(series.index).astype(bool)
    else:
        result = pd.Series(np.nan, index=series.index, dtype=object)
        result.loc[flags.index] = flags.astype(object)
    true_words = set(stripped[flags].unique())
    false_words = set(stripped[~flags].unique())
    if len(true_words) <= 1 and len(false_words) <= 1:
        spelling = {
            "kind": "boolean",
            "true": next(iter(true_words), None),
            "false": next(iter(false_words), None),
        }
        if spelling["true"] not in (None, "True") or spelling["false"] not in (None, "False"):
            info.column_formats[name] = spelling
    return result


def _short_parser_message(exc: Exception) -> str:
    message = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
    return message[:200]


# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------


def _check_xlsx_archive(file_path: Path) -> None:
    """Refuse workbooks whose ZIP index claims an implausible amount of data."""
    try:
        with zipfile.ZipFile(file_path) as archive:
            members = archive.infolist()
    except (zipfile.BadZipFile, OSError) as exc:
        raise DataLoadError(
            f"{file_path.name} is not a readable XLSX workbook (it may be damaged, "
            "password-protected or in the old .xls format)."
        ) from exc
    total = sum(m.file_size for m in members)
    if len(members) > MAX_XLSX_MEMBERS or total > MAX_XLSX_UNCOMPRESSED_BYTES:
        raise DataLoadError(
            f"{file_path.name} was refused: it contains {len(members):,} parts that would "
            f"unpack to {total / 1024**3:.1f} GB, more than Baba's safety limit "
            f"({MAX_XLSX_UNCOMPRESSED_BYTES / 1024**3:.0f} GB, {MAX_XLSX_MEMBERS:,} parts). "
            "Export the data to CSV instead."
        )
    for member in members:
        if (
            member.file_size >= _RATIO_CHECK_FROM_BYTES
            and member.file_size > MAX_XLSX_COMPRESSION_RATIO * max(member.compress_size, 1)
        ):
            raise DataLoadError(
                f"{file_path.name} was refused: one part is compressed more than "
                f"{MAX_XLSX_COMPRESSION_RATIO}x, which is typical of a ZIP bomb, not a workbook."
            )


def _open_workbook(file_path: Path) -> Any:
    # Imported lazily: openpyxl is only needed for Excel files.
    from openpyxl import load_workbook  # noqa: PLC0415

    _check_xlsx_archive(file_path)
    try:
        return load_workbook(file_path, read_only=True, data_only=True)
    except BABAError:
        raise
    except Exception as exc:  # openpyxl raises many types for damaged parts
        raise DataLoadError(
            f"{file_path.name} is not a readable XLSX workbook (it may be damaged or "
            f"incomplete): {type(exc).__name__}."
        ) from exc


def list_sheets(path: str | os.PathLike[str], *, include_hidden: bool = True) -> list[str]:
    """Return the worksheet names of an XLSX workbook in workbook order.

    Hidden worksheets are included by default (use :func:`sheet_states` to see
    which ones are hidden); pass ``include_hidden=False`` for visible sheets only.
    """
    states = sheet_states(path)
    return [name for name, state in states.items() if include_hidden or state == "visible"]


def sheet_states(path: str | os.PathLike[str]) -> dict[str, str]:
    """Worksheet name -> ``"visible"``, ``"hidden"`` or ``"veryHidden"``, in workbook order."""
    file_path = _check_path(path)
    _check_excel_extension(file_path)
    workbook = _open_workbook(file_path)
    try:
        return {ws.title: str(ws.sheet_state) for ws in workbook.worksheets}
    finally:
        workbook.close()


def read_excel(
    path: str | os.PathLike[str],
    *,
    sheet: str | int | None = None,
    na_values: Iterable[str] | None = None,
    keep_default_na: bool = True,
    nrows: int | None = None,
) -> tuple[pd.DataFrame, SourceInfo]:
    """Read one worksheet of an XLSX workbook (the first one by default)."""
    file_path = _check_path(path)
    _check_excel_extension(file_path)
    info = SourceInfo(source_type="excel", path=str(file_path))
    info.file_size_bytes = file_path.stat().st_size
    if info.file_size_bytes == 0:
        raise EmptyDatasetError(f"The file is empty: {file_path.name}")

    workbook = _open_workbook(file_path)
    try:
        states = {ws.title: str(ws.sheet_state) for ws in workbook.worksheets}
        sheets = list(states)
        hidden = [name for name, state in states.items() if state != "visible"]
        info.available_sheets = sheets
        info.hidden_sheets = hidden
        if not sheets:
            raise EmptyDatasetError(f"{file_path.name} contains no worksheets.")
        if sheet is None:
            visible = [name for name in sheets if name not in hidden]
            if not visible:
                raise DataLoadError(
                    f"Every worksheet in {file_path.name} is hidden. Choose one deliberately "
                    f"with sheet=...; available sheets: {', '.join(sheets)}"
                )
            sheet_name = visible[0]
            if len(visible) > 1:
                info.warnings.append(
                    f"The workbook has {len(visible)} sheets{' (visible)' if hidden else ''}; "
                    f"loaded the first one "
                    f"({sheet_name!r}). Pass sheet=... to choose another."
                )
            if hidden:
                info.warnings.append(
                    f"The workbook has {len(hidden)} hidden sheet(s) ({', '.join(hidden)}) that "
                    "were not loaded. Pass sheet=... to load one deliberately."
                )
        elif isinstance(sheet, int):
            if not 0 <= sheet < len(sheets):
                raise DataLoadError(
                    f"Sheet index {sheet} is out of range; the workbook has {len(sheets)} sheet(s)."
                )
            sheet_name = sheets[sheet]
        else:
            if sheet not in sheets:
                raise DataLoadError(
                    f"Sheet {sheet!r} not found. Available sheets: {', '.join(sheets)}"
                )
            sheet_name = sheet
        if sheet_name in hidden:
            info.warnings.append(
                f"Sheet {sheet_name!r} is hidden in the workbook; it was loaded because you "
                "selected it."
            )
        worksheet = workbook[sheet_name]
        raw_header: list[Any] = []
        for row in worksheet.iter_rows(min_row=1, max_row=1, values_only=True):
            raw_header = list(row)
        zero_padded = {
            cell.column - 1
            for row in worksheet.iter_rows(min_row=2, max_row=_FORMAT_ROWS + 1)
            for cell in row
            if isinstance(cell.value, (int, float)) and _ZERO_PADDED.fullmatch(cell.number_format)
        }
    finally:
        workbook.close()
    info.sheet_name = sheet_name

    try:
        df = pd.read_excel(
            file_path,
            sheet_name=sheet_name,
            engine="openpyxl",
            na_values=list(na_values) if na_values is not None else None,
            keep_default_na=keep_default_na,
            nrows=nrows,
            # The cells as stored: pandas would otherwise turn text cells such as "00123"
            # or "+44123" into the numbers 123 and 44123.
            dtype=object,
        )
    except BABAError:
        raise
    except Exception as exc:  # damaged parts raise many exception types
        raise DataLoadError(
            f"Could not read sheet {sheet_name!r} of {file_path.name}: {safe_error_text(exc)}"
        ) from exc

    if df.shape[1] == 0:
        raise EmptyDatasetError(f"Sheet {sheet_name!r} in {file_path.name} is empty.")
    while raw_header and raw_header[-1] is None and len(raw_header) > len(df.columns):
        raw_header.pop()
    if len(raw_header) < len(df.columns):
        raw_header = raw_header + [None] * (len(df.columns) - len(raw_header))
    source_names: Sequence[Any] = (
        raw_header if len(raw_header) == len(df.columns) else list(df.columns)
    )
    names, name_warnings = normalize_column_names(source_names)
    df.columns = pd.Index(names)
    info.warnings.extend(name_warnings)
    _ensure_not_empty(df, f"{file_path.name} [{sheet_name}]")
    df = _infer_excel_types(df, info)
    if zero_padded:
        shown = [n for i, n in enumerate(df.columns) if i in zero_padded]
        info.warnings.append(
            "Excel shows these numbers with leading zeros, but the file stores them without: "
            f"{', '.join(map(str, shown))}. They were loaded as plain numbers; use 'Clean "
            "identifiers' with a width to write the zeros."
        )
    _record_integer_columns(df, info)
    if df.isna().any().any() and _has_formulas(file_path):
        _check_uncached_formulas(file_path, sheet_name, df, info)
    return df, info


#: Rows examined for a number format that adds leading zeros, such as ``00000``.
_FORMAT_ROWS = 100
_ZERO_PADDED = re.compile(r"0{2,}")


def _infer_excel_types(df: pd.DataFrame, info: SourceInfo) -> pd.DataFrame:
    """Give every column the type of its cells, without changing what a cell holds.

    Numbers, dates and booleans keep the type Excel stores. Text cells follow the rules of
    a CSV file: they become numbers only where nothing is lost. A column that mixes text
    that is no plain number with other types keeps every cell as it is.
    """
    out: dict[str, pd.Series] = {}
    notes: dict[str, list[str]] = {}
    for position, column in enumerate(df.columns):
        name, series = str(column), df.iloc[:, position]
        present = series.dropna()
        is_text = present.map(lambda v: isinstance(v, str)).astype(bool)
        note = ""
        if not is_text.any():
            series = series.infer_objects()
        elif is_text.all():
            series, note = _infer_column(series, name, info)
        elif present[~is_text].map(_is_plain_number).all():
            # numbers of which some are stored as text
            scratch = SourceInfo(source_type="excel")
            numbers, note = _infer_column(present[is_text], name, scratch)
            if ptypes.is_numeric_dtype(numbers.dtype) and not ptypes.is_bool_dtype(numbers.dtype):
                merged = pd.concat([present[~is_text].infer_objects(), numbers])
                series = merged.reindex(series.index)
        out[name] = series.infer_objects()
        notes.setdefault(note, []).append(name)
    result = pd.DataFrame(out, index=df.index)
    result.columns = df.columns
    _report_notes(notes, info)
    return result


def _is_plain_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _record_integer_columns(df: pd.DataFrame, info: SourceInfo) -> None:
    """Note float columns that only hold whole numbers (an Excel integer column with
    gaps), so exports write ``1000`` and not ``1000.0``."""
    for name in df.columns:
        series = df[name]
        if not ptypes.is_float_dtype(series.dtype):
            continue
        values = series.dropna()
        if len(values) < len(series) and len(values):
            whole = bool(is_finite(values).all()) and bool((values == np.floor(values)).all())
            if whole and bool((values.abs() < MAX_EXACT_FLOAT_INT).all()):
                info.column_formats[str(name)] = {"kind": "integer"}


_FORMULA_TAG = re.compile(rb"<(?:\w+:)?f[ />]")


def _has_formulas(file_path: Path) -> bool:
    """Whether any worksheet of the workbook contains a formula cell.

    A plain search of the stored XML, far quicker than reading every cell again.
    """
    try:
        with zipfile.ZipFile(file_path) as archive:
            for name in archive.namelist():
                if not name.startswith("xl/worksheets/") or not name.endswith(".xml"):
                    continue
                with archive.open(name) as part:
                    tail = b""
                    while chunk := part.read(1 << 20):
                        if _FORMULA_TAG.search(tail + chunk):
                            return True
                        tail = chunk[-16:]
    except (OSError, zipfile.BadZipFile, NotImplementedError, RuntimeError):
        return True  # cannot tell: let the full check decide
    return False


def _check_uncached_formulas(
    file_path: Path, sheet_name: str, df: pd.DataFrame, info: SourceInfo
) -> None:
    """Warn about formula cells that were saved without a calculated result.

    Workbooks written by scripts (not by Excel) often store only the formula. Reading
    the stored results then gives empty cells, which look like genuinely missing data.
    """
    from openpyxl import load_workbook  # noqa: PLC0415

    try:
        workbook = load_workbook(file_path, read_only=True, data_only=False)
    except Exception:  # the data itself was readable; the check is best effort
        return
    # Data row i of the frame is worksheet row i + 2 (row 1 holds the header).
    uncached: dict[int, int] = {}
    rows, columns = df.shape
    missing = df.isna().to_numpy()
    try:
        worksheet = workbook[sheet_name]
        for offset, row in enumerate(
            worksheet.iter_rows(min_row=2, max_row=rows + 1, values_only=True)
        ):
            for position, value in enumerate(row[:columns]):
                is_formula = (isinstance(value, str) and value.startswith("=")) or (
                    type(value).__name__ in ("ArrayFormula", "DataTableFormula")
                )
                if is_formula and missing[offset, position]:
                    uncached[position] = uncached.get(position, 0) + 1
    except Exception:  # the data itself was readable; the check is best effort
        return
    finally:
        workbook.close()
    affected: list[str] = []
    for position, count in sorted(uncached.items()):
        name = str(df.columns[position])
        affected.append(f"{name} ({count} cell(s))")
        info.uncached_formula_columns.append(name)
    if affected:
        info.warnings.append(
            "Formula cells without a stored result were loaded as missing values: "
            + ", ".join(affected[:10])
            + ". The workbook was probably saved by a program that does not calculate "
            "formulas. Open it in Excel (or LibreOffice), save it, and load it again. "
            "These columns are not removed by the safe clean."
        )


# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------


def load_dataset(
    source: str | os.PathLike[str] | pd.DataFrame, **options: Any
) -> tuple[pd.DataFrame, SourceInfo]:
    """Load a CSV/XLSX path or a DataFrame into an internal copy."""
    if isinstance(source, pd.DataFrame):
        if options:
            raise DataLoadError(
                f"Reader options are not used for DataFrame input: {', '.join(sorted(options))}"
            )
        df, warnings = prepare_dataframe(source)
        if df.shape[1] == 0 or df.shape[0] == 0:
            raise EmptyDatasetError("The DataFrame has no rows or no columns.")
        info = SourceInfo(source_type="dataframe", warnings=warnings)
        return df, info

    file_path = _check_path(source)
    suffix = file_path.suffix.lower()
    if suffix in CSV_EXTENSIONS:
        allowed = {
            "encoding",
            "delimiter",
            "header",
            "na_values",
            "keep_default_na",
            "nrows",
            "on_bad_lines",
        }
        _check_options(options, allowed, "CSV")
        df, info = read_csv(file_path, **options)
    elif suffix in EXCEL_EXTENSIONS:
        _check_options(options, {"sheet", "na_values", "keep_default_na", "nrows"}, "XLSX")
        df, info = read_excel(file_path, **options)
    else:
        _raise_unsupported(file_path)
    df, warnings = prepare_dataframe(df)
    info.warnings.extend(w for w in warnings if w not in info.warnings)
    return df, info


def _check_options(options: dict[str, Any], allowed: set[str], kind: str) -> None:
    unknown = sorted(set(options) - allowed)
    if unknown:
        raise DataLoadError(f"Unsupported {kind} option(s): {', '.join(unknown)}")


def _check_path(path: str | os.PathLike[str]) -> Path:
    if not isinstance(path, (str, os.PathLike)):
        raise DataLoadError(
            f"Expected a file path or a pandas DataFrame, got {type(path).__name__}."
        )
    file_path = Path(path).expanduser()
    try:
        exists = file_path.exists()
        is_file = file_path.is_file()
    except (OSError, ValueError) as exc:
        raise DataLoadError(f"Cannot access {file_path}: {type(exc).__name__}.") from exc
    if not exists:
        raise DataLoadError(f"File not found: {file_path}")
    if not is_file:
        raise DataLoadError(f"Not a file: {file_path}")
    try:
        with file_path.open("rb"):
            pass
    except PermissionError as exc:
        raise DataLoadError(f"Permission denied reading {file_path}.") from exc
    except OSError as exc:
        reason = exc.strerror or type(exc).__name__
        raise DataLoadError(f"Cannot read {file_path}: {reason}") from exc
    return file_path


def _check_excel_extension(file_path: Path) -> None:
    if file_path.suffix.lower() not in EXCEL_EXTENSIONS:
        _raise_unsupported(file_path)


def _raise_unsupported(file_path: Path) -> NoReturn:
    suffix = file_path.suffix.lower() or "(no extension)"
    hint = " Save the workbook as .xlsx first." if suffix == ".xls" else ""
    raise UnsupportedFormatError(
        f"Unsupported file type {suffix}. Supported: {', '.join(SUPPORTED_EXTENSIONS)}.{hint}"
    )


def _ensure_not_empty(df: pd.DataFrame, label: str) -> None:
    if df.shape[1] == 0:
        raise EmptyDatasetError(f"{label} contains no columns.")
    if df.shape[0] == 0:
        raise EmptyDatasetError(f"{label} contains a header but no data rows.")
