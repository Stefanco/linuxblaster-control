from linuxblaster_control.tools.read_captures import format_packet, summarise_devices
from linuxblaster_control.tools.usbmon import UsbPacket


def packet(**changes) -> UsbPacket:
    fields = dict(
        event="S",
        transfer="interrupt",
        endpoint=0x04,
        bus=5,
        device=3,
        status=0,
        setup=None,
        data=b"\x5a\x06" + bytes(62),
    )
    fields.update(changes)
    return UsbPacket(**fields)


def test_format_interrupt_packet():
    line = format_packet(12, packet())
    assert line == "   12 S OUT interrupt 5:3 ep=0x04 len=64: 5a 06 (+62 zeros)"


def test_format_control_packet_shows_setup():
    setup = bytes([0x21, 0x09, 0x00, 0x02, 0x04, 0x00, 0x40, 0x00])
    line = format_packet(1, packet(transfer="control", endpoint=0x00, setup=setup, data=b""))
    assert line == "    1 S OUT control   5:3 ep=0x00 setup=21 09 00 02 04 00 40 00 len=0: (empty)"


def test_summarise_devices_counts_packets_per_device():
    packets = [packet(), packet(), packet(device=7, endpoint=0x81)]
    assert summarise_devices(packets) == ["5:3  2 packets  endpoints 0x04", "5:7  1 packets  endpoints 0x81"]
