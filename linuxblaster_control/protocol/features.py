"""The G6 features the app controls: addresses, ranges and how sure we are.

Status (evidence in docs/protocol.md):
  VERIFIED      read/write checked on our device, and the meaning confirmed
                (by ear, by the user watching the device, or by the name of an
                official-software capture)
  EXPERIMENTAL  read/write checked, but the meaning is a guess
"""

import math
from dataclasses import dataclass
from enum import Enum

from linuxblaster_control.protocol.commands import DAC_FILTERS, OUTPUT_HEADPHONES, OUTPUT_SPEAKERS
from linuxblaster_control.protocol.params import Param


class Kind(Enum):
    SWITCH = "switch"  # 0.0 = off, 1.0 = on
    LEVEL = "level"  # 0.0 .. 1.0, shown as percent
    DECIBEL = "decibel"
    NUMBER = "number"


class Status(Enum):
    VERIFIED = "verified"
    EXPERIMENTAL = "experimental"


@dataclass(frozen=True)
class Feature:
    key: str
    label: str
    param: Param
    kind: Kind
    minimum: float
    maximum: float
    step: float | None  # None: any value in the range
    status: Status
    group: str  # "sbx", "eq" or "voice"

    def clamp(self, value: float) -> float:
        # NaN would pass min/max unchanged and reach the device.
        if not math.isfinite(value):
            raise ValueError(f"{self.key}: {value} is not a number the device can take")
        return min(max(value, self.minimum), self.maximum)


@dataclass(frozen=True)
class Choice:
    key: str
    label: str
    options: dict[int, str]
    status: Status


def _switch(key: str, label: str, param: Param, status=Status.VERIFIED, group="sbx") -> Feature:
    return Feature(key, label, param, Kind.SWITCH, 0.0, 1.0, 1.0, status, group)


def _level(key: str, label: str, param: Param, status=Status.VERIFIED, group="sbx") -> Feature:
    return Feature(key, label, param, Kind.LEVEL, 0.0, 1.0, None, status, group)


EQ_BAND_LABELS = ("31 Hz", "62 Hz", "125 Hz", "250 Hz", "500 Hz", "1 kHz", "2 kHz", "4 kHz", "8 kHz", "16 kHz")


def _eq_bands() -> list[Feature]:
    bands = []
    for index, label in enumerate(EQ_BAND_LABELS):
        # 62 Hz is named by an official-software capture (set_eq_62hz_0db);
        # the other bands' order is inferred from it.
        status = Status.VERIFIED if label == "62 Hz" else Status.EXPERIMENTAL
        key = "eq_" + label.replace(" ", "").lower()
        bands.append(Feature(key, label, Param(0x96, 0x0B + index), Kind.DECIBEL, -12.0, 12.0, 0.5, status, "eq"))
    return bands


_ALL = [
    _switch("surround", "Surround", Param(0x96, 0x00)),
    _level("surround_level", "Surround level", Param(0x96, 0x01)),
    Feature("surround_distance", "Surround distance", Param(0x96, 0x17), Kind.NUMBER, 10.0, 300.0, 0.5, Status.EXPERIMENTAL, "sbx"),
    _switch("dialog_plus", "Dialog+", Param(0x96, 0x02)),
    _level("dialog_plus_level", "Dialog+ level", Param(0x96, 0x03)),
    _switch("smart_volume", "Smart Volume", Param(0x96, 0x04), Status.EXPERIMENTAL),
    _level("smart_volume_level", "Smart Volume level", Param(0x96, 0x05), Status.EXPERIMENTAL),
    _switch("crystalizer", "Crystalizer", Param(0x96, 0x07)),
    _level("crystalizer_level", "Crystalizer level", Param(0x96, 0x08)),
    _switch("bass", "Bass", Param(0x96, 0x18)),
    _level("bass_level", "Bass level", Param(0x96, 0x19)),
    _switch("eq", "Equalizer", Param(0x96, 0x09), group="eq"),
    Feature("eq_preamp", "Preamp", Param(0x96, 0x0A), Kind.DECIBEL, -6.0, 6.0, 0.5, Status.EXPERIMENTAL, "eq"),
    *_eq_bands(),
    _switch("noise_reduction", "Noise reduction", Param(0x95, 0x04), group="voice"),
    _level("noise_reduction_level", "Noise reduction level", Param(0x95, 0x05), group="voice"),
]


def _by_key(features: list[Feature]) -> dict[str, Feature]:
    table: dict[str, Feature] = {}
    for feature in features:
        if feature.key in table:
            raise ValueError(f"duplicate feature key {feature.key!r}")
        table[feature.key] = feature
    return table


FEATURES: dict[str, Feature] = _by_key(_ALL)
FEATURES_BY_PARAM: dict[Param, Feature] = {feature.param: feature for feature in _ALL}

OUTPUT = Choice("output", "Output", {OUTPUT_SPEAKERS: "Speakers", OUTPUT_HEADPHONES: "Headphones"}, Status.VERIFIED)
DAC_FILTER = Choice("dac_filter", "DAC filter", dict(DAC_FILTERS), Status.VERIFIED)
CHOICES: dict[str, Choice] = {OUTPUT.key: OUTPUT, DAC_FILTER.key: DAC_FILTER}
