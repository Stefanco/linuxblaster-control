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
