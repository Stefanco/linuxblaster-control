"""Check that writing a setting works: read -> write -> read back -> restore.

Usage (from anywhere):
    python -m linuxblaster_control.tools.verify_feature --list
    python -m linuxblaster_control.tools.verify_feature NAME [NAME ...]

Only targets in write_targets.TARGETS can be written. The original value is
always written back, also when a step fails.
"""

import argparse
import math
import sys
from collections.abc import Callable

from linuxblaster_control.device.session import DeviceError, Session
from linuxblaster_control.tools.connect import open_g6
from linuxblaster_control.tools.write_targets import TARGETS, WriteTarget


def verify(session, target: WriteTarget, out: Callable[[str], None]) -> None:
    out(f"== {target.name} ({target.evidence})")
    original = target.read(session)
    out(f"original: {original:g}")
    try:
        for value in target.test_values:
            target.write(session, value)
            read_back = target.read(session)
            verdict = "ok" if _same(read_back, value) else "MISMATCH"
            out(f"write {value:g} -> read {read_back:g}  {verdict}")
            _report_notifications(session, out)
    finally:
        target.write(session, original)
        restored = target.read(session)
        out(f"restored: {restored:g}" + ("" if _same(restored, original) else "  NOT RESTORED"))


def _same(a: float, b: float) -> bool:
    # float32 on the device, float64 here
    return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-6)


def _report_notifications(session, out: Callable[[str], None]) -> None:
    for frame in session.notifications:
        out(f"   notification {frame.command:02x}: {frame.payload.hex(' ')}")
    session.notifications.clear()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify writes to the G6, one target at a time.")
    parser.add_argument("--list", action="store_true", help="show the targets and exit")
    parser.add_argument("names", nargs="*", help="targets to test")
    args = parser.parse_args(argv)
    unknown = [name for name in args.names if name not in TARGETS]
    if unknown:
        parser.error(f"unknown target(s): {', '.join(unknown)}. See --list")

    if args.list:
        for target in TARGETS.values():
            values = ", ".join(f"{v:g}" for v in target.test_values)
            print(f"{target.name:22} test values {values:24} {target.evidence}")
        return 0
    if not args.names:
        parser.error("give target names, or --list")

    failed = []
    with open_g6() as device:
        session = Session(device)
        session.drain()
        session.notifications.clear()
        for name in args.names:
            # A rejected write is a result too: note it and go on with the next target.
            try:
                verify(session, TARGETS[name], print)
            except DeviceError as error:
                print(f"{name}: device error: {error}")
                failed.append(name)
            print()
    if failed:
        print(f"failed: {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
