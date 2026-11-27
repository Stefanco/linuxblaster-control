"""Save the current settings as a profile, or load one. Returns messages for the user.

Plain functions, so they can be tested without file dialogs.
"""

from pathlib import Path

from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.profiles.paths import remember_last_profile
from linuxblaster_control.profiles.profile import ProfileFileError, from_state, load, save

MAX_WARNINGS_SHOWN = 3

# Profiles store mixer volumes as fractions of these ranges (verified, mixer/controls.py).
VOLUME_RANGES = {
    key: control.volume_range for key, control in MIXER_CONTROLS.items() if control.kind is MixerKind.VOLUME
}


def save_profile(state, mixer_values: dict, path: Path) -> list[str]:
    try:
        profile = from_state(state, mixer_values)
        save(profile, path, VOLUME_RANGES)
        remember_last_profile(path)
    except (ProfileFileError, OSError, ValueError) as error:
        return [f"Could not save the profile: {error}"]
    return [f"Saved the profile {Path(path).name} ({len(profile.values)} settings)."] + _some(profile.warnings)


def load_profile(path: Path, controller) -> list[str]:
    try:
        profile = load(path, VOLUME_RANGES)
    except ProfileFileError as error:
        return [f"Could not load the profile: {error}"]
    controller.apply_changes(profile.values)
    try:
        remember_last_profile(path)
    except OSError:
        pass  # only a convenience for "apply the last profile on start"
    return [f"Loaded the profile {Path(path).name} ({len(profile.values)} settings)."] + _some(profile.warnings)


def _some(warnings) -> list[str]:
    shown = list(warnings[:MAX_WARNINGS_SHOWN])
    if len(warnings) > MAX_WARNINGS_SHOWN:
        shown.append(f"… and {len(warnings) - MAX_WARNINGS_SHOWN} more notes.")
    return shown
