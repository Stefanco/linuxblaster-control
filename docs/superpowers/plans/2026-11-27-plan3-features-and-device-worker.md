# Plan 3: Feature Table, Rules, State and Device Worker — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Qt-free background worker that owns the G6: it connects and reconnects, reads the full state, applies queued (coalesced) changes, follows the device's own notifications (buttons, output switch), and reports everything as events. Built on a feature table and rules taken only from verified evidence.

**Architecture:** `protocol/features.py` (what the app controls) and `protocol/rules.py` (device behaviour) are pure. `device/state.py` is a pure model updated from frames. `device/connection.py` opens the device and reads everything. `device/worker.py` runs one thread that waits with `poll()` on the hidraw fd and a wake-up pipe. A fake G6 (`tests/device/fake_g6.py`) lets all of it be tested without hardware. The UI (Plan 6) will bridge the worker's events into Qt signals.

**Tech Stack:** Python 3.11+, stdlib (`threading`, `select`, `os`), pytest.

**Evidence:** `docs/protocol.md` — sections "Write tests", "Status mask, Scout Mode and presets", "SBX effects identified by ear", "Claims from the spec".

---

## Roadmap change

| Plan | Content |
|---|---|
| 1, 2 | done |
| **3 (this)** | feature table, rules, state, connection, worker, fake G6, `watch` tool |
| 3b | ALSA mixer (needs `python-pyalsa`; G6 controls listed below) |
| 4 | AutoEq |
| 5 | Profiles |
| 6 | UI |
| 7–9 | tray/CLI/access, packaging, cold boot |

ALSA facts for Plan 3b (read-only, `amixer -c G6`, 2026-11-27): controls `PCM Capture Source` (enum: Line In, External Mic, S/PDIF In, What U Hear), Line In / External Mic / S/PDIF In each with Playback and Capture Switch + Volume (dB ranges -64..+9 playback, -48..+9 capture), `Input Gain Control` (0–3), `Speaker Clock Source` (enum: DSP Clock, Stereo Direct — likely Direct Mode).

## Rules for this plan

- Features enter the table only from `docs/protocol.md`. Status `VERIFIED` = read/write checked on our device **and** meaning confirmed (by ear, by the user watching the device, or by an official-software capture name). `EXPERIMENTAL` = read/write checked, meaning a guess.
- No new commands. The worker sends only commands verified in Plan 2.
- Never run anything from `reference/`.
- Only Task 9 touches the real device, and it only reads.

## File structure

| File | Responsibility |
|---|---|
| `linuxblaster_control/protocol/features.py` | Feature table: keys, labels, addresses, ranges, status |
| `linuxblaster_control/protocol/rules.py` | Status-mask decoding, write order, when reads show user values |
| `linuxblaster_control/device/state.py` | `DeviceState`: values, status, output, filter, connection; updated from frames |
| `linuxblaster_control/device/session.py` | (modify) bounded traffic log |
| `linuxblaster_control/device/connection.py` | Open + ping with retries; read everything |
| `linuxblaster_control/device/worker.py` | The worker thread, request queue, events |
| `linuxblaster_control/tools/watch.py` | Read-only live view of worker events |
| `tests/device/fake_g6.py` | Simulated G6 for tests |
| `tests/...` | One test file per module |

---

### Task 1: Feature table

**Files:**
- Create: `linuxblaster_control/protocol/features.py`
- Test: `tests/protocol/test_features.py`

- [ ] **Step 1: Write the failing tests**

`tests/protocol/test_features.py`:

```python
import pytest

from linuxblaster_control.protocol.commands import DAC_FILTERS, OUTPUT_HEADPHONES, OUTPUT_SPEAKERS
from linuxblaster_control.protocol.features import (
    CHOICES,
    FEATURES,
    FEATURES_BY_PARAM,
    Kind,
    Status,
    _by_key,
)
from linuxblaster_control.protocol.params import Param


def test_table_size_and_unique_addresses():
    assert len(FEATURES) == 25
    assert len(FEATURES_BY_PARAM) == 25


def test_verified_effect_addresses():
    assert FEATURES["surround"].param == Param(0x96, 0x00)
    assert FEATURES["dialog_plus"].param == Param(0x96, 0x02)
    assert FEATURES["crystalizer"].param == Param(0x96, 0x07)
    assert FEATURES["bass"].param == Param(0x96, 0x18)
    assert FEATURES["bass_level"].param == Param(0x96, 0x19)
    assert FEATURES["eq"].param == Param(0x96, 0x09)
    assert FEATURES["noise_reduction"].param == Param(0x95, 0x04)


def test_eq_bands():
    bands = [feature for feature in FEATURES.values() if feature.key.startswith("eq_") and feature.kind is Kind.DECIBEL and feature.key != "eq_preamp"]
    assert [band.param for band in bands] == [Param(0x96, 0x0B + i) for i in range(10)]
    assert FEATURES["eq_62hz"].param == Param(0x96, 0x0C)
    assert FEATURES["eq_62hz"].status is Status.VERIFIED
    assert FEATURES["eq_1khz"].status is Status.EXPERIMENTAL
    assert all((band.minimum, band.maximum, band.step) == (-12.0, 12.0, 0.5) for band in bands)


def test_preamp_range():
    preamp = FEATURES["eq_preamp"]
    assert (preamp.minimum, preamp.maximum, preamp.step) == (-6.0, 6.0, 0.5)


def test_unconfirmed_meanings_are_experimental():
    for key in ["smart_volume", "smart_volume_level", "eq_preamp", "surround_distance"]:
        assert FEATURES[key].status is Status.EXPERIMENTAL


def test_switches():
    for feature in FEATURES.values():
        if feature.kind is Kind.SWITCH:
            assert (feature.minimum, feature.maximum) == (0.0, 1.0)


def test_clamp():
    assert FEATURES["eq_62hz"].clamp(20.0) == 12.0
    assert FEATURES["eq_62hz"].clamp(-20.0) == -12.0
    assert FEATURES["bass_level"].clamp(0.4) == 0.4


def test_choices():
    assert CHOICES["output"].options == {OUTPUT_SPEAKERS: "Speakers", OUTPUT_HEADPHONES: "Headphones"}
    assert CHOICES["dac_filter"].options == DAC_FILTERS


def test_duplicate_keys_are_refused():
    feature = FEATURES["bass"]
    with pytest.raises(ValueError, match="duplicate"):
        _by_key([feature, feature])
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/protocol/test_features.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/protocol/features.py`:

