"""Device behaviour the app has to respect. Verified on our device (docs/protocol.md)."""

from dataclasses import dataclass

from linuxblaster_control.protocol.features import FEATURES, Kind

SBX_BIT = 0x01
SCOUT_BIT = 0x02
NOISE_REDUCTION_BIT = 0x04

# Pseudo-feature key for the SBX master switch. It is a command (26 07), not a parameter.
SBX = "sbx"


@dataclass(frozen=True)
class GlobalStatus:
    sbx: bool
    scout: bool
    noise_reduction: bool


def decode_status_mask(mask: int) -> GlobalStatus:
    return GlobalStatus(
        sbx=bool(mask & SBX_BIT),
        scout=bool(mask & SCOUT_BIT),
        noise_reduction=bool(mask & NOISE_REDUCTION_BIT),
    )


def user_values_readable(status: GlobalStatus) -> bool:
    """Whether reading the SBX parameters returns the user's own settings.

    While SBX is off, effect switches read 0 although the device remembers
    them. While Scout is on, reads return the Scout preset instead.
    """
    return status.sbx and not status.scout


def write_order(changes: dict[str, float]) -> list[tuple[str, float]]:
    """The order to write several settings in, e.g. when applying a profile.

    1. levels, decibels and numbers: no side effects
    2. switches: switching an effect on also switches SBX on
    3. SBX master last, so it ends up as asked
    The order within each group is kept.
    """

    def rank(key: str) -> int:
        if key == SBX:
            return 2
        if FEATURES[key].kind is Kind.SWITCH:
            return 1
        return 0

    return sorted(changes.items(), key=lambda item: rank(item[0]))
