# Plan 5: Profiles — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Save the G6's settings to a profile file and load one back, in the same JSON format and folder as the reference app, so profiles work in both apps. Turn a loaded profile into the minimal list of changes (only what differs) for the device worker and the mixer.

**Architecture:** A Qt-free package `linuxblaster_control/profiles/`. `format.py` is a pure table that maps the reference's feature ids to our keys and converts values both ways. `profile.py` loads (strictly) and saves files, builds a profile from the current state, and computes the differences. `apply.py` sends differences to the worker and mixer in the verified write order. No device writes in this plan; applying is exercised live in the UI plan.

**Tech Stack:** Python 3.11+, stdlib (`json`, `os`, `tempfile`), pytest.

**Spec:** §8.1. **Evidence:** `docs/protocol.md` (verified behaviour, write order), `docs/superpowers/specs/2026-11-27-g6-control-design.md`.

---

## The file format (from the reference's code, as a hint; checked against our evidence)

```json
{
  "features": [
    {"id": "SbxMaster", "value": 1.0},
    {"id": "Eq62Hz", "value": 3.0},
    {"id": "VoiceClarityNoiseReduction", "value": null}
  ]
}
```

- Folder: `$XDG_DATA_HOME/linuxblaster/profiles/` (default `~/.local/share/linuxblaster/profiles/`); the path of the last loaded or saved profile is in `$XDG_DATA_HOME/linuxblaster/last_profile`.
- `value` is a number, or `null` when it couldn't be read.
- Value scales in the file:

| Kind | File value | Our value |
|---|---|---|
| switches | 0.0 / 1.0 | same (device float), mixer switches as bool |
| effect levels | 0.0–1.0 | same |
| EQ preamp / bands | dB | same |
| Surround distance | 10–300 | same |
| `VoiceClarityNoiseReduction` | device value × 2 | device value |
| `DacFilter` | filter code − 1 (0 = fast minimum phase) | filter code |
| mixer volumes | fraction 0–1 of the volume range | dB (range from the mixer) |
| `CaptureSource` | item index | same |

- `Output`, `SpeakerSwitch`, `SpeakerVolume` are never stored (the reference leaves them out too).
- The reference rejects a whole file if it contains an id it doesn't know. So we **write only ids from the table below**, and when **reading** we skip unknown or unsupported ids with a warning.

Mapping (our key ↔ file id). Supported now:

| Our key | File id |
|---|---|
| `sbx` (status) | `SbxMaster` |
| `scout` (status, read-only) | `ScoutMode` |
| `dac_filter` | `DacFilter` |
| `surround`, `surround_level`, `surround_distance` | `SurroundToggle`, `SurroundLevel`, `SurroundDistance` |
| `dialog_plus`, `dialog_plus_level` | `DialogPlusToggle`, `DialogPlusLevel` |
| `smart_volume`, `smart_volume_level` | `SmartVolToggle`, `SmartVolLevel` |
| `crystalizer`, `crystalizer_level` | `CrystalizerToggle`, `CrystalizerLevel` |
| `bass`, `bass_level` | `BassToggle`, `BassLevel` |
| `eq`, `eq_preamp` | `EqToggle`, `EqPreAmp` |
| `eq_31hz` … `eq_16khz` | `Eq31Hz` … `Eq16kHz` |
| `noise_reduction`, `noise_reduction_level` | `VoiceClarityToggle`, `VoiceClarityNoiseReduction` |
| `monitor_line_in_switch/_volume` … | `MonitorLineInSwitch/Volume`, `MonitorMicSwitch/Volume`, `MonitorSpdifSwitch/Volume` |
| `record_line_in_switch/_volume` … | `RecordLineInSwitch/Volume`, `RecordMicSwitch/Volume`, `RecordSpdifSwitch/Volume`, `RecordWhatUHearSwitch/Volume` |
| `capture_source` | `CaptureSource` |

Known to the reference but not supported yet (skipped with a warning when loading, never written): `SmartVolMode`, `AcousticEchoCancellation`, `RecordingSmartVolToggle`, `MicEqToggle`, `MicEqBand1`–`8`, `MicBoost`, `Decoder`, `LightingToggle`, `LightingColor`. Never stored: `Output`, `SpeakerSwitch`, `SpeakerVolume`. Not in the reference, so never stored: Direct Mode (`clock_source`).

## Behaviour rules (verified, docs/protocol.md)

