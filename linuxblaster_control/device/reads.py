"""Read the G6's state into a DeviceState.

The `update_*` helpers read one thing and store it in a DeviceState. Each
first applies the notifications that arrived before the answer: they are
older than the answer, so applying them afterwards could undo a fresh value.
They add what changed to a `changed` set the caller owns, so the caller
still learns about every change when a later read fails.
"""

from linuxblaster_control.device.session import Session
from linuxblaster_control.device.state import DeviceState
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import GlobalStatus, decode_status_mask


def read_all(session: Session, state: DeviceState, changed: set[str]) -> None:
    """Read output, DAC filter, status and every feature, adding what changed to `changed`."""
    update_output(session, state, changed)
    update_dac_filter(session, state, changed)
    update_status(session, state, changed)
    status_read = state.status
    read_features(session, state, changed)
    # SBX or Scout switched while the features were read (e.g. a button
    # press): the features read before the switch show the old mode.
    # Read them all once more, but only once, so a device that keeps
    # switching can't keep the worker reading.
    if sbx_or_scout_changed(status_read, state.status):
        read_features(session, state, changed)


def read_features(session: Session, state: DeviceState, changed: set[str]) -> None:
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


def sbx_or_scout_changed(before: GlobalStatus | None, after: GlobalStatus | None) -> bool:
    """Whether reads of the effect values now mean something else (see DeviceState.values)."""
    if before is None or after is None:
        return False
    return before.sbx != after.sbx or before.scout != after.scout
