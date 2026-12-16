"""About metadata, licence and packaged company logo (no GUI needed)."""

from __future__ import annotations

import sys
from importlib import resources
from pathlib import Path

import pytest

from baba import _about, _brand
from baba._version import __version__

ROOT = Path(__file__).resolve().parents[2]

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    tomllib = pytest.importorskip("tomli")


def test_full_tagline_is_exact() -> None:
    assert _brand.FULL_TAGLINE == "Make Data Trustworthy, Understand. Clean. Analyze."
    # The About subtitle matches the sidebar logo box.
    assert _about.PRODUCT_TAGLINE == "Make Data Trustworthy. Make Data Reliable."
    assert f"{_brand.TAGLINE} {_brand.RELIABLE_LINE}" == _about.PRODUCT_TAGLINE


def test_version_comes_from_the_version_module() -> None:
    assert _about.version() == __version__


def test_company_details() -> None:
    assert _about.COMPANY_NAME == "Falcon Informatics"
    assert _about.COMPANY_WEBSITE == "https://falconinformatics.com/"
    assert _about.COMPANY_LINKEDIN == "https://www.linkedin.com/company/falconinformatics"
    assert _about.COMPANY_EMAILS == ("info@falconinformatics.com", "cs@falconinformatics.com")
    assert _about.COMPANY_COPYRIGHT == "© Falcon Informatics. All rights reserved."


def test_authors_exactly_as_supplied() -> None:
    assert _about.AUTHORS == (
        "Zabiullah Khan",
        "Syeda Zoya",
        "Juveria Talha",
        "Insiya Maryam",
        "Raju Kumar Allam",
        "Sasi Kumar A",
    )


def test_licence_text_is_complete_gpl3() -> None:
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert text.lstrip().startswith("GNU GENERAL PUBLIC LICENSE")
    assert "Version 3, 29 June 2007" in text
    assert "END OF TERMS AND CONDITIONS" in text
    assert "How to Apply These Terms to Your New Programs" in text
    assert len(text.splitlines()) == 674
    assert "MIT License" not in text


def test_licence_declared_consistently() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["license"] == "GPL-3.0-only" == _about.LICENSE_SPDX
    assert project["license-files"] == ["LICENSE"]
    assert [a["name"] for a in project["authors"]] == list(_about.AUTHORS)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "GNU General Public License v3.0 (GPL-3.0-only)" in readme
    assert "MIT" not in readme
    # README opening (also the top of the PyPI description), matching the PyPI summary.
    assert "<strong>Make Data Trustworthy. Make Data Reliable.</strong>" in readme
    assert (
        "Exploratory Data Analysis, Data Quality Assessment, Controlled Data Cleaning, "
        "Validation &amp; Reporting"
    ) in readme
    assert "Make Data Trustworthy. Make Data Reliable." in project["description"]
    assert _about.LICENSE_NAME == "GNU General Public License v3.0 (GPL-3.0)"
    assert _about.LICENSE_DESCRIPTION == (
        "Baba is free software released under the GNU General Public License v3.0 (GPL-3.0). "
        "See the LICENSE file for the complete licence terms."
    )


def test_licence_file_is_found() -> None:
    path = _about.license_file()
    assert path is not None
    assert "GNU GENERAL PUBLIC LICENSE" in path.read_text(encoding="utf-8")


def test_company_logo_is_packaged_unchanged() -> None:
    assert _about.company_logo_available()
    packaged = resources.files("baba.assets").joinpath(_about.COMPANY_LOGO_PNG).read_bytes()
    assert packaged.startswith(b"\x89PNG")
    source = ROOT / "branding" / "source" / "falcon-informatics-logo.png"
    if source.exists():
        assert packaged == source.read_bytes()
