# Plan 6a: Main Window, Panes and Live Updates — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A working PySide6 window that shows the G6's state live and changes it: SBX effects and EQ sliders, Playback (output, DAC filter, Direct Mode), Recording, Mixer. Values always come from the device; controls are disabled while a setting isn't available (Scout preset, Direct Mode) with a plain-words note.

**Architecture:** The device worker (Plan 3) and the mixer (Plan 3b) stay Qt-free. `ui/device_bridge.py` turns worker events (worker thread) into Qt signals (UI thread). `ui/mixer_bridge.py` owns the mixer on the UI thread and watches its fds with `QSocketNotifier`. `ui/controller.py` is what the panes call to change things (it knows the Direct Mode rule). Controls (`ui/controls.py`) never emit when the device updates them, and don't move under the user's hand while dragging. Panes are built from the feature and mixer tables.

**Tech Stack:** Python 3.11+, PySide6 6.12 (system), pytest + pytest-qt (offscreen).

**Spec:** §7. **UI notes from earlier plans:** end of `docs/superpowers/plans/2026-11-27-plan3-features-and-device-worker.md`. **Device facts:** `docs/protocol.md`.

**Out of scope (Plan 6b):** EQ curve, AutoEq dialog, profiles (save/load), Reset All. **Plan 7:** tray, CLI flags, single instance, "Allow access".

---

## Rules carried into this plan

