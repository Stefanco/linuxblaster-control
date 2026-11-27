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


def _pair(key: str, label: str, element: str, capture: bool) -> list[MixerControl]:
    return [
        MixerControl(f"{key}_switch", label, element, capture, MixerKind.SWITCH),
        MixerControl(f"{key}_volume", label, element, capture, MixerKind.VOLUME),
    ]


_ALL = [
    *_pair("speaker", "Output", "Speaker", capture=False),
    *_pair("monitor_line_in", "Monitor Line In", "Line In", capture=False),
    *_pair("monitor_mic", "Monitor Mic", "External Mic", capture=False),
    *_pair("monitor_spdif", "Monitor S/PDIF In", "S/PDIF In", capture=False),
    *_pair("record_line_in", "Record Line In", "Line In", capture=True),
    *_pair("record_mic", "Record Mic", "External Mic", capture=True),
    *_pair("record_spdif", "Record S/PDIF In", "S/PDIF In", capture=True),
    *_pair("record_what_u_hear", "Record What U Hear", "What U Hear", capture=True),
    MixerControl("capture_source", "Recording source", "PCM Capture Source", True, MixerKind.CHOICE),
    # "Stereo Direct" is Direct Mode (bypass of all effects): setting it makes the
    # Scout LED blink, as the manual describes Direct Mode (user saw it, 2026-11-27).
    MixerControl("clock_source", "Direct Mode", "Speaker Clock Source", False, MixerKind.CHOICE),
]

MIXER_CONTROLS: dict[str, MixerControl] = {control.key: control for control in _ALL}
