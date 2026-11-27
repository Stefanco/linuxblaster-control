"""Decode Linux usbmon packets (pcap link type 220).

Each packet starts with the kernel's 64-byte `struct usbmon_packet`
header, followed by the captured data.
"""

import struct
from dataclasses import dataclass

LINKTYPE_USB_LINUX_MMAPPED = 220

# The usbmon header uses the capturing host's byte order. These captures come
# from an x86 (little-endian) host, hence "<".
# id, type, xfer_type, epnum, devnum, busnum, flag_setup, flag_data,
# ts_sec, ts_usec, status, length, len_cap, setup,
# interval, start_frame, xfer_flags, ndesc
HEADER = struct.Struct("<QBBBBHbbqiiII8siiII")

ISO_DESCRIPTOR_SIZE = 16
ISO_TRANSFER = 0

TRANSFER_TYPES = {0: "iso", 1: "interrupt", 2: "control", 3: "bulk"}


@dataclass(frozen=True)
class UsbPacket:
    event: str  # "S" submit, "C" complete, "E" error
    transfer: str  # "iso", "interrupt", "control", "bulk"
    endpoint: int  # including the direction bit, e.g. 0x84
    bus: int
    device: int
    status: int
    setup: bytes | None  # 8 setup bytes for control submits, else None
    data: bytes

    @property
    def direction(self) -> str:
        return "IN" if self.endpoint & 0x80 else "OUT"


def decode(raw: bytes) -> UsbPacket:
    if len(raw) < HEADER.size:
        raise ValueError(f"usbmon packet too short: {len(raw)} bytes")

    (
        _id, event, xfer_type, endpoint, device, bus,
        flag_setup, _flag_data, _ts_sec, _ts_usec, status,
        _length, captured_length, setup,
        _interval, _start_frame, _xfer_flags, ndesc,
    ) = HEADER.unpack_from(raw, 0)

    # Iso transfers store `ndesc` descriptors between the header and the
    # data, so the data starts after them. Other transfers have none.
    data_start = HEADER.size
    if xfer_type == ISO_TRANSFER:
        data_start += ISO_DESCRIPTOR_SIZE * ndesc

    return UsbPacket(
        event=chr(event),
        transfer=TRANSFER_TYPES.get(xfer_type, f"type{xfer_type}"),
        endpoint=endpoint,
        bus=bus,
        device=device,
        status=status,
        # usbmon sets flag_setup to 0 when the setup bytes are valid
        setup=setup if flag_setup == 0 else None,
        data=raw[data_start : data_start + captured_length],
    )