- Values shown always come from the device. A control stays disabled until the device reported its value.
- While the user drags a slider, device updates don't move it; the newest is shown on release.
- Scout on → SBX/EQ controls disabled, note: press the Scout button. (Power-up quirk: the Scout bit can be set while the preset isn't active; the note still tells the user what to do.)
- Direct Mode on → SBX/EQ controls disabled, note.
- SBX off → controls enabled, note: switching an effect on also switches SBX on (verified).
- **Leaving Direct Mode → re-select the current output** (verified: otherwise Line/Optical Out stays silent).
- All text from outside (none in 6a; AutoEq names in 6b) is shown as plain text.

## File structure

| File | Responsibility |
|---|---|
| `pyproject.toml` | (modify) dev dependency `pytest-qt` |
| `tests/ui/conftest.py` | Offscreen Qt for tests |
| `linuxblaster_control/device/requests.py`, `worker.py` | (modify) `reselect_output` request |
| `linuxblaster_control/mixer/controls.py` | (modify) static volume ranges and choice items (verified facts) |
| `linuxblaster_control/ui/__init__.py` | Package marker |
| `linuxblaster_control/ui/controls.py` | `ValueSlider`, `SwitchButton`, `ChoiceBox` |
| `linuxblaster_control/ui/feature_controls.py` | Build controls from the feature / mixer tables |
| `linuxblaster_control/ui/availability.py` | When SBX/EQ controls are usable, and the note |
| `linuxblaster_control/ui/device_bridge.py` | Worker events → Qt signals |
| `linuxblaster_control/ui/mixer_bridge.py` | Mixer on the UI thread, change notifications, reconnect |
| `linuxblaster_control/ui/controller.py` | Changes requested by the panes (incl. the Direct Mode rule) |
| `linuxblaster_control/ui/panes.py` | `SettingsPane` + SBX, Playback, Recording, Mixer panes |
| `linuxblaster_control/ui/window.py` | `MainWindow`: navigation, panes, connection page, status bar |
| `linuxblaster_control/ui/app.py`, `linuxblaster_control/__main__.py` | Start the app |

---

### Task 1: Test setup for Qt

**Files:**
- Modify: `pyproject.toml`
- Create: `tests/ui/__init__.py` (empty), `tests/ui/conftest.py`, `tests/ui/test_smoke.py`

- [ ] **Step 1: Add the dev dependency**

In `pyproject.toml` change `dev = ["pytest>=8"]` to:

```toml
dev = ["pytest>=8", "pytest-qt>=4.4"]
```

Run: `.venv/bin/pip install -e ".[dev]"`
Expected: installs `pytest-qt`; does not download PySide6.

- [ ] **Step 2: Offscreen Qt for UI tests**

`tests/ui/conftest.py`:

```python
import os

# No window system needed for tests. Must be set before Qt starts.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
```

`tests/ui/test_smoke.py`:

```python
from PySide6.QtWidgets import QLabel


def test_qt_works(qtbot):
    label = QLabel("hello")
    qtbot.addWidget(label)
    assert label.text() == "hello"
```

- [ ] **Step 3: Run it**

Run: `.venv/bin/pytest tests/ui -v`
Expected: 1 passed

- [ ] **Step 4: Commit**

```bash
git add pyproject.toml tests/ui
git commit -m "test: pytest-qt with offscreen Qt"
```

---

### Task 2: Worker request "select the output again"

Leaving Direct Mode leaves Line/Optical Out silent until the output is selected again (`docs/protocol.md`, "ALSA mixer"). Writing the same output twice through the normal request would be coalesced into one write, so this is its own request: switch to the other output, then back.

**Files:**
- Modify: `linuxblaster_control/device/requests.py`, `linuxblaster_control/device/worker.py`
- Test: `tests/device/test_worker.py` (add)

- [ ] **Step 1: Write the failing test**

Add to `tests/device/test_worker.py`:

```python
def test_reselect_output_switches_away_and_back(worker, fake):
    from linuxblaster_control.protocol.commands import output_write_request

    before = len(fake.written)
    worker.reselect_output()
    worker.step(timeout=0)
    writes = [r for r in fake.written[before:] if r[1] == commands.OUTPUT and r[3] == commands.SUB_WRITE]
    assert writes == [output_write_request(commands.OUTPUT_HEADPHONES), output_write_request(commands.OUTPUT_SPEAKERS)]
    assert fake.output == commands.OUTPUT_SPEAKERS
```

- [ ] **Step 2: Run it to see it fail**

Run: `.venv/bin/pytest tests/device/test_worker.py -k reselect -v`
Expected: FAIL with `AttributeError: 'DeviceWorker' object has no attribute 'reselect_output'`

- [ ] **Step 3: Implement**

In `linuxblaster_control/device/requests.py`:

Replace

```python
REFRESH = "refresh"  # request key: read everything again
# Requests that read everything anyway, so they need no extra full read.
FULL_READ_REQUESTS = {REFRESH, OUTPUT.key}
```

with

```python
REFRESH = "refresh"  # request key: read everything again
RESELECT_OUTPUT = "reselect_output"  # request key: select the current output again
# Requests that read everything anyway, so they need no extra full read.
FULL_READ_REQUESTS = {REFRESH, OUTPUT.key, RESELECT_OUTPUT}
```

In `perform`, add this branch right after the `if key == REFRESH:` branch:

```python
    elif key == RESELECT_OUTPUT:
        # Leaving Direct Mode leaves Line/Optical Out silent until the output is
        # selected again (docs/protocol.md, "ALSA mixer"). Away and back fixes it.
        update_output(session, state, changed)
        current = state.output
        if current == commands.OUTPUT_SPEAKERS:
            other = commands.OUTPUT_HEADPHONES
        else:
            other = commands.OUTPUT_SPEAKERS
        session.write(commands.output_write_request(other))
        session.write(commands.output_write_request(current))
        read_all(session, state, changed)
```

In `read_back`, change `elif key == OUTPUT.key:` to `elif key in (OUTPUT.key, RESELECT_OUTPUT):`.

In `state_keys`, add before the final `return {key}`:

```python
    if key == RESELECT_OUTPUT:
        return {OUTPUT.key}
```

In `linuxblaster_control/device/worker.py`, import `RESELECT_OUTPUT` next to `REFRESH` (from `linuxblaster_control.device.requests`) and add after `refresh()`:

```python
    def reselect_output(self) -> None:
        """Select the current output again (needed after leaving Direct Mode)."""
        self._queue(RESELECT_OUTPUT, None)
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/device -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/device tests/device/test_worker.py
git commit -m "feat(device): request to select the current output again"
```

---

### Task 3: Static mixer facts for the UI

The UI builds its sliders before the mixer is open (or when it is missing), so the verified ranges and items go into the control table.

**Files:**
- Modify: `linuxblaster_control/mixer/controls.py`
- Test: `tests/mixer/test_controls.py` (add)

- [ ] **Step 1: Write the failing test**

Add to `tests/mixer/test_controls.py`:

```python
def test_static_facts_for_the_ui():
    assert MIXER_CONTROLS["speaker_volume"].volume_range == (-64.0, 0.0)
    assert MIXER_CONTROLS["monitor_mic_volume"].volume_range == (-64.0, 9.0)
    assert MIXER_CONTROLS["record_mic_volume"].volume_range == (-48.0, 9.0)
    assert MIXER_CONTROLS["capture_source"].items == ("Line In", "External Mic", "S/PDIF In", "What U Hear")
    assert MIXER_CONTROLS["clock_source"].items == ("DSP Clock", "Stereo Direct")
    assert MIXER_CONTROLS["speaker_switch"].volume_range is None
```

- [ ] **Step 2: Run it to see it fail**

Run: `.venv/bin/pytest tests/mixer/test_controls.py -v`
Expected: FAIL with `AttributeError: ... 'volume_range'`

- [ ] **Step 3: Implement**

In `linuxblaster_control/mixer/controls.py`:

Add two fields at the end of `MixerControl` (after `status`):

```python
    # Verified on our G6 (docs/protocol.md, "ALSA mixer"); the live mixer is
    # still the authority, these let the UI build its controls up front.
    volume_range: tuple[float, float] | None = None  # dB, volumes only
    items: tuple[str, ...] = ()  # choices only
```

Change `_pair` to take and pass the range:

```python
def _pair(key: str, label: str, element: str, capture: bool, volume_range: tuple[float, float]) -> list[MixerControl]:
    return [
        MixerControl(f"{key}_switch", label, element, capture, MixerKind.SWITCH),
        MixerControl(f"{key}_volume", label, element, capture, MixerKind.VOLUME, volume_range=volume_range),
    ]
```

and the table to:

```python
OUTPUT_RANGE = (-64.0, 0.0)
MONITOR_RANGE = (-64.0, 9.0)
RECORD_RANGE = (-48.0, 9.0)

_ALL = [
    *_pair("speaker", "Output", "Speaker", False, OUTPUT_RANGE),
    *_pair("monitor_line_in", "Monitor Line In", "Line In", False, MONITOR_RANGE),
    *_pair("monitor_mic", "Monitor Mic", "External Mic", False, MONITOR_RANGE),
    *_pair("monitor_spdif", "Monitor S/PDIF In", "S/PDIF In", False, MONITOR_RANGE),
    *_pair("record_line_in", "Record Line In", "Line In", True, RECORD_RANGE),
    *_pair("record_mic", "Record Mic", "External Mic", True, RECORD_RANGE),
    *_pair("record_spdif", "Record S/PDIF In", "S/PDIF In", True, RECORD_RANGE),
    *_pair("record_what_u_hear", "Record What U Hear", "What U Hear", True, RECORD_RANGE),
    MixerControl(
        "capture_source", "Recording source", "PCM Capture Source", True, MixerKind.CHOICE,
        items=("Line In", "External Mic", "S/PDIF In", "What U Hear"),
    ),
    # "Stereo Direct" is Direct Mode (bypass of all effects): setting it makes the
    # Scout LED blink, as the manual describes Direct Mode (user saw it, 2026-11-27).
    MixerControl(
        "clock_source", "Direct Mode", "Speaker Clock Source", False, MixerKind.CHOICE,
        items=("DSP Clock", "Stereo Direct"),
    ),
]
```

Keep the existing `MIXER_CONTROLS` line and the existing `Status` import.

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/mixer/controls.py tests/mixer/test_controls.py
git commit -m "feat(mixer): static ranges and items for the UI"
```

---

### Task 4: Controls

**Files:**
- Create: `linuxblaster_control/ui/__init__.py`, `linuxblaster_control/ui/controls.py`
- Test: `tests/ui/test_controls.py`

- [ ] **Step 1: Write the failing tests**

`tests/ui/test_controls.py`:

```python
from linuxblaster_control.ui.controls import ChoiceBox, SwitchButton, ValueSlider


def decibels(value):
    return f"{value:+.1f} dB"


def test_slider_is_disabled_until_the_device_reports(qtbot):
    slider = ValueSlider("62 Hz", -12.0, 12.0, 0.5, decibels)
    qtbot.addWidget(slider)
    assert not slider.isEnabled()
    slider.set_value(3.0)
    assert slider.isEnabled()
    assert slider.value_text.text() == "+3.0 dB"


def test_device_updates_do_not_emit(qtbot):
    slider = ValueSlider("62 Hz", -12.0, 12.0, 0.5, decibels)
    qtbot.addWidget(slider)
    chosen = []
    slider.value_chosen.connect(chosen.append)
    slider.set_value(3.0)
    assert chosen == []


def test_user_moves_emit_the_value(qtbot):
    slider = ValueSlider("62 Hz", -12.0, 12.0, 0.5, decibels)
    qtbot.addWidget(slider)
    slider.set_value(0.0)
    chosen = []
    slider.value_chosen.connect(chosen.append)
    slider.slider.setValue(slider.slider.value() + 2)  # two steps of 0.5 dB
    assert chosen == [1.0]


def test_device_updates_wait_while_dragging(qtbot):
    slider = ValueSlider("62 Hz", -12.0, 12.0, 0.5, decibels)
    qtbot.addWidget(slider)
    slider.set_value(0.0)
    slider.slider.setSliderDown(True)
    slider.set_value(5.0)
    assert slider.value_text.text() == "+0.0 dB"
    slider.slider.setSliderDown(False)  # emits sliderReleased
    assert slider.value_text.text() == "+5.0 dB"


def test_unavailable_stays_disabled(qtbot):
    slider = ValueSlider("Bass", 0.0, 1.0, 0.01, lambda v: f"{round(v * 100)} %")
    qtbot.addWidget(slider)
    slider.set_value(0.5)
    slider.set_available(False)
    assert not slider.isEnabled()
    slider.set_available(True)
    assert slider.isEnabled()


def test_switch(qtbot):
    switch = SwitchButton("Bass")
    qtbot.addWidget(switch)
    chosen = []
    switch.value_chosen.connect(chosen.append)
    switch.set_value(1.0)
    assert switch.isChecked() and chosen == []
    switch.click()
    assert chosen == [0.0]


def test_choice(qtbot):
    choice = ChoiceBox("Output", {0x02: "Speakers", 0x04: "Headphones"})
    qtbot.addWidget(choice)
    chosen = []
    choice.value_chosen.connect(chosen.append)
    choice.set_value(0x04)
    assert choice.combo.currentText() == "Headphones" and chosen == []
    choice.combo.activated.emit(0)  # what Qt sends when the user picks the first item
    assert chosen == [0x02]
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_controls.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/ui/__init__.py`:

```python
"""The PySide6 user interface."""
```

`linuxblaster_control/ui/controls.py`:

```python
"""Small controls that show a device value and report what the user chooses.

Rules for all of them:
- A shown value always comes from the device (set_value). Setting a value
  never emits value_chosen; only the user's input does.
- A control stays disabled until the device has reported a value, and while
  the setting is not available (set_available).
"""

from collections.abc import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QSlider, QWidget


class _DeviceValue:
    """Enabled only when the device reported a value and the setting is available."""

    _known = False
    _available = True

    def set_available(self, available: bool) -> None:
        self._available = available
        self._update_enabled()

    def _mark_known(self) -> None:
        self._known = True
        self._update_enabled()

    def _update_enabled(self) -> None:
        self.setEnabled(self._known and self._available)


def _plain_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


class ValueSlider(QWidget, _DeviceValue):
    """A labelled slider. While the user drags, device updates wait until release."""

    value_chosen = Signal(float)

    def __init__(self, label: str, minimum: float, maximum: float, step: float, describe: Callable[[float], str]):
        super().__init__()
        self._minimum = minimum
        self._step = step
        self._describe = describe
        self._pending: float | None = None
        self.label = _plain_label(label)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, round((maximum - minimum) / step))
        self.value_text = _plain_label("—")
        self.value_text.setMinimumWidth(70)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.label, 2)
        layout.addWidget(self.slider, 5)
        layout.addWidget(self.value_text, 1)
        self.slider.valueChanged.connect(self._on_slider_moved)
        self.slider.sliderReleased.connect(self._on_released)
        self._update_enabled()

    def set_value(self, value: float) -> None:
        if self.slider.isSliderDown():
            # Don't fight the user's hand: show it when they let go.
            self._pending = value
            return
        self._show(value)

    def _show(self, value: float) -> None:
        self.slider.blockSignals(True)  # a device update is not a user choice
        self.slider.setValue(round((value - self._minimum) / self._step))
        self.slider.blockSignals(False)
        self.value_text.setText(self._describe(value))
        self._mark_known()

    def _on_slider_moved(self, position: int) -> None:
        value = self._minimum + position * self._step
        self.value_text.setText(self._describe(value))
        self.value_chosen.emit(value)

    def _on_released(self) -> None:
        if self._pending is not None:
            value, self._pending = self._pending, None
            self._show(value)


