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
from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.profiles.format import (
    BY_FILE_ID,
    ENTRIES,
    NEVER_STORED,
    UNSUPPORTED,
    Target,
    from_file,
    to_file,
)

from linuxblaster_control.protocol.rules import user_values_readable

MAX_FILE_BYTES = 1_000_000  # a real profile is a few KB
MAX_WARNINGS = 20  # a broken file shouldn't flood the screen
VOLUME_TOLERANCE = 0.5  # dB: ALSA snaps mixer volumes to steps of 0.5 or 1 dB
DEFAULT_TOLERANCE = 1e-3  # float32 on the device


class ProfileFileError(ValueError):
    """A profile that can't be loaded or saved."""


@dataclass(frozen=True)
class Profile:
    values: dict  # key -> our value
    warnings: tuple[str, ...]  # what was skipped or worth knowing, in plain words


def from_state(state: DeviceState, mixer_values: dict) -> Profile:
    """The current settings as a profile."""
    if state.status is None:
        raise ProfileFileError("The G6's state hasn't been read yet.")
    if state.status.scout:
        raise ProfileFileError(
            "Turn Scout Mode off before saving: while it is on, the G6 reports "
            "the Scout preset instead of your settings."
        )
    warnings = []
    if not user_values_readable(state.status):  # Scout is already refused, so SBX is off
        warnings.append("SBX is off, so the effect switches are saved as off (that is what the G6 reports).")
    values, missing = {}, []
    for entry in ENTRIES:
        value = current_value(entry, state, mixer_values)
        if value is None:
            missing.append(entry.key)
        else:
            values[entry.key] = value
    if missing:
        warnings.append(f"{len(missing)} settings could not be read and were left out: {', '.join(missing)}.")
    return Profile(values, tuple(warnings))


def current_value(entry, state: DeviceState, mixer_values: dict):
    """Our current value for one profile entry, or None if it isn't known."""
    if entry.target is Target.STATUS:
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
    text = json.dumps({"features": features}, indent=2, allow_nan=False)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".profile-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.chmod(temporary, 0o644)  # mkstemp makes it 0o600; profiles aren't secret
        os.replace(temporary, path)  # never leaves a half-written profile
    except BaseException:
        os.unlink(temporary)
        raise


def load(path: Path, volume_ranges: dict) -> Profile:
    items = _read_items(Path(path))
    values, warnings, seen = {}, [], set()
    for item in items:
        file_id, number = item["id"], item["value"]
        if file_id in seen:
            warnings.append(f"{file_id} appears more than once; the last value is used.")
        seen.add(file_id)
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
    if len(warnings) > MAX_WARNINGS:
        warnings[MAX_WARNINGS:] = [f"\u2026 and {len(warnings) - MAX_WARNINGS} more"]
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
        # Out-of-range numbers (huge ints too) are skipped one by one in load().
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
            raise ProfileFileError(f"{path.name}: {item['id']} has a value that is not a number")
    return data["features"]


def differences(wanted: Profile, current: Profile) -> dict:
    """The values in `wanted` that differ from `current` (missing counts as different)."""
    changes = {}
    for key, value in wanted.values.items():
        if key not in current.values or not _same(key, value, current.values[key]):
            changes[key] = value
    return changes


def _same(key: str, a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    control = MIXER_CONTROLS.get(key)
    is_volume = control is not None and control.kind is MixerKind.VOLUME
    # A volume saved by the reference may fall between steps; the device snaps it.
    return math.isclose(a, b, abs_tol=VOLUME_TOLERANCE if is_volume else DEFAULT_TOLERANCE)
