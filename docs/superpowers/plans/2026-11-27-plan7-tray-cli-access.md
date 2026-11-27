# Plan 7: Tray, Command Line, Single Instance and Access Setup — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the app pleasant to run every day: a tray icon (show/hide, SBX, EQ presets, quit), command-line flags (`--apply-last`, `--apply-profile`, `--tray`/`--minimized`, `--minimize-to-tray`, `--no-tray`, `--debug`), only one running copy (a second launch shows the first window), applying a profile at start-up (only what differs), and an "Allow access" button that installs the udev rule safely.

**Architecture:** Qt-free pieces: `cli.py` (options), `profiles/sync.py` (differences against the current state), `access.py` (rule text, constant install script, `pkexec` run and exit-code messages). Qt pieces: `ui/single_instance.py` (QLockFile + QLocalServer), `ui/tray.py`, `ui/startup.py`, small window changes, and `ui/app.py` wiring them together. Everything is testable offscreen with injected fakes; the real tray and `pkexec` are only used live.

**Tech Stack:** Python 3.11+, PySide6 6.12 (QtWidgets, QtNetwork), pytest + pytest-qt.

**Spec:** §5.6 (single instance), §8.1 (start-up profile), §8.2 (tray), §8.3 (CLI), §8.4 (access setup). **Facts:** the user's desktop (KDE Plasma, Wayland) has a system tray; offscreen tests don't. `pkexec` and `/usr/bin/udevadm` exist. The rule is already installed on this machine, so the button is only tested with fakes here.

**Changes from the spec, decided here:** the tray's "Lighting on/off" item is replaced by an "SBX" toggle and an "EQ preset" submenu (lighting is not verified; presets are what the user asked for). `--minimize-to-tray` is kept but documented as X11-only (minimise events are unreliable on Wayland).

---

## File structure

| File | Responsibility |
|---|---|
| `linuxblaster_control/cli.py` | Parse the command line into `Options` |
| `linuxblaster_control/profiles/profile.py` | (modify) make `current_value` public |
| `linuxblaster_control/profiles/sync.py` | Device and mixer differences for a start-up profile |
| `linuxblaster_control/access.py` | Rule text, install script, `pkexec` run, messages |
| `linuxblaster_control/ui/startup.py` | Apply the start-up profile once the G6 and the mixer are known |
| `linuxblaster_control/ui/single_instance.py` | One running copy; a second launch asks the first to show |
| `linuxblaster_control/ui/icon.svg`, `ui/icon.py` | The app icon |
| `linuxblaster_control/ui/tray.py` | Tray icon and menu; start it when the tray is ready |
| `linuxblaster_control/ui/window.py` | (modify) hide on close, minimise to tray, Allow access button |
| `linuxblaster_control/ui/app.py` | (modify) wire options, instance, tray, start-up profile |
| `pyproject.toml` | (modify) ship `ui/icon.svg`; console script `linuxblaster-control` |

---

### Task 1: Command-line options

**Files:**
- Create: `linuxblaster_control/cli.py`
- Test: `tests/test_cli.py`

- [ ] **Step 1: Write the failing tests**

`tests/test_cli.py`:

```python
from pathlib import Path

import pytest

from linuxblaster_control.cli import Options, parse_args

NO_LAST = lambda: None  # noqa: E731


def test_defaults():
    assert parse_args([], last_profile=NO_LAST, environ={}) == Options(
        apply_profile=None, start_hidden=False, minimize_to_tray=False, tray=True, debug=False, notes=()
    )


def test_apply_last_uses_the_remembered_profile(tmp_path):
    remembered = tmp_path / "mine.json"
    options = parse_args(["--apply-last"], last_profile=lambda: remembered, environ={})
    assert options.apply_profile == remembered


def test_apply_last_without_a_remembered_profile_says_so():
    options = parse_args(["--apply-last"], last_profile=NO_LAST, environ={})
    assert options.apply_profile is None
    assert "no profile" in options.notes[0]


def test_apply_profile():
    options = parse_args(["--apply-profile", "x.json"], last_profile=NO_LAST, environ={})
    assert options.apply_profile == Path("x.json")


@pytest.mark.parametrize("flag", ["--tray", "--minimized"])
def test_start_hidden(flag):
    assert parse_args([flag], last_profile=NO_LAST, environ={}).start_hidden


def test_no_tray():
    options = parse_args(["--no-tray"], last_profile=NO_LAST, environ={})
    assert not options.tray


@pytest.mark.parametrize("argv", [["--tray", "--no-tray"], ["--apply-last", "--apply-profile", "x.json"]])
def test_contradicting_flags_are_refused(argv):
    with pytest.raises(SystemExit):
        parse_args(argv, last_profile=NO_LAST, environ={})


def test_debug_from_flag_or_environment():
    assert parse_args(["--debug"], last_profile=NO_LAST, environ={}).debug
    assert parse_args([], last_profile=NO_LAST, environ={"LINUXBLASTER_LOG": "debug"}).debug
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/test_cli.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/cli.py`:

```python
"""The command line.

    linuxblaster-control [--apply-last | --apply-profile FILE]
                         [--tray | --minimized] [--minimize-to-tray] [--no-tray] [--debug]
"""

import argparse
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from linuxblaster_control.profiles.paths import last_profile as remembered_profile


@dataclass(frozen=True)
class Options:
    apply_profile: Path | None  # applied once the G6 is connected (only what differs)
    start_hidden: bool  # start in the tray
    minimize_to_tray: bool  # minimising hides the window (X11 only)
    tray: bool  # show a tray icon
    debug: bool
    notes: tuple[str, ...]  # things to tell the user at start


def parse_args(
    argv: list[str],
    last_profile: Callable[[], Path | None] = remembered_profile,
    environ: Mapping[str, str] = os.environ,
) -> Options:
    parser = argparse.ArgumentParser(prog="linuxblaster-control", description="Control the Sound BlasterX G6.")
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument("--apply-last", action="store_true", help="apply the profile loaded or saved last")
    profile.add_argument("--apply-profile", type=Path, metavar="FILE", help="apply this profile")
    parser.add_argument("--tray", "--minimized", dest="start_hidden", action="store_true", help="start hidden in the tray")
    parser.add_argument("--minimize-to-tray", action="store_true", help="minimising hides the window in the tray (X11 only)")
    parser.add_argument("--no-tray", action="store_true", help="no tray icon; closing the window quits")
    parser.add_argument("--debug", action="store_true", help="detailed log, incl. device frames")
    args = parser.parse_args(argv)
    if args.no_tray and (args.start_hidden or args.minimize_to_tray):
        parser.error("--no-tray can't be combined with --tray, --minimized or --minimize-to-tray")

    notes = []
    apply_profile = args.apply_profile
    if args.apply_last:
        apply_profile = last_profile()
        if apply_profile is None:
            notes.append("--apply-last: no profile has been loaded or saved yet, nothing to apply.")

    return Options(
        apply_profile=apply_profile,
        start_hidden=args.start_hidden,
        minimize_to_tray=args.minimize_to_tray,
        tray=not args.no_tray,
        debug=args.debug or environ.get("LINUXBLASTER_LOG", "").lower() == "debug",
        notes=tuple(notes),
    )
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/test_cli.py -v`
Expected: 10 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/cli.py tests/test_cli.py
git commit -m "feat: command-line options"
```

---

### Task 2: Profile differences against the current state

**Files:**
- Modify: `linuxblaster_control/profiles/profile.py`
- Create: `linuxblaster_control/profiles/sync.py`
- Test: `tests/profiles/test_sync.py`

- [ ] **Step 1: Write the failing tests**

`tests/profiles/test_sync.py`:

```python
from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.profiles.profile import Profile
from linuxblaster_control.profiles.sync import device_changes, mixer_changes, scout_note
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import GlobalStatus


def state(scout=False):
    values = {key: 0.0 for key in FEATURES}
    values["surround_distance"] = 80.0
    return DeviceState(Connection.CONNECTED, values, GlobalStatus(sbx=True, scout=scout, noise_reduction=True), 0x02, 0x01)


def test_device_changes_only_list_what_differs():
    profile = Profile({"bass": 1.0, "eq_62hz": 0.0, "sbx": True, "dac_filter": 4, "capture_source": 1}, ())
    assert device_changes(profile, state()) == {"bass": 1.0, "dac_filter": 4}


def test_scout_is_never_a_device_change():
    assert device_changes(Profile({"scout": True}, ()), state()) == {}


def test_mixer_changes_only_list_what_differs():
    profile = Profile({"capture_source": 1, "record_mic_volume": -10.0, "bass": 1.0}, ())
    assert mixer_changes(profile, {"capture_source": 0, "record_mic_volume": -10.0}) == {"capture_source": 1}


def test_everything_is_written_while_the_reads_are_not_the_users_values():
    profile = Profile({"bass": 0.0, "sbx": True, "capture_source": 1}, ())
    sbx_off = state()
    sbx_off.status = GlobalStatus(sbx=False, scout=False, noise_reduction=True)
    assert device_changes(profile, sbx_off) == {"bass": 0.0, "sbx": True}
    assert device_changes(profile, state(scout=True)) == {"bass": 0.0, "sbx": True}


def test_scout_note():
    assert scout_note(Profile({"scout": True}, ()), state(scout=False))
    assert scout_note(Profile({"scout": False}, ()), state(scout=False)) is None
    assert scout_note(Profile({}, ()), state(scout=True)) is None
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/profiles/test_sync.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

In `linuxblaster_control/profiles/profile.py`, rename `_current_value` to `current_value` (it becomes public; update its single caller in `from_state`) and give it a docstring: `"""Our current value for one profile entry, or None if it isn't known."""`.

`linuxblaster_control/profiles/sync.py`:

```python
"""Bring the G6 to a profile by writing only what differs (used at start-up).

The device part (incl. SBX and the DAC filter) and the mixer part are
separate, because the mixer can appear later than the device or not at all.
Scout Mode can't be set by software; a difference only produces a note.
"""

from linuxblaster_control.device.state import DeviceState
from linuxblaster_control.profiles.format import BY_KEY, ENTRIES, Target
from linuxblaster_control.profiles.profile import Profile, current_value, differences
from linuxblaster_control.protocol.rules import user_values_readable


def device_changes(profile: Profile, state: DeviceState) -> dict:
    wanted = {key: value for key, value in profile.values.items() if _is_device(key)}
    if state.status is None or not user_values_readable(state.status):
        return wanted  # reads show 0 (SBX off) or the Scout preset: can't compare
    current = {}
    for entry in ENTRIES:
        if _is_device(entry.key):
            value = current_value(entry, state, {})
            if value is not None:
                current[entry.key] = value
    return differences(Profile(wanted, ()), Profile(current, ()))


def mixer_changes(profile: Profile, mixer_values: dict) -> dict:
    wanted = {key: value for key, value in profile.values.items() if BY_KEY[key].target is Target.MIXER}
    current = {key: value for key, value in mixer_values.items() if key in wanted}
    return differences(Profile(wanted, ()), Profile(current, ()))


def scout_note(profile: Profile, state: DeviceState) -> str | None:
    if "scout" not in profile.values or state.status is None or profile.values["scout"] == state.status.scout:
        return None
    wanted = "on" if profile.values["scout"] else "off"
    return f"The profile has Scout Mode {wanted}: press the Scout button on the G6 (it can't be set by software)."


def _is_device(key: str) -> bool:
    return key != "scout" and BY_KEY[key].target is not Target.MIXER
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/profiles -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/profiles tests/profiles/test_sync.py
git commit -m "feat(profiles): differences against the current state for start-up"
```

