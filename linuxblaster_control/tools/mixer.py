"""Show the G6 mixer, or verify one write.

Usage (from anywhere):
    python -m linuxblaster_control.tools.mixer                 # read-only list
    python -m linuxblaster_control.tools.mixer --verify KEY    # read -> write -> read -> restore

Only the targets in VERIFY_TARGETS can be written, after the user agreed.
"""

import argparse
import sys
from collections.abc import Callable

from linuxblaster_control.mixer.card import find_g6_card
from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.mixer.mixer import Mixer

# Harmless writes: the recording source, mic monitoring (no mic plugged in),
# and the clock source (probably Direct Mode; audible change, ask first).
VERIFY_TARGETS: dict[str, tuple] = {
    "capture_source": (1,),  # External Mic
    "monitor_mic_switch": (True, False),
    "clock_source": (1,),  # Stereo Direct
}


def format_value(mixer: Mixer, key: str, value) -> str:
    kind = MIXER_CONTROLS[key].kind
    if kind is MixerKind.VOLUME:
        return f"{value:g} dB"
    if kind is MixerKind.SWITCH:
        return "on" if value else "off"
    return mixer.choice_items(key)[value]


def describe(mixer: Mixer) -> list[str]:
    return [f"{key:27} {format_value(mixer, key, value)}" for key, value in mixer.values.items()]


def verify(mixer: Mixer, key: str, out: Callable[[str], None]) -> str:
    original = mixer.values[key]
    out(f"== {key}: original {format_value(mixer, key, original)}")
    result = "ok"
    try:
        for value in VERIFY_TARGETS[key]:
            mixer.set(key, value)
            read_back = mixer.values[key]
            verdict = "ok" if read_back == value else "MISMATCH"
            if verdict != "ok":
                result = "mismatch"
            out(f"write {format_value(mixer, key, value)} -> read {format_value(mixer, key, read_back)}  {verdict}")
    finally:
        mixer.set(key, original)
        out(f"restored: {format_value(mixer, key, mixer.values[key])}")
    return result if mixer.values[key] == original else "not_restored"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Show the G6 mixer, or verify one write.")
    parser.add_argument("--verify", choices=sorted(VERIFY_TARGETS))
    args = parser.parse_args(argv)

    card = find_g6_card()
    if card is None:
        sys.exit("No G6 sound card found.")
    from linuxblaster_control.mixer.backend import PyAlsaBackend

    mixer = Mixer(PyAlsaBackend(card))
    mixer.read_all()
    if args.verify:
        return 0 if verify(mixer, args.verify, print) == "ok" else 1
    print(f"card {card}")
    for line in describe(mixer):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