class SwitchButton(QCheckBox, _DeviceValue):
    """An on/off control. Emits 1.0 (on) or 0.0 (off)."""

    value_chosen = Signal(float)

    def __init__(self, label: str):
        super().__init__(label)
        # clicked is only sent for the user's clicks, not for setChecked().
        self.clicked.connect(self._on_clicked)
        self._update_enabled()

    def set_value(self, value: float) -> None:
        self.setChecked(value >= 0.5)
        self._mark_known()

    def _on_clicked(self, checked: bool) -> None:
        self.value_chosen.emit(1.0 if checked else 0.0)


class ChoiceBox(QWidget, _DeviceValue):
    """A labelled list of options. Emits the chosen option's code."""

    value_chosen = Signal(int)

    def __init__(self, label: str, options: dict[int, str]):
        super().__init__()
        self.label = _plain_label(label)
        self.combo = QComboBox()
        for code, name in options.items():
            self.combo.addItem(name, code)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.label, 2)
        layout.addWidget(self.combo, 6)
        # activated is only sent for the user's choices, not for setCurrentIndex().
        self.combo.activated.connect(self._on_activated)
        self._update_enabled()

    def set_value(self, code: int) -> None:
        self.combo.setCurrentIndex(self.combo.findData(code))  # -1 (blank) for an unknown code
        self._mark_known()

    def _on_activated(self, index: int) -> None:
        self.value_chosen.emit(self.combo.itemData(index))
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/ui/test_controls.py -v`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui tests/ui/test_controls.py
git commit -m "feat(ui): slider, switch and choice controls"
```

---

### Task 5: Controls from the tables, and availability

**Files:**
- Create: `linuxblaster_control/ui/feature_controls.py`, `linuxblaster_control/ui/availability.py`
- Test: `tests/ui/test_feature_controls.py`, `tests/ui/test_availability.py`

- [ ] **Step 1: Write the failing tests**

`tests/ui/test_feature_controls.py`:

```python
from linuxblaster_control.ui.controls import ChoiceBox, SwitchButton, ValueSlider
from linuxblaster_control.ui.feature_controls import decibels, feature_control, mixer_control, percent


def test_formats():
    assert percent(0.12) == "12 %"
    assert decibels(-3.0) == "-3.0 dB"
    assert decibels(2.5) == "+2.5 dB"


def test_feature_controls(qtbot):
    bass = feature_control("bass")
    level = feature_control("bass_level")
    band = feature_control("eq_62hz")
    for control in (bass, level, band):
        qtbot.addWidget(control)
    assert isinstance(bass, SwitchButton)
    assert isinstance(level, ValueSlider) and level.slider.maximum() == 100
    assert isinstance(band, ValueSlider) and band.slider.maximum() == 48  # -12..12 in 0.5 dB


def test_experimental_features_say_so(qtbot):
    control = feature_control("smart_volume")
    qtbot.addWidget(control)
    assert "experimental" in control.text()
    assert control.toolTip()


def test_mixer_controls(qtbot):
    volume = mixer_control("record_mic_volume")
    switch = mixer_control("record_mic_switch")
    source = mixer_control("capture_source")
    for control in (volume, switch, source):
        qtbot.addWidget(control)
    assert isinstance(volume, ValueSlider) and volume.slider.maximum() == 114  # -48..9 in 0.5 dB
    assert isinstance(switch, SwitchButton)
    assert isinstance(source, ChoiceBox) and source.combo.count() == 4
```

`tests/ui/test_availability.py`:

```python
from linuxblaster_control.protocol.rules import GlobalStatus
from linuxblaster_control.ui.availability import effect_availability


def status(sbx=True, scout=False):
    return GlobalStatus(sbx=sbx, scout=scout, noise_reduction=False)


def test_normal():
    availability = effect_availability(status(), direct_mode=False)
    assert availability.effects and availability.note == ""


def test_sbx_off_is_usable_with_a_note():
    availability = effect_availability(status(sbx=False), direct_mode=False)
    assert availability.effects and "switches SBX on" in availability.note


def test_scout_disables_with_a_note():
    availability = effect_availability(status(scout=True), direct_mode=False)
    assert not availability.effects and "Scout button" in availability.note


def test_direct_mode_disables_first():
    availability = effect_availability(status(scout=True), direct_mode=True)
    assert not availability.effects and "Direct Mode" in availability.note


def test_unknown_status():
    assert not effect_availability(None, direct_mode=False).effects
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_feature_controls.py tests/ui/test_availability.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/ui/feature_controls.py`:

