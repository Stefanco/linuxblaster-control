import pytest

from linuxblaster_control.protocol.frames import (
    MAX_PAYLOAD,
    Ack,
    Frame,
    FrameError,
    build_frame,
    parse_ack,
    parse_frame,
)


def test_build_frame():
    assert build_frame(0x11, b"\x01\x96\x07") == bytes.fromhex("5a 11 03 01 96 07")


def test_build_frame_without_payload():
    assert build_frame(0x05) == bytes.fromhex("5a 05 00")


def test_build_frame_rejects_long_payload():
    with pytest.raises(FrameError):
        build_frame(0x11, bytes(MAX_PAYLOAD + 1))


def test_parse_frame_from_padded_report():
    report = bytes.fromhex("5a 11 08 01 00 96 07 00 00 80 3f") + bytes(53)
    assert parse_frame(report) == Frame(0x11, bytes.fromhex("01 00 96 07 00 00 80 3f"))


def test_parse_frame_rejects_wrong_magic():
    with pytest.raises(FrameError, match="magic"):
        parse_frame(bytes.fromhex("5b 11 00"))


def test_parse_frame_rejects_length_beyond_report():
    with pytest.raises(FrameError, match="length"):
        parse_frame(bytes.fromhex("5a 11 05 01"))


def test_parse_frame_rejects_too_short():
    with pytest.raises(FrameError, match="short"):
        parse_frame(b"\x5a")


def test_parse_ack_ok():
    # set_filter_fast_linear #8: 5a 02 0a 6c 00 00 04
    ack = parse_ack(parse_frame(bytes.fromhex("5a 02 0a 6c 00 00 04 00 00 00 00 00 00")))
    assert ack == Ack(command=0x6C, status=0x00)
    assert ack.ok


def test_parse_ack_error():
    # sbc_startup-01 #30: 5a 02 0a 39 81
    ack = parse_ack(parse_frame(bytes.fromhex("5a 02 0a 39 81 00 00 00 00 00 00 00 00")))
    assert ack == Ack(command=0x39, status=0x81)
    assert not ack.ok


def test_parse_ack_returns_none_for_other_frames():
    assert parse_ack(Frame(0x11, b"\x01\x00")) is None
