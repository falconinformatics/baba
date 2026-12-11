"""Structured exceptions raised by BABA.

Messages never include raw cell values from the dataset; they reference
column names, counts and file paths only.
"""

from __future__ import annotations


class BABAError(Exception):
    """Base class for every error raised by BABA."""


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


class ApprovalRequiredError(CleaningError):
    """An operation that needs explicit approval was executed without it."""


class ExportError(BABAError):
    """Writing an output file failed."""


class GUIDependencyError(BABAError, ImportError):
    """The desktop GUI cannot start: Qt (PySide6) is missing or unusable."""