```python
"""The G6 features the app controls: addresses, ranges and how sure we are.

Status (evidence in docs/protocol.md):
  VERIFIED      read/write checked on our device, and the meaning confirmed
                (by ear, by the user watching the device, or by the name of an
                official-software capture)
  EXPERIMENTAL  read/write checked, but the meaning is a guess
"""

from dataclasses import dataclass
from enum import Enum

from linuxblaster_control.protocol.commands import DAC_FILTERS, OUTPUT_HEADPHONES, OUTPUT_SPEAKERS
from linuxblaster_control.protocol.params import Param


class Kind(Enum):
    SWITCH = "switch"  # 0.0 = off, 1.0 = on
    LEVEL = "level"  # 0.0 .. 1.0, shown as percent
    DECIBEL = "decibel"
    NUMBER = "number"


class Status(Enum):
    VERIFIED = "verified"
    EXPERIMENTAL = "experimental"


@dataclass(frozen=True)
class Feature:
    key: str
    label: str
    param: Param
    kind: Kind
    minimum: float
    maximum: float
    step: float | None  # None: any value in the range
    status: Status
    group: str  # "sbx", "eq" or "voice"

    def clamp(self, value: float) -> float:
        return min(max(value, self.minimum), self.maximum)


@dataclass(frozen=True)
class Choice:
    key: str
    label: str
    options: dict[int, str]
    status: Status


def _switch(key: str, label: str, param: Param, status=Status.VERIFIED, group="sbx") -> Feature:
    return Feature(key, label, param, Kind.SWITCH, 0.0, 1.0, 1.0, status, group)


def _level(key: str, label: str, param: Param, status=Status.VERIFIED, group="sbx") -> Feature:
    return Feature(key, label, param, Kind.LEVEL, 0.0, 1.0, None, status, group)


EQ_BAND_LABELS = ("31 Hz", "62 Hz", "125 Hz", "250 Hz", "500 Hz", "1 kHz", "2 kHz", "4 kHz", "8 kHz", "16 kHz")


def _eq_bands() -> list[Feature]:
    bands = []
    for index, label in enumerate(EQ_BAND_LABELS):
        # 62 Hz is named by an official-software capture (set_eq_62hz_0db);
        # the other bands' order is inferred from it.
        status = Status.VERIFIED if label == "62 Hz" else Status.EXPERIMENTAL
        key = "eq_" + label.replace(" ", "").lower()
        bands.append(Feature(key, label, Param(0x96, 0x0B + index), Kind.DECIBEL, -12.0, 12.0, 0.5, status, "eq"))
    return bands


_ALL = [
    _switch("surround", "Surround", Param(0x96, 0x00)),
    _level("surround_level", "Surround level", Param(0x96, 0x01)),
    Feature("surround_distance", "Surround distance", Param(0x96, 0x17), Kind.NUMBER, 10.0, 300.0, 0.5, Status.EXPERIMENTAL, "sbx"),
    _switch("dialog_plus", "Dialog+", Param(0x96, 0x02)),
    _level("dialog_plus_level", "Dialog+ level", Param(0x96, 0x03)),
    _switch("smart_volume", "Smart Volume", Param(0x96, 0x04), Status.EXPERIMENTAL),
    _level("smart_volume_level", "Smart Volume level", Param(0x96, 0x05), Status.EXPERIMENTAL),
    _switch("crystalizer", "Crystalizer", Param(0x96, 0x07)),
    _level("crystalizer_level", "Crystalizer level", Param(0x96, 0x08)),
    _switch("bass", "Bass", Param(0x96, 0x18)),
    _level("bass_level", "Bass level", Param(0x96, 0x19)),
    _switch("eq", "Equalizer", Param(0x96, 0x09), group="eq"),
    Feature("eq_preamp", "Preamp", Param(0x96, 0x0A), Kind.DECIBEL, -6.0, 6.0, 0.5, Status.EXPERIMENTAL, "eq"),
    *_eq_bands(),
    _switch("noise_reduction", "Noise reduction", Param(0x95, 0x04), group="voice"),
    _level("noise_reduction_level", "Noise reduction level", Param(0x95, 0x05), group="voice"),
]


def _by_key(features: list[Feature]) -> dict[str, Feature]:
    table: dict[str, Feature] = {}
    for feature in features:
        if feature.key in table:
            raise ValueError(f"duplicate feature key {feature.key!r}")
        table[feature.key] = feature
    return table


FEATURES: dict[str, Feature] = _by_key(_ALL)
FEATURES_BY_PARAM: dict[Param, Feature] = {feature.param: feature for feature in _ALL}

OUTPUT = Choice("output", "Output", {OUTPUT_SPEAKERS: "Speakers", OUTPUT_HEADPHONES: "Headphones"}, Status.VERIFIED)
DAC_FILTER = Choice("dac_filter", "DAC filter", dict(DAC_FILTERS), Status.VERIFIED)
CHOICES: dict[str, Choice] = {OUTPUT.key: OUTPUT, DAC_FILTER.key: DAC_FILTER}
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/protocol/test_features.py -v`
Expected: 9 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/protocol/features.py tests/protocol/test_features.py
git commit -m "feat(protocol): feature table from verified evidence"
```

---

### Task 2: Rules

**Files:**
- Create: `linuxblaster_control/protocol/rules.py`
- Test: `tests/protocol/test_rules.py`

- [ ] **Step 1: Write the failing tests**

`tests/protocol/test_rules.py`:

```python
import pytest

from linuxblaster_control.protocol.rules import (
    SBX,
    GlobalStatus,
    decode_status_mask,
    user_values_readable,
    write_order,
)


def test_decode_status_mask():
    # docs/protocol.md: bit 0 SBX, bit 1 Scout, bit 2 noise reduction
    assert decode_status_mask(0x06) == GlobalStatus(sbx=False, scout=True, noise_reduction=True)
    assert decode_status_mask(0x05) == GlobalStatus(sbx=True, scout=False, noise_reduction=True)
    assert decode_status_mask(0x00) == GlobalStatus(sbx=False, scout=False, noise_reduction=False)


def test_user_values_readable_only_with_sbx_on_and_scout_off():
    assert user_values_readable(GlobalStatus(sbx=True, scout=False, noise_reduction=False))
    assert not user_values_readable(GlobalStatus(sbx=False, scout=False, noise_reduction=False))
    assert not user_values_readable(GlobalStatus(sbx=False, scout=True, noise_reduction=False))


def test_write_order_levels_then_switches_then_sbx():
    changes = {SBX: 0.0, "bass": 1.0, "bass_level": 0.5, "eq": 1.0, "eq_62hz": 3.0}
    assert write_order(changes) == [
        ("bass_level", 0.5),
        ("eq_62hz", 3.0),
        ("bass", 1.0),
        ("eq", 1.0),
        (SBX, 0.0),
    ]


