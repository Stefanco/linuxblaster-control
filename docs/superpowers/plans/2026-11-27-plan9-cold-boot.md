# Plan 9: Cold Boot (USB 1.1 Fallback) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tell the user when the G6 started in its USB 1.1 fallback mode (the cause of "no sound after boot until replugging"), and document the opt-in fix: load `snd-usb-audio` from the initramfs.

**Architecture:** A Qt-free check reads the G6's USB speed from sysfs. A small UI object watches connection changes and shows one message per connection through the existing message path (status bar, tray balloon while hidden). README and spec get the fix; nothing is installed automatically (spec §9.2: opt-in).

**Tech Stack:** Python 3.11+, PySide6, pytest.

**Evidence:** `docs/evidence/coldboot-2026-11-27.md`. The G6 falls back to USB 1.1 (full speed, bcdUSB 1.10, other serial) when no audio driver talks to it within ~3.5 s; with `snd_usb_audio` in the initramfs it stays USB 2.0. Only the mkinitcpio variant was tested; dracut and initramfs-tools instructions are marked untested.

---

### Task 1: Detect the fallback mode

**Files:** Create `linuxblaster_control/device/usb_mode.py`; Test `tests/device/test_usb_mode.py`

- [ ] **Step 1: Failing tests**

```python
from linuxblaster_control.device.usb_mode import g6_in_fallback_mode


def usb_device(root, name, vendor, product, speed):
    device = root / name
    device.mkdir()
    (device / "idVendor").write_text(vendor + "\n")
    (device / "idProduct").write_text(product + "\n")
    (device / "speed").write_text(speed + "\n")


def test_full_speed_g6_is_the_fallback_mode(tmp_path):
    usb_device(tmp_path, "5-1", "05e3", "0608", "480")
    usb_device(tmp_path, "5-1.1", "041e", "3256", "12")
    assert g6_in_fallback_mode(tmp_path)


def test_high_speed_g6_is_normal(tmp_path):
    usb_device(tmp_path, "5-1.1", "041e", "3256", "480")
    assert not g6_in_fallback_mode(tmp_path)


def test_no_g6_or_no_sysfs(tmp_path):
    (tmp_path / "5-1:1.0").mkdir()  # interfaces have no idVendor
    assert not g6_in_fallback_mode(tmp_path)
    assert not g6_in_fallback_mode(tmp_path / "missing")
```

- [ ] **Step 2:** `.venv/bin/pytest tests/device/test_usb_mode.py -v` → FAIL (ImportError)

- [ ] **Step 3: Implement**

```python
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
```

- [ ] **Step 4:** tests pass. **Step 5:** commit `feat(device): detect the G6's USB 1.1 fallback mode`.

---

### Task 2: Warn once per connection

**Files:** Create `linuxblaster_control/ui/usb_warning.py`; Modify `linuxblaster_control/ui/app.py`; Test `tests/ui/test_usb_warning.py`

- [ ] **Step 1: Failing tests**

```python
from linuxblaster_control.device.state import Connection
from linuxblaster_control.ui.usb_warning import FALLBACK_NOTE, UsbFallbackWarning


def make(in_fallback):
    shown = []
    return UsbFallbackWarning(shown.append, check=lambda: in_fallback), shown


def test_warns_once_per_connection_in_fallback_mode():
    warning, shown = make(True)
    warning.on_connection(Connection.CONNECTED)
    warning.on_connection(Connection.CONNECTED)
    assert shown == [[FALLBACK_NOTE]]
    warning.on_connection(Connection.NOT_FOUND)  # unplugged …
    warning.on_connection(Connection.CONNECTED)  # … and back, still in fallback mode
    assert len(shown) == 2


def test_quiet_in_normal_mode_or_without_connection():
    warning, shown = make(False)
    warning.on_connection(Connection.CONNECTED)
    warning, shown_too = make(True)
    warning.on_connection(Connection.NOT_ANSWERING)
    assert shown == [] and shown_too == []
```

- [ ] **Step 2:** run → FAIL (ImportError)

- [ ] **Step 3: Implement**

`linuxblaster_control/ui/usb_warning.py`:

```python
"""Tell the user when the G6 came up in its USB 1.1 fallback mode."""

import logging
from collections.abc import Callable

from linuxblaster_control.device.state import Connection
from linuxblaster_control.device.usb_mode import g6_in_fallback_mode

log = logging.getLogger(__name__)

FALLBACK_NOTE = (
    "The G6 started in its USB 1.1 fallback mode, so there may be no sound. "
    "Unplug it and plug it back in; for a permanent fix see the README, "
    "“No sound after boot”."
)


class UsbFallbackWarning:
    def __init__(self, show_messages: Callable[[list[str]], None], check=g6_in_fallback_mode):
        self._show_messages = show_messages
        self._check = check
        self._warned = False  # for the current connection

    def on_connection(self, connection: Connection) -> None:
        if connection is not Connection.CONNECTED:
            self._warned = False
            return
        if not self._warned and self._check():
            self._warned = True
            log.warning("G6 is in its USB 1.1 fallback mode")
            self._show_messages([FALLBACK_NOTE])
```

In `ui/app.py` `main()`, after `show_messages = _message_shower(window, tray)`:

```python
    usb_warning = UsbFallbackWarning(show_messages)
    device.connection_changed.connect(usb_warning.on_connection)
```

and import `UsbFallbackWarning`. (`usb_warning` lives as long as `main()`, like `startup`.)

- [ ] **Step 4:** `.venv/bin/pytest -q` → all pass. **Step 5:** commit `feat(ui): warn when the G6 is in its USB 1.1 fallback mode`.

---

### Task 3: README and spec

- [ ] README: a section "No sound after boot until replugging" (cause in two sentences; check with `cat /sys/bus/usb/devices/*/speed` … simpler: `lsusb -t` or the app's message; the fix for mkinitcpio (tested), dracut and initramfs-tools (untested), each with undo). Not installed by the package.
- [ ] Spec §9.2: replace the "only built if the problem exists" plan with the result: reproduced, cause, fix is documentation plus the in-app warning; no udev helper, no reset (the `authorized` re-enumeration made it worse).
- [ ] Commit `docs: cold-boot fix in README and spec`.

---

## Done when

`.venv/bin/pytest` passes; the README explains the fix; the app warns in fallback mode (tested with fakes; live only if the fallback happens again).
