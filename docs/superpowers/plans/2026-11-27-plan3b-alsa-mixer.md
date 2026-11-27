# Plan 3b: ALSA Mixer — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Read and change the G6's USB-audio mixer (output volume, monitoring, recording levels, recording source, clock source) through ALSA, find the card by USB id, and report changes made elsewhere (volume knob, other apps).

**Architecture:** `mixer/controls.py` is a pure table of the controls. `mixer/backend.py` is a thin wrapper over `python-pyalsa`: `alsamixer` for volumes (in dB) and switches, `alsahcontrol` for the two choice controls (alsamixer cannot read item names). `mixer/mixer.py` holds all logic (validation, clamping, change detection) and talks only to a backend interface, so it is tested with a fake backend. Threading is left to the UI (Plan 6): ALSA calls are short, and `fds()` lets the UI watch for changes with `QSocketNotifier`.

**Tech Stack:** Python 3.11+, `python-pyalsa` 1.2.14 (Arch `extra`, installed 2026-11-27), pytest.

---

## Facts checked on 2026-11-27 (our device, read-only)

- The G6 is ALSA card 0; `/proc/asound/card0/usbid` = `041e:3256`, `id` = `G6`.
- Simple mixer elements (`alsamixer.Mixer.list()`): `Speaker`, `Speaker Clock Source`, `PCM` (0, 1), `PCM Capture Source`, `Line In` (0, 1), `External Mic` (0, 1), `Input Gain Control`, `S/PDIF In` (0, 1), `What U Hear`.
- Volumes and switches (index 0; index 1 elements have no usable volume):

| Element | Playback (monitoring) | Capture (recording) |
|---|---|---|
| Speaker | volume 0..128 = -64..0 dB, switch | — |
| Line In | volume 0..146 = -64..+9 dB, switch | volume 0..57 = -48..+9 dB, switch |
| External Mic | same as Line In | same as Line In |
| S/PDIF In | same as Line In | same as Line In |
| What U Hear | — | volume -48..+9 dB, switch |

- `get_volume_dB` returns hundredths of a dB (`-3100` = -31 dB). `set_volume_all_dB` takes the same unit.
- Choice controls (`alsahcontrol`, read-only check): `PCM Capture Source` items `Line In`, `External Mic`, `S/PDIF In`, `What U Hear`, current value `0` (Line In — spec claim 10 confirmed). `Speaker Clock Source` items `DSP Clock`, `Stereo Direct`, current `0`.
- `alsamixer.Element.is_enumerated` is a flag; alsamixer has no item access, hence `alsahcontrol` for choices.
- Not included: `PCM` and `Input Gain Control` (no dB, unclear meaning; mic boost is HID command `3c`, a later plan).

## Rules for this plan

- Only the controls in the table are read or written.
- Live writes only in Task 6, after the user approves each one, and every write is restored.
- Never run anything from `reference/`.

## File structure

| File | Responsibility |
|---|---|
| `linuxblaster_control/mixer/__init__.py` | Package marker |
| `linuxblaster_control/mixer/card.py` | Find the G6's ALSA card by USB id |
| `linuxblaster_control/mixer/controls.py` | The mixer control table |
| `linuxblaster_control/mixer/backend.py` | Thin `python-pyalsa` wrapper (live-tested only) |
| `linuxblaster_control/mixer/mixer.py` | `Mixer`: read, set (validated), change detection |
| `linuxblaster_control/tools/mixer.py` | CLI: list values; verify a write (read → write → read → restore) |
| `tests/mixer/fake_backend.py` | Fake backend for tests |
| `tests/mixer/test_*.py` | Tests |

---

### Task 1: Find the card

**Files:**
- Create: `linuxblaster_control/mixer/__init__.py`, `linuxblaster_control/mixer/card.py`
- Test: `tests/mixer/__init__.py` (empty), `tests/mixer/test_card.py`

- [ ] **Step 1: Write the failing tests**

`tests/mixer/test_card.py`:

```python
from linuxblaster_control.mixer.card import find_g6_card


def fake_card(root, number, usbid):
    card = root / f"card{number}"
    card.mkdir()
    if usbid is not None:
        (card / "usbid").write_text(usbid + "\n")


def test_finds_the_g6_by_usb_id(tmp_path):
    fake_card(tmp_path, 0, None)  # not a USB card
    fake_card(tmp_path, 1, "046d:0a8f")
    fake_card(tmp_path, 2, "041e:3256")
    assert find_g6_card(tmp_path) == "hw:2"


def test_no_g6(tmp_path):
    fake_card(tmp_path, 0, "046d:0a8f")
    assert find_g6_card(tmp_path) is None


def test_missing_proc(tmp_path):
    assert find_g6_card(tmp_path / "missing") is None
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/mixer/test_card.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/mixer/__init__.py`:

```python
"""The G6's USB-audio mixer, through ALSA."""
```

`linuxblaster_control/mixer/card.py`:

```python
"""Find the G6's ALSA card by its USB id, not by a fixed card number or name."""

from pathlib import Path

G6_USB_ID = "041e:3256"
PROC_ASOUND = Path("/proc/asound")


def find_g6_card(proc_asound: Path = PROC_ASOUND) -> str | None:
    """ALSA device name like "hw:0", or None if no G6 is present."""
    if not proc_asound.is_dir():
        return None
    for card in sorted(proc_asound.glob("card[0-9]*")):
        try:
            usb_id = (card / "usbid").read_text().strip()
        except OSError:
            continue  # not a USB card
        if usb_id == G6_USB_ID:
            return f"hw:{card.name.removeprefix('card')}"
    return None
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/mixer/test_card.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/mixer tests/mixer
git commit -m "feat(mixer): find the G6 ALSA card by USB id"
```

---

### Task 2: Control table

**Files:**
- Create: `linuxblaster_control/mixer/controls.py`
- Test: `tests/mixer/test_controls.py`

- [ ] **Step 1: Write the failing tests**

`tests/mixer/test_controls.py`:

```python
from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.protocol.features import Status


def test_table():
    assert len(MIXER_CONTROLS) == 18
    assert MIXER_CONTROLS["speaker_volume"].element == "Speaker"
    assert MIXER_CONTROLS["speaker_volume"].capture is False
    assert MIXER_CONTROLS["record_mic_volume"].element == "External Mic"
    assert MIXER_CONTROLS["record_mic_volume"].capture is True
    assert MIXER_CONTROLS["capture_source"].element == "PCM Capture Source"
    assert MIXER_CONTROLS["capture_source"].kind is MixerKind.CHOICE


def test_clock_source_meaning_is_unconfirmed():
    assert MIXER_CONTROLS["clock_source"].status is Status.EXPERIMENTAL


def test_every_volume_has_a_switch():
    for key, control in MIXER_CONTROLS.items():
        if control.kind is MixerKind.VOLUME:
            assert key.removesuffix("_volume") + "_switch" in MIXER_CONTROLS
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/mixer/test_controls.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/mixer/controls.py`:

