"""Write cleaned datasets and logs to disk safely.

Files are written to a temporary file in the target directory and moved into
place only after a successful write, so a failure never leaves a truncated
output. The dataset's own source file is protected from being overwritten.
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from baba.exceptions import ExportError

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
    except PermissionError as exc:
        raise ExportError(
            f"Permission denied writing {target}. Is the file open in another program?"
        ) from exc
    except OSError as exc:
        raise ExportError(f"Could not write {target}: {exc}") from exc
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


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
    return out


def export_dataframe(
    df: pd.DataFrame,
    path: str | os.PathLike[str],
    *,
    file_format: str | None = None,
    protected: list[str] | None = None,
    overwrite: bool = True,
    index: bool = False,
    sheet_name: str = "cleaned_data",
) -> ExportResult:
    """Export ``df`` to CSV or XLSX (chosen by ``file_format`` or the extension)."""
    target = resolve_output_path(path, protected=protected, overwrite=overwrite)
    fmt = (file_format or target.suffix.lstrip(".")).lower()
    warnings: list[str] = []
    if fmt == "csv":
        _atomic_write(target, lambda p: df.to_csv(p, index=index, encoding="utf-8"))
    elif fmt in ("xlsx", "excel"):
        fmt = "xlsx"
        ready = _excel_ready(df, warnings)
        _atomic_write(
            target,
            lambda p: ready.to_excel(p, index=index, sheet_name=sheet_name[:31], engine="openpyxl"),
        )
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
