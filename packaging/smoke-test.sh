#!/bin/sh
# Check an installed linuxblaster-control package. Runs inside a fresh
# container, without a G6: it only checks that everything is in place and
# that the window can be built.
#   smoke-test.sh [python]    # python: the interpreter the app uses (default python3)
set -eu
python=${1:-python3}

linuxblaster-control --help >/dev/null
echo "ok: command"

QT_QPA_PLATFORM=offscreen "$python" - <<'PYEOF'
from PySide6.QtWidgets import QApplication
app = QApplication([])
from linuxblaster_control.ui.icon import app_icon
assert not app_icon().pixmap(32, 32).isNull(), "the SVG icon can't be drawn (Qt SVG plugin missing?)"
from linuxblaster_control.autoeq.database import load_bundled
assert len(load_bundled().entries) > 8000, "bundled AutoEq database missing"
from linuxblaster_control.ui.app import build
window, device, mixer = build()  # builds everything, starts nothing
print("ok: window, icon, AutoEq database")
try:
    from pyalsa import alsahcontrol, alsamixer  # noqa: F401  (what the app imports)
    print("ok: pyalsa")
except ImportError:
    print("MISSING: pyalsa (mixer controls will be unavailable)")
    raise SystemExit(1)
PYEOF

if [ "${SKIP_SYSTEM_FILES:-}" != 1 ]; then
    test -f /usr/share/applications/linuxblaster-control.desktop
    test -f /usr/share/icons/hicolor/scalable/apps/linuxblaster-control.svg
    test -f /usr/lib/udev/rules.d/70-linuxblaster-control.rules
    echo "ok: menu entry, icon, udev rule"
fi
