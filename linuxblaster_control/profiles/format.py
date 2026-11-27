"""The profile file's feature ids, and how their values convert to ours.

The format comes from the reference app (see docs/profile-format.md). Values
in the file use its scales; values in the app use device scales (dB for the
mixer). Every value read from a file is checked before it can reach the device.
"""

import math
from dataclasses import dataclass
from enum import Enum

from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.protocol.commands import DAC_FILTERS
from linuxblaster_control.protocol.features import FEATURES, Kind


class Target(Enum):
    DEVICE = "device"  # a feature in protocol.features (written by the device worker)
    STATUS = "status"  # SBX master / Scout (from the status mask)
    CHOICE = "choice"  # DAC filter (written by the device worker)
    MIXER = "mixer"  # an ALSA mixer control


class Scale(Enum):
    SAME = "same"
    DOUBLED = "doubled"  # file = device value x 2 (noise reduction level)
    CODE_MINUS_ONE = "code minus one"  # file = filter code - 1
    FRACTION = "fraction"  # file = fraction 0..1 of the mixer volume range


@dataclass(frozen=True)
class Entry:
    file_id: str
    key: str
    target: Target
    scale: Scale = Scale.SAME


_DEVICE_IDS = {
    "surround": "SurroundToggle",
    "surround_level": "SurroundLevel",
    "surround_distance": "SurroundDistance",
    "dialog_plus": "DialogPlusToggle",
    "dialog_plus_level": "DialogPlusLevel",
    "smart_volume": "SmartVolToggle",
    "smart_volume_level": "SmartVolLevel",
    "crystalizer": "CrystalizerToggle",
    "crystalizer_level": "CrystalizerLevel",
    "bass": "BassToggle",
    "bass_level": "BassLevel",
    "eq": "EqToggle",
    "eq_preamp": "EqPreAmp",
    "eq_31hz": "Eq31Hz",
    "eq_62hz": "Eq62Hz",
    "eq_125hz": "Eq125Hz",
    "eq_250hz": "Eq250Hz",
    "eq_500hz": "Eq500Hz",
    "eq_1khz": "Eq1kHz",
    "eq_2khz": "Eq2kHz",
    "eq_4khz": "Eq4kHz",
    "eq_8khz": "Eq8kHz",
    "eq_16khz": "Eq16kHz",
    "noise_reduction": "VoiceClarityToggle",
    "noise_reduction_level": "VoiceClarityNoiseReduction",
}

_MIXER_IDS = {
    "monitor_line_in": "MonitorLineIn",
    "monitor_mic": "MonitorMic",
    "monitor_spdif": "MonitorSpdif",
    "record_line_in": "RecordLineIn",
    "record_mic": "RecordMic",
    "record_spdif": "RecordSpdif",
    "record_what_u_hear": "RecordWhatUHear",
}


def _entries() -> list[Entry]:
    entries = [
        Entry("SbxMaster", "sbx", Target.STATUS),
        Entry("ScoutMode", "scout", Target.STATUS),
        Entry("DacFilter", "dac_filter", Target.CHOICE, Scale.CODE_MINUS_ONE),
        Entry("CaptureSource", "capture_source", Target.MIXER),
    ]
    for key, file_id in _DEVICE_IDS.items():
        scale = Scale.DOUBLED if key == "noise_reduction_level" else Scale.SAME
        entries.append(Entry(file_id, key, Target.DEVICE, scale))
    for key, file_id in _MIXER_IDS.items():
        entries.append(Entry(file_id + "Switch", key + "_switch", Target.MIXER))
        entries.append(Entry(file_id + "Volume", key + "_volume", Target.MIXER, Scale.FRACTION))
    return entries


ENTRIES: list[Entry] = _entries()
BY_FILE_ID: dict[str, Entry] = {entry.file_id: entry for entry in ENTRIES}
BY_KEY: dict[str, Entry] = {entry.key: entry for entry in ENTRIES}

