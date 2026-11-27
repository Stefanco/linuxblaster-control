"""Print USB packets from usbmon pcapng captures.

Usage:
    python -m linuxblaster_control.tools.read_captures [--device BUS:DEV] FILE...

Captures are read as data only. Nothing in them is executed.
"""

import argparse
import sys
from collections import defaultdict
from pathlib import Path

from linuxblaster_control.tools.hexfmt import format_report
from linuxblaster_control.tools.pcapng import PcapngError, read_packets
from linuxblaster_control.tools.usbmon import LINKTYPE_USB_LINUX_MMAPPED, UsbPacket, decode


def format_packet(index: int, packet: UsbPacket) -> str:
    setup = f"setup={packet.setup.hex(' ')} " if packet.setup is not None else ""
    return (
        f"{index:5d} {packet.event} {packet.direction:3} {packet.transfer:9} "
        f"{packet.bus}:{packet.device} ep=0x{packet.endpoint:02x} "
        f"{setup}len={len(packet.data)}: {format_report(packet.data)}"
    )


def summarise_devices(packets: list[UsbPacket]) -> list[str]:
    counts: dict[tuple[int, int], int] = defaultdict(int)
    endpoints: dict[tuple[int, int], set[int]] = defaultdict(set)
    for packet in packets:
        key = (packet.bus, packet.device)
        counts[key] += 1
        endpoints[key].add(packet.endpoint)
    lines = []
    for key in sorted(counts):
        endpoint_list = " ".join(f"0x{e:02x}" for e in sorted(endpoints[key]))
        lines.append(f"{key[0]}:{key[1]}  {counts[key]} packets  endpoints {endpoint_list}")
    return lines


def load_usb_packets(path: Path) -> list[UsbPacket]:
    return [
        decode(packet.data)
        for packet in read_packets(path)
        if packet.link_type == LINKTYPE_USB_LINUX_MMAPPED
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print USB packets from usbmon captures.")
    parser.add_argument("--device", help="only show this device, as BUS:DEV (e.g. 3:5)")
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args(argv)

    for path in args.files:
        try:
            packets = load_usb_packets(path)
        except (OSError, PcapngError, ValueError) as error:
            print(f"{path}: {error}", file=sys.stderr)
            return 1

        print(f"== {path.name}")
        print("devices:")
        for line in summarise_devices(packets):
            print(f"  {line}")
        print("packets with data or setup:")
        for index, packet in enumerate(packets):
            if args.device and f"{packet.bus}:{packet.device}" != args.device:
                continue
            if packet.data or packet.setup is not None:
                print(format_packet(index, packet))
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
