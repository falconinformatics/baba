"""Structured exceptions raised by Baba.

Messages never include raw cell values from the dataset; they reference
column names, counts and file paths only.
"""

from __future__ import annotations

import re

_QUOTED = re.compile(r"""(['"])(?:(?!\1).){1,200}\1""")
_MAX_ERROR_CHARS = 300


def safe_error_text(exc: BaseException, limit: int = _MAX_ERROR_CHARS) -> str:
    """``"TypeName: message"`` for an exception, safe to store in logs and reports.

    Baba's own messages name columns, counts and file paths only and are kept as
    they are. Messages raised by pandas, NumPy, openpyxl or Python can quote a cell
    value, so for those anything in quotes is replaced by ``'...'`` and the text is
    shortened. This is a best-effort safeguard, not a guarantee.
    """
    if isinstance(exc, BABAError):
        text = " ".join(str(exc).split())
    else:
        text = _QUOTED.sub("'...'", " ".join(str(exc).split()))
    return f"{type(exc).__name__}: {text}"[:limit]


class BABAError(Exception):
    """Base class for every error raised by Baba."""


class ConfigurationError(BABAError, ValueError):
    """A configuration value or option has an invalid type or value."""


class DataLoadError(BABAError):
    """A dataset could not be read."""


class UnsupportedFormatError(DataLoadError):
    """The file extension or format is not supported."""


class EmptyDatasetError(DataLoadError):
    """The source contains no usable rows or columns."""


class ColumnNotFoundError(BABAError, KeyError):
    """One or more requested columns do not exist."""

    def __init__(self, columns: list[str]) -> None:
        self.columns = list(columns)
        super().__init__(f"Column(s) not found: {', '.join(map(repr, self.columns))}")

    def __str__(self) -> str:  # KeyError would otherwise repr() the message
        return str(self.args[0])


class CleaningError(BABAError):
    """A cleaning operation is invalid or failed."""


class OperationNotFoundError(CleaningError, KeyError):
    """A plan has no operation with the requested id."""

    def __str__(self) -> str:  # KeyError would otherwise repr() the message
        return str(self.args[0]) if self.args else ""


class ApprovalRequiredError(CleaningError):
    """An operation that needs explicit approval was executed without it."""


class ExportError(BABAError):
    """Writing an output file failed."""


class GUIDependencyError(BABAError, ImportError):
    """The desktop GUI cannot start: Qt (PySide6) is missing or unusable."""