def test_write_order_refuses_unknown_keys():
    with pytest.raises(KeyError):
        write_order({"volume_to_eleven": 11.0})
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/protocol/test_rules.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/protocol/rules.py`:

```python
"""Device behaviour the app has to respect. Verified on our device (docs/protocol.md)."""

from dataclasses import dataclass

from linuxblaster_control.protocol.features import FEATURES, Kind

SBX_BIT = 0x01
SCOUT_BIT = 0x02
NOISE_REDUCTION_BIT = 0x04

# Pseudo-feature key for the SBX master switch. It is a command (26 07), not a parameter.
SBX = "sbx"


@dataclass(frozen=True)
class GlobalStatus:
    sbx: bool
    scout: bool
    noise_reduction: bool


def decode_status_mask(mask: int) -> GlobalStatus:
    return GlobalStatus(
        sbx=bool(mask & SBX_BIT),
        scout=bool(mask & SCOUT_BIT),
        noise_reduction=bool(mask & NOISE_REDUCTION_BIT),
    )


def user_values_readable(status: GlobalStatus) -> bool:
    """Whether reading the SBX parameters returns the user's own settings.

    While SBX is off, effect switches read 0 although the device remembers
    them. While Scout is on, reads return the Scout preset instead.
    """
    return status.sbx and not status.scout


def write_order(changes: dict[str, float]) -> list[tuple[str, float]]:
    """The order to write several settings in, e.g. when applying a profile.

    1. levels, decibels and numbers: no side effects
    2. switches: switching an effect on also switches SBX on
    3. SBX master last, so it ends up as asked
    The order within each group is kept.
    """

    def rank(key: str) -> int:
        if key == SBX:
            return 2
        if FEATURES[key].kind is Kind.SWITCH:
            return 1
        return 0

    return sorted(changes.items(), key=lambda item: rank(item[0]))
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/protocol/test_rules.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/protocol/rules.py tests/protocol/test_rules.py
git commit -m "feat(protocol): status mask decoding and write order rules"
```

---

### Task 3: Device state model

**Files:**
- Create: `linuxblaster_control/device/state.py`
- Test: `tests/device/test_state.py`

- [ ] **Step 1: Write the failing tests**

`tests/device/test_state.py`:

```python
from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.protocol.frames import Frame, parse_frame
from linuxblaster_control.protocol.rules import GlobalStatus

h = bytes.fromhex


def frame(text):
    # The real device always sends full 64-byte reports.
    return parse_frame(h(text).ljust(64, b"\x00"))


def test_value_report_updates_known_features():
    state = DeviceState()
    changed = state.apply(frame("5a 11 08 01 00 96 18 00 00 80 3f"))
    assert changed == {"bass"}
    assert state.values["bass"] == 1.0


def test_unchanged_value_is_not_reported():
    state = DeviceState()
    state.apply(frame("5a 11 08 01 00 96 18 00 00 80 3f"))
    assert state.apply(frame("5a 11 08 01 00 96 18 00 00 80 3f")) == set()


def test_unknown_params_are_ignored():
    # 96:70 appears in output-switch batches but is not a feature
    assert DeviceState().apply(frame("5a 11 08 01 00 96 70 00 00 00 40")) == set()


def test_status_mask_report():
    state = DeviceState()
    assert state.apply(frame("5a 26 0b 08 ff ff 06 00 00 00 00 00 00 00")) == {"status"}
    assert state.status == GlobalStatus(sbx=False, scout=True, noise_reduction=True)


def test_output_and_filter_reports():
    state = DeviceState()
    assert state.apply(frame("5a 2c 05 01 04 00 00 00")) == {"output"}
    assert state.output == 0x04
    assert state.apply(frame("5a 6c 03 01 05 00")) == {"dac_filter"}
    assert state.dac_filter == 0x05


def test_acks_and_damaged_reports_change_nothing():
    state = DeviceState()
    assert state.apply(frame("5a 02 0a 12 00")) == set()
    assert state.apply(Frame(0x11, h("02 00 96 18 00 00 80 3f"))) == set()  # says 2 entries, has 1


def test_setters_report_changes():
    state = DeviceState()
    assert state.set_value("bass", 1.0) == {"bass"}
    assert state.set_value("bass", 1.0) == set()
    assert state.set_output(0x02) == {"output"}


def test_copy_is_independent():
    state = DeviceState()
    state.set_value("bass", 1.0)
    snapshot = state.copy()
    state.set_value("bass", 0.0)
    assert snapshot.values["bass"] == 1.0
    assert snapshot.connection is Connection.NOT_FOUND
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/device/test_state.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/device/state.py`:

```python
"""What the app knows about the device. Pure: updated from values and frames, no I/O."""

from dataclasses import dataclass, field, replace
from enum import Enum

from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.features import FEATURES_BY_PARAM
from linuxblaster_control.protocol.frames import Frame, FrameError
from linuxblaster_control.protocol.params import READ_PARAM, parse_values
from linuxblaster_control.protocol.rules import GlobalStatus, decode_status_mask


class Connection(Enum):
    NOT_FOUND = "not found"
    NO_PERMISSION = "no permission"
    NOT_ANSWERING = "not answering"
    CONNECTED = "connected"


@dataclass
class DeviceState:
    connection: Connection = Connection.NOT_FOUND
    values: dict[str, float] = field(default_factory=dict)  # feature key -> value
    status: GlobalStatus | None = None
    output: int | None = None
    dac_filter: int | None = None

    def copy(self) -> "DeviceState":
        return replace(self, values=dict(self.values))

    # --- setters: each returns the names that changed ----------------------

    def set_value(self, key: str, value: float) -> set[str]:
        if self.values.get(key) == value:
            return set()
        self.values[key] = value
        return {key}

    def set_status(self, status: GlobalStatus) -> set[str]:
        return self._set("status", status)

    def set_output(self, code: int) -> set[str]:
        return self._set("output", code)

    def set_dac_filter(self, code: int) -> set[str]:
        return self._set("dac_filter", code)

    # --- frames the device sent --------------------------------------------

    def apply(self, frame: Frame) -> set[str]:
        """Update from a frame the device sent. Returns the names that changed."""
        try:
            if frame.command == READ_PARAM:
                return self._apply_values(parse_values(frame))
            if _is(frame, commands.GLOBAL, commands.GLOBAL_STATUS_MASK):
                return self.set_status(decode_status_mask(commands.parse_status_mask(frame)))
            if _is(frame, commands.OUTPUT, commands.SUB_READ):
                return self.set_output(commands.parse_output(frame))
            if _is(frame, commands.DAC_FILTER, commands.SUB_READ):
                return self.set_dac_filter(commands.parse_filter(frame))
        except FrameError:
            # A damaged report: ignore it. The next full read corrects the state.
            return set()
        return set()

    def _apply_values(self, values) -> set[str]:
        changed: set[str] = set()
        for param, value in values.items():
            feature = FEATURES_BY_PARAM.get(param)
            if feature is not None:  # the device also reports parameters the app doesn't use
                changed |= self.set_value(feature.key, value)
        return changed

    def _set(self, name: str, value) -> set[str]:
        if getattr(self, name) == value:
            return set()
        setattr(self, name, value)
        return {name}