```python
"""Build the right control for a device feature or a mixer control."""

from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.protocol.features import FEATURES, Kind, Status
from linuxblaster_control.ui.controls import ChoiceBox, SwitchButton, ValueSlider

EXPERIMENTAL_TIP = "The meaning of this setting is not confirmed yet."
LEVEL_STEP = 0.01  # the device takes any level 0..1; whole percents are enough
MIXER_STEP = 0.5  # dB; ALSA snaps to the device's own steps


def percent(value: float) -> str:
    return f"{round(value * 100)} %"


def decibels(value: float) -> str:
    return f"{value:+.1f} dB"


def plain(value: float) -> str:
    return f"{value:g}"


def feature_control(key: str):
    feature = FEATURES[key]
    experimental = feature.status is Status.EXPERIMENTAL
    label = feature.label + (" (experimental)" if experimental else "")
    if feature.kind is Kind.SWITCH:
        control = SwitchButton(label)
    elif feature.kind is Kind.LEVEL:
        control = ValueSlider(label, 0.0, 1.0, LEVEL_STEP, percent)
    elif feature.kind is Kind.DECIBEL:
        control = ValueSlider(label, feature.minimum, feature.maximum, feature.step, decibels)
    else:
        control = ValueSlider(label, feature.minimum, feature.maximum, feature.step, plain)
    if experimental:
        control.setToolTip(EXPERIMENTAL_TIP)
    return control


def mixer_control(key: str):
    control = MIXER_CONTROLS[key]
    if control.kind is MixerKind.SWITCH:
        return SwitchButton(control.label)
    if control.kind is MixerKind.CHOICE:
        return ChoiceBox(control.label, dict(enumerate(control.items)))
    low, high = control.volume_range
    return ValueSlider(control.label + " volume", low, high, MIXER_STEP, decibels)
```

`linuxblaster_control/ui/availability.py`:

```python
"""When the SBX and EQ controls can be used, and what to tell the user.

Verified device behaviour (docs/protocol.md): Direct Mode bypasses all
effects; while Scout is on, the G6 reports its Scout preset; while SBX is
off, switching an effect on switches SBX on.
"""

from dataclasses import dataclass

from linuxblaster_control.protocol.rules import GlobalStatus


@dataclass(frozen=True)
class Availability:
    effects: bool  # SBX effects and EQ can be changed
    note: str  # shown above the controls; empty for none


def effect_availability(status: GlobalStatus | None, direct_mode: bool) -> Availability:
    if direct_mode:
        return Availability(False, "Direct Mode is on: effects and EQ are bypassed. Switch it off under Playback to use them.")
    if status is None:
        return Availability(False, "Waiting for the G6…")
    if status.scout:
        return Availability(
            False,
            "Scout Mode is on: the G6 uses its Scout preset. "
            "Press the Scout button on the G6 to edit your own settings.",
        )
    if not status.sbx:
        return Availability(True, "SBX is off. Switching an effect on also switches SBX on.")
    return Availability(True, "")
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/ui -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/feature_controls.py linuxblaster_control/ui/availability.py tests/ui/test_feature_controls.py tests/ui/test_availability.py
git commit -m "feat(ui): controls from the feature tables, effect availability"
```

---

### Task 6: Bridges to the worker and the mixer

**Files:**
- Create: `linuxblaster_control/ui/device_bridge.py`, `linuxblaster_control/ui/mixer_bridge.py`
- Test: `tests/ui/test_bridges.py`

- [ ] **Step 1: Write the failing tests**

`tests/ui/test_bridges.py`:

```python
import threading

from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.device.worker import ConnectionChanged, StateChanged, WriteFailed
from linuxblaster_control.mixer.mixer import Mixer
from linuxblaster_control.ui.device_bridge import DeviceBridge
from linuxblaster_control.ui.mixer_bridge import MixerBridge

from tests.mixer.fake_backend import FakeBackend


class FakeWorker:
    def __init__(self, on_event):
        self.on_event = on_event
        self.started = self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def send_from_another_thread(self, event):
        thread = threading.Thread(target=self.on_event, args=(event,))
        thread.start()
        thread.join()


def test_device_bridge_delivers_worker_events_as_signals(qtbot):
    bridge = DeviceBridge(make_worker=FakeWorker)
    with qtbot.waitSignal(bridge.connection_changed) as blocker:
        bridge.worker.send_from_another_thread(ConnectionChanged(Connection.CONNECTED))
    assert blocker.args == [Connection.CONNECTED]

    state = DeviceState(values={"bass": 1.0})
    with qtbot.waitSignal(bridge.state_changed) as blocker:
        bridge.worker.send_from_another_thread(StateChanged(frozenset({"bass"}), state))
    assert blocker.args == [frozenset({"bass"}), state]

    with qtbot.waitSignal(bridge.write_failed) as blocker:
        bridge.worker.send_from_another_thread(WriteFailed("bass", "not connected"))
    assert blocker.args == ["bass", "not connected"]


def test_device_bridge_start_stop():
    bridge = DeviceBridge(make_worker=FakeWorker)
    bridge.start()
    bridge.stop()
    assert bridge.worker.started and bridge.worker.stopped


def test_mixer_bridge_reads_and_follows_outside_changes(qtbot):
    backend = FakeBackend()
    bridge = MixerBridge(open_mixer=lambda: Mixer(backend))
    with qtbot.waitSignal(bridge.values_changed) as blocker:
        bridge.start()
    keys, values = blocker.args
    assert "speaker_volume" in keys and values["capture_source"] == 0

    with qtbot.waitSignal(bridge.values_changed) as blocker:
        backend.change_from_outside("Speaker", False, -30.0)
    assert blocker.args[0] == frozenset({"speaker_volume"})
    bridge.stop()


def test_mixer_bridge_set_converts_types(qtbot):
    backend = FakeBackend()
    bridge = MixerBridge(open_mixer=lambda: Mixer(backend))
    bridge.start()
    bridge.set("record_mic_switch", 0.0)  # what a SwitchButton sends
    bridge.set("capture_source", 1)
    assert backend.switches[("External Mic", True)] is False
    assert backend.choices["PCM Capture Source"] == 1
    bridge.stop()


def test_mixer_bridge_without_a_card_retries(qtbot):
    bridge = MixerBridge(open_mixer=lambda: None, retry_ms=10)
    bridge.start()
    assert not bridge.available
    bridge.set("speaker_volume", -10.0)  # ignored, no crash
    bridge.stop()


def test_mixer_bridge_lost_device(qtbot):
    backend = FakeBackend()
    bridge = MixerBridge(open_mixer=lambda: Mixer(backend), retry_ms=10_000)
    bridge.start()
    backend.fail = True
    with qtbot.waitSignal(bridge.available_changed) as blocker:
        bridge.set("speaker_volume", -10.0)
    assert blocker.args == [False]
    assert not bridge.available
    bridge.stop()
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_bridges.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/ui/device_bridge.py`:

```python
"""Run the device worker and turn its events into Qt signals.

The worker calls on_event on its own thread. Emitting a signal of an object
that lives on the UI thread queues the call there, so slots run on the UI
thread and may touch widgets.
"""

from PySide6.QtCore import QObject, Signal

from linuxblaster_control.device.worker import ConnectionChanged, DeviceWorker, StateChanged, WriteFailed


class DeviceBridge(QObject):
    connection_changed = Signal(object)  # Connection
    state_changed = Signal(object, object)  # frozenset of keys, DeviceState copy
    write_failed = Signal(str, str)  # key, message

    def __init__(self, make_worker=DeviceWorker):
        super().__init__()
        self.worker = make_worker(self._on_event)

    def start(self) -> None:
        self.worker.start()

    def stop(self) -> None:
        self.worker.stop()

    def _on_event(self, event) -> None:  # runs on the worker thread
        if isinstance(event, ConnectionChanged):
            self.connection_changed.emit(event.connection)
        elif isinstance(event, StateChanged):
            self.state_changed.emit(event.keys, event.state)
        elif isinstance(event, WriteFailed):
            self.write_failed.emit(event.key, event.message)
```

`linuxblaster_control/ui/mixer_bridge.py`:

```python
"""The G6 mixer on the UI thread.

ALSA calls are short, so they run here directly. QSocketNotifiers watch the
mixer's fds for changes made elsewhere (volume knob, other apps). If the G6
disappears, the notifiers are switched off, the mixer is closed, and a timer
looks for the card again.
"""

import logging

from PySide6.QtCore import QObject, QSocketNotifier, QTimer, Signal

from linuxblaster_control.mixer.card import find_g6_card
from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.mixer.mixer import Mixer, MixerError

log = logging.getLogger(__name__)
RETRY_MS = 2000


def open_g6_mixer() -> Mixer | None:
    """The G6 mixer, or None if there is no G6 card (or no python-pyalsa)."""
    card = find_g6_card()
    if card is None:
        return None
    try:
        from linuxblaster_control.mixer.backend import PyAlsaBackend  # optional system package
    except ImportError:
        log.warning("python-pyalsa is not installed: the mixer is not available")
        return None
    try:
        return Mixer(PyAlsaBackend(card))
    except Exception as error:  # pyalsa raises several types
        raise MixerError(f"cannot open the mixer on {card}: {error}") from error


class MixerBridge(QObject):
    values_changed = Signal(object, object)  # frozenset of keys, dict of all values
    available_changed = Signal(bool)

    def __init__(self, open_mixer=open_g6_mixer, retry_ms: int = RETRY_MS):
        super().__init__()
        self._open_mixer = open_mixer
        self._mixer: Mixer | None = None
        self._notifiers: list[QSocketNotifier] = []
        self._retry = QTimer(self)
        self._retry.setInterval(retry_ms)
        self._retry.timeout.connect(self._try_open)

    @property
    def available(self) -> bool:
        return self._mixer is not None

    def start(self) -> None:
        self._try_open()
        if self._mixer is None:
            self._retry.start()

    def stop(self) -> None:
        self._retry.stop()
        self._close()

    def set(self, key: str, value) -> None:
        if self._mixer is None:
            return  # no mixer: the controls are disabled anyway
        try:
            keys = self._mixer.set(key, _typed(key, value))
        except MixerError as error:
            log.warning("mixer lost: %s", error)
            self._lost()
            return
        self._emit(keys)

    def _try_open(self) -> None:
        try:
            mixer = self._open_mixer()
            if mixer is None:
                return
            keys = mixer.read_all()
        except MixerError as error:
            log.warning("%s", error)
            return
        self._mixer = mixer
        self._retry.stop()
        for fd in mixer.fds():
            notifier = QSocketNotifier(fd, QSocketNotifier.Type.Read, self)
            notifier.activated.connect(self._on_events)
            self._notifiers.append(notifier)
        self.available_changed.emit(True)
        self._emit(keys)

    def _on_events(self) -> None:
        try:
            keys = self._mixer.handle_events()
        except MixerError as error:
            log.warning("mixer lost: %s", error)
            self._lost()
            return
        self._emit(keys)

    def _lost(self) -> None:
        # The fds stay readable after an unplug: switch the notifiers off first.
        self._close()
        self.available_changed.emit(False)
        self._retry.start()

    def _close(self) -> None:
        for notifier in self._notifiers:
            notifier.setEnabled(False)
            notifier.deleteLater()
        self._notifiers.clear()
        if self._mixer is not None:
            self._mixer.close()
            self._mixer = None

    def _emit(self, keys: set[str]) -> None:
        if keys and self._mixer is not None:
            self.values_changed.emit(frozenset(keys), dict(self._mixer.values))


def _typed(key: str, value):
    """Controls send floats; the mixer wants its own types."""
    kind = MIXER_CONTROLS[key].kind
    if kind is MixerKind.SWITCH:
        return value >= 0.5
    if kind is MixerKind.CHOICE:
        return int(value)
    return float(value)
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/ui/test_bridges.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/device_bridge.py linuxblaster_control/ui/mixer_bridge.py tests/ui/test_bridges.py
git commit -m "feat(ui): bridges from the device worker and the mixer to Qt"
```

---

### Task 7: Controller

**Files:**
- Create: `linuxblaster_control/ui/controller.py`
- Test: `tests/ui/test_controller.py`

- [ ] **Step 1: Write the failing tests**

`tests/ui/test_controller.py`:

```python
from linuxblaster_control.ui.controller import DIRECT_MODE_ON, Controller


class Recorder:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *args: self.calls.append((name, *args))


class FakeDeviceBridge:
    def __init__(self):
        self.worker = Recorder()


def make():
    device, mixer = FakeDeviceBridge(), Recorder()
    return Controller(device, mixer), device.worker, mixer


def test_device_and_mixer_requests():
    controller, worker, mixer = make()
    controller.set_feature("bass", 1.0)
    controller.set_sbx(False)
    controller.set_choice("dac_filter", 4)
    controller.set_mixer("record_mic_volume", -6.0)
    assert worker.calls == [("set_feature", "bass", 1.0), ("set_sbx", False), ("set_choice", "dac_filter", 4)]
    assert mixer.calls == [("set", "record_mic_volume", -6.0)]


def test_direct_mode_on():
    controller, worker, mixer = make()
    controller.set_direct_mode(True)
    assert mixer.calls == [("set", "clock_source", DIRECT_MODE_ON)]
    assert worker.calls == []


def test_leaving_direct_mode_selects_the_output_again():
    controller, worker, mixer = make()
    controller.set_direct_mode(False)
    assert mixer.calls == [("set", "clock_source", 0)]
    assert worker.calls == [("reselect_output",)]
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_controller.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/ui/controller.py`:

```python
"""What the panes call to change something.

Device settings go to the device worker, mixer settings to the mixer.
Direct Mode needs both: it is a mixer control, and leaving it leaves the
speakers silent until the output is selected again (docs/protocol.md).
"""

from linuxblaster_control.mixer.controls import MIXER_CONTROLS

DIRECT_MODE_ON = MIXER_CONTROLS["clock_source"].items.index("Stereo Direct")
DIRECT_MODE_OFF = MIXER_CONTROLS["clock_source"].items.index("DSP Clock")


class Controller:
    def __init__(self, device, mixer):
        self._device = device  # DeviceBridge
        self._mixer = mixer  # MixerBridge

    def set_feature(self, key: str, value: float) -> None:
        self._device.worker.set_feature(key, value)

    def set_sbx(self, on: bool) -> None:
        self._device.worker.set_sbx(on)

    def set_choice(self, key: str, code: int) -> None:
        self._device.worker.set_choice(key, code)

    def set_mixer(self, key: str, value) -> None:
        self._mixer.set(key, value)

    def set_direct_mode(self, on: bool) -> None:
        self._mixer.set("clock_source", DIRECT_MODE_ON if on else DIRECT_MODE_OFF)
        if not on:
            self._device.worker.reselect_output()
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/ui/test_controller.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/controller.py tests/ui/test_controller.py
git commit -m "feat(ui): controller with the Direct Mode rule"
```

---

### Task 8: Panes

**Files:**
- Create: `linuxblaster_control/ui/panes.py`
- Test: `tests/ui/test_panes.py`

- [ ] **Step 1: Write the failing tests**

`tests/ui/test_panes.py`:

```python
from linuxblaster_control.device.state import DeviceState
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import GlobalStatus
from linuxblaster_control.ui.availability import effect_availability
from linuxblaster_control.ui.panes import MixerPane, PlaybackPane, RecordingPane, SbxPane


class FakeController:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *args: self.calls.append((name, *args))


def state():
    values = {key: 0.0 for key in FEATURES}
    values["bass"] = 1.0
    values["eq_62hz"] = 3.0
    return DeviceState(values=values, status=GlobalStatus(True, False, True), output=0x02, dac_filter=0x01)


def test_sbx_pane_shows_values_and_sends_changes(qtbot):
    controller = FakeController()
    pane = SbxPane(controller)
    qtbot.addWidget(pane)
    pane.show_device(frozenset(FEATURES), state())
    pane.show_status(state().status)
    assert pane.device_controls["bass"].isChecked()
    assert pane.device_controls["eq_62hz"].value_text.text() == "+3.0 dB"
    pane.device_controls["bass"].click()
    pane.sbx.click()
    assert controller.calls == [("set_feature", "bass", 0.0), ("set_sbx", False)]


def test_sbx_pane_availability(qtbot):
    pane = SbxPane(FakeController())
    qtbot.addWidget(pane)
    pane.show_device(frozenset(FEATURES), state())
    pane.show_availability(effect_availability(GlobalStatus(False, True, False), direct_mode=False))
    assert not pane.device_controls["bass"].isEnabled()
    assert "Scout button" in pane.note.text()


def test_playback_pane(qtbot):
    controller = FakeController()
    pane = PlaybackPane(controller)
    qtbot.addWidget(pane)
    pane.show_device(frozenset({"output", "dac_filter"}), state())
    pane.show_mixer(frozenset({"clock_source"}), {"clock_source": 1})
    assert pane.output.combo.currentText() == "Speakers"
    assert pane.direct_mode.isChecked()
    pane.direct_mode.click()  # switch Direct Mode off
    pane.dac_filter.combo.activated.emit(2)  # third item
    assert controller.calls[0] == ("set_direct_mode", False)
    assert controller.calls[1][:2] == ("set_choice", "dac_filter")


def test_recording_and_mixer_panes(qtbot):
    controller = FakeController()
    recording, mixer = RecordingPane(controller), MixerPane(controller)
    qtbot.addWidget(recording)
    qtbot.addWidget(mixer)
    values = {"capture_source": 1, "record_mic_volume": -6.0, "speaker_volume": -31.0, "speaker_switch": True}
    recording.show_mixer(frozenset(values), values)
    mixer.show_mixer(frozenset(values), values)
    assert recording.mixer_controls["capture_source"].combo.currentText() == "External Mic"
    assert mixer.mixer_controls["speaker_volume"].value_text.text() == "-31.0 dB"
    mixer.mixer_controls["speaker_switch"].click()
    assert controller.calls == [("set_mixer", "speaker_switch", 0.0)]
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_panes.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/ui/panes.py`:

```python
"""The panes of the main window: one column of controls per area."""

from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from linuxblaster_control.autoeq.fit import BAND_KEYS
from linuxblaster_control.protocol.features import DAC_FILTER, OUTPUT
from linuxblaster_control.ui.availability import Availability
from linuxblaster_control.ui.controller import DIRECT_MODE_ON
from linuxblaster_control.ui.controls import ChoiceBox, SwitchButton
from linuxblaster_control.ui.feature_controls import feature_control, mixer_control

# Each effect: its switch, then its other settings.
EFFECTS = [
    ("surround", ["surround_level", "surround_distance"]),
    ("dialog_plus", ["dialog_plus_level"]),
    ("smart_volume", ["smart_volume_level"]),
    ("crystalizer", ["crystalizer_level"]),
    ("bass", ["bass_level"]),
]
MONITOR_KEYS = ["monitor_line_in", "monitor_mic", "monitor_spdif"]
RECORD_KEYS = ["record_line_in", "record_mic", "record_spdif", "record_what_u_hear"]


def _heading(text: str) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    font = QFont(label.font())
    font.setBold(True)
    label.setFont(font)
    return label


class SettingsPane(QWidget):
    """A column of controls. Device and mixer values flow in; changes go to the controller."""

    def __init__(self, title: str, controller):
        super().__init__()
        self._controller = controller
        self.device_controls: dict = {}
        self.mixer_controls: dict = {}
        self._layout = QVBoxLayout(self)
        self._layout.addWidget(_heading(title))
        self.note = QLabel("")
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        self.note.hide()
        self._layout.addWidget(self.note)

    # --- building --------------------------------------------------------------

    def add_heading(self, text: str) -> None:
        self._layout.addWidget(_heading(text))

    def add_widget(self, widget) -> None:
        self._layout.addWidget(widget)

    def add_feature(self, key: str) -> None:
        control = feature_control(key)
        control.value_chosen.connect(partial(self._controller.set_feature, key))
        self.device_controls[key] = control
        self._layout.addWidget(control)

    def add_mixer(self, key: str) -> None:
        control = mixer_control(key)
        control.value_chosen.connect(partial(self._controller.set_mixer, key))
        self.mixer_controls[key] = control
        self._layout.addWidget(control)

    def finish(self) -> None:
        self._layout.addStretch(1)

    # --- values from the device -------------------------------------------------

    def show_device(self, keys, state) -> None:
        for key in keys:
            control = self.device_controls.get(key)
            if control is not None and key in state.values:
                control.set_value(state.values[key])

    def show_mixer(self, keys, values) -> None:
        for key in keys:
            control = self.mixer_controls.get(key)
            if control is not None and key in values:
                control.set_value(values[key])

    def set_note(self, text: str) -> None:
        self.note.setText(text)
        self.note.setVisible(bool(text))


class SbxPane(SettingsPane):
    def __init__(self, controller):
        super().__init__("SBX effects and equalizer", controller)
        self.sbx = SwitchButton("SBX")
        self.sbx.value_chosen.connect(lambda value: controller.set_sbx(value >= 0.5))
        self.add_widget(self.sbx)
        for switch, settings in EFFECTS:
            self.add_feature(switch)
            for key in settings:
                self.add_feature(key)
        self.add_heading("Equalizer")
        self.add_feature("eq")
        self.add_feature("eq_preamp")
        for key in BAND_KEYS:
            self.add_feature(key)
        self.finish()

    def show_status(self, status) -> None:
        self.sbx.set_value(1.0 if status.sbx else 0.0)

    def show_availability(self, availability: Availability) -> None:
        for control in self.device_controls.values():
            control.set_available(availability.effects)
        self.sbx.set_available(availability.effects)
        self.set_note(availability.note)


class PlaybackPane(SettingsPane):
    def __init__(self, controller):
        super().__init__("Playback", controller)
        self.output = ChoiceBox(OUTPUT.label, OUTPUT.options)
        self.output.value_chosen.connect(partial(controller.set_choice, OUTPUT.key))
        self.dac_filter = ChoiceBox(DAC_FILTER.label, DAC_FILTER.options)
        self.dac_filter.value_chosen.connect(partial(controller.set_choice, DAC_FILTER.key))
        self.direct_mode = SwitchButton("Direct Mode (bypasses all effects and EQ)")
        self.direct_mode.value_chosen.connect(lambda value: controller.set_direct_mode(value >= 0.5))
        for widget in (self.output, self.dac_filter, self.direct_mode):
            self.add_widget(widget)
        self.finish()

    def show_device(self, keys, state) -> None:
        if OUTPUT.key in keys and state.output is not None:
            self.output.set_value(state.output)
        if DAC_FILTER.key in keys and state.dac_filter is not None:
            self.dac_filter.set_value(state.dac_filter)

    def show_mixer(self, keys, values) -> None:
        if "clock_source" in keys and "clock_source" in values:
            self.direct_mode.set_value(1.0 if values["clock_source"] == DIRECT_MODE_ON else 0.0)

    def set_mixer_available(self, available: bool) -> None:
        self.direct_mode.set_available(available)


class RecordingPane(SettingsPane):
    def __init__(self, controller):
        super().__init__("Recording", controller)
        self.add_feature("noise_reduction")
        self.add_feature("noise_reduction_level")
        self.add_heading("Recording source and levels")
        self.add_mixer("capture_source")
        for key in RECORD_KEYS:
            self.add_mixer(key + "_switch")
            self.add_mixer(key + "_volume")
        self.finish()


class MixerPane(SettingsPane):
    def __init__(self, controller):
        super().__init__("Mixer", controller)
        self.add_mixer("speaker_switch")
        self.add_mixer("speaker_volume")
        self.add_heading("Monitoring (hear an input on the output)")
        for key in MONITOR_KEYS:
            self.add_mixer(key + "_switch")
            self.add_mixer(key + "_volume")
        self.finish()
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/ui/test_panes.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/panes.py tests/ui/test_panes.py
git commit -m "feat(ui): SBX, playback, recording and mixer panes"
```

