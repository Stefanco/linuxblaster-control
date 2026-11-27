"""Open the G6 and read its full state."""

import time
from collections.abc import Callable
from dataclasses import dataclass

from linuxblaster_control.device.hidraw import HidrawDevice, find_control_node
from linuxblaster_control.device.session import DeviceError, Session
from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import decode_status_mask

PING_ATTEMPTS = 3
PING_RETRY_DELAY = 0.3  # seconds


class NotFound(Exception):
    """No G6 control interface is present."""


@dataclass
class Connected:
    device: object  # HidrawDevice, or a fake in tests
    session: Session


def open_control_device() -> HidrawDevice:
    node = find_control_node()
    if node is None:
        raise NotFound()
    return HidrawDevice.open(node)


def connect(
    open_device: Callable[[], object] = open_control_device,
    timeout: float = 2.0,
    retry_delay: float = PING_RETRY_DELAY,
) -> Connected | Connection:
    """Open the device and check that it answers a ping.

    Returns Connected, or the reason it failed. A silent device is closed and
    opened again between attempts, because a re-enumeration leaves the old
    file descriptor dead. Never resets the USB device.
    """
    for attempt in range(PING_ATTEMPTS):
        try:
            device = open_device()
        except NotFound:
            return Connection.NOT_FOUND
        except PermissionError:
            return Connection.NO_PERMISSION
        except OSError:
            return Connection.NOT_FOUND
        session = Session(device, timeout=timeout)
        try:
            session.ping()
            return Connected(device, session)
        except (DeviceError, OSError):
            device.close()
            if attempt + 1 < PING_ATTEMPTS:
                time.sleep(retry_delay)
    return Connection.NOT_ANSWERING


def read_all(session: Session, state: DeviceState) -> set[str]:
    """Read output, DAC filter, status and every feature. Returns what changed."""
    changed = state.set_output(session.read_output())
    changed |= state.set_dac_filter(session.read_filter())
    changed |= state.set_status(decode_status_mask(session.read_status_mask()))
    for feature in FEATURES.values():
        changed |= state.set_value(feature.key, session.read_param(feature.param))
    return changed
