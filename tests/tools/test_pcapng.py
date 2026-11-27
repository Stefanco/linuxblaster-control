import struct

import pytest

from linuxblaster_control.tools.pcapng import Packet, PcapngError, parse_packets


def block(block_type: int, body: bytes) -> bytes:
    body += b"\x00" * ((-len(body)) % 4)
    length = 12 + len(body)
    return struct.pack("<II", block_type, length) + body + struct.pack("<I", length)


def section_header() -> bytes:
    # byte-order magic, version 1.0, section length unknown (-1)
    return block(0x0A0D0D0A, struct.pack("<IHHq", 0x1A2B3C4D, 1, 0, -1))


def interface(link_type: int) -> bytes:
    return block(0x00000001, struct.pack("<HHI", link_type, 0, 0))


def enhanced_packet(interface_id: int, data: bytes, timestamp: int = 0) -> bytes:
    header = struct.pack(
        "<IIIII",
        interface_id,
        timestamp >> 32,
        timestamp & 0xFFFFFFFF,
        len(data),
        len(data),
    )
    return block(0x00000006, header + data)


def test_reads_one_packet():
    raw = section_header() + interface(220) + enhanced_packet(0, b"\x01\x02\x03", 7)
    assert parse_packets(raw) == [Packet(link_type=220, timestamp=7, data=b"\x01\x02\x03")]


def test_skips_unknown_blocks():
    statistics_block = block(0x00000005, b"\x00" * 12)
    raw = section_header() + interface(220) + statistics_block + enhanced_packet(0, b"\xaa")
    assert [p.data for p in parse_packets(raw)] == [b"\xaa"]


def test_unknown_interface_is_an_error():
    raw = section_header() + enhanced_packet(0, b"\xaa")
    with pytest.raises(PcapngError, match="unknown interface"):
        parse_packets(raw)


def test_bad_byte_order_magic_is_an_error():
    raw = block(0x0A0D0D0A, struct.pack("<IHHq", 0x12345678, 1, 0, -1))
    with pytest.raises(PcapngError, match="byte-order"):
        parse_packets(raw)


def test_truncated_file_is_an_error():
    raw = section_header() + interface(220) + enhanced_packet(0, b"\xaa")
    with pytest.raises(PcapngError):
        parse_packets(raw[:-3])


def test_big_endian_section():
    def be_block(block_type: int, body: bytes) -> bytes:
        body += b"\x00" * ((-len(body)) % 4)
        length = 12 + len(body)
        return struct.pack(">II", block_type, length) + body + struct.pack(">I", length)

    raw = (
        be_block(0x0A0D0D0A, struct.pack(">IHHq", 0x1A2B3C4D, 1, 0, -1))
        + be_block(1, struct.pack(">HHI", 220, 0, 0))
        + be_block(6, struct.pack(">IIIII", 0, 0, 0, 1, 1) + b"\x55")
    )
    assert parse_packets(raw) == [Packet(link_type=220, timestamp=0, data=b"\x55")]


def test_short_interface_block_is_an_error():
    empty_interface = block(0x00000001, b"")  # padding can't make it 2+ bytes
    with pytest.raises(PcapngError, match="truncated interface description block"):
        parse_packets(section_header() + empty_interface)


def test_each_section_has_its_own_interface_table():
    raw = (
        section_header() + interface(220) + enhanced_packet(0, b"\x01")
        + section_header() + interface(1) + enhanced_packet(0, b"\x02")
    )
    assert [p.link_type for p in parse_packets(raw)] == [220, 1]


def test_packet_longer_than_its_block_is_an_error():
    # Claims 10 captured bytes but the block only holds 1.
    header = struct.pack("<IIIII", 0, 0, 0, 10, 10)
    raw = section_header() + interface(220) + block(0x00000006, header + b"\x01")
    with pytest.raises(PcapngError, match="truncated packet data"):
        parse_packets(raw)