```python
"""The G6 mixer controls the app uses (ALSA element names checked on our device)."""

from dataclasses import dataclass
from enum import Enum

from linuxblaster_control.protocol.features import Status


class MixerKind(Enum):
    VOLUME = "volume"  # dB
    SWITCH = "switch"  # on/off
    CHOICE = "choice"  # one of the control's items


@dataclass(frozen=True)
class MixerControl:
    key: str
    label: str
    element: str  # ALSA control name
    capture: bool  # False: playback side (output, or monitoring an input)
    kind: MixerKind
    status: Status = Status.VERIFIED


def _pair(key: str, label: str, element: str, capture: bool) -> list[MixerControl]:
    return [
        MixerControl(f"{key}_switch", label, element, capture, MixerKind.SWITCH),
        MixerControl(f"{key}_volume", label, element, capture, MixerKind.VOLUME),
    ]


_ALL = [
    *_pair("speaker", "Output", "Speaker", capture=False),
    *_pair("monitor_line_in", "Monitor Line In", "Line In", capture=False),
    *_pair("monitor_mic", "Monitor Mic", "External Mic", capture=False),
    *_pair("monitor_spdif", "Monitor S/PDIF In", "S/PDIF In", capture=False),
    *_pair("record_line_in", "Record Line In", "Line In", capture=True),
    *_pair("record_mic", "Record Mic", "External Mic", capture=True),
    *_pair("record_spdif", "Record S/PDIF In", "S/PDIF In", capture=True),
    *_pair("record_what_u_hear", "Record What U Hear", "What U Hear", capture=True),
    MixerControl("capture_source", "Recording source", "PCM Capture Source", True, MixerKind.CHOICE),
    # "Stereo Direct" probably means Direct Mode (bypass of all effects); unconfirmed.
    MixerControl("clock_source", "Clock source", "Speaker Clock Source", False, MixerKind.CHOICE, Status.EXPERIMENTAL),
]

MIXER_CONTROLS: dict[str, MixerControl] = {control.key: control for control in _ALL}
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/mixer/test_controls.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/mixer/controls.py tests/mixer/test_controls.py
git commit -m "feat(mixer): control table"
```

---

### Task 3: Fake backend and `Mixer`

Revised after code review: see commit 9744212.

**Files:**
- Create: `tests/mixer/fake_backend.py`
- Create: `linuxblaster_control/mixer/mixer.py`
- Test: `tests/mixer/test_mixer.py`

- [ ] **Step 1: Write the fake backend**

`tests/mixer/fake_backend.py`:

```python
"""A fake ALSA backend with the G6's controls, for tests."""

import os

from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind

CHOICES = {
    "PCM Capture Source": ("Line In", "External Mic", "S/PDIF In", "What U Hear"),
    "Speaker Clock Source": ("DSP Clock", "Stereo Direct"),
}


class FakeBackend:
    def __init__(self):
        self.volumes = {}  # (element, capture) -> dB
        self.switches = {}  # (element, capture) -> bool
        self.choices = {element: 0 for element in CHOICES}
        for control in MIXER_CONTROLS.values():
            side = (control.element, control.capture)
            if control.kind is MixerKind.VOLUME:
                self.volumes[side] = 0.0
            elif control.kind is MixerKind.SWITCH:
                self.switches[side] = True
        self.fail = False
        self._read_fd, self._write_fd = os.pipe()

    # --- backend interface -----------------------------------------------

    def volume_range_db(self, element, capture):
        if element == "Speaker":
            return (-64.0, 0.0)
        return (-48.0, 9.0) if capture else (-64.0, 9.0)

    def read_volume_db(self, element, capture):
        self._maybe_fail()
        return self.volumes[(element, capture)]

    def write_volume_db(self, element, capture, db):
        self._maybe_fail()
        self.volumes[(element, capture)] = db

    def read_switch(self, element, capture):
        self._maybe_fail()
        return self.switches[(element, capture)]

    def write_switch(self, element, capture, on):
        self._maybe_fail()
        self.switches[(element, capture)] = on

    def choice_items(self, element):
        return CHOICES[element]

    def read_choice(self, element):
        self._maybe_fail()
        return self.choices[element]

    def write_choice(self, element, index):
        self._maybe_fail()
        self.choices[element] = index

    def poll_fds(self):
        return [self._read_fd]

    def handle_events(self):
        while self._pending():
            os.read(self._read_fd, 1)

    def close(self):
        os.close(self._read_fd)
        os.close(self._write_fd)

    # --- test helpers ------------------------------------------------------

    def change_from_outside(self, element, capture, db):
        """Someone turned a knob or used another mixer app."""
        self.volumes[(element, capture)] = db
        os.write(self._write_fd, b"x")

    def _pending(self):
        import select

        return bool(select.select([self._read_fd], [], [], 0)[0])

    def _maybe_fail(self):
        if self.fail:
            raise OSError("device gone")
```