def _is(frame: Frame, command: int, sub: int) -> bool:
    return frame.command == command and frame.payload[:1] == bytes([sub])
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/device/test_state.py -v`
Expected: 8 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/device/state.py tests/device/test_state.py
git commit -m "feat(device): pure device state model"
```

---

### Task 4: Bounded traffic log in the session

A long-running worker must not grow the traffic log forever (Plan 2 review).

**Files:**
- Modify: `linuxblaster_control/device/session.py`
- Modify: `tests/device/test_session.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/device/test_session.py`:

```python
def test_traffic_log_is_bounded():
    from linuxblaster_control.device.session import TRAFFIC_LIMIT

    device = ScriptedDevice({read_request(CRYSTALIZER): [h("5a 11 08 01 00 96 07 00 00 80 3f")]})
    session = Session(device)
    for _ in range(TRAFFIC_LIMIT):
        session.read_param(CRYSTALIZER)
    assert len(session.traffic) == TRAFFIC_LIMIT
```

and in `test_traffic_log_records_both_directions` change `assert session.traffic == [` to `assert list(session.traffic) == [`.

- [ ] **Step 2: Run it to see it fail**

Run: `.venv/bin/pytest tests/device/test_session.py -v`
Expected: FAIL with `ImportError: cannot import name 'TRAFFIC_LIMIT'`

- [ ] **Step 3: Implement**

In `linuxblaster_control/device/session.py`:

- add `from collections import deque` to the imports
- add below `DRAIN_QUIET_TIME`:

```python
# Keep only the newest frames: the worker runs for hours.
TRAFFIC_LIMIT = 500
```

- in `__init__` replace `self.traffic: list[tuple[str, bytes]] = []` with

```python
        self.traffic: deque[tuple[str, bytes]] = deque(maxlen=TRAFFIC_LIMIT)
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/device/session.py tests/device/test_session.py
git commit -m "fix(device): bound the session traffic log"
```

---

### Task 5: Fake G6 for tests

A simulated device that answers like the real one for every command the worker uses. It exposes a real file descriptor (a pipe) so `poll()` works on it.

**Files:**
- Create: `tests/device/fake_g6.py`
- Test: `tests/device/test_fake_g6.py`

- [ ] **Step 1: Write the fake**

`tests/device/fake_g6.py`:

```python
"""A simulated G6 for tests. Behaves like the real device for the commands we use.

Answers and notifications are queued; `fd` becomes readable when something
is waiting, so code that polls the device works unchanged.
"""

import errno
import os
import select

from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.frames import ACK_COMMAND, build_frame, parse_frame
from linuxblaster_control.protocol.params import READ_PARAM, VALUE, WRITE_PARAM, Param

ACK_REJECTED = 0x81


class FakeG6:
    def __init__(self):
        self.params: dict[Param, float] = {feature.param: 0.0 for feature in FEATURES.values()}
        self.mask = 0x04  # noise reduction on, as on the real device
        self.output = commands.OUTPUT_SPEAKERS
        self.filter = 0x01
        self.reject_writes = False
        self.silent = False  # True: accept requests but never answer
        self.unplugged = False
        self.written: list[bytes] = []
        self._queue: list[bytes] = []
        self._read_fd, self._write_fd = os.pipe()
        self._closed = False

    # --- the device interface (same as HidrawDevice) -----------------------

    @property
    def fd(self) -> int:
        return self._read_fd

    def write_report(self, payload: bytes) -> None:
        if self.unplugged:
            raise OSError(errno.ENODEV, "unplugged")
        self.written.append(payload)
        if not self.silent:
            for reply in self._respond(parse_frame(payload)):
                self._push(reply)

    def read_report(self, timeout: float) -> bytes | None:
        if self.unplugged:
            raise OSError(errno.ENODEV, "unplugged")
        poller = select.poll()
        poller.register(self._read_fd, select.POLLIN)
        if not poller.poll(timeout * 1000):
            return None
        os.read(self._read_fd, 1)
        return self._queue.pop(0).ljust(64, b"\x00")

    def close(self) -> None:
        if not self._closed:
            os.close(self._read_fd)
            os.close(self._write_fd)
            self._closed = True

    # --- things a user does on the hardware --------------------------------

    def press_scout(self) -> None:
        self.mask ^= 0x02
        self._push(self._mask_report())

    def switch_output_on_device(self, code: int) -> None:
        self.output = code
        self._push(self._output_report())

    def unplug(self) -> None:
        self.unplugged = True
        os.write(self._write_fd, b"x")  # wake anyone polling, like a hang-up

    # --- answers ------------------------------------------------------------

    def _respond(self, frame) -> list[bytes]:
        command, payload = frame.command, frame.payload
        if command == commands.PING:
            return [build_frame(commands.PING, payload)]
        if command == READ_PARAM:
            return [self._value_report(Param(payload[1], payload[2]))]
        if command == WRITE_PARAM:
            return self._write_param(Param(payload[1], payload[2]), VALUE.unpack(payload[3:7])[0])
        if command == commands.GLOBAL and payload[0] == commands.GLOBAL_STATUS_MASK:
            return [self._mask_report()]
        if command == commands.GLOBAL and payload[0] == commands.GLOBAL_SBX_MASTER:
            self.mask = (self.mask | 0x01) if payload[3] == 0x01 else (self.mask & ~0x01)
            return [self._ack(command), self._mask_report()]
        if command == commands.OUTPUT and payload[0] == commands.SUB_READ:
            return [self._output_report()]
        if command == commands.OUTPUT and payload[0] == commands.SUB_WRITE:
            self.output = payload[1]
            return [self._ack(command), self._output_report()]
        if command == commands.DAC_FILTER and payload[0] == commands.SUB_READ:
            return [build_frame(commands.DAC_FILTER, bytes([commands.SUB_READ, self.filter, 0x00]))]
        if command == commands.DAC_FILTER and payload[0] == commands.SUB_WRITE:
            self.filter = payload[1]
            return [self._ack(command)]
        return [self._ack(command, ACK_REJECTED)]

    def _write_param(self, param: Param, value: float) -> list[bytes]:
        if self.reject_writes:
            return [self._ack(WRITE_PARAM, ACK_REJECTED)]
        self.params[param] = value
        return [self._ack(WRITE_PARAM), self._value_report(param)]

    def _value_report(self, param: Param) -> bytes:
        value = VALUE.pack(self.params.get(param, 0.0))
        return build_frame(READ_PARAM, bytes([0x01, 0x00, param.family, param.id]) + value)

    def _mask_report(self) -> bytes:
        return build_frame(commands.GLOBAL, bytes([commands.GLOBAL_STATUS_MASK, 0xFF, 0xFF, self.mask]) + bytes(7))

    def _output_report(self) -> bytes:
        return build_frame(commands.OUTPUT, bytes([commands.SUB_READ, self.output, 0x00, 0x00, 0x00]))

    def _ack(self, command: int, status: int = 0x00) -> bytes:
        return build_frame(ACK_COMMAND, bytes([command, status]) + bytes(8))

    def _push(self, report: bytes) -> None:
        self._queue.append(report)
        os.write(self._write_fd, b"x")
```

