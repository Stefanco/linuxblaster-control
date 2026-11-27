"""What Reset All sets: the values the G6 reported before it was ever configured.

Source: the first live dump, docs/evidence/params-speakers-2026-11-27.txt
(spec §4.7). Reset All covers the SBX effects, the EQ and noise reduction,
and switches SBX off last. It does not touch the output, the DAC filter,
the mixer, Direct Mode or Scout Mode.
"""

from linuxblaster_control.protocol.rules import SBX

_EQ_KEYS = ["eq_preamp", "eq_31hz", "eq_62hz", "eq_125hz", "eq_250hz", "eq_500hz",
            "eq_1khz", "eq_2khz", "eq_4khz", "eq_8khz", "eq_16khz"]

DEFAULTS: dict[str, float] = {
    "surround": 0.0,
    "surround_level": 0.12,
    "surround_distance": 80.0,
    "dialog_plus": 0.0,
    "dialog_plus_level": 0.0,
    "smart_volume": 0.0,
    "smart_volume_level": 0.0,
    "crystalizer": 1.0,  # what the device reported; with SBX off it has no effect
    "crystalizer_level": 0.5,
    "bass": 0.0,
    "bass_level": 0.5,
    "eq": 0.0,
    **{key: 0.0 for key in _EQ_KEYS},
    "noise_reduction": 1.0,
    "noise_reduction_level": 0.0,
}

# Everything Reset All writes, SBX included (rules.write_order puts it last).
RESET_CHANGES: dict[str, float] = {**DEFAULTS, SBX: 0.0}
