"""Frames for the commands that aren't parameter reads/writes.

Byte layouts come from docs/protocol.md. Meanings marked "experimental"
are being checked by the write tests in Plan 2.
"""

from linuxblaster_control.protocol.frames import Frame, FrameError, build_frame

PING = 0x06
GLOBAL = 0x26  # sub 07: SBX master switch, sub 08: status mask
OUTPUT = 0x2C
DAC_FILTER = 0x6C

GLOBAL_SBX_MASTER = 0x07
GLOBAL_STATUS_MASK = 0x08
SUB_WRITE = 0x00
SUB_READ = 0x01

OUTPUT_SPEAKERS = 0x02  # verified: user confirmed Speakers while the device reported 02
OUTPUT_HEADPHONES = 0x04  # experimental: seen at startup in the captures

# set_filter_* captures. 03 was never seen.
DAC_FILTERS = {
    0x01: "fast minimum phase",
    0x02: "slow minimum phase",
    0x04: "fast linear phase",
    0x05: "slow linear phase",
}


def ping_request() -> bytes:
    return build_frame(PING, b"\x01")


def is_ping_reply(frame: Frame) -> bool:
    # The device echoes the ping.
    return frame.command == PING and frame.payload == b"\x01"


def status_mask_request() -> bytes:
    return build_frame(GLOBAL, bytes([GLOBAL_STATUS_MASK, 0xFF, 0xFF]))


def parse_status_mask(frame: Frame) -> int:
    """Bit 0 seems to follow SBX, bit 2 noise reduction (experimental)."""
    _require(frame, GLOBAL, GLOBAL_STATUS_MASK, min_length=4)
    return frame.payload[3]


def sbx_master_request(on: bool) -> bytes:
    return build_frame(GLOBAL, bytes([GLOBAL_SBX_MASTER, 0x01, 0x00, 0x01 if on else 0x00, 0x00]))


def output_read_request() -> bytes:
    return build_frame(OUTPUT, bytes([SUB_READ]))


def parse_output(frame: Frame) -> int:
    _require(frame, OUTPUT, SUB_READ, min_length=2)
    return frame.payload[1]


def output_write_request(code: int) -> bytes:
    return build_frame(OUTPUT, bytes([SUB_WRITE, code, 0x00, 0x00, 0x00]))


def filter_read_request() -> bytes:
    return build_frame(DAC_FILTER, bytes([SUB_READ]))


def parse_filter(frame: Frame) -> int:
    _require(frame, DAC_FILTER, SUB_READ, min_length=2)
    return frame.payload[1]


def filter_write_request(code: int) -> bytes:
    return build_frame(DAC_FILTER, bytes([SUB_WRITE, code, 0x00]))


def _require(frame: Frame, command: int, sub: int, min_length: int) -> None:
    if frame.command != command or len(frame.payload) < min_length or frame.payload[0] != sub:
        raise FrameError(
            f"expected command 0x{command:02x} sub 0x{sub:02x}, got "
            f"0x{frame.command:02x} {frame.payload.hex(' ')}"
        )
