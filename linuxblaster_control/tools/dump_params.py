"""Read every parameter the official software reads at startup (read-only).

Usage (from anywhere):
    python -m linuxblaster_control.tools.dump_params

Sends `11` reads for the addresses in STARTUP_PARAMS, plus the read-only
`2c 01` (output), `6c 01` (DAC filter) and `26 08` (status mask) queries.
"""

import sys

from linuxblaster_control.device.session import DeviceError, Session
from linuxblaster_control.protocol.commands import DAC_FILTERS
from linuxblaster_control.protocol.params import Param
from linuxblaster_control.tools.connect import open_g6


def _params(family: int, ids) -> list[Param]:
    return [Param(family, id_) for id_ in ids]


# The exact addresses the official software reads with `11` in
# sbc_startup-01 (#314-#891). Nothing else is read.
STARTUP_PARAMS: tuple[Param, ...] = tuple(
    _params(0x95, [0x00, 0x04, 0x05])
    + _params(0x95, range(0x0A, 0x1C))
    + _params(0x95, [0x2C])
    + _params(0x96, range(0x00, 0x15))
    + _params(0x96, range(0x17, 0x1E))
    + _params(0x97, [0x02])
)


def dump(session, params) -> list[str]:
    lines = []
    for param in params:
        try:
            lines.append(f"{param}  {session.read_param(param):g}")
        except DeviceError as error:
            lines.append(f"{param}  error: {error}")
    return lines


def main() -> int:
    with open_g6() as device:
        session = Session(device)
        session.drain()
        print(f"output: 0x{session.read_output():02x}")
        filter_code = session.read_filter()
        print(f"dac filter: 0x{filter_code:02x} ({DAC_FILTERS.get(filter_code, 'unknown')})")
        print(f"status mask: 0x{session.read_status_mask():02x}")
        for line in dump(session, STARTUP_PARAMS):
            print(line)
        print(f"notifications received: {len(session.notifications)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