- Write order: values, then switches, then SBX master last (`rules.write_order`).
- Scout Mode can't be set by software (no known command). If a profile's `ScoutMode` differs from the device, the user gets a note: "press the Scout button".
- While Scout is on, reads show the Scout preset, not the user's settings. **Saving is refused while Scout is on**, with a clear message.
- While SBX is off, effect switches read 0. Saving then stores 0 for them (what the device reports); this is said in a note.
- Every value is range-checked when loading. Out-of-range or wrongly typed entries are skipped with a warning; a file that isn't the expected shape is rejected.

## File structure

| File | Responsibility |
|---|---|
| `linuxblaster_control/profiles/__init__.py` | Package marker |
| `linuxblaster_control/profiles/paths.py` | Profile folder, `last_profile` read/write |
| `linuxblaster_control/profiles/format.py` | Id table and value conversions (pure) |
| `linuxblaster_control/profiles/profile.py` | `Profile`, load/save, from current state, differences |
| `linuxblaster_control/profiles/apply.py` | Send differences to the worker and the mixer |
| `linuxblaster_control/tools/profile.py` | CLI: save the current state, show a file, show differences (read-only) |
| `docs/profile-format.md` | The format, for users and the reference's author |
| `tests/profiles/...` | Tests |

---

### Task 1: Paths

**Files:**
- Create: `linuxblaster_control/profiles/__init__.py`, `linuxblaster_control/profiles/paths.py`
- Test: `tests/profiles/__init__.py` (empty), `tests/profiles/test_paths.py`

- [ ] **Step 1: Write the failing tests**

`tests/profiles/test_paths.py`:

```python
from pathlib import Path

from linuxblaster_control.profiles.paths import data_dir, last_profile, profiles_dir, remember_last_profile


def test_xdg_data_home(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert data_dir() == tmp_path / "linuxblaster"
    assert profiles_dir() == tmp_path / "linuxblaster" / "profiles"


def test_relative_xdg_data_home_is_ignored(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", "relative/path")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert data_dir() == tmp_path / ".local" / "share" / "linuxblaster"


def test_last_profile_round_trip(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert last_profile() is None
    profile = tmp_path / "x.json"
    profile.write_text("{}")
    remember_last_profile(profile)
    assert last_profile() == profile.resolve()


def test_last_profile_ignores_garbage(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    (tmp_path / "linuxblaster").mkdir()
    (tmp_path / "linuxblaster" / "last_profile").write_text("  \n")
    assert last_profile() is None
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/profiles/test_paths.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/profiles/__init__.py`:

```python
"""Saving and loading G6 settings, compatible with the reference app's profiles."""
```

`linuxblaster_control/profiles/paths.py`:

```python
"""Where profiles live (same place as the reference app, so both apps share them)."""

import os
from pathlib import Path


def data_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME", "")
    # The XDG spec says to ignore relative paths here.
    if not base or not Path(base).is_absolute():
        base = str(Path(os.environ.get("HOME", str(Path.home()))) / ".local" / "share")
    return Path(base) / "linuxblaster"


def profiles_dir() -> Path:
    return data_dir() / "profiles"


def _last_profile_file() -> Path:
    return data_dir() / "last_profile"


def last_profile() -> Path | None:
    """The profile loaded or saved last, if any."""
    try:
        text = _last_profile_file().read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return Path(text) if text else None


def remember_last_profile(path: Path) -> None:
    _last_profile_file().parent.mkdir(parents=True, exist_ok=True)
    _last_profile_file().write_text(str(Path(path).resolve()), encoding="utf-8")
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/profiles/test_paths.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/profiles tests/profiles
git commit -m "feat(profiles): profile folder and last profile"
```

---

### Task 2: Id table and value conversions

**Files:**
- Create: `linuxblaster_control/profiles/format.py`
- Test: `tests/profiles/test_format.py`

- [ ] **Step 1: Write the failing tests**

`tests/profiles/test_format.py`:

```python
import pytest

from linuxblaster_control.profiles.format import (
    BY_FILE_ID,
    BY_KEY,
    NEVER_STORED,
    UNSUPPORTED,
    Target,
    from_file,
    to_file,
)

RANGES = {"monitor_line_in_volume": (-64.0, 9.0), "record_mic_volume": (-48.0, 9.0)}


def test_table_is_consistent():
    assert len(BY_FILE_ID) == len(BY_KEY)
    assert BY_FILE_ID["Eq62Hz"].key == "eq_62hz"
    assert BY_KEY["noise_reduction_level"].file_id == "VoiceClarityNoiseReduction"
    assert BY_FILE_ID["SbxMaster"].target is Target.STATUS
    assert BY_FILE_ID["CaptureSource"].target is Target.MIXER
    assert not (set(BY_FILE_ID) & (UNSUPPORTED | NEVER_STORED))


def test_identity_values():
    assert to_file(BY_KEY["eq_62hz"], 3.0, RANGES) == 3.0
    assert from_file(BY_KEY["eq_62hz"], 3.0, RANGES) == 3.0


def test_noise_reduction_level_is_doubled_in_the_file():
    entry = BY_KEY["noise_reduction_level"]
    assert to_file(entry, 0.25, RANGES) == 0.5
    assert from_file(entry, 0.5, RANGES) == 0.25


def test_dac_filter_is_code_minus_one():
    entry = BY_KEY["dac_filter"]
    assert to_file(entry, 0x04, RANGES) == 3.0
    assert from_file(entry, 3.0, RANGES) == 0x04


def test_mixer_volume_is_a_fraction_of_the_range():
    entry = BY_KEY["monitor_line_in_volume"]
    assert to_file(entry, 9.0, RANGES) == 1.0
    assert to_file(entry, -64.0, RANGES) == 0.0
    assert from_file(entry, 0.5, RANGES) == pytest.approx(-27.5)


def test_mixer_switch_and_choice():
    assert to_file(BY_KEY["record_mic_switch"], True, RANGES) == 1.0
    assert from_file(BY_KEY["record_mic_switch"], 0.0, RANGES) is False
    assert from_file(BY_KEY["capture_source"], 1.0, RANGES) == 1


def test_sbx_and_scout():
    assert from_file(BY_KEY["sbx"], 1.0, RANGES) is True
    assert to_file(BY_KEY["scout"], False, RANGES) == 0.0


@pytest.mark.parametrize(
    "key, value",
    [
        ("eq_62hz", 13.0),
        ("eq", 0.5),  # a switch must be 0 or 1
        ("dac_filter", 2.0),  # code 3 (NOS) is not supported
        ("dac_filter", 1.5),
        ("monitor_line_in_volume", 1.2),
        ("capture_source", 4.0),
        ("capture_source", 1.5),
        ("sbx", 2.0),
        ("noise_reduction_level", 2.5),  # device value 1.25 > 1
    ],
)
def test_out_of_range_values_are_refused(key, value):
    with pytest.raises(ValueError):
        from_file(BY_KEY[key], value, RANGES)
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/profiles/test_format.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/profiles/format.py`:

```python
"""The profile file's feature ids, and how their values convert to ours.

The format comes from the reference app (see docs/profile-format.md). Values
in the file use its scales; values in the app use device scales (dB for the
mixer). Every value read from a file is checked before it can reach the device.
"""

import math
from dataclasses import dataclass
from enum import Enum

from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.protocol.commands import DAC_FILTERS
from linuxblaster_control.protocol.features import FEATURES, Kind


class Target(Enum):
    DEVICE = "device"  # a feature in protocol.features (written by the device worker)
    STATUS = "status"  # SBX master / Scout (from the status mask)
    CHOICE = "choice"  # DAC filter (written by the device worker)
    MIXER = "mixer"  # an ALSA mixer control


class Scale(Enum):
    SAME = "same"
    DOUBLED = "doubled"  # file = device value x 2 (noise reduction level)
    CODE_MINUS_ONE = "code minus one"  # file = filter code - 1
    FRACTION = "fraction"  # file = fraction 0..1 of the mixer volume range


@dataclass(frozen=True)
class Entry:
    file_id: str
    key: str
    target: Target
    scale: Scale = Scale.SAME


_DEVICE_IDS = {
    "surround": "SurroundToggle",
    "surround_level": "SurroundLevel",
    "surround_distance": "SurroundDistance",
    "dialog_plus": "DialogPlusToggle",
    "dialog_plus_level": "DialogPlusLevel",
    "smart_volume": "SmartVolToggle",
    "smart_volume_level": "SmartVolLevel",
    "crystalizer": "CrystalizerToggle",
    "crystalizer_level": "CrystalizerLevel",
    "bass": "BassToggle",
    "bass_level": "BassLevel",
    "eq": "EqToggle",
    "eq_preamp": "EqPreAmp",
    "eq_31hz": "Eq31Hz",
    "eq_62hz": "Eq62Hz",
    "eq_125hz": "Eq125Hz",
    "eq_250hz": "Eq250Hz",
    "eq_500hz": "Eq500Hz",
    "eq_1khz": "Eq1kHz",
    "eq_2khz": "Eq2kHz",
    "eq_4khz": "Eq4kHz",
    "eq_8khz": "Eq8kHz",
    "eq_16khz": "Eq16kHz",
    "noise_reduction": "VoiceClarityToggle",
    "noise_reduction_level": "VoiceClarityNoiseReduction",
}

_MIXER_IDS = {
    "monitor_line_in": "MonitorLineIn",
    "monitor_mic": "MonitorMic",
    "monitor_spdif": "MonitorSpdif",
    "record_line_in": "RecordLineIn",
    "record_mic": "RecordMic",
    "record_spdif": "RecordSpdif",
    "record_what_u_hear": "RecordWhatUHear",
}


def _entries() -> list[Entry]:
    entries = [
        Entry("SbxMaster", "sbx", Target.STATUS),
        Entry("ScoutMode", "scout", Target.STATUS),
        Entry("DacFilter", "dac_filter", Target.CHOICE, Scale.CODE_MINUS_ONE),
        Entry("CaptureSource", "capture_source", Target.MIXER),
    ]
    for key, file_id in _DEVICE_IDS.items():
        scale = Scale.DOUBLED if key == "noise_reduction_level" else Scale.SAME
        entries.append(Entry(file_id, key, Target.DEVICE, scale))
    for key, file_id in _MIXER_IDS.items():
        entries.append(Entry(file_id + "Switch", key + "_switch", Target.MIXER))
        entries.append(Entry(file_id + "Volume", key + "_volume", Target.MIXER, Scale.FRACTION))
    return entries


ENTRIES: list[Entry] = _entries()
BY_FILE_ID: dict[str, Entry] = {entry.file_id: entry for entry in ENTRIES}
BY_KEY: dict[str, Entry] = {entry.key: entry for entry in ENTRIES}

# Known to the reference app, but not supported here yet.
UNSUPPORTED = frozenset(
    {"SmartVolMode", "AcousticEchoCancellation", "RecordingSmartVolToggle", "MicEqToggle", "MicBoost",
     "Decoder", "LightingToggle", "LightingColor"}
    | {f"MicEqBand{number}" for number in range(1, 9)}
)
# The reference app never stores these either.
NEVER_STORED = frozenset({"Output", "SpeakerSwitch", "SpeakerVolume"})


def to_file(entry: Entry, value, volume_ranges: dict[str, tuple[float, float]]) -> float:
    """Our value -> the number stored in the file."""
    if entry.scale is Scale.DOUBLED:
        return float(value) * 2
    if entry.scale is Scale.CODE_MINUS_ONE:
        return float(value - 1)
    if entry.scale is Scale.FRACTION:
        low, high = volume_ranges[entry.key]
        return (value - low) / (high - low)
    return float(value)  # bools become 0.0 / 1.0


def from_file(entry: Entry, number: float, volume_ranges: dict[str, tuple[float, float]]):
    """The number in the file -> our value. Raises ValueError if it is not allowed."""
    if isinstance(number, bool) or not isinstance(number, (int, float)) or not math.isfinite(number):
        raise ValueError(f"{entry.file_id}: {number!r} is not a number")
    if entry.target is Target.STATUS:
        return _switch(entry, number)
    if entry.target is Target.CHOICE:
        code = _whole(entry, number) + 1
        if code not in DAC_FILTERS:
            raise ValueError(f"{entry.file_id}: filter {number:g} is not supported")
        return code
    if entry.target is Target.MIXER:
        return _mixer_value(entry, number, volume_ranges)
    return _device_value(entry, number)


def _device_value(entry: Entry, number: float) -> float:
    feature = FEATURES[entry.key]
    value = number / 2 if entry.scale is Scale.DOUBLED else float(number)
    if feature.kind is Kind.SWITCH:
        return float(_switch(entry, value))
    if not feature.minimum <= value <= feature.maximum:
        raise ValueError(f"{entry.file_id}: {number:g} is outside the allowed range")
    return value


def _mixer_value(entry: Entry, number: float, volume_ranges):
    kind = MIXER_CONTROLS[entry.key].kind
    if kind is MixerKind.SWITCH:
        return _switch(entry, number)
    if kind is MixerKind.CHOICE:
        index = _whole(entry, number)
        if not 0 <= index < 4:  # the G6's recording source has 4 items
            raise ValueError(f"{entry.file_id}: item {index} does not exist")
        return index
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{entry.file_id}: {number:g} is not a fraction 0..1")
    low, high = volume_ranges[entry.key]
    return low + number * (high - low)


def _switch(entry: Entry, number: float) -> bool:
    if number not in (0.0, 1.0):
        raise ValueError(f"{entry.file_id}: {number:g} is not 0 or 1")
    return number == 1.0


def _whole(entry: Entry, number: float) -> int:
    if number != int(number):
        raise ValueError(f"{entry.file_id}: {number:g} is not a whole number")
    return int(number)
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/profiles/test_format.py -v`
Expected: 16 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/profiles/format.py tests/profiles/test_format.py
git commit -m "feat(profiles): feature id table and value conversions"
```

---

### Task 3: Profile load, save, from state, differences

Revised after code review: see commit 1ec9ff8.

**Files:**
- Create: `linuxblaster_control/profiles/profile.py`
- Test: `tests/profiles/test_profile.py`

- [ ] **Step 1: Write the failing tests**

`tests/profiles/test_profile.py`:

```python
import json

