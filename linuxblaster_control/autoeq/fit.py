"""Fit an AutoEq profile to what the G6 can do.

The G6's preamp goes down to -6 dB and its bands to ±12 dB, in 0.5 dB steps
(verified by write tests, docs/protocol.md). AutoEq preamps are often lower
(HD 600: -7.5 dB). Moving the rest of the preamp into every band keeps the
overall level the same, so nothing clips.
"""

import math
from dataclasses import dataclass

from linuxblaster_control.autoeq.profile import EqProfile
from linuxblaster_control.protocol.features import EQ_BAND_LABELS, FEATURES

PREAMP = FEATURES["eq_preamp"]
BAND_KEYS = tuple("eq_" + label.replace(" ", "").lower() for label in EQ_BAND_LABELS)


@dataclass(frozen=True)
class DeviceEq:
    preamp: float
    gains: tuple[float, ...]
    notes: tuple[str, ...]  # what had to be changed, in plain words


def fit_to_device(profile: EqProfile) -> DeviceEq:
    notes: list[str] = []
    preamp, shift = profile.preamp, 0.0
    if preamp < PREAMP.minimum:
        shift = preamp - PREAMP.minimum
        notes.append(
            f"Preamp {preamp:g} dB is below the G6's {PREAMP.minimum:g} dB: "
            f"moved {shift:g} dB into every band."
        )
        preamp = PREAMP.minimum
    elif preamp > PREAMP.maximum:
        notes.append(f"Preamp {preamp:g} dB is above the G6's {PREAMP.maximum:g} dB: set to {PREAMP.maximum:g} dB.")
        preamp = PREAMP.maximum

    rounded_preamp = _round_to_step(preamp, PREAMP.step)
    was_rounded = _was_rounded(rounded_preamp, preamp)
    gains = []
    for key, gain in zip(BAND_KEYS, profile.gains):
        band = FEATURES[key]
        wanted = gain + shift
        rounded = _round_to_step(wanted, band.step)
        was_rounded = was_rounded or _was_rounded(rounded, wanted)
        fitted = band.clamp(rounded)
        if fitted != rounded:
            notes.append(f"{band.label}: {rounded:g} dB is outside ±{band.maximum:g} dB, set to {fitted:g} dB.")
        gains.append(fitted)
    if was_rounded:
        notes.append("Values were rounded to the G6's 0.5 dB steps.")
    return DeviceEq(rounded_preamp, tuple(gains), tuple(notes))


def _was_rounded(rounded: float, wanted: float) -> bool:
    return not math.isclose(rounded, wanted, abs_tol=1e-9)  # float noise doesn't count


def _round_to_step(value: float, step: float) -> float:
    # Halves round up (0.25 -> 0.5, -0.25 -> 0.0), the same in both directions.
    return math.floor(value / step + 0.5) * step


def device_changes(eq: DeviceEq) -> dict[str, float]:
    """Feature changes for the device worker.

    Includes switching the EQ on; rules.write_order() puts that last, so the
    old curve isn't heard while the new one is being written.
    """
    changes = {PREAMP.key: eq.preamp}
    changes.update(zip(BAND_KEYS, eq.gains))
    changes["eq"] = 1.0
    return changes
