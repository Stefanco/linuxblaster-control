"""When the SBX and EQ controls can be used, and what to tell the user.

Verified device behaviour (docs/protocol.md): Direct Mode bypasses all
effects; while Scout is on, the G6 reports its Scout preset; while SBX is
off, switching an effect on switches SBX on.
"""

from dataclasses import dataclass

from linuxblaster_control.protocol.rules import GlobalStatus


EFFECTS_UNAVAILABLE = "Effects are not available right now (Scout or Direct Mode)."


@dataclass(frozen=True)
class Availability:
    effects: bool  # SBX effects and EQ can be changed
    sbx: bool  # the SBX switch can be used (it is the way out of Scout Mode)
    note: str  # shown above the controls; empty for none


def effect_availability(status: GlobalStatus | None, direct_mode: bool) -> Availability:
    if direct_mode:
        return Availability(False, False, "Direct Mode is on: effects and EQ are bypassed. Switch it off under Playback to use them.")
    if status is None:
        return Availability(False, False, "Waiting for the G6…")
    if status.scout:
        return Availability(
            False,
            True,
            "Scout Mode is on: the G6 uses its Scout preset. "
            "Switch SBX on, or press the Scout button on the G6, to edit your own settings.",
        )
    if not status.sbx:
        return Availability(True, True, "SBX is off. Switching an effect on also switches SBX on.")
    return Availability(True, True, "")
