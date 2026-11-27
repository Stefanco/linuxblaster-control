"""Open the G6 for a command-line tool, with clear messages on failure."""

import sys

from linuxblaster_control.device.hidraw import HidrawDevice, find_control_node


def open_g6() -> HidrawDevice:
    """The opened G6 control node. Exits the program with a message if that fails."""
    node = find_control_node()
    if node is None:
        sys.exit("No Sound BlasterX G6 found.")
    try:
        return HidrawDevice.open(node)
    except PermissionError:
        sys.exit(f"No permission to open {node}. Install the udev rule first.")
    except OSError as error:
        sys.exit(f"Cannot open {node}: {error}")
