"""GUI pages, in navigation order."""

from baba.gui.pages.about import AboutPage
from baba.gui.pages.cleaning import CleaningPage
from baba.gui.pages.eda import EDAPage
from baba.gui.pages.explorer import ExplorerPage
from baba.gui.pages.export import ExportPage
from baba.gui.pages.home import HomePage
from baba.gui.pages.overview import OverviewPage
from baba.gui.pages.quality import QualityPage
from baba.gui.pages.validation import ValidationPage

PAGE_CLASSES = (
    HomePage,
    OverviewPage,
    ExplorerPage,
    EDAPage,
    QualityPage,
    CleaningPage,
    ValidationPage,
    ExportPage,
    AboutPage,
)

__all__ = [
    "PAGE_CLASSES",
    "AboutPage",
    "CleaningPage",
    "EDAPage",
    "ExplorerPage",
    "ExportPage",
    "HomePage",
    "OverviewPage",
    "QualityPage",
    "ValidationPage",
]
