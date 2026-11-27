import pytest

from linuxblaster_control.tools.usbmon import HEADER, UsbPacket, decode


def raw_packet(
    *,
    event=b"S",
    xfer_type=1,
    endpoint=0x04,
    device=3,
    bus=5,
    flag_setup=ord("-"),
    ndesc=0,
    iso_descriptors=b"",
    status=0,
    setup=bytes(8),
    data=b"",
) -> bytes:
    header = HEADER.pack(
        1,                      # id
        event[0],               # type
        xfer_type,              # xfer_type
        endpoint,               # epnum
        device,                 # devnum
        bus,                    # busnum
        flag_setup,              # flag_setup: 0 means setup present
        0,                      # flag_data
        0,                      # ts_sec
        0,                      # ts_usec
        status,                 # status
        len(data),              # length
        len(data),              # len_cap
        setup,                  # setup
        0, 0, 0, ndesc,         # interval, start_frame, xfer_flags, ndesc
    )
    return header + iso_descriptors + data


def test_header_is_64_bytes():
    assert HEADER.size == 64


def test_interrupt_out_submit():
    packet = decode(raw_packet(data=b"\x5a\x06"))
    assert packet == UsbPacket(
        event="S",
        transfer="interrupt",
        endpoint=0x04,
        bus=5,
        device=3,
        status=0,
        setup=None,
        data=b"\x5a\x06",
    )
    assert packet.direction == "OUT"


def test_interrupt_in_complete():
    packet = decode(raw_packet(event=b"C", endpoint=0x84, data=b"\x5a"))
    assert packet.event == "C"
    assert packet.direction == "IN"


def test_control_submit_keeps_setup_bytes():
    setup = bytes([0x21, 0x09, 0x00, 0x02, 0x04, 0x00, 0x40, 0x00])
    packet = decode(raw_packet(xfer_type=2, endpoint=0x00, flag_setup=0, setup=setup))
    assert packet.transfer == "control"
    assert packet.setup == setup


def test_too_short_is_an_error():
    with pytest.raises(ValueError, match="too short"):
        decode(b"\x00" * 10)


def test_iso_packet_skips_descriptors_before_data():
    descriptors = bytes(16)  # one 16-byte iso descriptor
    packet = decode(raw_packet(xfer_type=0, ndesc=1, iso_descriptors=descriptors, data=b"\x5a\x06"))
    assert packet.transfer == "iso"
    assert packet.data == b"\x5a\x06"
