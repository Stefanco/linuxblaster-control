"""Show what the device worker sees. Read-only.

Usage (from anywhere):
    python -m linuxblaster_control.tools.watch [--seconds 30]

Connects, prints the full state, then every change the device reports
(buttons, other software). Sends only reads.
"""

import argparse
import sys
import time

from linuxblaster_control.device.state import DeviceState
from linuxblaster_control.device.worker import ConnectionChanged, DeviceWorker, Event, StateChanged, WriteFailed
from linuxblaster_control.protocol.features import DAC_FILTER, OUTPUT


def describe(event: Event) -> str:
    if isinstance(event, ConnectionChanged):
        return f"connection: {event.connection.value}"
    if isinstance(event, StateChanged):
        parts = [f"{key}={_value(event.state, key)}" for key in sorted(event.keys)]
        return "changed: " + ", ".join(parts)
    if isinstance(event, WriteFailed):
        return f"write failed: {event.key}: {event.message}"
    return repr(event)


def _value(state: DeviceState, key: str) -> str:
    if key == "status":
        status = state.status
        if status is None:  # not read yet
            return "unknown"
        return (
            f"sbx {_on(status.sbx)}, scout {_on(status.scout)}, "
            f"noise reduction {_on(status.noise_reduction)}"
        )
    if key == OUTPUT.key:
        return _choice(OUTPUT.options, state.output)
    if key == DAC_FILTER.key:
        return _choice(DAC_FILTER.options, state.dac_filter)
    if key not in state.values:
        return "unknown"
    return f"{state.values[key]:g}"


def _choice(options: dict[int, str], code: int | None) -> str:
    if code is None:  # not read yet
        return "unknown"
    return options.get(code, f"{code:#04x}")


def _on(flag: bool) -> str:
    return "on" if flag else "off"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Show the G6 state and its changes (read-only).")
    parser.add_argument("--seconds", type=float, default=30.0)
    args = parser.parse_args(argv)

    worker = DeviceWorker(lambda event: print(describe(event), flush=True))
    worker.start()
    try:
        time.sleep(args.seconds)
    finally:
        worker.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