- [ ] **Step 2: Write tests that check the fake against the real session**

`tests/device/test_fake_g6.py`:

```python
import pytest

from linuxblaster_control.device.session import DeviceError, Session
from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.params import Param

from tests.device.fake_g6 import FakeG6

BASS = Param(0x96, 0x18)


@pytest.fixture
def fake():
    device = FakeG6()
    yield device
    device.close()


def test_param_write_and_read(fake):
    session = Session(fake)
    session.write_param(BASS, 1.0)
    assert session.read_param(BASS) == 1.0


def test_typed_reads(fake):
    session = Session(fake)
    session.ping()
    assert session.read_output() == commands.OUTPUT_SPEAKERS
    assert session.read_filter() == 0x01
    assert session.read_status_mask() == 0x04


def test_sbx_master(fake):
    session = Session(fake)
    session.write(commands.sbx_master_request(True))
    assert session.read_status_mask() & 0x01


def test_rejected_write(fake):
    fake.reject_writes = True
    with pytest.raises(DeviceError, match="status 81"):
        Session(fake).write_param(BASS, 1.0)


def test_button_press_is_a_notification(fake):
    session = Session(fake)
    fake.press_scout()
    session.drain()
    assert [frame.command for frame in session.take_notifications()] == [commands.GLOBAL]


def test_unplug(fake):
    fake.unplug()
    with pytest.raises(OSError):
        Session(fake).ping()
```

`tests/__init__.py` already exists, so `tests.device.fake_g6` imports as a package path. Also create `tests/device/__init__.py` if it is missing (it exists since Plan 1).

- [ ] **Step 3: Run the tests**

Run: `.venv/bin/pytest tests/device/test_fake_g6.py -v`
Expected: 6 passed

- [ ] **Step 4: Commit**

```bash
git add tests/device/fake_g6.py tests/device/test_fake_g6.py
git commit -m "test: simulated G6 for device tests"
```

---

### Task 6: Connection (open, ping, read everything)

**Files:**
- Create: `linuxblaster_control/device/connection.py`
- Test: `tests/device/test_connection.py`

- [ ] **Step 1: Write the failing tests**

`tests/device/test_connection.py`:

```python
from linuxblaster_control.device.connection import Connected, NotFound, connect, read_all
from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.params import Param

from tests.device.fake_g6 import FakeG6


def test_connect_success():
    fake = FakeG6()
    result = connect(lambda: fake)
    assert isinstance(result, Connected)
    assert result.device is fake
    fake.close()


def test_connect_not_found():
    def missing():
        raise NotFound()

    assert connect(missing) is Connection.NOT_FOUND


def test_connect_no_permission():
    def denied():
        raise PermissionError()

    assert connect(denied) is Connection.NO_PERMISSION


def test_connect_not_answering_retries_then_gives_up():
    opened = []

    def silent_device():
        fake = FakeG6()
        fake.silent = True
        opened.append(fake)
        return fake

    assert connect(silent_device, timeout=0.05, retry_delay=0) is Connection.NOT_ANSWERING
    assert len(opened) == 3


def test_read_all_fills_the_state():
    fake = FakeG6()
    fake.params[Param(0x96, 0x18)] = 1.0
    state = DeviceState()
    changed = read_all(connect(lambda: fake).session, state)
    assert state.values["bass"] == 1.0
    assert len(state.values) == len(FEATURES)
    assert {"output", "dac_filter", "status", "bass"} <= changed
    fake.close()
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/device/test_connection.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/device/connection.py`:

```python
"""Open the G6 and read its full state."""

import time
from collections.abc import Callable
from dataclasses import dataclass

from linuxblaster_control.device.hidraw import HidrawDevice, find_control_node
from linuxblaster_control.device.session import DeviceError, Session
from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import decode_status_mask

PING_ATTEMPTS = 3
PING_RETRY_DELAY = 0.3  # seconds


class NotFound(Exception):
    """No G6 control interface is present."""


@dataclass
class Connected:
    device: object  # HidrawDevice, or a fake in tests
    session: Session


def open_control_device() -> HidrawDevice:
    node = find_control_node()
    if node is None:
        raise NotFound()
    return HidrawDevice.open(node)


def connect(
    open_device: Callable[[], object] = open_control_device,
    timeout: float = 2.0,
    retry_delay: float = PING_RETRY_DELAY,
) -> Connected | Connection:
    """Open the device and check that it answers a ping.

    Returns Connected, or the reason it failed. A silent device is closed and
    opened again between attempts, because a re-enumeration leaves the old
    file descriptor dead. Never resets the USB device.
    """
    for attempt in range(PING_ATTEMPTS):
        try:
            device = open_device()
        except NotFound:
            return Connection.NOT_FOUND
        except PermissionError:
            return Connection.NO_PERMISSION
        except OSError:
            return Connection.NOT_FOUND
        session = Session(device, timeout=timeout)
        try:
            session.ping()
            return Connected(device, session)
        except (DeviceError, OSError):
            device.close()
            if attempt + 1 < PING_ATTEMPTS:
                time.sleep(retry_delay)
    return Connection.NOT_ANSWERING


def read_all(session: Session, state: DeviceState) -> set[str]:
    """Read output, DAC filter, status and every feature. Returns what changed."""
    changed = state.set_output(session.read_output())
    changed |= state.set_dac_filter(session.read_filter())
    changed |= state.set_status(decode_status_mask(session.read_status_mask()))
    for feature in FEATURES.values():
        changed |= state.set_value(feature.key, session.read_param(feature.param))
    return changed
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/device/test_connection.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/device/connection.py tests/device/test_connection.py
git commit -m "feat(device): connect with ping retries and full state read"
```

---

### Task 7: Worker (requests, coalescing, notifications, reconnect)

