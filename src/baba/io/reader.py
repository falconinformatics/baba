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
import warnings
import zipfile
from collections.abc import Hashable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, NoReturn

import pandas as pd

from baba.exceptions import DataLoadError, EmptyDatasetError, UnsupportedFormatError

CSV_EXTENSIONS = (".csv", ".tsv", ".txt")
EXCEL_EXTENSIONS = (".xlsx", ".xlsm")
SUPPORTED_EXTENSIONS = CSV_EXTENSIONS + EXCEL_EXTENSIONS
_SAMPLE_BYTES = 1024 * 1024
_LARGE_FILE_BYTES = 500 * 1024 * 1024
_CANDIDATE_DELIMITERS = ",;\t|"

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
    has_header: bool = True
    skipped_lines: int = 0
    loaded_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_type": self.source_type,
            "path": self.path,
            "file_size_bytes": self.file_size_bytes,
            "encoding": self.encoding,
            "delimiter": self.delimiter,
            "sheet_name": self.sheet_name,
            "available_sheets": list(self.available_sheets),
            "has_header": self.has_header,
            "skipped_lines": self.skipped_lines,
            "loaded_at": self.loaded_at,
            "warnings": list(self.warnings),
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
    """Copy a user DataFrame into BABA's internal form.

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


def detect_encoding(sample: bytes, complete: bool = True) -> str:
    """Detect a text encoding from a byte sample (BOM, UTF-8, then cp1252).

    ``complete`` says whether ``sample`` is the whole file; if not, a multi-byte
    character cut off at the end of the sample is not treated as an error.
    """
    if sample.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    if sample.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"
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

    sample = _read_sample(file_path)
    detected = encoding or detect_encoding(sample, complete=len(sample) < _SAMPLE_BYTES)
    text_sample = sample.decode(detected, errors="replace")
    if not text_sample.strip():
        raise EmptyDatasetError(f"The file contains no data: {file_path.name}")
    sep = delimiter or detect_delimiter(text_sample)
    info.delimiter = sep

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
        "index_col": False,
        "low_memory": False,
        "on_bad_lines": "warn" if on_bad_lines == "skip" else "error",
    }

    candidates = [detected] if encoding else [detected, "cp1252", "latin-1"]
    df: pd.DataFrame | None = None
    last_error: Exception | None = None
    skipped = 0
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
            raise DataLoadError(
                f"Malformed CSV in {file_path.name}: {_short_parser_message(exc)}. "
                "Check the delimiter/quoting, or pass on_bad_lines='skip' to skip "
                "malformed rows (they will be counted)."
            ) from exc
        except LookupError as exc:
            raise DataLoadError(f"Unknown encoding: {candidate!r}") from exc
        except (OSError, ValueError) as exc:
            raise DataLoadError(f"Could not read {file_path.name}: {exc}") from exc
        messages = [str(w.message) for w in caught if issubclass(w.category, Warning)]
        if any("loss of data" in m for m in messages):
            raise DataLoadError(
                f"Malformed CSV in {file_path.name}: the first data row has more fields than "
                "the header, so values would be lost. Fix the header or the row."
            )
        skipped = sum(m.count("Skipping line") for m in messages)
        if candidate != detected:
            info.warnings.append(
                f"The file is not valid {detected}; it was decoded as {candidate}. "
                "Pass encoding=... if characters look wrong."
            )
        info.encoding = candidate
        break
    if df is None:
        raise DataLoadError(f"Could not decode {file_path.name}: {last_error}")

    if skipped:
        info.skipped_lines = skipped
        info.warnings.append(
            f"{skipped} malformed line(s) were skipped because on_bad_lines='skip'."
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
    return df, info


def _short_parser_message(exc: Exception) -> str:
    message = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
    return message[:200]


# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------


def _open_workbook(file_path: Path) -> Any:
    # Imported lazily: openpyxl is only needed for Excel files.
    from openpyxl import load_workbook  # noqa: PLC0415
    from openpyxl.utils.exceptions import InvalidFileException  # noqa: PLC0415

    try:
        return load_workbook(file_path, read_only=True, data_only=True)
    except (zipfile.BadZipFile, InvalidFileException, KeyError, OSError, ValueError) as exc:
        raise DataLoadError(
            f"{file_path.name} is not a readable XLSX workbook (it may be damaged, "
            "password-protected or in the old .xls format)."
        ) from exc


def list_sheets(path: str | os.PathLike[str]) -> list[str]:
    """Return the worksheet names of an XLSX workbook in workbook order."""
    file_path = _check_path(path)
    _check_excel_extension(file_path)
    workbook = _open_workbook(file_path)
    try:
        return list(workbook.sheetnames)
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
        sheets = list(workbook.sheetnames)
        info.available_sheets = sheets
        if not sheets:
            raise EmptyDatasetError(f"{file_path.name} contains no worksheets.")
        if sheet is None:
            sheet_name = sheets[0]
            if len(sheets) > 1:
                info.warnings.append(
                    f"The workbook has {len(sheets)} sheets; loaded the first one "
                    f"({sheet_name!r}). Pass sheet=... to choose another."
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
        worksheet = workbook[sheet_name]
        raw_header: list[Any] = []
        for row in worksheet.iter_rows(min_row=1, max_row=1, values_only=True):
            raw_header = list(row)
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
        )
    except ValueError as exc:
        raise DataLoadError(f"Could not read sheet {sheet_name!r}: {exc}") from exc
    except (zipfile.BadZipFile, OSError, KeyError) as exc:
        raise DataLoadError(f"{file_path.name} could not be read: {exc}") from exc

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
    return df, info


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
    if not file_path.exists():
        raise DataLoadError(f"File not found: {file_path}")
    if not file_path.is_file():
        raise DataLoadError(f"Not a file: {file_path}")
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
