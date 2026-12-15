"""Console entry point for the desktop GUI.

The ``baba`` and ``baba-gui`` commands and ``python -m baba`` all call :func:`main`.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    from baba._version import __version__

    parser = argparse.ArgumentParser(prog="baba", description="Baba desktop GUI")
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
        help="print the Baba version and exit (does not start the GUI)",
    )
    parser.add_argument("file", nargs="?", help="CSV or XLSX file to open on start-up")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="start the GUI, verify it initialises, and exit (used by installation checks)",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    from baba.exceptions import GUIDependencyError
    from baba.gui import require_display, require_gui

    try:
        require_display()
        require_gui()
    except GUIDependencyError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from baba.gui.window import MainWindow, apply_style

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Baba")
    app.setOrganizationName("Falcon Informatics")
    apply_style(app)  # type: ignore[arg-type]
    window = MainWindow()
    window.show()
    if args.file:
        window.open_path(args.file)
    if args.smoke_test:
        pages = window.page_names()
        QTimer.singleShot(300, app.quit)
        code = app.exec()
        print(f"Baba GUI smoke test OK: {len(pages)} pages ({', '.join(pages)})")
        return int(code)
    return int(app.exec())


if __name__ == "__main__":
    sys.exit(main())