---

### Task 3: Apply the start-up profile

**Files:**
- Create: `linuxblaster_control/ui/startup.py`
- Test: `tests/ui/test_startup.py`

- [ ] **Step 1: Write the failing tests**

`tests/ui/test_startup.py`:

```python
from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.profiles.profile import Profile, save
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import GlobalStatus
from linuxblaster_control.ui.profile_actions import VOLUME_RANGES
from linuxblaster_control.ui.startup import StartupProfile

from tests.ui.test_panes import FakeController


def state(connection=Connection.CONNECTED):
    values = {key: 0.0 for key in FEATURES}
    values["surround_distance"] = 80.0
    return DeviceState(connection, values, GlobalStatus(sbx=True, scout=False, noise_reduction=True), 0x02, 0x01)


def make(tmp_path, values):
    path = tmp_path / "start.json"
    save(Profile(values, ()), path, VOLUME_RANGES)
    controller, messages = FakeController(), []
    return StartupProfile(path, controller, messages.extend), controller, messages


def test_applies_only_what_differs_once(tmp_path):
    startup, controller, messages = make(tmp_path, {"bass": 1.0, "eq_62hz": 0.0})
    startup.on_device_state(frozenset(FEATURES), state())
    startup.on_device_state(frozenset(FEATURES), state())
    assert controller.calls == [("apply_changes", {"bass": 1.0})]
    assert any("start.json" in message for message in messages)


def test_waits_for_the_connection(tmp_path):
    startup, controller, _ = make(tmp_path, {"bass": 1.0})
    startup.on_device_state(frozenset(FEATURES), state(Connection.NOT_FOUND))
    assert controller.calls == []


def test_mixer_part_when_the_mixer_appears(tmp_path):
    startup, controller, _ = make(tmp_path, {"capture_source": 1})
    startup.on_mixer_values(frozenset({"capture_source"}), {"capture_source": 0})
    assert controller.calls == [("apply_changes", {"capture_source": 1})]


def test_nothing_to_do_says_so(tmp_path):
    startup, controller, messages = make(tmp_path, {"bass": 0.0})
    startup.on_device_state(frozenset(FEATURES), state())
    assert controller.calls == []
    assert any("already matches" in message for message in messages)


def test_a_broken_file_is_reported(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("nope")
    controller, messages = FakeController(), []
    startup = StartupProfile(path, controller, messages.extend)
    startup.on_device_state(frozenset(FEATURES), state())
    assert controller.calls == [] and "broken.json" in messages[0]
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_startup.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/ui/startup.py`:

```python
"""Apply a profile given on the command line, once, writing only what differs.

The device part waits until the G6 is connected and its state is known; the
mixer part waits for the first mixer values. Each part runs once.
"""

from collections.abc import Callable
from pathlib import Path

from linuxblaster_control.device.state import Connection
from linuxblaster_control.profiles.profile import ProfileFileError, load
from linuxblaster_control.profiles.sync import device_changes, mixer_changes, scout_note
from linuxblaster_control.ui.profile_actions import VOLUME_RANGES


class StartupProfile:
    def __init__(self, path: Path, controller, show_messages: Callable[[list[str]], None]):
        self._name = Path(path).name
        self._controller = controller
        self._show_messages = show_messages
        self._device_done = self._mixer_done = False
        try:
            self._profile = load(path, VOLUME_RANGES)
        except ProfileFileError as error:
            self._profile = None
            show_messages([f"Start-up profile: {error}"])

    def on_device_state(self, keys, state) -> None:
        if self._profile is None or self._device_done:
            return
        if state.connection is not Connection.CONNECTED or state.status is None:
            return
        self._device_done = True
        changes = device_changes(self._profile, state)
        messages = [self._summary(changes)]
        note = scout_note(self._profile, state)
        if note:
            messages.append(note)
        if changes:
            self._controller.apply_changes(changes)
        self._show_messages(messages)

    def on_mixer_values(self, keys, values) -> None:
        if self._profile is None or self._mixer_done:
            return
        self._mixer_done = True
        changes = mixer_changes(self._profile, values)
        if changes:
            self._controller.apply_changes(changes)

    def _summary(self, changes: dict) -> str:
        if not changes:
            return f"The G6 already matches the start-up profile {self._name}."
        return f"Start-up profile {self._name}: {len(changes)} settings applied."
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/ui/test_startup.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/startup.py tests/ui/test_startup.py
git commit -m "feat(ui): apply a start-up profile once, only what differs"
```

---

### Task 4: Single instance

**Files:**
- Create: `linuxblaster_control/ui/single_instance.py`
- Test: `tests/ui/test_single_instance.py`

- [ ] **Step 1: Write the failing tests**

`tests/ui/test_single_instance.py`:

```python
import subprocess
import sys

from linuxblaster_control.ui.single_instance import SingleInstance

# tmp_path_factory.mktemp gives short paths: a local socket path must stay
# under 108 characters, which long test names in tmp_path can exceed.

LOCK_AND_DIE = """
import os, signal, sys
from PySide6.QtCore import QLockFile
lock = QLockFile(sys.argv[1])
assert lock.tryLock(100)
os.kill(os.getpid(), signal.SIGKILL)
"""


def test_only_one_copy_and_the_second_asks_the_first_to_show(qtbot, tmp_path_factory):
    runtime = tmp_path_factory.mktemp("si")
    first, second = SingleInstance(runtime), SingleInstance(runtime)
    assert first.acquire()
    assert not second.acquire()
    with qtbot.waitSignal(first.show_requested, timeout=3000):
        assert second.ask_running_instance_to_show()
    first.release()
    assert second.acquire()
    second.release()


def test_asking_without_a_running_copy_fails(qtbot, tmp_path_factory):
    assert not SingleInstance(tmp_path_factory.mktemp("si")).ask_running_instance_to_show()


def test_a_lock_left_by_a_killed_copy_is_taken_over(qtbot, tmp_path_factory):
    runtime = tmp_path_factory.mktemp("si")
    subprocess.run([sys.executable, "-c", LOCK_AND_DIE, str(runtime / "linuxblaster-control.lock")])
    instance = SingleInstance(runtime)
    assert instance.acquire()
    instance.release()
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_single_instance.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/ui/single_instance.py`:

```python
"""Only one running copy (spec §5.6).

hidraw gives every input report to every open file descriptor, so two
copies would read each other's answers. A lock file in $XDG_RUNTIME_DIR
decides who runs; a second launch connects to the first copy's local
socket, which asks it to show its window, and exits. Both files live in
the user's runtime directory, so other users and test runs don't collide.
"""

import os
import tempfile
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

TIMEOUT_MS = 1000


class SingleInstance(QObject):
    show_requested = Signal()

    def __init__(self, runtime_dir: Path | None = None):
        super().__init__()
        runtime = Path(runtime_dir or os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir())
        self._lock = QLockFile(str(runtime / "linuxblaster-control.lock"))
        self._lock.setStaleLockTime(0)  # never stale by age; Qt still takes over a lock whose process is gone
        self._name = str(runtime / "linuxblaster-control.sock")  # a full path: QLocalServer uses it as is
        self._server: QLocalServer | None = None

    def acquire(self) -> bool:
        """True if this is the only running copy (it then listens for others)."""
        if not self._lock.tryLock(100):
            return False
        QLocalServer.removeServer(self._name)  # a socket left behind by a crash
        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._on_connection)
        self._server.listen(self._name)
        return True

    def ask_running_instance_to_show(self) -> bool:
        socket = QLocalSocket()
        socket.connectToServer(self._name)
        if not socket.waitForConnected(TIMEOUT_MS):
            return False
        socket.write(b"show\n")
        socket.waitForBytesWritten(TIMEOUT_MS)
        socket.disconnectFromServer()
        return True

    def release(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None
        self._lock.unlock()

    def _on_connection(self) -> None:
        # Any connection means "another launch happened": show the window.
        while self._server is not None and self._server.hasPendingConnections():
            self._server.nextPendingConnection().deleteLater()
            self.show_requested.emit()
```

