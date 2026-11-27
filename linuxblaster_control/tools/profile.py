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
from linuxblaster_control.device.session import DeviceError
from linuxblaster_control.device.state import DeviceState
from linuxblaster_control.mixer.card import find_g6_card
from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.mixer.mixer import Mixer, MixerError
from linuxblaster_control.profiles.profile import ProfileFileError, differences, from_state, load, save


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
    # Imported here because pyalsa is an optional system package.
    from linuxblaster_control.mixer.backend import PyAlsaBackend

    mixer = Mixer(PyAlsaBackend(card))
    try:
        mixer.read_all()
    except BaseException:
        mixer.close()  # the caller never gets the mixer, so it can't close it
        raise
    return state, mixer


def _volume_ranges(mixer: Mixer) -> dict:
    return {key: mixer.volume_range(key) for key, control in MIXER_CONTROLS.items() if control.kind is MixerKind.VOLUME}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Save or compare G6 profiles (read-only).")
    parser.add_argument("command", choices=["save", "diff"])
    parser.add_argument("file", type=Path)
    args = parser.parse_args(argv)

    try:
        return _run(args)
    except (ProfileFileError, MixerError, DeviceError, OSError) as error:
        sys.exit(f"{args.command} failed: {error}")


def _run(args) -> int:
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
