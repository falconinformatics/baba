"""Release consistency for 0.6.9: metadata, minimum versions, CI matrix, workflows, docs."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest
from packaging.version import Version

from baba import __version__

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    tomllib = pytest.importorskip("tomli")

ROOT = Path(__file__).resolve().parents[2]
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
PROJECT = PYPROJECT["project"]
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
PUBLISH = (ROOT / ".github" / "workflows" / "publish.yml").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def _minimum(requirement_name: str) -> str:
    for requirement in PROJECT["dependencies"]:
        match = re.match(rf"{re.escape(requirement_name)}>=([\d.]+)", requirement, re.IGNORECASE)
        if match:
            return match.group(1)
    raise AssertionError(requirement_name)


def test_required_minimum_versions() -> None:
    assert _minimum("pandas") == "2.2"
    assert _minimum("matplotlib") == "3.8.1"


def test_minimum_constraints_file_matches_declared_minimums() -> None:
    pins: dict[str, str] = {}
    for raw in (ROOT / "ci" / "constraints-min.txt").read_text(encoding="utf-8").splitlines():
        line = raw.split("#")[0].strip()
        if line:
            name, version = line.split("==")
            pins[name.lower()] = version
    assert set(pins) == {"pandas", "numpy", "openpyxl", "matplotlib", "pyside6-essentials"}
    for name, version in pins.items():
        declared = _minimum(name)
        # the pin is the declared minimum (pip treats 2.2 and 2.2.0 as the same version)
        assert Version(version) == Version(declared), (name, version, declared)
    assert "constraints-min.txt" in CI


def test_description_and_license_metadata() -> None:
    # The short PyPI summary is exactly the tagline (0.8.9); the descriptive line follows it
    # at the top of the README, which is the PyPI project description.
    assert PROJECT["description"] == (
        "Make Data Trustworthy. Make Data Reliable. Exploratory Data Analysis, Data Quality "
        "Assessment, Controlled Data Cleaning, Validation & Reporting"
    )
    assert PROJECT["license"] == "GPL-3.0-only"
    assert PROJECT["readme"] == "README.md"
    assert {a["name"] for a in PROJECT["authors"]} == {
        "Zabiullah Khan",
        "Syeda Zoya",
        "Juveria Talha",
        "Insiya Maryam",
        "Raju Kumar Allam",
        "Sasi Kumar A",
    }
    assert PROJECT["maintainers"][0]["email"] == "info@falconinformatics.com"
    assert PROJECT["urls"]["Repository"] == "https://github.com/falconinformatics/baba"
    assert "SECURITY.md" in (ROOT / "MANIFEST.in").read_text(encoding="utf-8")


def test_platform_classifiers_describe_what_is_tested() -> None:
    classifiers = PROJECT["classifiers"]
    assert "Operating System :: OS Independent" not in classifiers
    assert "Operating System :: Microsoft :: Windows" in classifiers
    assert "Operating System :: POSIX :: Linux" in classifiers
    assert not [c for c in classifiers if "MacOS" in c or "32" in c]
    assert "ubuntu-latest, windows-latest" in CI  # the two platforms listed above


def test_every_python_classifier_is_in_the_ci_matrix() -> None:
    declared = {
        c.rsplit(" :: ", 1)[1]
        for c in PROJECT["classifiers"]
        if re.fullmatch(r"Programming Language :: Python :: 3\.\d+", c)
    }
    match = re.search(r"python-version: \[([^\]]+)\]", CI)
    assert match
    matrix = {v.strip().strip('"') for v in match.group(1).split(",")}
    assert declared <= matrix, declared - matrix
    assert PROJECT["requires-python"] == ">=3.10"
    # no version is advertised beyond what CI runs
    assert not {"3.15", "3.16"} & declared


def test_ci_runs_a_minimum_dependency_job_and_the_version_command() -> None:
    assert "minimum-dependencies:" in CI
    assert "--version" in CI
    assert "twine check --strict" in CI


def test_publish_workflow_is_tag_driven_and_has_no_stale_recovery_path() -> None:
    assert re.search(r"on:\s*\n\s*push:\s*\n\s*tags:\s*\n\s*- \"v\*\"", PUBLISH)
    assert "workflow_dispatch" not in PUBLISH
    assert "v0.6.1" not in PUBLISH and "1a9afda" not in PUBLISH
    assert "does not match the package version" in PUBLISH  # tag == version check kept
    assert "twine check --strict" in PUBLISH
    assert PUBLISH.count("pypa/gh-action-pypi-publish@") == 1


def test_security_policy_exists_and_makes_no_certification_claims() -> None:
    text = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    for needed in ("Supported versions", "Reporting a vulnerability", "info@falconinformatics.com"):
        assert needed in text
    lowered = text.lower()
    for claim in ("iso 27001", "soc 2", "soc2", "certified", "compliant", "hipaa", "gdpr"):
        assert claim not in lowered, claim
    assert f"| {__version__} (latest) |" in text


def test_version_is_consistent_everywhere() -> None:
    assert __version__ == "0.9.15"
    assert re.search(rf"^## {re.escape(__version__)}\b", CHANGELOG, re.MULTILINE)
    first = re.search(r"^## (\S+)", CHANGELOG, re.MULTILINE)
    assert first and first.group(1) == __version__  # newest entry on top
    for older in ("0.9.1", "0.8.91", "0.8.9", "0.6.9", "0.6.2", "0.6.1"):  # history is kept
        assert re.search(rf"^## {re.escape(older)}\b", CHANGELOG, re.MULTILINE)


def test_development_guide_describes_tag_publishing() -> None:
    text = (ROOT / "docs" / "DEVELOPMENT.md").read_text(encoding="utf-8")
    assert "CI never publishes" not in text and "twine upload" not in text
    assert "publish.yml" in text


def test_readme_names_the_real_requirements() -> None:
    assert re.search(r"\| pandas \| 2\.2 \|", README)
    assert re.search(r"\| Matplotlib \| 3\.8\.1 \|", README)


_RAW_PREFIX = "https://raw.githubusercontent.com/falconinformatics/baba/main/"


def test_every_readme_image_hosted_on_github_exists_in_the_repository() -> None:
    """README images use absolute URLs (PyPI cannot resolve relative ones); the files must exist."""
    sources = re.findall(r'<img[^>]+src="([^"]+)"', README)
    hosted = [s for s in sources if s.startswith(_RAW_PREFIX)]
    assert any("docs/images/" in s for s in hosted), "the GUI screenshots are in the README"
    for source in hosted:
        path = ROOT / source.removeprefix(_RAW_PREFIX)
        assert path.is_file(), f"README image missing from the repository: {path}"
        assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"), path
    for source in sources:
        assert source.startswith("https://"), source


def test_every_readme_image_has_alt_text() -> None:
    for tag in re.findall(r"<img[^>]*>", README):
        assert re.search(r'alt="[^"]{3,}"', tag), tag


def test_screenshots_are_a_consistent_size() -> None:
    import struct

    sizes = set()
    for path in (ROOT / "docs" / "images").glob("baba-*.png"):
        width, height = struct.unpack(">II", path.read_bytes()[16:24])
        sizes.add((width, height))
        assert path.stat().st_size < 400_000, f"{path.name} is larger than needed"
    assert len(sizes) == 1, sizes


def test_publishing_waits_for_the_tests_on_the_tagged_commit() -> None:
    jobs = dict(re.findall(r"^  (\w+):\n((?:(?:    .*)?\n)+)", PUBLISH.split("\njobs:\n")[1], re.M))
    assert set(jobs) == {"build", "test", "publish"}
    assert "needs: [build, test]" in jobs["publish"]
    for command in ("ruff check", "mypy", "pytest"):
        assert command in jobs["test"], command
    assert "ref: refs/tags/${{ github.ref_name }}" in jobs["test"]