If `test_a_lock_left_by_a_killed_copy_is_taken_over` fails, Qt doesn't treat a dead process's lock as stale with stale time 0: remove the `setStaleLockTime(0)` line (Qt's default 30 s) and report it.

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/ui/test_single_instance.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/single_instance.py tests/ui/test_single_instance.py
git commit -m "feat(ui): only one running copy"
```

---

### Task 5: Icon and tray

**Files:**
- Create: `linuxblaster_control/ui/icon.svg`, `linuxblaster_control/ui/icon.py`, `linuxblaster_control/ui/tray.py`
- Modify: `pyproject.toml`
- Test: `tests/ui/test_tray.py`

- [ ] **Step 1: The icon**

`linuxblaster_control/ui/icon.svg` (teal rounded square with a white speaker and two sound waves):

```xml
<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">
  <rect x="2" y="2" width="60" height="60" rx="14" fill="#22c7c7"/>
  <path d="M14 26h8l10-8v28l-10-8h-8z" fill="#ffffff"/>
  <path d="M38 24c3 2 4 5 4 8s-1 6-4 8" fill="none" stroke="#ffffff" stroke-width="3.5" stroke-linecap="round"/>
  <path d="M44 18c5 4 7 9 7 14s-2 10-7 14" fill="none" stroke="#ffffff" stroke-width="3.5" stroke-linecap="round"/>
</svg>
```

`linuxblaster_control/ui/icon.py`:

```python
"""The app icon, shipped as ui/icon.svg."""

from importlib import resources

from PySide6.QtGui import QIcon


def app_icon() -> QIcon:
    with resources.as_file(resources.files("linuxblaster_control.ui") / "icon.svg") as path:
        return QIcon(str(path))
```

In `pyproject.toml`, add `"ui/icon.svg"` to the `linuxblaster_control` package-data list.

- [ ] **Step 2: Write the failing tests**

`tests/ui/test_tray.py`:

```python
from PySide6.QtWidgets import QSystemTrayIcon, QWidget

from linuxblaster_control.device.state import DeviceState
from linuxblaster_control.eq.presets import BUILT_IN, preset_changes
from linuxblaster_control.protocol.rules import GlobalStatus
from linuxblaster_control.ui.icon import app_icon
from linuxblaster_control.ui.tray import Tray, start_tray_when_ready

from tests.ui.test_panes import FakeController


class FakeWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.hide_on_close = False
        self.minimize_to_tray = False


def make(qtbot):
    window, controller = FakeWindow(), FakeController()
    qtbot.addWidget(window)
    no_user_presets = lambda: ([], [])  # noqa: E731  (don't read the real preset folder)
    return Tray(window, controller, app_icon(), load_presets=no_user_presets), window, controller


def test_icon_loads():
    assert not app_icon().isNull()


def test_menu(qtbot):
    tray, _, _ = make(qtbot)
    texts = [action.text() for action in tray.menu.actions() if not action.isSeparator()]
    assert texts == ["Show window", "SBX", "EQ preset", "Quit"]
    assert [action.text() for action in tray.presets_menu.actions()] == [p.name for p in BUILT_IN]


def test_left_click_toggles_the_window(qtbot):
    tray, window, _ = make(qtbot)
    tray.icon.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
    assert window.isVisible()
    tray.icon.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
    assert not window.isVisible()


def test_sbx_follows_the_device_and_switches_it(qtbot):
    tray, _, controller = make(qtbot)
    assert not tray.sbx_action.isEnabled()
    tray.show_state(frozenset({"status"}), DeviceState(status=GlobalStatus(sbx=True, scout=False, noise_reduction=False)))
    assert tray.sbx_action.isEnabled() and tray.sbx_action.isChecked()
    tray.sbx_action.trigger()  # unchecks
    assert controller.calls == [("set_sbx", False)]


def test_preset_from_the_tray(qtbot):
    tray, _, controller = make(qtbot)
    metal = next(action for action in tray.presets_menu.actions() if action.text() == "Metal")
    metal.trigger()
    assert controller.calls == [("apply_changes", preset_changes(next(p for p in BUILT_IN if p.name == "Metal")))]


def test_start_hidden_when_the_tray_is_ready(qtbot):
    tray, window, _ = make(qtbot)
    start_tray_when_ready(tray, window, start_hidden=True, minimize_to_tray=False, is_available=lambda: True)
    assert window.hide_on_close and not window.isVisible()


def test_without_a_tray_the_window_shows_after_the_timeout(qtbot):
    tray, window, _ = make(qtbot)
    start_tray_when_ready(tray, window, start_hidden=True, minimize_to_tray=False, is_available=lambda: False, timeout_ms=50, interval_ms=10)
    qtbot.waitUntil(window.isVisible, timeout=2000)
    assert not window.hide_on_close
```

- [ ] **Step 3: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_tray.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 4: Implement**

`linuxblaster_control/ui/tray.py`:

```python
"""The tray icon: show/hide the window, SBX, EQ presets, quit.

A left click shows or hides the window. With a tray, closing the window
only hides it (see MainWindow.hide_on_close).
"""

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from linuxblaster_control.eq.presets import BUILT_IN, load_user_presets, preset_changes

TRAY_WAIT_MS = 10_000  # at log-in the tray may appear a little after the app
TRAY_POLL_MS = 500


class Tray(QObject):
    def __init__(self, window, controller, icon, load_presets=load_user_presets):
        super().__init__()
        self._window = window
        self._controller = controller
        self._load_presets = load_presets
        self.icon = QSystemTrayIcon(icon)
        self.icon.setToolTip("Linuxblaster Control")
        self.menu = QMenu()
        self.show_action = self.menu.addAction("Show window")
        self.show_action.triggered.connect(self.toggle_window)
        self.sbx_action = self.menu.addAction("SBX")
        self.sbx_action.setCheckable(True)
        self.sbx_action.setEnabled(False)  # until the device has told us
        self.sbx_action.triggered.connect(lambda checked: controller.set_sbx(checked))
        self.presets_menu = self.menu.addMenu("EQ preset")
        self.menu.addSeparator()
        self.menu.addAction("Quit").triggered.connect(QApplication.quit)
        self.menu.aboutToShow.connect(self._refresh)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._on_activated)
        self._fill_presets()

    def show(self) -> None:
        self.icon.show()

    def toggle_window(self) -> None:
        if self._window.isVisible():
            self._window.hide()
        else:
            self._window.showNormal()
            self._window.raise_()
            self._window.activateWindow()

    def show_state(self, keys, state) -> None:
        if "status" in keys and state.status is not None:
            self.sbx_action.setEnabled(True)
            self.sbx_action.setChecked(state.status.sbx)  # setChecked doesn't emit triggered

    def _on_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_window()

    def _refresh(self) -> None:
        self.show_action.setText("Hide window" if self._window.isVisible() else "Show window")
        self._fill_presets()  # pick up presets saved since

    def _fill_presets(self) -> None:
        self.presets_menu.clear()
        user_presets, _ = self._load_presets()  # broken preset files are reported in the EQ panel
        for preset in [*BUILT_IN, *user_presets]:
            action = self.presets_menu.addAction(preset.name)
            # triggered passes `checked`; the default argument binds this preset
            action.triggered.connect(lambda _checked=False, preset=preset: self._apply_preset(preset))

    def _apply_preset(self, preset) -> None:
        self._controller.apply_changes(preset_changes(preset))


