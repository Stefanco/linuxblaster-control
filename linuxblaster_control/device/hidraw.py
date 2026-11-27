"""Find and talk to the G6's HID control interface through hidraw.

Verified from the device's report descriptor: one 64-byte input report and
one 64-byte output report, without a report ID. hidraw therefore expects a
leading 0x00 on writes and returns plain 64-byte reports on reads.
"""

import logging
import os
import select
from pathlib import Path

log = logging.getLogger(__name__)

G6_HID_ID = "0003:0000041E:00003256"
# The G6 has two HID interfaces. Only interface 4 is the control interface.
# The interface number isn't in the uevent, but HID_PHYS ends in /inputN.
CONTROL_PHYS_SUFFIX = "/input4"
REPORT_SIZE = 64
NO_REPORT_ID = b"\x00"

SYSFS_HIDRAW = Path("/sys/class/hidraw")
DEV = Path("/dev")


def find_control_node(sysfs_root: Path = SYSFS_HIDRAW, dev_root: Path = DEV) -> Path | None:
    """Path of the G6 control node (e.g. /dev/hidraw2), or None if absent."""
    if not sysfs_root.is_dir():
        return None
    for entry in sorted(sysfs_root.iterdir()):
        uevent = _read_uevent(entry / "device" / "uevent")
        is_g6 = uevent.get("HID_ID", "").upper() == G6_HID_ID
        is_control = uevent.get("HID_PHYS", "").endswith(CONTROL_PHYS_SUFFIX)
        if is_g6 and is_control:
            return dev_root / entry.name
    return None


def _read_uevent(path: Path) -> dict[str, str]:
    try:
        text = path.read_text()
    except OSError:
        return {}
    fields = {}
    for line in text.splitlines():
        key, _, value = line.partition("=")
        fields[key] = value
    return fields


class HidrawDevice:
    """A hidraw file descriptor that sends and receives 64-byte reports."""

    def __init__(self, fd: int):
        self.fd = fd

    @classmethod
    def open(cls, path: Path) -> "HidrawDevice":
        """Open read/write. Raises PermissionError without the udev rule."""
        return cls(os.open(path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC))

    def write_report(self, payload: bytes) -> None:
        """Send one output report, zero-padded to 64 bytes.

        Output reports go out as USB control transfers, so this can block for
        up to the USB timeout (about 5 s) even with O_NONBLOCK. If the device
        was unplugged or stalls it raises OSError (ENODEV, EPIPE, ETIMEDOUT).
        The future device worker must handle both.
        """
        if len(payload) > REPORT_SIZE:
            raise ValueError(f"report payload is {len(payload)} bytes, max {REPORT_SIZE}")
        padded = payload + bytes(REPORT_SIZE - len(payload))
        log.debug("sent %s", _hex(payload))  # shown with --debug
        written = os.write(self.fd, NO_REPORT_ID + padded)
        if written < REPORT_SIZE + 1:
            raise OSError(f"short write: {written} of {REPORT_SIZE + 1} bytes")

    def read_report(self, timeout: float) -> bytes | None:
        """Next report, or None if nothing arrives within `timeout` seconds.

        If the device is unplugged, poll reports the fd as ready and
        os.read raises OSError (EIO or ENODEV); the device worker must treat
        that as "device gone". A read may in principle return fewer than 64
        bytes, so callers must not assume the length.
        """
        # poll, not select: select breaks for fd numbers >= 1024, which a
        # long-running GUI process can reach. poll takes milliseconds.
        poller = select.poll()
        poller.register(self.fd, select.POLLIN)
        if not poller.poll(timeout * 1000):
            return None
        report = os.read(self.fd, REPORT_SIZE)
        log.debug("received %s", _hex(report))
        return report

    def close(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1

    def __enter__(self) -> "HidrawDevice":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()


def _hex(report: bytes) -> str:
    """A report as hex for the debug log, without the zero padding.

    A frame is 5a CMD LEN PAYLOAD, so its length is known; anything else is
    shown with only trailing zeros removed.
    """
    if len(report) >= 3 and report[0] == 0x5A:
        report = report[: 3 + report[2]]
    else:
        report = report.rstrip(b"\x00")
    return report.hex(" ")
