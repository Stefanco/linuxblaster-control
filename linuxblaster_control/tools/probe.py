"""Send reviewed read-only queries to the G6 and print the replies.

Usage (from the repository root):
    python -m linuxblaster_control.tools.probe [--allowlist FILE] [NAME ...]

Only entries in the allowlist can be sent. The allowlist must contain
read-only queries only; it is reviewed by a human before use.
"""

import argparse
import sys
from pathlib import Path

from linuxblaster_control.device.hidraw import HidrawDevice, find_control_node
from linuxblaster_control.tools.allowlist import AllowlistError, load_allowlist, select_queries
from linuxblaster_control.tools.hexfmt import format_report

DEFAULT_ALLOWLIST = Path("docs/evidence/query_allowlist.txt")


def collect_replies(device, quiet_time: float = 0.3, max_reports: int = 50) -> list[bytes]:
    """Read reports until none arrives for `quiet_time` seconds."""
    replies = []
    while len(replies) < max_reports:
        report = device.read_report(timeout=quiet_time)
        if report is None:
            break
        replies.append(report)
    return replies


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Send allow-listed queries to the G6.")
    parser.add_argument("--allowlist", type=Path, default=DEFAULT_ALLOWLIST)
    parser.add_argument("names", nargs="*", help="queries to send (default: all)")
    args = parser.parse_args(argv)

    try:
        queries = select_queries(load_allowlist(args.allowlist), args.names)
    except (OSError, AllowlistError) as error:
        print(f"allowlist: {error}", file=sys.stderr)
        return 1

    node = find_control_node()
    if node is None:
        print("No Sound BlasterX G6 found.", file=sys.stderr)
        return 1

    try:
        device = HidrawDevice.open(node)
    except PermissionError:
        print(f"No permission to open {node}. Install the udev rule first.", file=sys.stderr)
        return 1

    with device:
        # Throw away anything the device sent before we started.
        collect_replies(device, quiet_time=0.05)
        for query in queries:
            device.write_report(query.payload)
            print(f"> {query.name}: {format_report(query.payload)}")
            for reply in collect_replies(device):
                print(f"< {format_report(reply)}")
            print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