def start_tray_when_ready(
    tray: Tray,
    window,
    start_hidden: bool,
    minimize_to_tray: bool,
    is_available=QSystemTrayIcon.isSystemTrayAvailable,
    timeout_ms: int = TRAY_WAIT_MS,
    interval_ms: int = TRAY_POLL_MS,
) -> None:
    """Show the tray icon as soon as the desktop has a tray.

    Hidden start: wait up to timeout_ms for the tray; without one, show the
    window after all (otherwise the app would be unreachable).
    """
    if not start_hidden:
        window.show()
    waited = {"ms": 0}

    def attempt() -> bool:
        if is_available():
            tray.show()
            window.hide_on_close = True
            window.minimize_to_tray = minimize_to_tray
            return True
        return False

    if attempt():
        return
    timer = QTimer(tray)
    timer.setInterval(interval_ms)

    def poll() -> None:
        waited["ms"] += interval_ms
        if attempt():
            timer.stop()
        elif waited["ms"] >= timeout_ms:
            timer.stop()
            if not window.isVisible():
                window.show()

    timer.timeout.connect(poll)
    timer.start()
```

- [ ] **Step 5: Run the tests**

Run: `.venv/bin/pytest tests/ui/test_tray.py -v`
Expected: 7 passed

- [ ] **Step 6: Commit**

```bash
git add linuxblaster_control/ui/icon.svg linuxblaster_control/ui/icon.py linuxblaster_control/ui/tray.py pyproject.toml tests/ui/test_tray.py
git commit -m "feat(ui): app icon and tray with SBX and EQ presets"
```

---

### Task 6: Window: hide on close, minimise to tray, controller access

**Files:**
- Modify: `linuxblaster_control/ui/window.py`
- Test: `tests/ui/test_window.py` (add)

- [ ] **Step 1: Write the failing tests**

Add to `tests/ui/test_window.py`:

```python
def test_close_hides_when_a_tray_is_active(qtbot):
    window = make(qtbot)
    window.show()
    window.hide_on_close = True
    assert window.close() is False  # the close was turned into a hide
    assert not window.isVisible()


def test_close_quits_without_a_tray(qtbot):
    window = make(qtbot)
    window.show()
    assert window.close() is True


def test_controller_is_available_for_the_tray(qtbot):
    controller = FakeController()
    window = MainWindow(controller)
    qtbot.addWidget(window)
    assert window.controller is controller
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_window.py -v`
Expected: FAIL (`hide_on_close` has no effect; no `controller` property)

- [ ] **Step 3: Implement**

In `linuxblaster_control/ui/window.py`, in `MainWindow.__init__` set:

```python
        self.hide_on_close = False  # set by the tray: closing then only hides the window
        self.minimize_to_tray = False  # --minimize-to-tray (X11; Wayland may not report minimising)
```

and add:

```python
    @property
    def controller(self):
        return self._controller

    def closeEvent(self, event) -> None:
        # At log-out Qt closes all windows; refusing would cancel the log-out.
        if self.hide_on_close and not QApplication.instance().isSavingSession():
            event.ignore()
            self.hide()
        else:
            event.accept()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if self.minimize_to_tray and event.type() == QEvent.Type.WindowStateChange and self.isMinimized():
            QTimer.singleShot(0, self.hide)  # hide after Qt has finished minimising
```

Imports: add `QEvent, QTimer` to the QtCore import.

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/ui -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/window.py tests/ui/test_window.py
git commit -m "feat(ui): close hides to the tray, optional minimise to tray"
```

---

### Task 7: Allow access

**Files:**
- Create: `linuxblaster_control/access.py`
- Modify: `linuxblaster_control/ui/window.py`
- Test: `tests/test_access.py`, `tests/ui/test_window.py` (add)

- [ ] **Step 1: Write the failing tests**

`tests/test_access.py`:

```python
import subprocess
from pathlib import Path

from linuxblaster_control.access import INSTALL_SCRIPT, RULE_NAME, RULE_TEXT, install_command, install_rule, rule_installed

REPO = Path(__file__).resolve().parents[1]


class Completed:
    def __init__(self, returncode, stderr=""):
        self.returncode, self.stderr = returncode, stderr


def test_rule_text_is_the_shipped_rule():
    assert RULE_TEXT == (REPO / "packaging" / RULE_NAME).read_text()


def test_script_is_a_constant_shell_script_without_user_input():
    assert "/etc/udev/rules.d" in INSTALL_SCRIPT
    assert "/tmp" not in INSTALL_SCRIPT  # temp file is created next to the rule, not in /tmp
    assert "udevadm control --reload" in INSTALL_SCRIPT
    assert "0003:0000041E:00003256" in INSTALL_SCRIPT  # only the G6's hidraw nodes are triggered
    subprocess.run(["sh", "-n", "-c", INSTALL_SCRIPT], check=True)  # valid shell syntax


def test_command_runs_the_script_through_pkexec_without_a_shell():
    assert install_command() == ["pkexec", "/bin/sh", "-c", INSTALL_SCRIPT]


def test_results():
    assert install_rule(run=lambda *a, **k: Completed(0)).ok
    assert "Cancelled" in install_rule(run=lambda *a, **k: Completed(126)).message
    assert "authoris" in install_rule(run=lambda *a, **k: Completed(127)).message
    failed = install_rule(run=lambda *a, **k: Completed(1, "boom\n"))
    assert not failed.ok and "boom" in failed.message


def test_missing_pkexec():
    def missing(*args, **kwargs):
        raise FileNotFoundError("pkexec")

    assert "pkexec" in install_rule(run=missing).message


def test_rule_installed(tmp_path):
    assert not rule_installed((tmp_path,))
    (tmp_path / RULE_NAME).write_text(RULE_TEXT)
    assert rule_installed((tmp_path,))
```

Add to `tests/ui/test_window.py`:

