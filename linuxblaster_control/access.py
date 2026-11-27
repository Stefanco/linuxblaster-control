"""Give the logged-in user access to the G6 (spec §8.4).

The udev rule grants access to the active local session ("uaccess"). It is
installed with ONE pkexec call running a constant shell script: nothing in
it comes from the user, the environment or a file, and the temporary file is
created next to the rule (not in /tmp, where another user could swap it).
Only the G6's hidraw nodes are re-triggered.
"""

import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path

RULE_NAME = "70-linuxblaster-control.rules"
RULE_TEXT = (
    "# Give the logged-in local user access to the Sound BlasterX G6 HID control interface.\n"
    'SUBSYSTEM=="hidraw", ATTRS{idVendor}=="041e", ATTRS{idProduct}=="3256", TAG+="uaccess"\n'
)
# Packages install the rule to /usr/lib; the button installs to /etc.
RULE_DIRS = (Path("/etc/udev/rules.d"), Path("/usr/lib/udev/rules.d"))
G6_HID_ID = "0003:0000041E:00003256"
TIMEOUT = 300  # seconds; the password dialog waits for the user

_RULE_LINES = " ".join(shlex.quote(line) for line in RULE_TEXT.splitlines())

# No `set -e`: pkexec itself uses exit 126 (cancelled) and 127 (not authorised),
# so a failing command must exit with our own code 3 instead.
INSTALL_SCRIPT = f"""set -u
dir=/etc/udev/rules.d
mkdir -p "$dir" || exit 3
tmp=$(mktemp "$dir/.{RULE_NAME}.XXXXXX") || exit 3
trap 'rm -f "$tmp"' EXIT  # after a failure, leave nothing half-done behind
printf '%s\\n' {_RULE_LINES} > "$tmp" || exit 3
chmod 644 "$tmp" || exit 3
mv -f "$tmp" "$dir/{RULE_NAME}" || exit 3
/usr/bin/udevadm control --reload || exit 3
for node in /sys/class/hidraw/hidraw*; do
    if grep -qix 'HID_ID={G6_HID_ID}' "$node/device/uevent" 2>/dev/null; then
        /usr/bin/udevadm trigger --action=change "$node" || exit 3
    fi
done
/usr/bin/udevadm settle || exit 3
"""


@dataclass(frozen=True)
class InstallResult:
    ok: bool
    message: str


def rule_installed(dirs=RULE_DIRS) -> bool:
    return any((Path(directory) / RULE_NAME).is_file() for directory in dirs)


def install_command() -> list[str]:
    return ["/usr/bin/pkexec", "/bin/sh", "-c", INSTALL_SCRIPT]


def install_rule(run=subprocess.run) -> InstallResult:
    """Install the rule (asks for the password). Blocking: run it in the background."""
    try:
        completed = run(install_command(), capture_output=True, text=True, timeout=TIMEOUT)
    except FileNotFoundError:
        return InstallResult(False, "pkexec is not installed, so the rule can't be installed from the app. See the README.")
    except (subprocess.TimeoutExpired, PermissionError):  # the root child can't be killed on timeout
        return InstallResult(False, "No answer to the password dialog in time.")
    if completed.returncode == 0:
        return InstallResult(True, "Access allowed. If the G6 still isn't found, unplug it and plug it back in.")
    if completed.returncode == 126:
        return InstallResult(False, "Cancelled.")
    if completed.returncode == 127:
        return InstallResult(False, "Not authorised (or the password dialog could not be shown).")
    detail = (completed.stderr or "").strip().splitlines()[-1:] or ["no details"]
    return InstallResult(False, f"Installing the rule failed (exit {completed.returncode}): {detail[0]}")
