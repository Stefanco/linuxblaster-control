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