import pytest

from linuxblaster_control.device.state import DeviceState
from linuxblaster_control.profiles.profile import (
    Profile,
    ProfileFileError,
    differences,
    from_state,
    load,
    save,
)
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import GlobalStatus

RANGES = {key: (-64.0, 9.0) for key in ("monitor_line_in_volume", "monitor_mic_volume", "monitor_spdif_volume")}
RANGES |= {key: (-48.0, 9.0) for key in ("record_line_in_volume", "record_mic_volume", "record_spdif_volume", "record_what_u_hear_volume")}


def device_state(scout=False, sbx=True):
    state = DeviceState(values={key: 0.0 for key in FEATURES}, output=0x02, dac_filter=0x01)
    state.status = GlobalStatus(sbx=sbx, scout=scout, noise_reduction=True)
    state.values["bass"] = 1.0
    state.values["eq_62hz"] = 3.0
    state.values["noise_reduction_level"] = 0.25
    state.values["surround_distance"] = 100.0  # the device never reports 0 (its range is 10..300)
    return state


def mixer_values():
    values = {}
    for key in RANGES:
        values[key] = -10.0
        values[key.replace("_volume", "_switch")] = True
    values["capture_source"] = 0
    values["speaker_volume"] = -31.0
    values["speaker_switch"] = True
    values["clock_source"] = 0
    return values


def test_from_state_save_and_load_round_trip(tmp_path):
    profile = from_state(device_state(), mixer_values())
    path = tmp_path / "p.json"
    save(profile, path, RANGES)
    loaded = load(path, RANGES)
    assert set(loaded.values) == set(profile.values)
    assert differences(loaded, profile) == {}  # mixer fractions may differ in the last float bit
    assert loaded.warnings == ()


def test_saved_file_uses_reference_ids_and_scales(tmp_path):
    path = tmp_path / "p.json"
    save(from_state(device_state(), mixer_values()), path, RANGES)
    data = {item["id"]: item["value"] for item in json.loads(path.read_text())["features"]}
    assert data["BassToggle"] == 1.0
    assert data["Eq62Hz"] == 3.0
    assert data["VoiceClarityNoiseReduction"] == 0.5  # doubled
    assert data["DacFilter"] == 0.0  # code 1 - 1
    assert data["SbxMaster"] == 1.0
    assert data["MonitorMicVolume"] == pytest.approx((-10.0 + 64.0) / 73.0)
    assert not {"Output", "SpeakerVolume", "SpeakerSwitch"} & set(data)


def test_saving_while_scout_is_on_is_refused(tmp_path):
    with pytest.raises(ProfileFileError, match="Scout"):
        from_state(device_state(scout=True), mixer_values())


def test_saving_with_sbx_off_notes_it():
    assert any("SBX" in note for note in from_state(device_state(sbx=False), mixer_values()).warnings)


def write(tmp_path, features):
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"features": features}))
    return path


def test_unknown_unsupported_null_and_bad_entries_are_skipped_with_warnings(tmp_path):
    path = write(
        tmp_path,
        [
            {"id": "Eq62Hz", "value": 2.0},
            {"id": "SomethingNew", "value": 1.0},
            {"id": "MicBoost", "value": 1.0},
            {"id": "Output", "value": 1.0},
            {"id": "BassLevel", "value": None},
            {"id": "Eq31Hz", "value": 40.0},
        ],
    )
    profile = load(path, RANGES)
    assert profile.values == {"eq_62hz": 2.0}
    assert len(profile.warnings) == 4  # unknown, unsupported, out of range, never stored; null is silent


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        "[]",
        '{"features": {}}',
        '{"features": [{"id": 5, "value": 1.0}]}',
        '{"features": [{"id": "Eq62Hz", "value": "loud"}]}',
        '{"features": [{"value": 1.0}]}',
    ],
)
def test_malformed_files_are_rejected(tmp_path, content):
    path = tmp_path / "p.json"
    path.write_text(content)
    with pytest.raises(ProfileFileError):
        load(path, RANGES)


