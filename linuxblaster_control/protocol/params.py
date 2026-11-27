"""DSP parameters: read (command 11) and write (command 12).

A parameter is addressed by family + id, written like "96:07".
Values are float32 little-endian; switches use 0.0 / 1.0.
"""

import struct
from dataclasses import dataclass

from linuxblaster_control.protocol.frames import Frame, FrameError, build_frame

READ_PARAM = 0x11
WRITE_PARAM = 0x12
ENTRY_SIZE = 6  # family, id, float32
VALUE = struct.Struct("<f")


@dataclass(frozen=True, order=True)
class Param:
    family: int
    id: int

    def __str__(self) -> str:
        return f"{self.family:02x}:{self.id:02x}"

    @classmethod
    def parse(cls, text: str) -> "Param":
        family, separator, id_ = text.partition(":")
        if not separator:
            raise ValueError(f"expected FAMILY:ID like 96:07, got {text!r}")
        return cls(int(family, 16), int(id_, 16))


def read_request(param: Param) -> bytes:
    # The leading 01 is a count; the official software always reads one at a time.
    return build_frame(READ_PARAM, bytes([0x01, param.family, param.id]))


def write_request(param: Param, value: float) -> bytes:
    return build_frame(WRITE_PARAM, bytes([0x01, param.family, param.id]) + VALUE.pack(value))


def parse_values(frame: Frame) -> dict[Param, float]:
    """Values in a parameter report: the answer to a read, or a change notification.

    Payload: count, 00, then count x (family, id, float32).
    """
    if frame.command != READ_PARAM:
        raise FrameError(f"not a parameter report: command 0x{frame.command:02x}")
    if len(frame.payload) < 2:
        raise FrameError("parameter report too short")
    count = frame.payload[0]
    entries = frame.payload[2:]
    if len(entries) < count * ENTRY_SIZE:
        raise FrameError(f"parameter report says {count} entries but has {len(entries)} bytes")

    values = {}
    for index in range(count):
        entry = entries[index * ENTRY_SIZE : (index + 1) * ENTRY_SIZE]
        (value,) = VALUE.unpack(entry[2:])
        values[Param(entry[0], entry[1])] = value
    return values
