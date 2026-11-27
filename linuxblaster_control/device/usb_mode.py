"""Is the G6 in its USB 1.1 fallback mode?

If no audio driver talks to the G6 within about 3.5 s after the PC starts,
it drops off the bus and comes back as a USB 1.1 (full-speed) device with
another serial number. PipeWire then treats it as a new device at a very
low volume: no sound until it is replugged. Loading snd-usb-audio from the
initramfs prevents it. See docs/evidence/coldboot-2026-11-27.md.
"""

from pathlib import Path

SYSFS_USB = Path("/sys/bus/usb/devices")
G6_VENDOR, G6_PRODUCT = "041e", "3256"
FULL_SPEED = "12"  # Mbit/s; the normal mode is 480 (high speed)


def g6_in_fallback_mode(root: Path = SYSFS_USB) -> bool:
    try:
        devices = list(root.iterdir())
    except OSError:
        return False
    return any(_is_g6(device) and _read(device / "speed") == FULL_SPEED for device in devices)


def _is_g6(device: Path) -> bool:
    return _read(device / "idVendor") == G6_VENDOR and _read(device / "idProduct") == G6_PRODUCT


def _read(path: Path) -> str:
    try:
        return path.read_text().strip().lower()
    except OSError:
        return ""