> **Revised after code review** (commit `b0fcfd7`, "fix(device): apply plan 3 worker review
> findings"). The code below is the first version; the worker in the repository now also survives
> timeouts and on_event errors, reports partial reads, applies notifications before each read-back,
> fails pending requests on a silent or unplugged device, paces reconnects and stops cleanly.
> **SBX/Scout decision:** whenever `status.sbx` or `status.scout` changes (an SBX write, an effect
> switch that turns SBX on, or a Scout button press), the worker reads all features again.
> `DeviceState.values` holds what reads currently show; `rules.user_values_readable(status)` tells
> whether those are the user's own settings.
>
> **Split for readability** (commit `f91ad76`, "refactor(device): split worker into queue, reads
> and requests"). The code below lives in several small modules now:
> - `device/request_queue.py`: `RequestQueue`, the pending requests (newest value wins) and the
>   wake pipe. A request after close is logged and ignored instead of raising.
> - `device/reads.py`: `read_all`, the `update_*` helpers, `apply_notifications`,
>   `sbx_or_scout_changed` (moved from `connection.py`, which now only opens and connects).
> - `device/requests.py`: `perform`, `read_back`, `needs_full_read`, `state_keys`, `REFRESH`,
>   `FULL_READ_REQUESTS`, as plain functions over session and state.
> - `device/worker.py`: the thread loop, the connection lifecycle and the events.
>
> Later fixes: the retry pause counts from the end of a connection attempt, `connect()` takes
> `should_stop` and checks it between ping attempts (commit `2c92b08`), and `read_all` reads the
> features once more when SBX or Scout switches while they are read (commit `12f1451`).

The worker's `step()` does one round of work. The thread (Task 8) just calls it in a loop, so tests drive `step()` directly.

**Files:**
- Create: `linuxblaster_control/device/worker.py`
- Test: `tests/device/test_worker.py`

- [ ] **Step 1: Write the failing tests**

`tests/device/test_worker.py`:

```python
import pytest

from linuxblaster_control.device.connection import connect
from linuxblaster_control.device.state import Connection
from linuxblaster_control.device.worker import ConnectionChanged, DeviceWorker, StateChanged, WriteFailed
from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.params import WRITE_PARAM, Param

from tests.device.fake_g6 import FakeG6

BASS = Param(0x96, 0x18)
BASS_LEVEL = Param(0x96, 0x19)


@pytest.fixture
def fake():
    device = FakeG6()
    yield device
    device.close()


@pytest.fixture
def events():
    return []


@pytest.fixture
def worker(fake, events):
    worker = DeviceWorker(events.append, connect=lambda: connect(lambda: fake))
    worker.step(timeout=0)  # connect
    events.clear()
    yield worker
    worker.close()


def changed_keys(events):
    keys = set()
    for event in events:
        if isinstance(event, StateChanged):
            keys |= event.keys
    return keys


def param_writes(fake, param):
    return [r for r in fake.written if r[1] == WRITE_PARAM and r[4:6] == bytes([param.family, param.id])]


def test_connecting_reads_everything(fake):
    events = []
    worker = DeviceWorker(events.append, connect=lambda: connect(lambda: fake))
    worker.step(timeout=0)
    assert ConnectionChanged(Connection.CONNECTED) in events
    assert {"output", "status", "bass", "eq_62hz"} <= changed_keys(events)
    worker.close()


def test_set_feature_writes_and_reports(worker, fake, events):
    worker.set_feature("bass", 1.0)
    worker.step(timeout=0)
    assert fake.params[BASS] == 1.0
    assert "bass" in changed_keys(events)


def test_requests_for_the_same_feature_are_coalesced(worker, fake):
    for level in (0.2, 0.5, 0.9):
        worker.set_feature("bass_level", level)
    worker.step(timeout=0)
    assert len(param_writes(fake, BASS_LEVEL)) == 1
    assert fake.params[BASS_LEVEL] == pytest.approx(0.9)


def test_values_are_clamped(worker, fake):
    worker.set_feature("eq_62hz", 20.0)
    worker.step(timeout=0)
    assert fake.params[Param(0x96, 0x0C)] == 12.0


def test_bad_requests_are_refused_immediately(worker):
    with pytest.raises(KeyError):
        worker.set_feature("volume_to_eleven", 1.0)
    with pytest.raises(ValueError):
        worker.set_choice("dac_filter", 0x03)


def test_sbx_and_choices(worker, fake):
    worker.set_sbx(True)
    worker.set_choice("dac_filter", 0x04)
    worker.step(timeout=0)
    assert fake.mask & 0x01
    assert fake.filter == 0x04


def test_rejected_write_is_reported(worker, fake, events):
    fake.reject_writes = True
    worker.set_feature("bass", 1.0)
    worker.step(timeout=0)
    assert any(isinstance(e, WriteFailed) and e.key == "bass" for e in events)


def test_button_press_updates_the_state(worker, fake, events):
    fake.press_scout()
    worker.step(timeout=0)
    state_events = [e for e in events if isinstance(e, StateChanged)]
    assert state_events[-1].state.status.scout is True


def test_output_change_on_the_device_reads_everything_again(worker, fake):
    reads_before = len(fake.written)
    fake.switch_output_on_device(commands.OUTPUT_HEADPHONES)
    worker.step(timeout=0)
    new_requests = fake.written[reads_before:]
    assert sum(1 for r in new_requests if r[1] == 0x11) >= len(FEATURES)  # every feature read again


def test_unplug_disconnects(worker, fake, events):
    fake.unplug()
    worker.step(timeout=0)
    assert ConnectionChanged(Connection.NOT_FOUND) in events


def test_requests_fail_while_not_connected(events):
    worker = DeviceWorker(events.append, connect=lambda: Connection.NOT_FOUND)
    worker.set_feature("bass", 1.0)
    worker.step(timeout=0)
    assert ConnectionChanged(Connection.NOT_FOUND) in events
    assert WriteFailed("bass", "not connected") in events
    worker.close()
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/device/test_worker.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/device/worker.py`:

```python
"""Background worker that owns the G6.

Everything that talks to the device runs on one thread. Other threads (the
UI) call the request methods, which only queue the request and wake the
worker. Results come back as events through `on_event`, which is called on
the worker thread and must not raise.
"""

import os
import select
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass

from linuxblaster_control.device.connection import Connected, connect, read_all
from linuxblaster_control.device.session import DeviceError
from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.features import CHOICES, DAC_FILTER, FEATURES, OUTPUT
from linuxblaster_control.protocol.rules import SBX, decode_status_mask

RETRY_INTERVAL = 2.0  # seconds between connection attempts
REFRESH = "refresh"  # request key: read everything again


@dataclass(frozen=True)
class ConnectionChanged:
    connection: Connection


@dataclass(frozen=True)
class StateChanged:
    keys: frozenset[str]
    state: DeviceState  # a copy, safe to keep


@dataclass(frozen=True)
class WriteFailed:
    key: str
    message: str


Event = ConnectionChanged | StateChanged | WriteFailed


class DeviceWorker:
    def __init__(
        self,
        on_event: Callable[[Event], None],
        connect: Callable[[], Connected | Connection] = connect,
        retry_interval: float = RETRY_INTERVAL,
    ):
        self._on_event = on_event
        self._connect = connect
        self._retry_interval = retry_interval
        self._state = DeviceState()
        self._reported_connection: Connection | None = None
        self._link: Connected | None = None
        self._pending: OrderedDict[str, float | None] = OrderedDict()
        self._lock = threading.Lock()
        self._wake_read, self._wake_write = os.pipe()
        os.set_blocking(self._wake_read, False)
        self._stopping = False
        self._thread: threading.Thread | None = None

    # --- requests: safe to call from any thread ------------------------------

    def set_feature(self, key: str, value: float) -> None:
        feature = FEATURES[key]  # KeyError for unknown keys
        self._queue(key, feature.clamp(value))

    def set_sbx(self, on: bool) -> None:
        self._queue(SBX, 1.0 if on else 0.0)

    def set_choice(self, key: str, code: int) -> None:
        if code not in CHOICES[key].options:
            raise ValueError(f"{code:#04x} is not a valid {key}")
        self._queue(key, float(code))

    def refresh(self) -> None:
        self._queue(REFRESH, None)

    def _queue(self, key: str, value: float | None) -> None:
        with self._lock:
            # The newest value wins: a dragged slider sends many values,
            # only the last one matters.
            self._pending.pop(key, None)
            self._pending[key] = value
        os.write(self._wake_write, b"x")

    # --- the thread ---------------------------------------------------------

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="g6-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stopping = True
        os.write(self._wake_write, b"x")
        if self._thread is not None:
            self._thread.join(timeout=5)
        self.close()

    def close(self) -> None:
        """Release the device and the wake-up pipe (also used by tests)."""
        if self._link is not None:
            self._close_device()
        if self._wake_read >= 0:
            os.close(self._wake_read)
            os.close(self._wake_write)
            self._wake_read = self._wake_write = -1

    def _run(self) -> None:
        while not self._stopping:
            self.step(timeout=None)

    # --- one round of work --------------------------------------------------

    def step(self, timeout: float | None) -> None:
        """Do one round of work, waiting up to `timeout` seconds (None: until woken)."""
        if self._link is None:
            self._try_connect()
        if self._link is None:
            self._wait([self._wake_read], self._retry_interval if timeout is None else timeout)
            self._drain_wake()
            self._fail_pending("not connected")
            return
        try:
            self._wait([self._link.device.fd, self._wake_read], timeout)
            self._drain_wake()
            self._run_pending()
            self._handle_notifications()
        except OSError:
            # hidraw reports an unplugged device as an I/O error.
            self._close_device()
            self._set_connection(Connection.NOT_FOUND)

    def _try_connect(self) -> None:
        result = self._connect()
        if isinstance(result, Connection):
            self._set_connection(result)
            return
        self._link = result
        try:
            changed = read_all(result.session, self._state)
        except (DeviceError, OSError):
            self._close_device()
            self._set_connection(Connection.NOT_ANSWERING)
            return
        self._set_connection(Connection.CONNECTED)
        self._emit_state(changed)

    def _run_pending(self) -> None:
        with self._lock:
            pending = list(self._pending.items())
            self._pending.clear()
        for key, value in pending:
            try:
                changed = self._perform(key, value)
            except DeviceError as error:
                self._on_event(WriteFailed(key, str(error)))
                changed = self._read_back(key)
            self._emit_state(changed)

    def _perform(self, key: str, value: float | None) -> set[str]:
        session = self._link.session
        if key == REFRESH:
            return read_all(session, self._state)
        if key == SBX:
            session.write(commands.sbx_master_request(value >= 0.5))
            return self._state.set_status(decode_status_mask(session.read_status_mask()))
        if key == OUTPUT.key:
            session.write(commands.output_write_request(int(value)))
            # The device keeps separate settings per output: read everything again.
            return read_all(session, self._state)
        if key == DAC_FILTER.key:
            session.write(commands.filter_write_request(int(value)))
            return self._state.set_dac_filter(session.read_filter())
        feature = FEATURES[key]
        session.write_param(feature.param, value)
        return self._state.set_value(key, session.read_param(feature.param))

    def _read_back(self, key: str) -> set[str]:
        """After a failed write: show what the device actually has."""
        session = self._link.session
        try:
            if key == SBX:
                return self._state.set_status(decode_status_mask(session.read_status_mask()))
            if key == OUTPUT.key:
                return self._state.set_output(session.read_output())
            if key == DAC_FILTER.key:
                return self._state.set_dac_filter(session.read_filter())
            if key in FEATURES:
                return self._state.set_value(key, session.read_param(FEATURES[key].param))
        except DeviceError:
            pass
        return set()

    def _handle_notifications(self) -> None:
        session = self._link.session
        session.drain()
        changed: set[str] = set()
        for frame in session.take_notifications():
            changed |= self._state.apply(frame)
        if "output" in changed:
            # Switched on the device: the other output has its own settings.
            changed |= read_all(session, self._state)
        self._emit_state(changed)

    # --- helpers --------------------------------------------------------------

    def _fail_pending(self, message: str) -> None:
        with self._lock:
            keys = list(self._pending)
            self._pending.clear()
        for key in keys:
            if key != REFRESH:
                self._on_event(WriteFailed(key, message))

    def _set_connection(self, connection: Connection) -> None:
        self._state.connection = connection
        # Report the first result, and every change after it.
        if connection != self._reported_connection:
            self._reported_connection = connection
            self._on_event(ConnectionChanged(connection))

    def _emit_state(self, changed: set[str]) -> None:
        if changed:
            self._on_event(StateChanged(frozenset(changed), self._state.copy()))

    def _close_device(self) -> None:
        try:
            self._link.device.close()
        except OSError:
            pass
        self._link = None

    def _wait(self, fds: list[int], timeout: float | None) -> None:
        poller = select.poll()
        for fd in fds:
            poller.register(fd, select.POLLIN)
        poller.poll(None if timeout is None else timeout * 1000)

    def _drain_wake(self) -> None:
        try:
            while os.read(self._wake_read, 64):
                pass
        except BlockingIOError:
            pass
```

A first connection attempt is always reported, even when its result equals the initial state (`_reported_connection` starts as `None`). Both connection tests rely on that.

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/device/test_worker.py -v`
Expected: 11 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/device/worker.py tests/device/test_worker.py
git commit -m "feat(device): worker with coalesced requests, notifications and reconnect"
```

---

### Task 8: Worker thread

**Files:**
- Test: `tests/device/test_worker_thread.py`

- [ ] **Step 1: Write the test**

`tests/device/test_worker_thread.py`:

```python
import threading

from linuxblaster_control.device.connection import connect
from linuxblaster_control.device.state import Connection
from linuxblaster_control.device.worker import ConnectionChanged, DeviceWorker, StateChanged
from linuxblaster_control.protocol.params import Param

from tests.device.fake_g6 import FakeG6


def test_thread_connects_applies_a_request_and_stops():
    fake = FakeG6()
    connected = threading.Event()
    bass_changed = threading.Event()

    def on_event(event):
        if event == ConnectionChanged(Connection.CONNECTED):
            connected.set()
        if isinstance(event, StateChanged) and "bass" in event.keys and event.state.values["bass"] == 1.0:
            bass_changed.set()

    worker = DeviceWorker(on_event, connect=lambda: connect(lambda: fake))
    worker.start()
    try:
        assert connected.wait(timeout=5)
        worker.set_feature("bass", 1.0)
        assert bass_changed.wait(timeout=5)
        assert fake.params[Param(0x96, 0x18)] == 1.0
    finally:
        worker.stop()
```

- [ ] **Step 2: Run it**

Run: `.venv/bin/pytest tests/device/test_worker_thread.py -v`
Expected: 1 passed (the thread code was written in Task 7)

- [ ] **Step 3: Run the full suite**

Run: `.venv/bin/pytest -q`
Expected: all pass

- [ ] **Step 4: Commit**

```bash
git add tests/device/test_worker_thread.py
git commit -m "test(device): worker thread end to end with the fake G6"
```

---

### Task 9: `watch` tool and live read-only check

**Files:**
- Create: `linuxblaster_control/tools/watch.py`
- Test: `tests/tools/test_watch.py`

- [ ] **Step 1: Write the failing tests**

`tests/tools/test_watch.py`:

```python
from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.device.worker import ConnectionChanged, StateChanged, WriteFailed
from linuxblaster_control.protocol.rules import GlobalStatus
from linuxblaster_control.tools.watch import describe


def test_describe_connection():
    assert describe(ConnectionChanged(Connection.CONNECTED)) == "connection: connected"


def test_describe_state_change():
    state = DeviceState(values={"bass": 1.0}, status=GlobalStatus(sbx=False, scout=True, noise_reduction=True), output=0x02)
    text = describe(StateChanged(frozenset({"bass", "status", "output"}), state))
    assert text == "changed: bass=1, output=Speakers, status=sbx off, scout on, noise reduction on"


def test_describe_write_failed():
    assert describe(WriteFailed("bass", "not connected")) == "write failed: bass: not connected"
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/tools/test_watch.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/tools/watch.py`:

```python
"""Show what the device worker sees. Read-only.

Usage (from anywhere):
    python -m linuxblaster_control.tools.watch [--seconds 30]

Connects, prints the full state, then every change the device reports
(buttons, other software). Sends only reads.
"""

import argparse
import sys
import time

from linuxblaster_control.device.state import DeviceState
from linuxblaster_control.device.worker import ConnectionChanged, DeviceWorker, Event, StateChanged, WriteFailed
from linuxblaster_control.protocol.features import DAC_FILTER, OUTPUT


def describe(event: Event) -> str:
    if isinstance(event, ConnectionChanged):
        return f"connection: {event.connection.value}"
    if isinstance(event, StateChanged):
        parts = [f"{key}={_value(event.state, key)}" for key in sorted(event.keys)]
        return "changed: " + ", ".join(parts)
    if isinstance(event, WriteFailed):
        return f"write failed: {event.key}: {event.message}"
    return repr(event)


def _value(state: DeviceState, key: str) -> str:
    if key == "status":
        status = state.status
        return (
            f"sbx {_on(status.sbx)}, scout {_on(status.scout)}, "
            f"noise reduction {_on(status.noise_reduction)}"
        )
    if key == OUTPUT.key:
        return OUTPUT.options.get(state.output, f"{state.output:#04x}")
    if key == DAC_FILTER.key:
        return DAC_FILTER.options.get(state.dac_filter, f"{state.dac_filter:#04x}")
    return f"{state.values[key]:g}"


def _on(flag: bool) -> str:
    return "on" if flag else "off"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Show the G6 state and its changes (read-only).")
    parser.add_argument("--seconds", type=float, default=30.0)
    args = parser.parse_args(argv)

    worker = DeviceWorker(lambda event: print(describe(event), flush=True))
    worker.start()
    try:
        time.sleep(args.seconds)
    finally:
        worker.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/tools/watch.py tests/tools/test_watch.py
git commit -m "feat(tools): read-only watch of worker events"
```

- [ ] **Step 6: Live check with the user (read-only)**

Tell the user: the watch runs 40 s; during it, short-press the Scout button twice (on, then off again). Then run:

```bash
.venv/bin/python -m linuxblaster_control.tools.watch --seconds 40 | tee docs/evidence/watch-2026-11-27.txt
```

Expected: `connection: connected`, one `changed:` line with all 25 features plus output, DAC filter and status, then `status=… scout on …` and `status=… scout off …` lines (plus `11` value changes from the Scout preset) when the button is pressed. Commit the evidence:

```bash
git add docs/evidence/watch-2026-11-27.txt
git commit -m "docs: live worker watch evidence"
```

---

## Done when

- `.venv/bin/pytest` passes.
- The worker connects to the real G6, reads the full state and reports Scout button presses (Task 9 evidence).
- No hardware writes were needed for this plan.

## Notes for Plan 6 (UI)

- The fake G6 doesn't simulate Scout-preset reads (while Scout is on, the real device reads the
  Scout preset) or the zero reads of effect switches while SBX is off. UI tests that need those
  must add them to the fake first.
- The power-up quirk (the Scout bit is set while the Scout preset isn't active, see
  `docs/protocol.md`) isn't reflected in `rules.user_values_readable(status)`: right after power-up
  it can say the values aren't the user's own when they are.
- `DeviceState.values` holds what reads currently show, not necessarily the user's own settings.
  Use `rules.user_values_readable(status)` to tell before showing them as such.
- AutoEq names, testers and rigs come from a downloaded index: show them as plain text
  (Qt.PlainText), never as rich text.
- Direct Mode (mixer `clock_source` = Stereo Direct): after switching it OFF, Line/Optical Out stays
  silent until the output is selected again over HID. The UI must, after leaving Direct Mode,
  re-select the current output (e.g. write the other output, then the current one) and tell the
  user briefly. See docs/protocol.md, "ALSA mixer".