def test_huge_files_are_rejected(tmp_path):
    path = tmp_path / "p.json"
    path.write_text(" " * 2_000_000)
    with pytest.raises(ProfileFileError, match="large"):
        load(path, RANGES)


def test_differences_only_lists_what_differs():
    current = from_state(device_state(), mixer_values())
    wanted = Profile({**current.values, "eq_62hz": -2.0, "record_mic_switch": False}, ())
    assert differences(wanted, current) == {"eq_62hz": -2.0, "record_mic_switch": False}


def test_differences_ignore_tiny_float_noise():
    current = from_state(device_state(), mixer_values())
    wanted = Profile({**current.values, "eq_62hz": 3.0000001}, ())
    assert differences(wanted, current) == {}
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/profiles/test_profile.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/profiles/profile.py`:

```python
"""Profiles: load and save files, build one from the current state, compare.

A Profile holds our values (device scales, dB for mixer volumes), keyed by
the keys in format.BY_KEY. Files use the reference app's ids and scales.
"""

import json
import math
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from linuxblaster_control.device.state import DeviceState
from linuxblaster_control.profiles.format import (
    BY_FILE_ID,
    ENTRIES,
    NEVER_STORED,
    UNSUPPORTED,
    Target,
    from_file,
    to_file,
)

MAX_FILE_BYTES = 1_000_000  # a real profile is a few KB


class ProfileFileError(ValueError):
    """A profile that can't be loaded or saved."""


@dataclass(frozen=True)
class Profile:
    values: dict  # key -> our value
    warnings: tuple[str, ...]  # what was skipped or worth knowing, in plain words


def from_state(state: DeviceState, mixer_values: dict) -> Profile:
    """The current settings as a profile."""
    if state.status is not None and state.status.scout:
        raise ProfileFileError(
            "Turn Scout Mode off before saving: while it is on, the G6 reports "
            "the Scout preset instead of your settings."
        )
    warnings = []
    if state.status is not None and not state.status.sbx:
        warnings.append("SBX is off, so the effect switches are saved as off (that is what the G6 reports).")
    values = {}
    for entry in ENTRIES:
        value = _current_value(entry, state, mixer_values)
        if value is not None:
            values[entry.key] = value
    return Profile(values, tuple(warnings))


def _current_value(entry, state: DeviceState, mixer_values: dict):
    if entry.target is Target.STATUS:
        if state.status is None:
            return None
        return state.status.sbx if entry.key == "sbx" else state.status.scout
    if entry.target is Target.CHOICE:
        return state.dac_filter
    if entry.target is Target.MIXER:
        return mixer_values.get(entry.key)
    return state.values.get(entry.key)


def save(profile: Profile, path: Path, volume_ranges: dict) -> None:
    features = [
        {"id": entry.file_id, "value": to_file(entry, profile.values[entry.key], volume_ranges)}
        for entry in ENTRIES
        if entry.key in profile.values
    ]
    text = json.dumps({"features": features}, indent=2)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".profile-")
    with os.fdopen(handle, "w", encoding="utf-8") as file:
        file.write(text)
    os.replace(temporary, path)  # never leaves a half-written profile


def load(path: Path, volume_ranges: dict) -> Profile:
    items = _read_items(Path(path))
    values, warnings = {}, []
    for item in items:
        file_id, number = item["id"], item["value"]
        if number is None:
            continue  # couldn't be read when it was saved
        if file_id in NEVER_STORED:
            warnings.append(f"{file_id} is ignored (profiles don't change it).")
            continue
        if file_id in UNSUPPORTED:
            warnings.append(f"{file_id} is not supported yet and was skipped.")
            continue
        entry = BY_FILE_ID.get(file_id)
        if entry is None:
            warnings.append(f"Unknown setting {file_id!r} was skipped.")
            continue
        try:
            values[entry.key] = from_file(entry, number, volume_ranges)
        except ValueError as error:
            warnings.append(f"{error}; skipped.")
    return Profile(values, tuple(warnings))


