import pytest

from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.frames import FrameError, parse_frame


def frame(text):
    return parse_frame(bytes.fromhex(text))


def test_ping():
    assert commands.ping_request() == bytes.fromhex("5a 06 01 01")
    assert commands.is_ping_reply(frame("5a 06 01 01"))
    assert not commands.is_ping_reply(frame("5a 06 01 02"))


def test_status_mask():
    assert commands.status_mask_request() == bytes.fromhex("5a 26 03 08 ff ff")
    assert commands.parse_status_mask(frame("5a 26 0b 08 ff ff 06 00 00 00 00 00 00 00")) == 0x06


def test_sbx_master():
    # set_sbx_on #6 / set_sbx_off #6
    assert commands.sbx_master_request(True) == bytes.fromhex("5a 26 05 07 01 00 01 00")
    assert commands.sbx_master_request(False) == bytes.fromhex("5a 26 05 07 01 00 00 00")


def test_output():
    assert commands.output_read_request() == bytes.fromhex("5a 2c 01 01")
    assert commands.parse_output(frame("5a 2c 05 01 02 00 00 00")) == commands.OUTPUT_SPEAKERS
    # set_output_speakers #6
    assert commands.output_write_request(0x02) == bytes.fromhex("5a 2c 05 00 02 00 00 00")


def test_dac_filter():
    assert commands.filter_read_request() == bytes.fromhex("5a 6c 01 01")
    assert commands.parse_filter(frame("5a 6c 03 01 01 00")) == 0x01
    # set_filter_fast_linear #6: 5a 6c 03 00 04 (+ zero padding)
    assert commands.filter_write_request(0x04) == bytes.fromhex("5a 6c 03 00 04 00")


@pytest.mark.parametrize(
    "parser, text",
    [
        (commands.parse_status_mask, "5a 26 03 07 01 00"),
        (commands.parse_output, "5a 2c 02 02 00"),
        (commands.parse_filter, "5a 6c 02 02 05"),
        (commands.parse_output, "5a 6c 03 01 01 00"),
    ],
)
def test_parsers_reject_other_frames(parser, text):
    with pytest.raises(FrameError):
        parser(frame(text))
