"""G6 HID frames.

Verified on our device (docs/protocol.md, "Live probe 2026-11-27"):
    5a CMD LEN PAYLOAD[LEN], zero-padded to 64 bytes.
Writes are answered with an ack frame: 5a 02 LEN CMD STATUS ...
"""

from dataclasses import dataclass

MAGIC = 0x5A
HEADER_SIZE = 3  # magic, command, length
REPORT_SIZE = 64
MAX_PAYLOAD = REPORT_SIZE - HEADER_SIZE

ACK_COMMAND = 0x02
ACK_STATUS_OK = 0x00


class FrameError(ValueError):
    """Bytes that are not a valid G6 frame."""


@dataclass(frozen=True)
class Frame:
    command: int
    payload: bytes


@dataclass(frozen=True)
class Ack:
    command: int  # the command this ack answers
    status: int

    @property
    def ok(self) -> bool:
        return self.status == ACK_STATUS_OK


def build_frame(command: int, payload: bytes = b"") -> bytes:
    """Frame bytes without the zero padding (the hidraw layer pads)."""
    if len(payload) > MAX_PAYLOAD:
        raise FrameError(f"payload is {len(payload)} bytes, max {MAX_PAYLOAD}")
    return bytes([MAGIC, command, len(payload)]) + payload


def parse_frame(report: bytes) -> Frame:
    if len(report) < HEADER_SIZE:
        raise FrameError(f"report too short: {len(report)} bytes")
    if report[0] != MAGIC:
        raise FrameError(f"bad magic byte 0x{report[0]:02x}")
    length = report[2]
    if HEADER_SIZE + length > len(report):
        raise FrameError(f"length {length} goes beyond the {len(report)}-byte report")
    return Frame(report[1], report[HEADER_SIZE : HEADER_SIZE + length])


def parse_ack(frame: Frame) -> Ack | None:
    """The ack in `frame`, or None if it is not an ack."""
    if frame.command != ACK_COMMAND or len(frame.payload) < 2:
        return None
    return Ack(command=frame.payload[0], status=frame.payload[1])
