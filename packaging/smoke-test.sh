#!/bin/sh
# Check an installed linuxblaster-control package. Runs inside a fresh
# container, without a G6: `linuxblaster-control` must be on the PATH, so every
# package is tested through its real launcher.
set -eu

linuxblaster-control --help >/dev/null
echo "ok: command"

# Icon, AutoEq database, window and pyalsa (see linuxblaster_control/self_test.py).
linuxblaster-control --self-test

# The AppImage and the Nix build check the system files separately.
if [ "${SKIP_SYSTEM_FILES:-}" != 1 ]; then
    test -f /usr/share/applications/linuxblaster-control.desktop
    test -f /usr/share/icons/hicolor/scalable/apps/linuxblaster-control.svg
    test -f /usr/lib/udev/rules.d/70-linuxblaster-control.rules
    echo "ok: menu entry, icon, udev rule"
fi
