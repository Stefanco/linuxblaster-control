"""`linuxblaster-control --self-test`: check that an installed copy is complete.

The package build scripts run this in a fresh container, so it must work
without a G6. It never opens the device or the mixer, never starts the worker
and never takes the single-instance lock: it only builds things and looks.
"""

import os
import sys

MIN_AUTOEQ_ENTRIES = 8000  # the bundled database has about 10000


def check_icon() -> str:
    from linuxblaster_control.ui.icon import app_icon

    assert not app_icon().pixmap(32, 32).isNull(), "the SVG icon can't be drawn (Qt SVG plugin missing?)"
    return "SVG icon"


def check_autoeq_database() -> str:
    from linuxblaster_control.autoeq.database import load_bundled

    count = len(load_bundled().entries)
    assert count > MIN_AUTOEQ_ENTRIES, f"bundled AutoEq database missing or short ({count} entries)"
    return f"AutoEq database ({count} entries)"


def check_window() -> str:
    from linuxblaster_control.ui.app import build

    # build() only creates the window and the bridges; nothing is started,
    # so neither the hidraw device nor ALSA is opened.
    window, _device, _mixer = build()
    window.deleteLater()
    return "window builds"


def check_pyalsa() -> str:
    from pyalsa import alsahcontrol, alsamixer  # noqa: F401  (just the import, as in the app)

    return "pyalsa imports"


def _checks():
    # Looked up by name when called, so tests can replace one.
    return [check_icon, check_autoeq_database, check_window, check_pyalsa]


def run() -> int:
    """Print one line per check; 0 if all passed, else 1."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no display needed
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([sys.argv[0]])  # noqa: F841  (must stay alive)
    failed = False
    for check in _checks():
        try:
            print(f"ok: {check()}")
        except Exception as error:  # report every problem, not just the first
            print(f"FAILED: {error}")
            failed = True
    return 1 if failed else 0
