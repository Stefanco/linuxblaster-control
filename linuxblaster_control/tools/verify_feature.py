"""Check that writing a setting works: read -> write -> read back -> restore.

Usage (from anywhere):
    python -m linuxblaster_control.tools.verify_feature --list
    python -m linuxblaster_control.tools.verify_feature NAME [NAME ...]

Only targets in write_targets.TARGETS can be written. The original value is
written back also when a step fails. Exit code 1 if any target failed.
"""

import argparse
import math
import sys
from collections.abc import Callable

from linuxblaster_control.device.session import DeviceError, Session
from linuxblaster_control.tools.connect import open_g6
from linuxblaster_control.tools.write_targets import TARGETS, WriteTarget


def verify(session, target: WriteTarget, out: Callable[[str], None]) -> str:
    """Test one target. Returns "ok", "mismatch" or "not_restored"."""
    out(f"== {target.name} ({target.evidence})")
    if target.manual_check:
        out(f"MANUAL CHECK: {target.manual_check}")
    # If this read fails nothing has been written yet, so let it propagate.
    original = target.read(session)
    out(f"original: {original:g}")
    _show_status_mask(session, target, out, "before test")
    try:
        result = _write_test_values(session, target, out)
    finally:
        # Always put the original back, also when a step above failed.
        restored = _restore(session, target, original, out)
    return result if restored else "not_restored"


def _write_test_values(session, target: WriteTarget, out: Callable[[str], None]) -> str:
    result = "ok"
    for value in target.test_values:
        target.write(session, value)
        read_back = target.read(session)
        if _same(read_back, value):
            verdict = "ok"
        else:
            verdict = "MISMATCH"
            result = "mismatch"
        out(f"write {value:g} -> read {read_back:g}  {verdict}")
        _report_notifications(session, out)
        _show_status_mask(session, target, out, f"after write {value:g}")
    return result


def _restore(session, target: WriteTarget, original: float, out: Callable[[str], None]) -> bool:
    """Write the original value back. True if the read-back matches it."""
    try:
        target.write(session, original)
    except Exception:
        out(f"NOT RESTORED: write failed, device may be left at a test value; original was {original:g}")
        raise
    restored = target.read(session)
    if _same(restored, original):
        out(f"restored: {restored:g}")
    else:
        out(f"NOT RESTORED: read back {restored:g}, original {original:g}")
    _report_notifications(session, out)
    _show_status_mask(session, target, out, "after restore")
    return _same(restored, original)


def _same(a: float, b: float) -> bool:
    # float32 on the device, float64 here
    return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-6)


def _report_notifications(session, out: Callable[[str], None]) -> None:
    for frame in session.take_notifications():
        out(f"   notification {frame.command:02x}: {frame.payload.hex(' ')}")


def _show_status_mask(session, target: WriteTarget, out: Callable[[str], None], when: str) -> None:
    """Show the raw status mask, so the user can judge targets that need a manual check."""
    if target.manual_check:
        out(f"status mask {when}: 0x{session.read_status_mask():02x}")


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
            manual = "  [manual check]" if target.manual_check else ""
            print(f"{target.name:22} test values {values:24} {target.evidence}{manual}")
        return 0
    if not args.names:
        parser.error("give target names, or --list")

    failures = []  # (target name, what went wrong)
    with open_g6() as device:
        session = Session(device)
        session.drain()
        session.take_notifications()
        for name in args.names:
            # A rejected write is a result too: note it and go on with the next target.
            try:
                result = verify(session, TARGETS[name], print)
            except DeviceError as error:
                print(f"{name}: device error: {error}")
                failures.append((name, f"device error: {error}"))
            else:
                if result != "ok":
                    failures.append((name, result))
            print()
    for name, problem in failures:
        print(f"FAILED {name}: {problem}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