```python
def test_allow_access_button_only_without_a_rule(qtbot):
    from linuxblaster_control.access import InstallResult

    installed = []
    window = MainWindow(
        FakeController(),
        rule_installed=lambda: False,
        install_rule=lambda: installed.append(True) or InstallResult(True, "Access allowed."),
        run=lambda work, on_done, on_failed: on_done(work()),
    )
    qtbot.addWidget(window)
    window.show_connection(Connection.NO_PERMISSION)
    assert not window.allow_access_button.isHidden()
    window.allow_access_button.click()
    assert installed == [True]
    assert "Access allowed" in window.connection_page.text()


def test_rule_installed_but_no_permission_explains(qtbot):
    window = MainWindow(FakeController(), rule_installed=lambda: True)
    qtbot.addWidget(window)
    window.show_connection(Connection.NO_PERMISSION)
    assert window.allow_access_button.isHidden()
    assert "plug it back in" in window.connection_page.text()
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/test_access.py tests/ui/test_window.py -v`
Expected: FAIL

- [ ] **Step 3: Implement**

`linuxblaster_control/access.py`:

```python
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

INSTALL_SCRIPT = f"""set -eu
dir=/etc/udev/rules.d
mkdir -p "$dir"
tmp=$(mktemp "$dir/.{RULE_NAME}.XXXXXX")
trap 'rm -f "$tmp"' EXIT  # after a failure, leave nothing half-done behind
printf '%s\\n' {_RULE_LINES} > "$tmp"
chmod 644 "$tmp"
mv -f "$tmp" "$dir/{RULE_NAME}"
/usr/bin/udevadm control --reload
for node in /sys/class/hidraw/hidraw*; do
    if grep -qix 'HID_ID={G6_HID_ID}' "$node/device/uevent" 2>/dev/null; then
        /usr/bin/udevadm trigger --action=change "$node"
    fi
done
/usr/bin/udevadm settle
"""


@dataclass(frozen=True)
class InstallResult:
    ok: bool
    message: str


def rule_installed(dirs=RULE_DIRS) -> bool:
    return any((Path(directory) / RULE_NAME).is_file() for directory in dirs)


def install_command() -> list[str]:
    return ["pkexec", "/bin/sh", "-c", INSTALL_SCRIPT]


def install_rule(run=subprocess.run) -> InstallResult:
    """Install the rule (asks for the password). Blocking: run it in the background."""
    try:
        completed = run(install_command(), capture_output=True, text=True, timeout=TIMEOUT)
    except FileNotFoundError:
        return InstallResult(False, "pkexec is not installed, so the rule can't be installed from the app. See the README.")
    except subprocess.TimeoutExpired:
        return InstallResult(False, "No answer to the password dialog in time.")
    if completed.returncode == 0:
        return InstallResult(True, "Access allowed. If the G6 still isn't found, unplug it and plug it back in.")
    if completed.returncode == 126:
        return InstallResult(False, "Cancelled.")
    if completed.returncode == 127:
        return InstallResult(False, "Not authorised (or the password dialog could not be shown).")
    detail = (completed.stderr or "").strip().splitlines()[-1:] or ["no details"]
    return InstallResult(False, f"Installing the rule failed (exit {completed.returncode}): {detail[0]}")
```

In `linuxblaster_control/ui/window.py`:
- `MainWindow.__init__(..., rule_installed=None, install_rule=None, run=None)` (keep the existing keyword arguments); store `self._rule_installed = rule_installed or access.rule_installed`, `self._install_rule = install_rule or access.install_rule`, `self._run = run or run_in_background`.
- Build the connection page as a small widget: the existing `self.connection_page` label, and below it `self.allow_access_button = QPushButton("Allow access")` (hidden by default, `clicked` → `self._allow_access`), centred in a `QVBoxLayout` with stretches above and below; add that widget to `self.pages` at index 0 instead of the bare label.
- Change `CONNECTION_TEXT[Connection.NO_PERMISSION]` to mention the button:

```python
    Connection.NO_PERMISSION: "No permission to control the G6.\n\nClick “Allow access” to install the "
    "access rule (asks for your password). Without it, see the README.",
```

- Add the text constant

```python
RULE_PRESENT_TEXT = (
    "No permission to control the G6, although the access rule is installed.\n\n"
    "Unplug the G6 and plug it back in. Access is only given to the active local session "
    "(not over SSH or from another user's session)."
)
```

- In `show_connection`, after setting the text for non-connected states:

```python
            needs_rule = connection is Connection.NO_PERMISSION and not self._rule_installed()
            if connection is Connection.NO_PERMISSION and not needs_rule:
                self.connection_page.setText(RULE_PRESENT_TEXT)
            self.allow_access_button.setVisible(needs_rule)
```

- Add:

```python
    def _allow_access(self) -> None:
        self.allow_access_button.setEnabled(False)
        self.connection_page.setText("Waiting for the password dialog…")
        self._run(self._install_rule, self._access_result, lambda error: self._access_result(InstallResult(False, str(error))))

    def _access_result(self, result) -> None:
        self.allow_access_button.setEnabled(True)
        self.connection_page.setText(result.message)
        if result.ok:
            self.allow_access_button.hide()
```

