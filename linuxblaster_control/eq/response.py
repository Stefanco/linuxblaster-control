"""The equalizer's frequency response, for drawing the curve.

Each band is drawn as a peaking filter (the "RBJ audio EQ cookbook" formula)
with Q 1.41 — the filter AutoEq's fixed-band profiles assume. The G6's own
filter shapes are not known, so the curve is an approximation.
"""

import cmath
import math

from linuxblaster_control.autoeq.profile import BAND_FREQUENCIES

SAMPLE_RATE = 48_000
Q = 1.41


def band_db(frequency: float, centre: float, gain_db: float, q: float = Q) -> float:
    """Gain in dB of one peaking filter at `frequency`."""
    if gain_db == 0:
        return 0.0
    amplitude = 10 ** (gain_db / 40)
    w0 = 2 * math.pi * centre / SAMPLE_RATE
    alpha = math.sin(w0) / (2 * q)
    cos_w0 = math.cos(w0)
    b0, b1, b2 = 1 + alpha * amplitude, -2 * cos_w0, 1 - alpha * amplitude
    a0, a1, a2 = 1 + alpha / amplitude, -2 * cos_w0, 1 - alpha / amplitude
    z = cmath.exp(-1j * 2 * math.pi * frequency / SAMPLE_RATE)
    response = (b0 + b1 * z + b2 * z * z) / (a0 + a1 * z + a2 * z * z)
    return 20 * math.log10(abs(response))


def response_db(frequency: float, preamp: float, gains) -> float:
    """Total gain in dB of the preamp and all bands at `frequency`."""
    return preamp + sum(band_db(frequency, centre, gain) for centre, gain in zip(BAND_FREQUENCIES, gains))


def log_frequencies(count: int = 200, low: float = 20.0, high: float = 20_000.0) -> list[float]:
    """`count` frequencies spread evenly on a log scale."""
    ratio = high / low
    return [low * ratio ** (index / (count - 1)) for index in range(count)]
