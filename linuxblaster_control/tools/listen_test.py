"""Listening test: switch one SBX effect on and off so the user can hear it.

Usage (from anywhere, with audio playing at a moderate volume):
    python -m linuxblaster_control.tools.listen_test --list
    python -m linuxblaster_control.tools.listen_test NAME [--rounds 3] [--hold 4]

The addresses come from the reference app (hints, unverified). The user's ears
decide whether an address really is that effect. Only the chosen effect's
switch and level are written, plus SBX master, which the device switches on
by itself; everything is put back afterwards.
"""

import argparse
import math
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, replace

from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.params import Param
from linuxblaster_control.tools.connect import open_g6

SBX_BIT = 0x01
SCOUT_BIT = 0x02


@dataclass(frozen=True)
class Effect:
    name: str
    toggle: Param
    level: Param | None  # None if the effect has no level
    level_value: float | None  # level used during the test
    evidence: str


EFFECTS: dict[str, Effect] = {
    effect.name: effect
    for effect in [
        # Crystalizer's switch is verified; use it first to calibrate your ears.
        Effect("crystalizer", Param(0x96, 0x07), Param(0x96, 0x08), 1.0, "switch verified; level hint"),
        Effect("surround", Param(0x96, 0x00), Param(0x96, 0x01), 1.0, "reference hint"),
        Effect("dialog_plus", Param(0x96, 0x02), Param(0x96, 0x03), 1.0, "reference hint"),
        Effect("smart_volume", Param(0x96, 0x04), Param(0x96, 0x05), 1.0, "reference hint; Scout preset uses it"),
        Effect("bass", Param(0x96, 0x18), Param(0x96, 0x19), 1.0, "reference hint"),
    ]
}


def run(session, effect: Effect, rounds: int, hold: float, out: Callable[[str], None]) -> None:
    """Switch the effect on and off `rounds` times, then put everything back."""
    sbx_was_on = bool(session.read_status_mask() & SBX_BIT)
    original_toggle = session.read_param(effect.toggle)
    original_level = session.read_param(effect.level) if effect.level else None
    out(f"== {effect.name} (switch {effect.toggle}, level {effect.level}; {effect.evidence})")

    problems: list[str] = []
    try:
        if effect.level:
            session.write_param(effect.level, effect.level_value)
            out(f"level {effect.level} set to {effect.level_value:g} for the test")
        for _ in range(rounds):
            session.write_param(effect.toggle, 1.0)
            out("EFFECT ON")
            time.sleep(hold)
            session.write_param(effect.toggle, 0.0)
            out("effect off")
            time.sleep(hold)
    finally:
        problems = _restore(session, effect, original_toggle, original_level, sbx_was_on)
        for problem in problems:
            out(f"NOT RESTORED: {problem}")
        if not problems:
            out("restored")
    if problems:
        raise RuntimeError("not everything was restored")


def _restore(session, effect: Effect, toggle: float, level: float | None, sbx_on: bool) -> list[str]:
    """Write the original values back. Returns what could not be restored."""
    problems = []
    writes = [(effect.toggle, toggle)]
    if effect.level:
        writes.append((effect.level, level))
    for param, value in writes:
        try:
            session.write_param(param, value)
            read_back = session.read_param(param)
        except Exception as error:  # keep going: restore as much as possible
            problems.append(f"{param}: {error} (original {value:g})")
            continue
        if not math.isclose(read_back, value, abs_tol=1e-6):
            problems.append(f"{param}: read back {read_back:g}, original {value:g}")
    # Last, because writing an effect switch turns SBX on by itself.
    try:
        session.write(commands.sbx_master_request(sbx_on))
    except Exception as error:
        problems.append(f"SBX master: {error} (original {'on' if sbx_on else 'off'})")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Switch one SBX effect on and off to hear it.")
    parser.add_argument("--list", action="store_true", help="show the effects and exit")
    parser.add_argument("name", nargs="?", help="effect to test")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--hold", type=float, default=4.0, help="seconds per on/off step")
    parser.add_argument("--level", type=float, help="effect level for the test (default 1.0, range 0..1)")
    args = parser.parse_args(argv)

    if args.list:
        for effect in EFFECTS.values():
            print(f"{effect.name:14} switch {effect.toggle}  level {effect.level}  ({effect.evidence})")
        return 0
    if args.name not in EFFECTS:
        parser.error("give an effect name, see --list")
    if args.level is not None and not 0.0 <= args.level <= 1.0:
        parser.error("--level must be between 0 and 1")
    effect = EFFECTS[args.name]
    if args.level is not None:
        effect = replace(effect, level_value=args.level)

    from linuxblaster_control.device.session import Session

    with open_g6() as device:
        session = Session(device)
        session.drain()
        if session.read_status_mask() & SCOUT_BIT:
            # Scout can't be switched back on by software (no known command).
            sys.exit("Scout Mode is on. Switch it off with a short press of the Scout button first.")
        run(session, effect, args.rounds, args.hold, print)
    return 0


if __name__ == "__main__":
    sys.exit(main())
