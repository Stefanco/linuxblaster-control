"""The G6 mixer controls the app uses (ALSA element names checked on our device)."""

from dataclasses import dataclass
from enum import Enum

from linuxblaster_control.protocol.features import Status


class MixerKind(Enum):
    VOLUME = "volume"  # dB
    SWITCH = "switch"  # on/off
    CHOICE = "choice"  # one of the control's items


@dataclass(frozen=True)
class MixerControl:
    key: str
    label: str
    element: str  # ALSA control name
    capture: bool  # False: playback side (output, or monitoring an input)
    kind: MixerKind
    status: Status = Status.VERIFIED
    # Verified on our G6 (docs/protocol.md, "ALSA mixer"); the live mixer is
    # still the authority, these let the UI build its controls up front.
    volume_range: tuple[float, float] | None = None  # dB, volumes only
    volume_step: float | None = None  # dB between the device's volume steps, volumes only
    items: tuple[str, ...] = ()  # choices only


def _pair(
    key: str, label: str, element: str, capture: bool, volume_range: tuple[float, float], volume_step: float
) -> list[MixerControl]:
    return [
        MixerControl(f"{key}_switch", label, element, capture, MixerKind.SWITCH),
        MixerControl(
            f"{key}_volume", label, element, capture, MixerKind.VOLUME,
            volume_range=volume_range, volume_step=volume_step,
        ),
    ]


# (range in dB, step in dB): Speaker has 0..128 steps, monitoring 0..146, recording 0..57.
OUTPUT = ((-64.0, 0.0), 0.5)
MONITOR = ((-64.0, 9.0), 0.5)
RECORD = ((-48.0, 9.0), 1.0)

_ALL = [
    *_pair("speaker", "Output", "Speaker", False, *OUTPUT),
    *_pair("monitor_line_in", "Monitor Line In", "Line In", False, *MONITOR),
    *_pair("monitor_mic", "Monitor Mic", "External Mic", False, *MONITOR),
    *_pair("monitor_spdif", "Monitor S/PDIF In", "S/PDIF In", False, *MONITOR),
    *_pair("record_line_in", "Record Line In", "Line In", True, *RECORD),
    *_pair("record_mic", "Record Mic", "External Mic", True, *RECORD),
    *_pair("record_spdif", "Record S/PDIF In", "S/PDIF In", True, *RECORD),
    *_pair("record_what_u_hear", "Record What U Hear", "What U Hear", True, *RECORD),
    MixerControl(
        "capture_source", "Recording source", "PCM Capture Source", True, MixerKind.CHOICE,
        items=("Line In", "External Mic", "S/PDIF In", "What U Hear"),
    ),
    # "Stereo Direct" is Direct Mode (bypass of all effects): setting it makes the
    # Scout LED blink, as the manual describes Direct Mode (user saw it, 2026-11-27).
    MixerControl(
        "clock_source", "Direct Mode", "Speaker Clock Source", False, MixerKind.CHOICE,
        items=("DSP Clock", "Stereo Direct"),
    ),
]

MIXER_CONTROLS: dict[str, MixerControl] = {control.key: control for control in _ALL}
