"""Optional PySide6 desktop GUI for BABA.

Install with ``pip install "baba[gui]"`` and start with ``baba-gui`` or
``python -m baba.gui``. Every page calls the shared :class:`baba.BABA`
engine; the GUI contains presentation code only.
"""

from __future__ import annotations

from baba.exceptions import GUIDependencyError


def require_gui() -> None:
    """Raise :class:`GUIDependencyError` with install instructions if PySide6 is missing."""
    try:
        import PySide6  # noqa: F401, PLC0415  (optional dependency probe)
    except ImportError as exc:
        raise GUIDependencyError(
            'The BABA desktop GUI needs PySide6. Install it with:  pip install "baba[gui]"'
        ) from exc


def launch() -> int:
    """Start the GUI and block until the window is closed."""
    from baba.gui.main import main  # noqa: PLC0415  (Qt loaded only on launch)

    return main()


__all__ = ["launch", "require_gui"]