- [ ] **Step 2: Write the failing tests**

`tests/mixer/test_mixer.py`:

```python
import pytest

from linuxblaster_control.mixer.mixer import Mixer, MixerError

from tests.mixer.fake_backend import FakeBackend


@pytest.fixture
def backend():
    fake = FakeBackend()
    yield fake
    fake.close()


@pytest.fixture
def mixer(backend):
    mixer = Mixer(backend)
    mixer.read_all()
    return mixer


def test_read_all(mixer):
    assert mixer.values["speaker_volume"] == 0.0
    assert mixer.values["speaker_switch"] is True
    assert mixer.values["capture_source"] == 0
    assert len(mixer.values) == 18


def test_set_volume_reads_back(mixer, backend):
    assert "speaker_volume" in mixer.set("speaker_volume", -20.0)
    assert backend.volumes[("Speaker", False)] == -20.0
    assert mixer.values["speaker_volume"] == -20.0


def test_volume_is_clamped_to_the_range(mixer, backend):
    mixer.set("speaker_volume", 10.0)
    assert backend.volumes[("Speaker", False)] == 0.0
    mixer.set("record_mic_volume", -99.0)
    assert backend.volumes[("External Mic", True)] == -48.0


def test_switch_and_choice(mixer, backend):
    mixer.set("monitor_mic_switch", False)
    assert backend.switches[("External Mic", False)] is False
    mixer.set("capture_source", 1)
    assert backend.choices["PCM Capture Source"] == 1
    assert mixer.choice_items("capture_source")[1] == "External Mic"


def test_bad_values_are_refused(mixer):
    with pytest.raises(ValueError):
        mixer.set("capture_source", 9)
    with pytest.raises(ValueError):
        mixer.set("speaker_volume", float("nan"))
    with pytest.raises(KeyError):
        mixer.set("volume_to_eleven", 1.0)


def test_changes_from_outside(mixer, backend):
    backend.change_from_outside("Speaker", False, -30.0)
    assert mixer.handle_events() == {"speaker_volume"}
    assert mixer.values["speaker_volume"] == -30.0


def test_nothing_changed(mixer):
    assert mixer.handle_events() == set()


def test_backend_errors_become_mixer_errors(mixer, backend):
    backend.fail = True
    with pytest.raises(MixerError):
        mixer.read_all()
    with pytest.raises(MixerError):
        mixer.set("speaker_volume", -10.0)


def test_fds(mixer, backend):
    assert mixer.fds() == backend.poll_fds()
```

- [ ] **Step 3: Run them to see them fail**

Run: `.venv/bin/pytest tests/mixer/test_mixer.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 4: Implement**

`linuxblaster_control/mixer/mixer.py`:

```python
"""The G6 mixer: read every control, change one, notice changes made elsewhere.

Talks to a backend (backend.PyAlsaBackend, or a fake in tests). ALSA calls
are short, so the UI may call these directly; it watches `fds()` (e.g. with
QSocketNotifier) and calls `handle_events()` when one becomes readable.
"""

import math

from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerControl, MixerKind


class MixerError(Exception):
    """The mixer could not be read or changed (e.g. the G6 was unplugged)."""


