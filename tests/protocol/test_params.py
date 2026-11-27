import pytest

from linuxblaster_control.protocol.frames import Frame, FrameError, parse_frame
from linuxblaster_control.protocol.params import Param, parse_values, read_request, write_request

CRYSTALIZER = Param(0x96, 0x07)


def test_param_text_round_trip():
    assert str(CRYSTALIZER) == "96:07"
    assert Param.parse("96:07") == CRYSTALIZER


def test_param_parse_rejects_bad_text():
    with pytest.raises(ValueError):
        Param.parse("9607")


def test_read_request_matches_capture():
    # sbc_startup-01 #406
    assert read_request(CRYSTALIZER) == bytes.fromhex("5a 11 03 01 96 07")


def test_write_request_matches_capture():
    # set_crystalizer_on #6: 5a 12 07 01 96 07 00 00 80 3f
    assert write_request(CRYSTALIZER, 1.0) == bytes.fromhex("5a 12 07 01 96 07 00 00 80 3f")


def test_parse_single_value():
    frame = parse_frame(bytes.fromhex("5a 11 08 01 00 96 07 00 00 80 3f"))
    assert parse_values(frame) == {CRYSTALIZER: 1.0}


def test_zero_value_is_padding():
    # live probe: 5a 11 08 01 00 96 09 (value bytes are zero padding)
    frame = parse_frame(bytes.fromhex("5a 11 08 01 00 96 09") + bytes(57))
    assert parse_values(frame) == {Param(0x96, 0x09): 0.0}


def test_parse_batch():
    payload = bytes.fromhex("02 00 96 07 00 00 80 3f 95 04 00 00 00 00")
    assert parse_values(Frame(0x11, payload)) == {CRYSTALIZER: 1.0, Param(0x95, 0x04): 0.0}


def test_parse_values_rejects_other_commands():
    with pytest.raises(FrameError):
        parse_values(Frame(0x12, bytes(8)))


def test_parse_values_rejects_missing_entries():
    with pytest.raises(FrameError):
        parse_values(Frame(0x11, bytes.fromhex("02 00 96 07 00 00 80 3f")))