- imports: `from linuxblaster_control import access`, `from linuxblaster_control.access import InstallResult`, `from linuxblaster_control.ui.background import run_in_background`; `QPushButton` is already imported (Plan 6c).

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/access.py linuxblaster_control/ui/window.py tests/test_access.py tests/ui/test_window.py
git commit -m "feat: Allow access button installs the udev rule through pkexec"
```

---

### Task 8: Wire it all up in `main()`

**Files:**
- Modify: `linuxblaster_control/ui/app.py`, `pyproject.toml`
- Test: `tests/ui/test_app.py` (add)

- [ ] **Step 1: Write the failing test**

Add to `tests/ui/test_app.py`:

```python
def test_second_launch_shows_the_first_and_exits(qtbot, tmp_path_factory, monkeypatch):
    from linuxblaster_control.ui import app as app_module
    from linuxblaster_control.ui.single_instance import SingleInstance

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path_factory.mktemp("app")))  # never the real app's socket
    first = SingleInstance()
    assert first.acquire()
    with qtbot.waitSignal(first.show_requested, timeout=3000):
        assert app_module.main(["--no-tray"]) == 0  # returns at once: another copy runs
    first.release()
```

- [ ] **Step 2: Run it to see it fail**

Run: `.venv/bin/pytest tests/ui/test_app.py -v`
Expected: FAIL (main doesn't check for a running copy; it would start an event loop — run it with `timeout 20` if needed)

- [ ] **Step 3: Implement**

Replace `main()` in `linuxblaster_control/ui/app.py`:

```python
def main(argv: list[str] | None = None) -> int:
    options = parse_args(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(
        level=logging.DEBUG if options.debug else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    app = QApplication.instance() or QApplication([sys.argv[0]])
    app.setApplicationName("linuxblaster-control")
    app.setDesktopFileName("linuxblaster-control")

    instance = SingleInstance()
    if not instance.acquire():
        shown = instance.ask_running_instance_to_show()
        print("Linuxblaster Control is already running" + ("; showed its window." if shown else "."), file=sys.stderr)
        return 0

    apply_theme(app)
    icon = app_icon()
    app.setWindowIcon(icon)
    window, device, mixer = build()
    instance.show_requested.connect(lambda: _bring_to_front(window))
    if options.notes:
        window.show_messages(list(options.notes))
    if options.apply_profile is not None:
        startup = StartupProfile(options.apply_profile, window.controller, window.show_messages)
        device.state_changed.connect(startup.on_device_state)
        mixer.values_changed.connect(startup.on_mixer_values)
    app.aboutToQuit.connect(device.stop)
    app.aboutToQuit.connect(mixer.stop)
    app.aboutToQuit.connect(instance.release)
    device.start()
    mixer.start()
    if options.tray:
        tray = Tray(window, window.controller, icon)
        device.state_changed.connect(tray.show_state)
        start_tray_when_ready(tray, window, options.start_hidden, options.minimize_to_tray)
    else:
        window.show()
    return app.exec()


def _bring_to_front(window) -> None:
    window.showNormal()
    window.raise_()
    window.activateWindow()
```

Imports: `from linuxblaster_control.cli import parse_args`, `from linuxblaster_control.ui.icon import app_icon`, `from linuxblaster_control.ui.single_instance import SingleInstance`, `from linuxblaster_control.ui.startup import StartupProfile`, `from linuxblaster_control.ui.tray import Tray, start_tray_when_ready`. Keep `build()` unchanged.

Note: with a tray and `--tray`, the `tray` object must stay alive for the whole run: it is a local in `main()`, which lives until `app.exec()` returns — fine.

In `pyproject.toml` add a console script, so packages and `pipx` install a `linuxblaster-control` command:

```toml
[project.scripts]
linuxblaster-control = "linuxblaster_control.ui.app:main"
```

Run `.venv/bin/pip install -e ".[dev]"` again so the command exists in the venv.

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/app.py pyproject.toml tests/ui/test_app.py
git commit -m "feat: main wires options, single instance, tray and start-up profile"
```

---

### Task 9: Live check

Ask the user first. Then:

1. `.venv/bin/linuxblaster-control --tray` → no window; the teal icon is in the tray. Left click shows the window, left click again hides it. Right click: SBX toggle, EQ preset submenu (pick Metal, then Flat), Show window, Quit.
2. Close the window with the title-bar ✕ → it hides; the tray icon stays.
3. While it runs, start `.venv/bin/linuxblaster-control` again in a terminal → it prints "already running; showed its window." and the window comes to the front.
4. Quit from the tray. Then `.venv/bin/linuxblaster-control --apply-last` (applies `test.json` from the Plan 6c check, the AutoEq HD 600 EQ — ask whether that's wanted; otherwise skip) → status bar says how many settings were applied.

The "Allow access" button can't be tried live here (the rule is installed); it is covered by tests with fakes.

Record the answers in `docs/evidence/ui-live-2026-11-27.txt` and commit.

---

## Done when

- `.venv/bin/pytest` passes.
- The tray works on the user's KDE desktop, a second launch shows the first window, closing hides to the tray, and a start-up profile applies only what differs.

## Changes after the final review

1. The tray's SBX item and EQ preset menu follow the window's availability (disabled without a connection, Scout or Direct Mode).
2. No Scout note at start-up when the profile switches SBX on and wants Scout off (SBX on ends Scout).
3. Start-up messages also show as a tray balloon while the window is hidden.
4. The install script uses `|| exit 3` instead of `set -e` (pkexec owns exit 126/127), pkexec is called by absolute path, and a PermissionError on timeout gives the "No answer" message.
5. Single-instance lock and socket names include the user id; a failed listen is logged.
6. The second-launch test fails if the app would start (build and apply_theme raise).
7. The closeEvent comment explains why session saving isn't relied on under Wayland.
8. start_tray_when_ready uses a plain `nonlocal` counter.