class Mixer:
    def __init__(self, backend):
        self._backend = backend
        # key -> dB (volumes), bool (switches) or item index (choices)
        self.values: dict[str, float | bool | int] = {}

    def read_all(self) -> set[str]:
        """Read every control. Returns the keys whose value changed."""
        changed: set[str] = set()
        for control in MIXER_CONTROLS.values():
            changed |= self._store(control.key, self._read(control))
        return changed

    def set(self, key: str, value: float | bool | int) -> set[str]:
        """Change a control and read it back. Returns the changed keys (always incl. `key`)."""
        control = MIXER_CONTROLS[key]  # KeyError for unknown keys
        self._write(control, value)
        return self._store(key, self._read(control)) | {key}

    def handle_events(self) -> set[str]:
        """Call when one of `fds()` is readable. Returns the keys that changed."""
        self._call(self._backend.handle_events)
        return self.read_all()

    def fds(self) -> list[int]:
        return self._backend.poll_fds()

    def volume_range(self, key: str) -> tuple[float, float]:
        control = MIXER_CONTROLS[key]
        return self._call(self._backend.volume_range_db, control.element, control.capture)

    def choice_items(self, key: str) -> tuple[str, ...]:
        return self._call(self._backend.choice_items, MIXER_CONTROLS[key].element)

    # --- internals -----------------------------------------------------------

    def _read(self, control: MixerControl):
        if control.kind is MixerKind.VOLUME:
            return self._call(self._backend.read_volume_db, control.element, control.capture)
        if control.kind is MixerKind.SWITCH:
            return self._call(self._backend.read_switch, control.element, control.capture)
        return self._call(self._backend.read_choice, control.element)

    def _write(self, control: MixerControl, value) -> None:
        if control.kind is MixerKind.VOLUME:
            if not math.isfinite(value):
                raise ValueError(f"{control.key}: {value} is not a volume")
            low, high = self.volume_range(control.key)
            self._call(self._backend.write_volume_db, control.element, control.capture, min(max(value, low), high))
        elif control.kind is MixerKind.SWITCH:
            self._call(self._backend.write_switch, control.element, control.capture, bool(value))
        else:
            items = self.choice_items(control.key)
            if value not in range(len(items)):
                raise ValueError(f"{control.key}: {value} is not one of {len(items)} items")
            self._call(self._backend.write_choice, control.element, value)

    def _store(self, key: str, value) -> set[str]:
        if self.values.get(key) == value:
            return set()
        self.values[key] = value
        return {key}

    def _call(self, function, *args):
        try:
            return function(*args)
        except (ValueError, KeyError):
            raise
        except Exception as error:  # pyalsa raises several types (OSError, SystemError, ...)
            raise MixerError(f"{function.__name__}: {error}") from error
```

- [ ] **Step 5: Run the tests**

Run: `.venv/bin/pytest tests/mixer/test_mixer.py -v`
Expected: 9 passed

- [ ] **Step 6: Commit**

```bash
git add linuxblaster_control/mixer/mixer.py tests/mixer/fake_backend.py tests/mixer/test_mixer.py
git commit -m "feat(mixer): mixer logic over a backend, with a fake for tests"
```

---

### Task 4: pyalsa backend

Thin: every method is one or two pyalsa calls. It is checked against the real G6 in Task 5 (read-only) and Task 6 (writes).

**Files:**
- Create: `linuxblaster_control/mixer/backend.py`

- [ ] **Step 1: Implement**

`linuxblaster_control/mixer/backend.py`:

```python
"""python-pyalsa backend for the G6 mixer.

alsamixer handles volumes (in dB) and switches; alsahcontrol handles the
choice controls, because alsamixer cannot read their item names. pyalsa
reports dB in hundredths (-3100 = -31 dB). Checked on our G6, 2026-11-27.
"""

CENTI_DB = 100
LEFT_CHANNEL = 0  # stereo controls: read the left channel, write all channels


