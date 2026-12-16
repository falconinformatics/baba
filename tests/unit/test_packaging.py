"""Packaging contract for 0.6.2: one install gives the library and the GUI."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from baba.exceptions import GUIDependencyError
from baba.gui import require_display

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    tomllib = pytest.importorskip("tomli")

ROOT = Path(__file__).resolve().parents[2]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]


def _names(requirements: list[str]) -> set[str]:
    return {re.split(r"[<>=!~;\[ ]", r, maxsplit=1)[0].lower() for r in requirements}


def test_default_install_includes_the_gui() -> None:
    runtime = _names(PROJECT["dependencies"])
    assert {"pandas", "numpy", "openpyxl", "matplotlib", "pyside6-essentials"} <= runtime
    # The full PySide6 meta-package would add Qt Addons, WebEngine and Pdf (unused).
    assert "pyside6" not in runtime
    # Skewness and kurtosis are computed with NumPy; SciPy is a test reference only.
    assert "scipy" not in runtime
    assert set(PROJECT.get("optional-dependencies", {})) == {"dev"}


def test_dev_tools_are_not_runtime_dependencies() -> None:
    runtime = _names(PROJECT["dependencies"])
    dev = _names(PROJECT["optional-dependencies"]["dev"])
    for tool in ("pytest", "pytest-qt", "pytest-cov", "ruff", "mypy", "pandas-stubs", "build"):
        assert tool in dev and tool not in runtime


def test_gui_commands_share_one_entry_point() -> None:
    scripts = PROJECT["scripts"]
    # One launcher only: the duplicate ``baba-gui`` alias (still in the v0.6.9 tag) was
    # removed in 0.8.9.
    assert scripts == {"baba": "baba.gui.main:main"}
    assert "gui-scripts" not in PROJECT
    main_module = (ROOT / "src" / "baba" / "__main__.py").read_text(encoding="utf-8")
    assert "from baba.gui.main import main" in main_module  # python -m baba
    assert not (ROOT / "src" / "baba" / "gui" / "__main__.py").exists()  # removed in 0.6.2


def test_no_packaging_file_declares_a_second_launcher() -> None:
    # Launchers come from [project.scripts]/[project.gui-scripts] or, in legacy setups, from
    # entry points in setup.py/setup.cfg. None of those may bring baba-gui back.
    assert set(PROJECT.get("scripts", {})) == {"baba"}
    assert not PROJECT.get("gui-scripts")
    assert "entry-points" not in PROJECT
    for legacy in ("setup.py", "setup.cfg"):
        assert not (ROOT / legacy).exists()
    assert "baba-gui" not in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_installed_metadata_creates_exactly_one_launcher() -> None:
    # What pip turns into Scripts/*.exe is the installed entry_points.txt, so check the
    # metadata of the installed Baba when it is this source tree's version.
    from importlib import metadata

    import baba

    try:
        dist = metadata.distribution("baba")
    except metadata.PackageNotFoundError:  # pragma: no cover - source checkout only
        pytest.skip("Baba is not installed")
    if dist.version != baba.__version__:
        pytest.skip(f"installed Baba {dist.version} is not this checkout ({baba.__version__})")
    launchers = {
        (ep.group, ep.name)
        for ep in dist.entry_points
        if ep.group in ("console_scripts", "gui_scripts")
    }
    assert launchers == {("console_scripts", "baba")}


@pytest.mark.skipif(sys.platform.startswith(("win", "darwin")), reason="X11/Wayland only")
def test_missing_display_gives_an_actionable_error(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("DISPLAY", "WAYLAND_DISPLAY", "QT_QPA_PLATFORM"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(GUIDependencyError, match="graphical display"):
        require_display()
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    require_display()  # an explicit Qt platform overrides the check


def test_display_check_passes_with_a_display(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    monkeypatch.setenv("DISPLAY", ":0")
    require_display()
