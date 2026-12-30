"""GUI pages, in navigation order."""

from baba.gui.pages.about import AboutPage
from baba.gui.pages.cleaning import CleaningPage
from baba.gui.pages.documentation import DocumentationPage
from baba.gui.pages.eda import EDAPage
from baba.gui.pages.explorer import ExplorerPage
from baba.gui.pages.export import ExportPage
from baba.gui.pages.features import FeaturesPage
from baba.gui.pages.home import HomePage
from baba.gui.pages.overview import OverviewPage
from baba.gui.pages.quality import QualityPage
from baba.gui.pages.report import ReportPage
from baba.gui.pages.results import ResultsPage
from baba.gui.pages.validation import ValidationPage

PAGE_CLASSES = (
    HomePage,
    OverviewPage,
    ExplorerPage,
    EDAPage,
    QualityPage,
    CleaningPage,
    ValidationPage,
    FeaturesPage,
    ResultsPage,
    ReportPage,
    ExportPage,
    DocumentationPage,
    AboutPage,
)

__all__ = [
    "PAGE_CLASSES",
    "AboutPage",
    "CleaningPage",
    "DocumentationPage",
    "EDAPage",
    "ExplorerPage",
    "ExportPage",
    "FeaturesPage",
    "HomePage",
    "OverviewPage",
    "QualityPage",
    "ReportPage",
    "ResultsPage",
    "ValidationPage",
]