class PyAlsaBackend:
    def __init__(self, card: str):
        # Imported here so the rest of the app works without python-pyalsa.
        from pyalsa import alsahcontrol, alsamixer

        self._alsamixer = alsamixer
        self._alsahcontrol = alsahcontrol
        self._mixer = alsamixer.Mixer()
        self._mixer.attach(card)
        self._mixer.load()
        self._controls = alsahcontrol.HControl(card)

    # --- volumes and switches (alsamixer) -------------------------------------

    def volume_range_db(self, element: str, capture: bool) -> tuple[float, float]:
        low, high = self._element(element).get_volume_range_dB(capture)
        return low / CENTI_DB, high / CENTI_DB

    def read_volume_db(self, element: str, capture: bool) -> float:
        return self._element(element).get_volume_dB(LEFT_CHANNEL, capture) / CENTI_DB

    def write_volume_db(self, element: str, capture: bool, db: float) -> None:
        self._element(element).set_volume_all_dB(round(db * CENTI_DB), capture)

    def read_switch(self, element: str, capture: bool) -> bool:
        return bool(self._element(element).get_switch(LEFT_CHANNEL, capture))

    def write_switch(self, element: str, capture: bool, on: bool) -> None:
        self._element(element).set_switch_all(on, capture)

    # --- choices (alsahcontrol) --------------------------------------------

    def choice_items(self, element: str) -> tuple[str, ...]:
        return tuple(self._info(element).item_names)

    def read_choice(self, element: str) -> int:
        info = self._info(element)
        value = self._alsahcontrol.Value(info.element)
        value.read()
        return value.get_tuple(info.type, info.count)[0]

    def write_choice(self, element: str, index: int) -> None:
        info = self._info(element)
        value = self._alsahcontrol.Value(info.element)
        value.set_tuple(info.type, (index,))
        value.write()

    # --- events ---------------------------------------------------------------

    def poll_fds(self) -> list[int]:
        return [fd for fd, _ in self._mixer.poll_fds] + [fd for fd, _ in self._controls.poll_fds]

    def handle_events(self) -> None:
        self._mixer.handle_events()
        self._controls.handle_events()

    def close(self) -> None:
        self._mixer.free()

    # --- helpers ----------------------------------------------------------------

    def _element(self, name: str):
        return self._alsamixer.Element(self._mixer, name, 0)

    def _info(self, name: str):
        for numid, _interface, _device, _subdevice, control_name, index in self._controls.list():
            if control_name == name and index == 0:
                return self._alsahcontrol.Info(self._alsahcontrol.Element(self._controls, numid))
        raise KeyError(f"no ALSA control named {name!r}")
```

- [ ] **Step 2: Commit**

```bash
git add linuxblaster_control/mixer/backend.py
git commit -m "feat(mixer): python-pyalsa backend"
```

---

### Task 5: Mixer CLI and live read-only check

**Files:**
- Create: `linuxblaster_control/tools/mixer.py`
- Test: `tests/tools/test_mixer_cli.py`

- [ ] **Step 1: Write the failing tests**

`tests/tools/test_mixer_cli.py`:

```python
from linuxblaster_control.mixer.mixer import Mixer
from linuxblaster_control.tools.mixer import VERIFY_TARGETS, describe, verify

from tests.mixer.fake_backend import FakeBackend


def make_mixer():
    mixer = Mixer(FakeBackend())
    mixer.read_all()
    return mixer


def test_describe():
    lines = [" ".join(line.split()) for line in describe(make_mixer())]  # ignore column padding
    assert "speaker_volume 0 dB" in lines
    assert "speaker_switch on" in lines
    assert "capture_source Line In" in lines


def test_verify_writes_reads_back_and_restores():
    mixer = make_mixer()
    lines = []
    assert verify(mixer, "capture_source", lines.append) == "ok"
    assert mixer.values["capture_source"] == 0
    assert "write External Mic -> read External Mic  ok" in lines
    assert lines[-1] == "restored: Line In"


def test_verify_targets_are_harmless_ones():
    assert set(VERIFY_TARGETS) == {"capture_source", "monitor_mic_switch", "clock_source"}
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/tools/test_mixer_cli.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/tools/mixer.py`:

```python
"""Show the G6 mixer, or verify one write.

Usage (from anywhere):
    python -m linuxblaster_control.tools.mixer                 # read-only list
    python -m linuxblaster_control.tools.mixer --verify KEY    # read -> write -> read -> restore

Only the targets in VERIFY_TARGETS can be written, after the user agreed.
"""

import argparse
import sys
from collections.abc import Callable

from linuxblaster_control.mixer.card import find_g6_card
from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.mixer.mixer import Mixer

# Harmless writes: the recording source, mic monitoring (no mic plugged in),
# and the clock source (probably Direct Mode; audible change, ask first).
VERIFY_TARGETS: dict[str, tuple] = {
    "capture_source": (1,),  # External Mic
    "monitor_mic_switch": (True, False),
    "clock_source": (1,),  # Stereo Direct
}


