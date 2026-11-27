"""Open the G6 and check that it answers. Reading its state is in reads.py."""

import time
from collections.abc import Callable
from dataclasses import dataclass

from linuxblaster_control.device.hidraw import HidrawDevice, find_control_node
from linuxblaster_control.device.session import DeviceError, Session
from linuxblaster_control.device.state import Connection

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
    should_stop: Callable[[], bool] = lambda: False,
) -> Connected | Connection:
    """Open the device and check that it answers a ping.

    Returns Connected, or the reason it failed. A silent device is closed and
    opened again between attempts, because a re-enumeration leaves the old
    file descriptor dead. Never resets the USB device. Gives up early (as
    NOT_ANSWERING) when `should_stop()` turns true between attempts.
    """
    for attempt in range(PING_ATTEMPTS):
        if attempt > 0:
            if should_stop():
                break  # each attempt can take a full ping timeout; don't hold up stop()
            time.sleep(retry_delay)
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
        except Exception:
            device.close()  # a bug must not leak the open device
            raise
    return Connection.NOT_ANSWERING
