"""Minimal pcapng reader.

Only reads what we need for USB captures: Section Header, Interface
Description and Enhanced Packet blocks. Every other block is skipped.
"""

import struct
from dataclasses import dataclass
from pathlib import Path

SECTION_HEADER_BYTES = b"\x0a\x0d\x0d\x0a"
INTERFACE_DESCRIPTION = 0x00000001
ENHANCED_PACKET = 0x00000006
BYTE_ORDER_MAGIC = 0x1A2B3C4D


class PcapngError(Exception):
    """The data is not a pcapng file this reader understands."""


@dataclass(frozen=True)
class Packet:
    link_type: int
    timestamp: int  # raw units from the file; only used for ordering
    data: bytes


def read_packets(path: Path) -> list[Packet]:
    return parse_packets(Path(path).read_bytes())


def parse_packets(raw: bytes) -> list[Packet]:
    packets: list[Packet] = []
    link_types: list[int] = []
    endian = "<"
    offset = 0

    while offset < len(raw):
        if offset + 12 > len(raw):
            raise PcapngError(f"truncated block header at offset {offset}")

        # The section header's type reads the same in both byte orders,
        # and its body tells us the byte order for the whole section.
        if raw[offset : offset + 4] == SECTION_HEADER_BYTES:
            endian = _section_byte_order(raw, offset)
            link_types = []  # interface ids start again in each section

        block_type, block_length = struct.unpack_from(endian + "II", raw, offset)
        if block_length < 12 or block_length % 4 or offset + block_length > len(raw):
            raise PcapngError(f"bad block length {block_length} at offset {offset}")

        body = raw[offset + 8 : offset + block_length - 4]
        if block_type == INTERFACE_DESCRIPTION:
            if len(body) < 2:
                raise PcapngError("truncated interface description block")
            (link_type,) = struct.unpack_from(endian + "H", body, 0)
            link_types.append(link_type)
        elif block_type == ENHANCED_PACKET:
            packets.append(_enhanced_packet(body, endian, link_types))

        offset += block_length

    return packets


def _section_byte_order(raw: bytes, offset: int) -> str:
    magic = raw[offset + 8 : offset + 12]
    if magic == struct.pack("<I", BYTE_ORDER_MAGIC):
        return "<"
    if magic == struct.pack(">I", BYTE_ORDER_MAGIC):
        return ">"
    raise PcapngError(f"unknown byte-order magic at offset {offset}")


def _enhanced_packet(body: bytes, endian: str, link_types: list[int]) -> Packet:
    if len(body) < 20:
        raise PcapngError("truncated enhanced packet block")
    interface_id, ts_high, ts_low, captured_length, _original_length = struct.unpack_from(
        endian + "IIIII", body, 0
    )
    if interface_id >= len(link_types):
        raise PcapngError(f"packet refers to unknown interface {interface_id}")
    data = body[20 : 20 + captured_length]
    if len(data) != captured_length:
        raise PcapngError("truncated packet data")
    return Packet(link_types[interface_id], (ts_high << 32) | ts_low, data)
