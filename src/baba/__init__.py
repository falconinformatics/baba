"""Baba - automated EDA, data profiling, data quality and data cleaning.

Quick start::

    from baba import BABA

    baba = BABA("dataset.csv")
    baba.overview()
    plan = baba.suggest_cleaning()
    baba.clean()            # safe operations only
    baba.validate()
    baba.export("cleaned.csv")
    baba.generate_report("eda_report.html")

The desktop GUI lives in :mod:`baba.gui` (start it with the ``baba`` command).
It is installed with the library but not imported here: ``import baba`` never
loads Qt, and matplotlib is loaded only when a chart or report is created.
"""

from baba._version import __version__
from baba.cleaning import (
    CleaningOperation,
    CleaningPlan,
    CleaningResult,
    available_operations,
)
from baba.config import BABAConfig
from baba.engine import BABA
from baba.exceptions import (
    ApprovalRequiredError,
    BABAError,
    CleaningError,
    ColumnNotFoundError,
    ConfigurationError,
    DataLoadError,
    EmptyDatasetError,
    ExportError,
    GUIDependencyError,
    OperationNotFoundError,
    UnsupportedFormatError,
)
from baba.io import list_sheets

__all__ = [
    "BABA",
    "ApprovalRequiredError",
    "BABAConfig",
    "BABAError",
    "CleaningError",
    "CleaningOperation",
    "CleaningPlan",
    "CleaningResult",
    "ColumnNotFoundError",
    "ConfigurationError",
    "DataLoadError",
    "EmptyDatasetError",
    "ExportError",
    "GUIDependencyError",
    "OperationNotFoundError",
    "UnsupportedFormatError",
    "__version__",
    "available_operations",
    "list_sheets",
]
