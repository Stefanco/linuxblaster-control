"""Equalizer presets: built-in starting points and the user's own.

A preset sets the preamp and the 10 bands (dB), then switches the EQ on.
The built-in curves are our own suggestions for guitar-driven music, not
Creative's presets; each lowers the preamp by its largest boost so nothing
clips. User presets are JSON files in ~/.local/share/linuxblaster/eq-presets/,
named by a hash of the preset name (never by the name itself).
"""

import hashlib
import json
import math
import os
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from linuxblaster_control.autoeq.fit import BAND_KEYS
from linuxblaster_control.profiles.paths import data_dir
from linuxblaster_control.protocol.features import FEATURES

MAX_NAME = 40
MAX_FILE_BYTES = 65_536
PREAMP = FEATURES["eq_preamp"]


class PresetError(ValueError):
    """A preset that can't be saved or loaded."""


@dataclass(frozen=True)
class EqPreset:
    name: str
    preamp: float
    gains: tuple[float, ...]  # dB, one per band from 31 Hz to 16 kHz
    built_in: bool = False


def _built_in(name: str, preamp: float, gains: tuple) -> EqPreset:
    return EqPreset(name, float(preamp), tuple(float(gain) for gain in gains), built_in=True)


BUILT_IN = (
    _built_in("Flat", 0, (0, 0, 0, 0, 0, 0, 0, 0, 0, 0)),
    # About 1.5x the first versions: at ±4 dB the user couldn't hear a clear
    # difference (live test 2026-11-27). -6 dB is the G6's lowest preamp.
    _built_in("Rock", -6, (6, 5, 3, 0, -2, -2, 0, 3, 5, 5)),
    _built_in("Alternative", -4, (4, 4, 2, 0, -2, 0, 2, 4, 4, 2)),
    _built_in("Punk", -5, (3, 5, 2, 0, 0, 2, 4, 5, 3, 2)),
    _built_in("Metal", -6, (6, 6, 3, -2, -4, -2, 2, 5, 5, 3)),
    _built_in("Loudness", -6, (6, 5, 2, 0, 0, 0, 0, 2, 5, 5)),
)


def presets_dir() -> Path:
    return data_dir() / "eq-presets"


def preset_changes(preset: EqPreset) -> dict[str, float]:
    """Feature changes for the device: preamp, bands, and the EQ switched on.

    rules.write_order() puts the switch last, so the new curve is complete
    before it is heard.
    """
    changes = {PREAMP.key: preset.preamp}
    changes.update(zip(BAND_KEYS, preset.gains))
    changes["eq"] = 1.0
    return changes


def current_preset(values: dict, presets) -> EqPreset | None:
    """The preset the device's EQ matches right now, if any."""
    if values.get("eq") != 1.0:
        return None
    for preset in presets:
        wanted = preset_changes(preset)
        if all(math.isclose(values.get(key, math.nan), value, abs_tol=0.01) for key, value in wanted.items()):
            return preset
    return None


def save_user_preset(name: str, preamp: float, gains, directory: Path | None = None) -> EqPreset:
    preset = EqPreset(name.strip(), float(preamp), tuple(float(gain) for gain in gains))
    _check(preset)
    directory = Path(directory or presets_dir())
    directory.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"name": preset.name, "preamp": preset.preamp, "gains": list(preset.gains)}, indent=2)
    handle, temporary = tempfile.mkstemp(dir=directory, prefix=".preset-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(text)
        os.replace(temporary, directory / _file_name(preset.name))
    except BaseException:
        os.unlink(temporary)
        raise
    return preset


def load_user_presets(directory: Path | None = None) -> tuple[list[EqPreset], list[str]]:
    """The user's presets, sorted by name, and warnings for files that were skipped."""
    directory = Path(directory or presets_dir())
    if not directory.is_dir():
        return [], []
    presets, warnings = [], []
    for path in sorted(directory.glob("*.json")):
        try:
            presets.append(_read(path))
        except (OSError, ValueError) as error:  # PresetError and JSON errors are ValueErrors
            warnings.append(f"Preset file {path.name} was skipped: {error}")
    return sorted(presets, key=lambda preset: preset.name.lower()), warnings


def delete_user_preset(name: str, directory: Path | None = None) -> None:
    path = Path(directory or presets_dir()) / _file_name(name.strip())
    path.unlink(missing_ok=True)


def _read(path: Path) -> EqPreset:
    if path.stat().st_size > MAX_FILE_BYTES:
        raise PresetError("file is too large")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("name"), str) or not isinstance(data.get("gains"), list):
        raise PresetError("not a preset")
    numbers = [data.get("preamp"), *data["gains"]]
    if not all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in numbers):
        raise PresetError("values are not numbers")
    preset = EqPreset(data["name"].strip(), float(data["preamp"]), tuple(float(gain) for gain in data["gains"]))
    _check(preset)
    return preset


def _check(preset: EqPreset) -> None:
    name = preset.name
    if not name or len(name) > MAX_NAME or any(unicodedata.category(char).startswith("C") for char in name):
        raise PresetError(f"The name must be 1 to {MAX_NAME} visible characters.")
    if name.lower() in {built_in.name.lower() for built_in in BUILT_IN}:
        raise PresetError(f"{name!r} is a built-in preset name.")
    if len(preset.gains) != len(BAND_KEYS):
        raise PresetError(f"A preset needs {len(BAND_KEYS)} bands.")
    _check_value(PREAMP.label, preset.preamp, PREAMP)
    for key, gain in zip(BAND_KEYS, preset.gains):
        _check_value(FEATURES[key].label, gain, FEATURES[key])


def _check_value(label: str, value: float, feature) -> None:
    if not math.isfinite(value) or not feature.minimum <= value <= feature.maximum:
        raise PresetError(f"{label} {value:g} dB is outside {feature.minimum:g}..{feature.maximum:g} dB.")
    if not math.isclose(value / feature.step, round(value / feature.step), abs_tol=1e-9):
        raise PresetError(f"{label} {value:g} dB is not a multiple of {feature.step:g} dB.")


def _file_name(name: str) -> str:
    return hashlib.sha256(name.encode("utf-8")).hexdigest()[:16] + ".json"