---

### Task 9: Main window

> Revised after code review and the first live run: see commits 5e90c40, 8a85339.

**Files:**
- Create: `linuxblaster_control/ui/window.py`
- Test: `tests/ui/test_window.py`

- [ ] **Step 1: Write the failing tests**

`tests/ui/test_window.py`:

```python
from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import GlobalStatus
from linuxblaster_control.ui.window import MainWindow

from tests.ui.test_panes import FakeController


def state(scout=False):
    return DeviceState(
        connection=Connection.CONNECTED,
        values={key: 0.0 for key in FEATURES},
        status=GlobalStatus(sbx=True, scout=scout, noise_reduction=True),
        output=0x02,
        dac_filter=0x01,
    )


def make(qtbot):
    window = MainWindow(FakeController())
    qtbot.addWidget(window)
    return window


def test_starts_on_the_connection_page(qtbot):
    window = make(qtbot)
    assert window.pages.currentIndex() == 0
    assert "No Sound BlasterX G6 found" in window.connection_page.text()


def test_no_permission_says_what_to_do(qtbot):
    window = make(qtbot)
    window.show_connection(Connection.NO_PERMISSION)
    assert "access rule" in window.connection_page.text()


def test_connected_shows_the_panes_and_values(qtbot):
    window = make(qtbot)
    window.show_connection(Connection.CONNECTED)
    window.show_device_state(frozenset(FEATURES) | {"status", "output", "dac_filter"}, state())
    assert window.pages.currentIndex() == 1
    assert window.sbx_pane.device_controls["bass"].isEnabled()
    assert "Speakers" in window.status_text.text()


def test_scout_disables_the_effects(qtbot):
    window = make(qtbot)
    window.show_device_state(frozenset(FEATURES) | {"status"}, state(scout=True))
    assert not window.sbx_pane.device_controls["bass"].isEnabled()


def test_direct_mode_disables_the_effects(qtbot):
    window = make(qtbot)
    window.show_device_state(frozenset(FEATURES) | {"status"}, state())
    window.show_mixer_values(frozenset({"clock_source"}), {"clock_source": 1})
    assert not window.sbx_pane.device_controls["bass"].isEnabled()
    assert "Direct Mode" in window.sbx_pane.note.text()


def test_mixer_missing_disables_mixer_controls(qtbot):
    window = make(qtbot)
    window.show_mixer_values(frozenset({"speaker_volume"}), {"speaker_volume": -31.0})
    window.show_mixer_available(False)
    assert not window.mixer_pane.mixer_controls["speaker_volume"].isEnabled()


def test_write_failed_is_shown(qtbot):
    window = make(qtbot)
    window.show_write_failed("bass", "not connected")
    assert "Bass" in window.statusBar().currentMessage()


def test_navigation(qtbot):
    window = make(qtbot)
    window.nav.setCurrentRow(2)
    assert window.stack.currentIndex() == 2
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/ui/test_window.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/ui/window.py`:

