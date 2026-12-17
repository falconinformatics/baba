"""Product, company, author and licence metadata, in one place.

The About page of the desktop GUI and the README read these values; nothing
else should repeat them. The version always comes from the installed package
metadata (:func:`version`), never from a literal.
"""

from __future__ import annotations

from importlib import metadata, resources
from pathlib import Path

from baba._brand import ICON_SVG, LOGO_SVG, RELIABLE_LINE, TAGLINE, TITLE_NAME
from baba._version import __version__

DISTRIBUTION = "baba"

PRODUCT_NAME = TITLE_NAME
#: The About page's subtitle: the same two lines as the sidebar logo box.
PRODUCT_TAGLINE = f"{TAGLINE} {RELIABLE_LINE}"
#: Product description for the About page, one string per paragraph.
PRODUCT_DESCRIPTION_PARAGRAPHS: tuple[str, ...] = (
    "Brings together data understanding, preparation, cleaning, transformation and "
    "visualization in one place.",
    "Combining the familiarity of spreadsheet workflows with the computational capabilities "
    "of Python, Baba enables users to explore datasets, identify data-quality issues, "
    "perform controlled transformations, visualize results and export prepared data.",
    "Designed for ERP consultants, students, data analysts, data engineers, business users, "
    "researchers and professionals, Baba provides an accessible environment for working with "
    "structured data through visual interaction and intelligent assistance.",
)
PRODUCT_DESCRIPTION = "\n\n".join(PRODUCT_DESCRIPTION_PARAGRAPHS)
PRODUCT_LOGO_SVG = LOGO_SVG
#: The geometric Baba symbol, shown above the product name on the About page.
PRODUCT_ICON_SVG = ICON_SVG

#: Release dates shown on the About page, as set by the product owner
#: (11 December 2026 for the initial release, 17 December 2026 for 0.8.91).
#: Update ``LATEST_UPDATE`` with each new release.
INITIAL_RELEASE = "11 December 2026"
LATEST_UPDATE = "17 December 2026"

COMPANY_NAME = "Falcon Informatics"
COMPANY_WEBSITE = "https://falconinformatics.com/"
COMPANY_LINKEDIN = "https://www.linkedin.com/company/falconinformatics"
COMPANY_EMAILS: tuple[str, ...] = ("info@falconinformatics.com", "cs@falconinformatics.com")
COMPANY_COPYRIGHT = f"© {COMPANY_NAME}. All rights reserved."
#: Official Falcon Informatics logo, packaged in ``baba.assets``. If the file is
#: absent the About page shows a text placeholder instead.
COMPANY_LOGO_PNG = "falcon-informatics-logo.png"

AUTHORS: tuple[str, ...] = (
    "Zabiullah Khan",
    "Syeda Zoya",
    "Juveria Talha",
    "Insiya Maryam",
    "Raju Kumar Allam",
    "Sasi Kumar A",
)

LICENSE_NAME = "GNU General Public License v3.0 (GPL-3.0)"
LICENSE_SPDX = "GPL-3.0-only"
LICENSE_URL = "https://www.gnu.org/licenses/gpl-3.0.html"
LICENSE_REPO_URL = "https://github.com/falconinformatics/baba/blob/main/LICENSE"
LICENSE_DESCRIPTION = (
    "Baba is free software released under the GNU General Public License v3.0 (GPL-3.0). "
    "See the LICENSE file for the complete licence terms."
)


def version() -> str:
    """The running Baba version.

    ``baba._version`` is the single source: the build reads it to write the
    package metadata (``[tool.setuptools.dynamic]``), so an installed wheel's
    metadata always matches it, while an editable install's metadata can go
    stale after a version bump.
    """
    return __version__


def company_logo_available() -> bool:
    """Whether the Falcon Informatics logo is packaged."""
    return resources.files("baba.assets").joinpath(COMPANY_LOGO_PNG).is_file()


def license_file() -> Path | None:
    """The LICENSE file installed with the distribution, if it can be found."""
    try:
        files = metadata.distribution(DISTRIBUTION).files or []
    except metadata.PackageNotFoundError:
        files = []
    for entry in files:
        if entry.name == "LICENSE":
            path = Path(str(entry.locate()))
            if path.is_file():
                return path
    # Source checkout: the repository's LICENSE next to ``src/``.
    candidate = Path(__file__).resolve().parents[2] / "LICENSE"
    return candidate if candidate.is_file() else None
