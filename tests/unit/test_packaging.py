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
    assert scripts["baba"] == "baba.gui.main:main"
    assert scripts["baba-gui"] == scripts["baba"]
    main_module = (ROOT / "src" / "baba" / "__main__.py").read_text(encoding="utf-8")
    assert "from baba.gui.main import main" in main_module  # python -m baba
    assert not (ROOT / "src" / "baba" / "gui" / "__main__.py").exists()  # removed in 0.6.2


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
