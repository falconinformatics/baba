"""PySide6 desktop GUI for Baba.

Installed with Baba itself (``pip install baba``) and started with ``baba``,
``python -m baba`` (or the older ``baba-gui`` command). Every page calls the shared
:class:`baba.BABA` engine; the GUI contains presentation code only. Nothing
here imports Qt until the GUI is launched.
"""

from __future__ import annotations

import os
import sys

from baba.exceptions import GUIDependencyError

_REINSTALL = "pip install --force-reinstall baba"


def require_gui() -> None:
    """Raise :class:`GUIDependencyError` with a fix if Qt cannot be loaded.

    PySide6 (from the ``PySide6-Essentials`` distribution) is a required
    dependency of Baba, so this only fails for a damaged or incomplete install.
    """
    try:
        from PySide6 import QtCore, QtGui, QtSvg, QtWidgets  # noqa: F401, PLC0415
    except ImportError as exc:
        hint = (
            " On Linux, also check that the Qt system libraries are installed "
            "(for example libEGL, libGL, libxkbcommon and fontconfig)."
            if sys.platform.startswith("linux")
            else ""
        )
        raise GUIDependencyError(
            "The Baba desktop GUI could not load Qt (PySide6): "
            f"{exc}. Repair the installation with:  {_REINSTALL}.{hint}"
        ) from exc


def require_display() -> None:
    """Raise :class:`GUIDependencyError` on Linux/BSD when no graphical display is available.

    Without this check Qt aborts the whole process when it cannot connect to a
    display. ``QT_QPA_PLATFORM`` (for example ``offscreen``) overrides the check.
    """
    if sys.platform.startswith(("win", "darwin")) or os.environ.get("QT_QPA_PLATFORM"):
        return
    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        return
    raise GUIDependencyError(
        "The Baba desktop GUI needs a graphical display, but neither DISPLAY nor "
        "WAYLAND_DISPLAY is set (for example on a server or over SSH without X forwarding). "
        "Run it from a desktop session, or use the Python library instead: "
        "from baba import BABA"
    )


def launch() -> int:
    """Start the GUI and block until the window is closed."""
    from baba.gui.main import main  # noqa: PLC0415  (Qt loaded only on launch)

    return main()


__all__ = ["launch", "require_display", "require_gui"]
