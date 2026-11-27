"""Bring the G6 to a profile by writing only what differs (used at start-up).

The device part (incl. SBX and the DAC filter) and the mixer part are
separate, because the mixer can appear later than the device or not at all.
Scout Mode can't be set by software; a difference only produces a note.
While SBX is off or Scout is on, the reads are not the user's own values
(rules.user_values_readable), so then the whole device part is written.
"""

from linuxblaster_control.device.state import DeviceState
from linuxblaster_control.profiles.format import BY_KEY, ENTRIES, Target
from linuxblaster_control.profiles.profile import Profile, current_value, differences
from linuxblaster_control.protocol.rules import user_values_readable


def device_changes(profile: Profile, state: DeviceState) -> dict:
    wanted = {key: value for key, value in profile.values.items() if _is_device(key)}
    if state.status is None or not user_values_readable(state.status):
        return wanted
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


def scout_note(profile: Profile, state: DeviceState, changes: dict) -> str | None:
    if "scout" not in profile.values or state.status is None or profile.values["scout"] == state.status.scout:
        return None
    if changes.get("sbx") is True and not profile.values["scout"]:
        return None  # switching SBX on switches Scout off (verified), so nothing is left to do by hand
    wanted = "on" if profile.values["scout"] else "off"
    return f"The profile has Scout Mode {wanted}: press the Scout button on the G6 (it can't be set by software)."


def _is_device(key: str) -> bool:
    return key != "scout" and BY_KEY[key].target is not Target.MIXER