def format_value(mixer: Mixer, key: str, value) -> str:
    kind = MIXER_CONTROLS[key].kind
    if kind is MixerKind.VOLUME:
        return f"{value:g} dB"
    if kind is MixerKind.SWITCH:
        return "on" if value else "off"
    return mixer.choice_items(key)[value]


def describe(mixer: Mixer) -> list[str]:
    return [f"{key:27} {format_value(mixer, key, value)}" for key, value in mixer.values.items()]


def verify(mixer: Mixer, key: str, out: Callable[[str], None]) -> str:
    original = mixer.values[key]
    out(f"== {key}: original {format_value(mixer, key, original)}")
    result = "ok"
    try:
        for value in VERIFY_TARGETS[key]:
            mixer.set(key, value)
            read_back = mixer.values[key]
            verdict = "ok" if read_back == value else "MISMATCH"
            if verdict != "ok":
                result = "mismatch"
            out(f"write {format_value(mixer, key, value)} -> read {format_value(mixer, key, read_back)}  {verdict}")
    finally:
        mixer.set(key, original)
        out(f"restored: {format_value(mixer, key, mixer.values[key])}")
    return result if mixer.values[key] == original else "not_restored"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Show the G6 mixer, or verify one write.")
    parser.add_argument("--verify", choices=sorted(VERIFY_TARGETS))
    args = parser.parse_args(argv)

    card = find_g6_card()
    if card is None:
        sys.exit("No G6 sound card found.")
    from linuxblaster_control.mixer.backend import PyAlsaBackend

    mixer = Mixer(PyAlsaBackend(card))
    mixer.read_all()
    if args.verify:
        return 0 if verify(mixer, args.verify, print) == "ok" else 1
    print(f"card {card}")
    for line in describe(mixer):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/tools/mixer.py tests/tools/test_mixer_cli.py
git commit -m "feat(tools): mixer CLI with read-only list and write verification"
```

- [ ] **Step 6: Live read-only check**

```bash
.venv/bin/python -m linuxblaster_control.tools.mixer | tee docs/evidence/mixer-2026-11-27.txt
```

Expected: `card hw:0` and 18 lines that match the facts table (e.g. `speaker_volume -31 dB` or whatever the knob is at, `capture_source Line In`, `clock_source DSP Clock`). Commit:

```bash
git add docs/evidence/mixer-2026-11-27.txt
git commit -m "docs: live read-only mixer evidence"
```

---

### Task 6: Live write checks (user approves each)

- [ ] **Step 1: Recording source and mic monitoring** — ask the user, then:

```bash
.venv/bin/python -m linuxblaster_control.tools.mixer --verify capture_source | tee -a docs/evidence/mixer-2026-11-27.txt
.venv/bin/python -m linuxblaster_control.tools.mixer --verify monitor_mic_switch | tee -a docs/evidence/mixer-2026-11-27.txt
```

Expected: `ok` lines and `restored:` with the original value.

- [ ] **Step 2: Clock source (optional, audible)** — ask the user first; they watch the Scout LED (the manual says Direct Mode makes it blink). Then:

```bash
.venv/bin/python -m linuxblaster_control.tools.mixer --verify clock_source | tee -a docs/evidence/mixer-2026-11-27.txt
```

Record what the user saw. If the LED blinks while `Stereo Direct` is set, Direct Mode is reachable through ALSA without any HID `39` command: note that in `docs/protocol.md` open question 15 and in the memory note about 0x39.

- [ ] **Step 3: Record in `docs/protocol.md`**

Add a section `## ALSA mixer (2026-11-27)` with the facts table from this plan, the live values, and the write-check results.

- [ ] **Step 4: Commit**

```bash
git add docs
git commit -m "docs: ALSA mixer write checks"
```

---

## Done when

- `.venv/bin/pytest` passes.
- The mixer CLI lists all 18 controls on the real G6.
- The approved write checks restored their original values.
