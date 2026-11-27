"""An AutoEq fixed-band EQ profile and its strict parser.

Format (checked against real AutoEq files, e.g. oratory1990 Sennheiser HD 600):
    Preamp: -7.5 dB
    Filter 1: ON PK Fc 31 Hz Gain 6.9 dB Q 1.41
    ...
    Filter 10: ON PK Fc 16000 Hz Gain -6.5 dB Q 1.41
The text may come from a download, so anything unexpected is rejected.
"""

import math
import re
from dataclasses import dataclass

BAND_FREQUENCIES = (31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)
FILTER_Q = 1.41
MAX_ABS_DB = 30.0  # beyond this it is not a real EQ profile
MAX_TEXT = 4096  # a real file is about 500 bytes

_PREAMP = re.compile(r"Preamp: (-?\d+(?:\.\d+)?) dB", re.ASCII)  # ASCII: \d must not accept other scripts' digits
_FILTER = re.compile(r"Filter (\d+): ON PK Fc (\d+) Hz Gain (-?\d+(?:\.\d+)?) dB Q (\d+(?:\.\d+)?)", re.ASCII)


class ProfileError(ValueError):
    """Text that is not a valid fixed-band EQ profile."""


@dataclass(frozen=True)
class EqProfile:
    preamp: float
    gains: tuple[float, ...]  # dB, one per BAND_FREQUENCIES


def parse_fixed_band_eq(text: str) -> EqProfile:
    if len(text) > MAX_TEXT:
        raise ProfileError("profile text is too long")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) != 1 + len(BAND_FREQUENCIES):
        raise ProfileError(f"expected 11 lines, got {len(lines)}")
    preamp = _parse_preamp(lines[0])
    gains = tuple(_parse_filter(number, line) for number, line in enumerate(lines[1:], start=1))
    return EqProfile(preamp, gains)


def _parse_preamp(line: str) -> float:
    match = _PREAMP.fullmatch(line)
    if not match:
        raise ProfileError(f"bad preamp line: {line!r}")
    return _decibels(match.group(1))


def _parse_filter(number: int, line: str) -> float:
    match = _FILTER.fullmatch(line)
    if not match:
        raise ProfileError(f"bad filter line: {line!r}")
    index, frequency, gain, q = match.groups()
    expected_frequency = BAND_FREQUENCIES[number - 1]
    if int(index) != number:
        raise ProfileError(f"filter {index} is out of order (expected {number})")
    if int(frequency) != expected_frequency:
        raise ProfileError(f"filter {number} is at {frequency} Hz, expected {expected_frequency} Hz")
    if float(q) != FILTER_Q:
        raise ProfileError(f"filter {number} has Q {q}, expected {FILTER_Q}")
    return _decibels(gain)


def _decibels(text: str) -> float:
    value = float(text)
    if not math.isfinite(value) or abs(value) > MAX_ABS_DB:
        raise ProfileError(f"{text} dB is out of range")
    return value