def _read_items(path: Path) -> list[dict]:
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            raise ProfileFileError(f"{path.name} is too large to be a profile")
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ProfileFileError(f"{path.name}: {error}") from error
    if not isinstance(data, dict) or not isinstance(data.get("features"), list):
        raise ProfileFileError(f"{path.name} is not a profile (no feature list)")
    for item in data["features"]:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or "value" not in item:
            raise ProfileFileError(f"{path.name}: an entry is not an id/value pair")
        value = item["value"]
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
            raise ProfileFileError(f"{path.name}: {item['id']} has a value that is not a number")
    return data["features"]


def differences(wanted: Profile, current: Profile) -> dict:
    """The values in `wanted` that differ from `current` (missing counts as different)."""
    changes = {}
    for key, value in wanted.values.items():
        if key not in current.values or not _same(value, current.values[key]):
            changes[key] = value
    return changes


def _same(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    # float32 on the device, mixer steps of 0.5 dB: anything closer is the same setting
    return math.isclose(a, b, abs_tol=1e-3)
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/profiles/test_profile.py -v`
Expected: 14 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/profiles/profile.py tests/profiles/test_profile.py
git commit -m "feat(profiles): load, save, from state and differences"
```

---

### Task 4: Apply differences

**Files:**
- Create: `linuxblaster_control/profiles/apply.py`
- Test: `tests/profiles/test_apply.py`

- [ ] **Step 1: Write the failing tests**

`tests/profiles/test_apply.py`:

```python
from linuxblaster_control.profiles.apply import apply_changes


class RecordingWorker:
    def __init__(self):
        self.calls = []

    def set_feature(self, key, value):
        self.calls.append(("feature", key, value))

    def set_sbx(self, on):
        self.calls.append(("sbx", on))

    def set_choice(self, key, code):
        self.calls.append(("choice", key, code))


class RecordingMixer:
    def __init__(self):
        self.calls = []

    def set(self, key, value):
        self.calls.append((key, value))


def test_device_changes_go_in_the_verified_order():
    worker, mixer = RecordingWorker(), RecordingMixer()
    notes = apply_changes(
        {"sbx": False, "bass": 1.0, "bass_level": 0.5, "dac_filter": 4, "record_mic_switch": False},
        worker,
        mixer,
    )
    assert worker.calls == [
        ("choice", "dac_filter", 4),
        ("feature", "bass_level", 0.5),
        ("feature", "bass", 1.0),
        ("sbx", False),
    ]
    assert mixer.calls == [("record_mic_switch", False)]
    assert notes == []


def test_scout_cannot_be_set_and_says_so():
    worker, mixer = RecordingWorker(), RecordingMixer()
    notes = apply_changes({"scout": True}, worker, mixer)
    assert worker.calls == []
    assert any("Scout button" in note for note in notes)


def test_no_changes_no_calls():
    worker, mixer = RecordingWorker(), RecordingMixer()
    assert apply_changes({}, worker, mixer) == []
    assert worker.calls == mixer.calls == []
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/pytest tests/profiles/test_apply.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement**

`linuxblaster_control/profiles/apply.py`:

```python
"""Send a profile's differences to the device worker and the mixer.

Order (verified, docs/protocol.md): the DAC filter, then values, then
switches, then SBX master last; rules.write_order() does values -> switches
-> SBX. Mixer controls are independent of the HID device.
"""

from linuxblaster_control.profiles.format import BY_KEY, Target
from linuxblaster_control.protocol.rules import SBX, write_order


def apply_changes(changes: dict, worker, mixer) -> list[str]:
    """Queue the changes. Returns notes for the user (things that couldn't be done)."""
    notes = []
    device_changes = {}
    for key, value in changes.items():
        target = BY_KEY[key].target
        if key == "scout":
            state = "on" if value else "off"
            notes.append(f"Scout Mode should be {state}: press the Scout button on the G6 (it can't be set by software).")
        elif target is Target.CHOICE:
            worker.set_choice(key, value)
        elif target is Target.MIXER:
            mixer.set(key, value)
        else:
            device_changes[key] = float(value)
    for key, value in write_order(device_changes):
        if key == SBX:
            worker.set_sbx(value >= 0.5)
        else:
            worker.set_feature(key, value)
    return notes
```

- [ ] **Step 4: Run the tests**

Run: `.venv/bin/pytest tests/profiles/test_apply.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add linuxblaster_control/profiles/apply.py tests/profiles/test_apply.py
git commit -m "feat(profiles): apply differences in the verified write order"
```

---

### Task 5: Format doc and read-only CLI

**Files:**
- Create: `docs/profile-format.md`
- Create: `linuxblaster_control/tools/profile.py`
- Test: `tests/tools/test_profile_cli.py`

- [ ] **Step 1: Write `docs/profile-format.md`**

Copy the section "The file format" and the mapping tables from this plan into `docs/profile-format.md`, under the title `# Profile file format`, with one added sentence at the top: "Compatible with the Linuxblaster Control reference app's profiles (same folder, ids and value scales)."

- [ ] **Step 2: Write the failing tests**

`tests/tools/test_profile_cli.py`:

```python
from linuxblaster_control.profiles.profile import Profile
from linuxblaster_control.tools.profile import describe_differences


def test_describe_differences():
    lines = describe_differences({"eq_62hz": -2.0, "record_mic_switch": False})
    assert lines == ["eq_62hz -> -2", "record_mic_switch -> off"]


def test_no_differences():
    assert describe_differences({}) == ["The device already matches the profile."]
```

- [ ] **Step 3: Run them to see them fail**

Run: `.venv/bin/pytest tests/tools/test_profile_cli.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 4: Implement**

`linuxblaster_control/tools/profile.py`:

```python
"""Save the current G6 settings as a profile, or compare a profile with the device.

Usage (from anywhere; reads the device, never writes it):
    python -m linuxblaster_control.tools.profile save FILE
    python -m linuxblaster_control.tools.profile diff FILE
"""

import argparse
import sys
from pathlib import Path

from linuxblaster_control.device.connection import Connected, connect
from linuxblaster_control.device.reads import read_all
from linuxblaster_control.device.state import DeviceState
from linuxblaster_control.mixer.card import find_g6_card
from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.mixer.mixer import Mixer
from linuxblaster_control.profiles.profile import differences, from_state, load, save


def describe_differences(changes: dict) -> list[str]:
    if not changes:
        return ["The device already matches the profile."]
    lines = []
    for key, value in changes.items():
        if isinstance(value, bool):
            text = "on" if value else "off"
        elif isinstance(value, float):
            text = f"{value:g}"
        else:
            text = str(value)
        lines.append(f"{key} -> {text}")
    return lines


def _read_current() -> tuple[DeviceState, Mixer]:
    link = connect()
    if not isinstance(link, Connected):
        sys.exit(f"G6: {link.value}")
    state = DeviceState()
    try:
        read_all(link.session, state, set())
    finally:
        link.device.close()
    card = find_g6_card()
    if card is None:
        sys.exit("No G6 sound card found.")
    from linuxblaster_control.mixer.backend import PyAlsaBackend

    mixer = Mixer(PyAlsaBackend(card))
    mixer.read_all()
    return state, mixer


def _volume_ranges(mixer: Mixer) -> dict:
    return {key: mixer.volume_range(key) for key, control in MIXER_CONTROLS.items() if control.kind is MixerKind.VOLUME}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Save or compare G6 profiles (read-only).")
    parser.add_argument("command", choices=["save", "diff"])
    parser.add_argument("file", type=Path)
    args = parser.parse_args(argv)

    state, mixer = _read_current()
    try:
        ranges = _volume_ranges(mixer)
        current = from_state(state, dict(mixer.values))
        if args.command == "save":
            save(current, args.file, ranges)
            print(f"saved {len(current.values)} settings to {args.file}")
            notes = current.warnings
        else:
            wanted = load(args.file, ranges)
            for line in describe_differences(differences(wanted, current)):
                print(line)
            notes = wanted.warnings
        for note in notes:
            print(f"note: {note}")
    finally:
        mixer.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 5: Run the tests**

Run: `.venv/bin/pytest -q`
Expected: all pass

- [ ] **Step 6: Commit**

```bash
git add docs/profile-format.md linuxblaster_control/tools/profile.py tests/tools/test_profile_cli.py
git commit -m "feat(tools): profile save/diff CLI and format doc"
```

- [ ] **Step 7: Live round trip (read-only)**

```bash
P=/tmp/claude-1000/-home-user-Workspace-fun-linuxblaster-control/300e14a3-d286-46e1-9fee-a6f53f7d5613/scratchpad/live-profile.json
.venv/bin/python -m linuxblaster_control.tools.profile save "$P"
.venv/bin/python -m linuxblaster_control.tools.profile diff "$P"
```

Expected: `saved N settings`, then `The device already matches the profile.` If the diff lists anything, that is a conversion bug (e.g. volume rounding): fix it before merging. Record the result in the commit message of a small `docs/evidence/profile-roundtrip-2026-11-27.txt` evidence commit.

---

## Done when

- `.venv/bin/pytest` passes.
- A profile saved from the live device compares as identical to the live device.
- No device writes were needed. Applying is wired up in the UI (Plan 6) through `apply_changes()`.
