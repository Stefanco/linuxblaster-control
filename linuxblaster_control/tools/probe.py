"""Send reviewed read-only queries to the G6 and print the replies.

Usage (from anywhere):
    python -m linuxblaster_control.tools.probe --all
    python -m linuxblaster_control.tools.probe NAME [NAME ...]

Only entries in the allowlist can be sent, and only if the allowlist file
still has the hash a human reviewed (REVIEWED_ALLOWLIST_SHA256).
"""

import argparse
import hashlib
import sys
from pathlib import Path

from linuxblaster_control.device.hidraw import HidrawDevice, find_control_node
from linuxblaster_control.tools.allowlist import AllowlistError, Query, parse_allowlist, select_queries
from linuxblaster_control.tools.hexfmt import format_report

# Found from this file's location, so it doesn't depend on the current directory.
DEFAULT_ALLOWLIST = Path(__file__).resolve().parents[2] / "docs" / "evidence" / "query_allowlist.txt"

# Set this to the SHA-256 (hex) of the allowlist file after the user reviews it.
# Any later change to the list requires updating this constant in a reviewed commit.
REVIEWED_ALLOWLIST_SHA256 = "7734981758c1c6cfddb424c6aca4c839782d26e414dcb6fcc8380c6c8613a089"


def sha256_of(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def check_reviewed(text: str, expected_sha256: str) -> None:
    """Refuse to continue unless `text` is exactly the allowlist a human reviewed."""
    if not expected_sha256:
        raise AllowlistError("allowlist has not been reviewed yet: REVIEWED_ALLOWLIST_SHA256 is empty")
    actual = sha256_of(text)
    if actual != expected_sha256:
        raise AllowlistError(f"allowlist changed since review: sha256 {actual} != {expected_sha256}")


def collect_replies(device, quiet_time: float = 0.3, max_reports: int = 50) -> list[bytes]:
    """Read reports until none arrives for `quiet_time` seconds."""
    replies = []
    while len(replies) < max_reports:
        report = device.read_report(timeout=quiet_time)
        if report is None:
            break
        replies.append(report)
    return replies


def run_queries(device, queries: list[Query]) -> list[str]:
    """Send each query and return the output lines: the query, then its replies."""
    # Throw away anything the device sent before we started.
    collect_replies(device, quiet_time=0.05)
    lines = []
    for query in queries:
        device.write_report(query.payload)
        lines.append(f"> {query.name}: {format_report(query.payload)}")
        for reply in collect_replies(device):
            lines.append(f"< {format_report(reply)}")
        lines.append("")
    return lines


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Send allow-listed queries to the G6.")
    parser.add_argument("--all", action="store_true", help="send every query in the allowlist")
    parser.add_argument("names", nargs="*", help="queries to send")
    args = parser.parse_args(argv)
    # Make the user say what they want; sending everything is never a default.
    if args.all and args.names:
        parser.error("give query names or --all, not both")
    if not args.all and not args.names:
        parser.error("give query names or --all")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    try:
        # Hash and parse the same bytes, so the reviewed file is the one we send from.
        text = DEFAULT_ALLOWLIST.read_bytes().decode("utf-8")
        print(f"allowlist: {DEFAULT_ALLOWLIST}")
        print(f"sha256: {sha256_of(text)}")
        check_reviewed(text, REVIEWED_ALLOWLIST_SHA256)
        queries = select_queries(parse_allowlist(text), args.names)
    except (OSError, UnicodeDecodeError, AllowlistError) as error:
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
    except OSError as error:
        print(f"Cannot open {node}: {error}", file=sys.stderr)
        return 1

    with device:
        print("\n".join(run_queries(device, queries)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