```python
"""The main window: navigation on the left, one pane at a time on the right.

Until the G6 is connected, a page says what's wrong and what to do.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QMainWindow, QScrollArea, QStackedWidget, QWidget

from linuxblaster_control.device.state import Connection
from linuxblaster_control.protocol.features import FEATURES, OUTPUT
from linuxblaster_control.mixer.controls import MIXER_CONTROLS
from linuxblaster_control.ui.availability import effect_availability
from linuxblaster_control.ui.controller import DIRECT_MODE_ON
from linuxblaster_control.ui.panes import MixerPane, PlaybackPane, RecordingPane, SbxPane

CONNECTION_TEXT = {
    Connection.NOT_FOUND: "No Sound BlasterX G6 found.\n\nConnect it with a USB data cable and switch it on. "
    "The app connects by itself.",
    Connection.NO_PERMISSION: "No permission to control the G6.\n\nInstall the access rule (see the README), "
    "then unplug the G6 and plug it back in.",
    Connection.NOT_ANSWERING: "The G6 is not answering.\n\nUnplug it and plug it back in.",
}
NAVIGATION = ["SBX & EQ", "Playback", "Recording", "Mixer"]


def _on(flag: bool) -> str:
    return "on" if flag else "off"


class MainWindow(QMainWindow):
    def __init__(self, controller):
        super().__init__()
        self.setWindowTitle("Linuxblaster Control")
        self.sbx_pane = SbxPane(controller)
        self.playback_pane = PlaybackPane(controller)
        self.recording_pane = RecordingPane(controller)
        self.mixer_pane = MixerPane(controller)
        self.panes = [self.sbx_pane, self.playback_pane, self.recording_pane, self.mixer_pane]

        self.nav = QListWidget()
        self.nav.addItems(NAVIGATION)
        self.nav.setFixedWidth(150)
        self.stack = QStackedWidget()
        for pane in self.panes:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(pane)
            self.stack.addWidget(scroll)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)

        main = QWidget()
        layout = QHBoxLayout(main)
        layout.addWidget(self.nav)
        layout.addWidget(self.stack, 1)

        self.connection_page = QLabel()
        self.connection_page.setTextFormat(Qt.TextFormat.PlainText)
        self.connection_page.setWordWrap(True)
        self.connection_page.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.connection_page)
        self.pages.addWidget(main)
        self.setCentralWidget(self.pages)

        self.status_text = QLabel()
        self.status_text.setTextFormat(Qt.TextFormat.PlainText)
        self.statusBar().addPermanentWidget(self.status_text)

        self._state = None
        self._direct_mode = False
        self.resize(900, 650)
        self.show_connection(Connection.NOT_FOUND)

    # --- slots for the bridges ---------------------------------------------------

    def show_connection(self, connection: Connection) -> None:
        if connection is Connection.CONNECTED:
            self.pages.setCurrentIndex(1)
        else:
            self.connection_page.setText(CONNECTION_TEXT[connection])
            self.pages.setCurrentIndex(0)
        self.status_text.setText(f"G6: {connection.value}")

    def show_device_state(self, keys, state) -> None:
        self._state = state
        for pane in self.panes:
            pane.show_device(keys, state)
        if "status" in keys and state.status is not None:
            self.sbx_pane.show_status(state.status)
        self._update_availability()
        self._update_status_text()

    def show_mixer_values(self, keys, values) -> None:
        for pane in self.panes:
            pane.show_mixer(keys, values)
        if "clock_source" in keys:
            self._direct_mode = values.get("clock_source") == DIRECT_MODE_ON
            self._update_availability()
            self._update_status_text()

    def show_mixer_available(self, available: bool) -> None:
        for pane in self.panes:
            for control in pane.mixer_controls.values():
                control.set_available(available)
        self.playback_pane.set_mixer_available(available)

    def show_write_failed(self, key: str, message: str) -> None:
        label = FEATURES[key].label if key in FEATURES else MIXER_CONTROLS[key].label if key in MIXER_CONTROLS else key
        self.statusBar().showMessage(f"Could not change {label}: {message}", 5000)

    # --- helpers ---------------------------------------------------------------------

    def _update_availability(self) -> None:
        status = self._state.status if self._state is not None else None
        self.sbx_pane.show_availability(effect_availability(status, self._direct_mode))

    def _update_status_text(self) -> None:
        state = self._state
        if state is None or state.status is None:
            return
        parts = [
            "G6: connected",
            OUTPUT.options.get(state.output, "unknown output"),
            f"SBX {_on(state.status.sbx)}",
            f"Scout {_on(state.status.scout)}",
        ]
        if self._direct_mode:
            parts.append("Direct Mode")
        self.status_text.setText(" · ".join(parts))
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/ui/test_window.py -v`
Expected: 8 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/window.py tests/ui/test_window.py
git commit -m "feat(ui): main window with navigation, connection page and status bar"
```

---

### Task 10: Start the app, live check

**Files:**
- Create: `linuxblaster_control/ui/app.py`, `linuxblaster_control/__main__.py`
- Test: `tests/ui/test_app.py`

- [ ] **Step 1: Write the failing test**

`tests/ui/test_app.py`:

```python
from linuxblaster_control.device.state import Connection
from linuxblaster_control.device.worker import ConnectionChanged
from linuxblaster_control.ui.app import build

from tests.ui.test_bridges import FakeWorker


def test_build_wires_everything(qtbot):
    window, device, mixer = build(make_worker=FakeWorker, open_mixer=lambda: None)
    qtbot.addWidget(window)
    device.worker.send_from_another_thread(ConnectionChanged(Connection.CONNECTED))
    qtbot.waitUntil(lambda: window.pages.currentIndex() == 1)
    mixer.stop()
```

- [ ] **Step 2: Run it to see it fail**

Run: `.venv/bin/pytest tests/ui/test_app.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/ui/app.py`:

```python
"""Start the app: build the window and the bridges, wire them, run."""

import logging
import sys

from PySide6.QtWidgets import QApplication

from linuxblaster_control.device.worker import DeviceWorker
from linuxblaster_control.ui.controller import Controller
from linuxblaster_control.ui.device_bridge import DeviceBridge
from linuxblaster_control.ui.mixer_bridge import MixerBridge, open_g6_mixer
from linuxblaster_control.ui.window import MainWindow


def build(make_worker=DeviceWorker, open_mixer=open_g6_mixer):
    """The window and its bridges, connected (not started). Tests pass fakes."""
    device = DeviceBridge(make_worker=make_worker)
    mixer = MixerBridge(open_mixer=open_mixer)
    window = MainWindow(Controller(device, mixer))
    device.connection_changed.connect(window.show_connection)
    device.state_changed.connect(window.show_device_state)
    device.write_failed.connect(window.show_write_failed)
    mixer.values_changed.connect(window.show_mixer_values)
    mixer.available_changed.connect(window.show_mixer_available)
    return window, device, mixer


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    app = QApplication(argv if argv is not None else sys.argv)
    window, device, mixer = build()
    app.aboutToQuit.connect(device.stop)
    app.aboutToQuit.connect(mixer.stop)
    window.show()
    device.start()
    mixer.start()
    return app.exec()
```

`linuxblaster_control/__main__.py`:

```python
"""python -m linuxblaster_control"""

import sys

from linuxblaster_control.ui.app import main

sys.exit(main())
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/ui/app.py linuxblaster_control/__main__.py tests/ui/test_app.py
git commit -m "feat(ui): start the app"
```

- [ ] **Step 6: Live check with the user**

Ask the user first. Then start the app on their desktop:

```bash
.venv/bin/python -m linuxblaster_control
```

Ask the user to check, and record their answers in `docs/evidence/ui-live-2026-11-27.txt`:

1. The window opens and shows "G6: connected · Speakers · SBX off · Scout off".
2. Values match the device (EQ off, Crystalizer level 50 %, Surround level 12 %, mixer Output -31 dB).
3. Pressing Scout on the G6 → SBX & EQ pane greys out with the Scout note; pressing again → back.
4. Moving the Output volume knob on the G6 → the Mixer pane's Output volume follows.
5. Optional, with music at normal volume: Playback → Direct Mode on (Scout LED blinks), then off → **sound continues** (the app selected the output again).

Commit the evidence:

```bash
git add docs/evidence/ui-live-2026-11-27.txt
git commit -m "docs: first live UI check"
```

---

## Done when

- `.venv/bin/pytest` passes.
- The app connects to the G6, shows live values, follows the Scout button and the volume knob, and leaving Direct Mode keeps the sound (user-confirmed).