# Known to the reference app, but not supported here yet.
UNSUPPORTED = frozenset(
    {"SmartVolMode", "AcousticEchoCancellation", "RecordingSmartVolToggle", "MicEqToggle", "MicBoost",
     "Decoder", "LightingToggle", "LightingColor"}
    | {f"MicEqBand{number}" for number in range(1, 9)}
)
# The reference app never stores these either.
NEVER_STORED = frozenset({"Output", "SpeakerSwitch", "SpeakerVolume"})


def to_file(entry: Entry, value, volume_ranges: dict[str, tuple[float, float]]) -> float:
    """Our value -> the number stored in the file."""
    if entry.scale is Scale.DOUBLED:
        return float(value) * 2
    if entry.scale is Scale.CODE_MINUS_ONE:
        return float(value - 1)
    if entry.scale is Scale.FRACTION:
        low, high = volume_ranges[entry.key]
        if high == low:
            raise ValueError(f"{entry.file_id}: the volume range is empty")
        return (value - low) / (high - low)
    return float(value)  # bools become 0.0 / 1.0


MAX_NUMBER = 1e300  # anything bigger is a mistake, and would overflow later arithmetic


def as_number(file_id: str, value) -> float:
    """A JSON number as a float. Raises ValueError for anything else (huge ints and NaN included)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{file_id}: {value!r} is not a number")
    try:
        number = float(value)  # a 400-digit int raises OverflowError here
    except OverflowError:
        number = math.inf
    if not abs(number) <= MAX_NUMBER:  # also false for NaN
        raise ValueError(f"{file_id}: the value is not a number")
    return number


def from_file(entry: Entry, number: float, volume_ranges: dict[str, tuple[float, float]]):
    """The number in the file -> our value. Raises ValueError if it is not allowed."""
    number = as_number(entry.file_id, number)
    if entry.target is Target.STATUS:
        return _switch(entry, number)
    if entry.target is Target.CHOICE:
        code = _whole(entry, number) + 1
        if code not in DAC_FILTERS:
            what = "the NOS filter" if code == 3 else f"filter {number:g}"
            raise ValueError(f"{entry.file_id}: {what} is not supported")
        return code
    if entry.target is Target.MIXER:
        return _mixer_value(entry, number, volume_ranges)
    return _device_value(entry, number)


def _device_value(entry: Entry, number: float) -> float:
    feature = FEATURES[entry.key]
    value = (number / 2 if entry.scale is Scale.DOUBLED else float(number)) + 0.0  # + 0.0 turns -0.0 into 0.0
    if feature.kind is Kind.SWITCH:
        return float(_switch(entry, value))
    if not feature.minimum <= value <= feature.maximum:
        raise ValueError(f"{entry.file_id}: {number:g} is outside the allowed range")
    return value


def _mixer_value(entry: Entry, number: float, volume_ranges):
    kind = MIXER_CONTROLS[entry.key].kind
    if kind is MixerKind.SWITCH:
        return _switch(entry, number)
    if kind is MixerKind.CHOICE:
        index = _whole(entry, number)
        # A first line of defence; Mixer checks again against the device's real items.
        if not 0 <= index < 4:  # the G6's recording source has 4 items
            raise ValueError(f"{entry.file_id}: item {index} does not exist")
        return index
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{entry.file_id}: {number:g} is not a fraction 0..1")
    low, high = volume_ranges[entry.key]
    return low + number * (high - low) + 0.0  # + 0.0 turns -0.0 into 0.0


def _switch(entry: Entry, number: float) -> bool:
    if number not in (0.0, 1.0):
        raise ValueError(f"{entry.file_id}: {number:g} is not 0 or 1")
    return number == 1.0


def _whole(entry: Entry, number: float) -> int:
    if number != int(number):
        raise ValueError(f"{entry.file_id}: {number:g} is not a whole number")
    return int(number)
