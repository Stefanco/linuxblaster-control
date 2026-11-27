"""Open the G6 and read its state.

The `update_*` helpers read one thing and store it in a DeviceState. Each
first applies the notifications that arrived before the answer: they are
older than the answer, so applying them afterwards could undo a fresh value.
They add what changed to a `changed` set the caller owns, so the caller
still learns about every change when a later read fails.
"""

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
        except Exception:
            device.close()  # a bug must not leak the open device
            raise
    return Connection.NOT_ANSWERING


def read_all(session: Session, state: DeviceState, changed: set[str]) -> None:
    """Read output, DAC filter, status and every feature, adding what changed to `changed`."""
    update_output(session, state, changed)
    update_dac_filter(session, state, changed)
    update_status(session, state, changed)
    for key in FEATURES:
        update_feature(session, state, key, changed)


def update_output(session: Session, state: DeviceState, changed: set[str]) -> None:
    code = session.read_output()
    apply_notifications(session, state, changed)
    changed |= state.set_output(code)


def update_dac_filter(session: Session, state: DeviceState, changed: set[str]) -> None:
    code = session.read_filter()
    apply_notifications(session, state, changed)
    changed |= state.set_dac_filter(code)


def update_status(session: Session, state: DeviceState, changed: set[str]) -> None:
    status = decode_status_mask(session.read_status_mask())
    apply_notifications(session, state, changed)
    changed |= state.set_status(status)


def update_feature(session: Session, state: DeviceState, key: str, changed: set[str]) -> None:
    value = session.read_param(FEATURES[key].param)
    apply_notifications(session, state, changed)
    changed |= state.set_value(key, value)


def apply_notifications(session: Session, state: DeviceState, changed: set[str]) -> None:
    """Apply the frames the device sent on its own, in the order they arrived."""
    for frame in session.take_notifications():
        changed |= state.apply(frame)
