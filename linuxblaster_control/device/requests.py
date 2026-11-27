"""Carry out one request on a connected G6 and read back what it changed.

Plain functions over a Session and a DeviceState; the worker decides when to
call them and what to do when they fail. Each adds the state names that
changed to a `changed` set the caller owns.
"""

from linuxblaster_control.device.reads import (
    read_all,
    sbx_or_scout_changed,
    update_dac_filter,
    update_feature,
    update_output,
    update_status,
)
from linuxblaster_control.device.session import Session
from linuxblaster_control.device.state import DeviceState
from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.features import DAC_FILTER, FEATURES, OUTPUT
from linuxblaster_control.protocol.rules import SBX, GlobalStatus

REFRESH = "refresh"  # request key: read everything again
RESELECT_OUTPUT = "reselect_output"  # request key: select the current output again
# Requests that read everything anyway, so they need no extra full read.
FULL_READ_REQUESTS = {REFRESH, OUTPUT.key, RESELECT_OUTPUT}


def perform(session: Session, state: DeviceState, key: str, value: float | None, changed: set[str]) -> None:
    """Send the request for `key`, then read back what it changed."""
    if key == REFRESH:
        read_all(session, state, changed)
    elif key == RESELECT_OUTPUT:
        # Leaving Direct Mode leaves Line/Optical Out silent until the output is
        # selected again (docs/protocol.md, "ALSA mixer"). Away and back fixes it.
        update_output(session, state, changed)
        current = state.output
        if current == commands.OUTPUT_SPEAKERS:
            other = commands.OUTPUT_HEADPHONES
        else:
            other = commands.OUTPUT_SPEAKERS
        session.write(commands.output_write_request(other))
        session.write(commands.output_write_request(current))
        read_all(session, state, changed)
    elif key == SBX:
        session.write(commands.sbx_master_request(value >= 0.5))
        update_status(session, state, changed)
    elif key == OUTPUT.key:
        session.write(commands.output_write_request(int(value)))
        # The device keeps separate settings per output: read everything again.
        read_all(session, state, changed)
    elif key == DAC_FILTER.key:
        session.write(commands.filter_write_request(int(value)))
        update_dac_filter(session, state, changed)
    else:
        session.write_param(FEATURES[key].param, value)
        update_feature(session, state, key, changed)


def read_back(session: Session, state: DeviceState, key: str, changed: set[str]) -> None:
    """After a failed write: read what the device actually has for `key`."""
    if key == SBX:
        update_status(session, state, changed)
    elif key in (OUTPUT.key, RESELECT_OUTPUT):
        update_output(session, state, changed)
    elif key == DAC_FILTER.key:
        update_dac_filter(session, state, changed)
    elif key in FEATURES:
        update_feature(session, state, key, changed)


def needs_full_read(key: str, status_before: GlobalStatus | None, status_after: GlobalStatus | None) -> bool:
    """Whether everything must be read again after the request for `key` ran."""
    if key in FULL_READ_REQUESTS:
        return False  # it read everything already
    # E.g. an effect switch that turned SBX on: the effect values read differently now.
    return sbx_or_scout_changed(status_before, status_after)


def state_keys(key: str) -> set[str]:
    """The state names a request writes."""
    if key == REFRESH:
        return set()
    if key == SBX:
        return {"status"}
    if key == RESELECT_OUTPUT:
        return {OUTPUT.key}
    return {key}
