"""What the app knows about the device. Pure: updated from values and frames, no I/O."""

from dataclasses import dataclass, field, replace
from enum import Enum

from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.features import FEATURES_BY_PARAM
from linuxblaster_control.protocol.frames import Frame, FrameError
from linuxblaster_control.protocol.params import READ_PARAM, parse_values
from linuxblaster_control.protocol.rules import GlobalStatus, decode_status_mask


class Connection(Enum):
    NOT_FOUND = "not found"
    NO_PERMISSION = "no permission"
    NOT_ANSWERING = "not answering"
    CONNECTED = "connected"


@dataclass
class DeviceState:
    connection: Connection = Connection.NOT_FOUND
    # Feature key -> value: what reads currently show. While SBX is off,
    # effect switches read 0; while Scout is on, reads show the Scout preset.
    # Use rules.user_values_readable(status) to tell.
    values: dict[str, float] = field(default_factory=dict)
    status: GlobalStatus | None = None
    output: int | None = None
    dac_filter: int | None = None

    def copy(self) -> "DeviceState":
        return replace(self, values=dict(self.values))

    # --- setters: each returns the names that changed ----------------------

    def set_value(self, key: str, value: float) -> set[str]:
        if self.values.get(key) == value:
            return set()
        self.values[key] = value
        return {key}

    def set_status(self, status: GlobalStatus) -> set[str]:
        return self._set("status", status)

    def set_output(self, code: int) -> set[str]:
        return self._set("output", code)

    def set_dac_filter(self, code: int) -> set[str]:
        return self._set("dac_filter", code)

    # --- frames the device sent --------------------------------------------

    def apply(self, frame: Frame) -> set[str]:
        """Update from a frame the device sent. Returns the names that changed."""
        try:
            if frame.command == READ_PARAM:
                return self._apply_values(parse_values(frame))
            if _is(frame, commands.GLOBAL, commands.GLOBAL_STATUS_MASK):
                return self.set_status(decode_status_mask(commands.parse_status_mask(frame)))
            if _is(frame, commands.OUTPUT, commands.SUB_READ):
                return self.set_output(commands.parse_output(frame))
            if _is(frame, commands.DAC_FILTER, commands.SUB_READ):
                return self.set_dac_filter(commands.parse_filter(frame))
        except FrameError:
            # A damaged report: ignore it. The next full read corrects the state.
            return set()
        return set()

    def _apply_values(self, values) -> set[str]:
        changed: set[str] = set()
        for param, value in values.items():
            feature = FEATURES_BY_PARAM.get(param)
            if feature is not None:  # the device also reports parameters the app doesn't use
                changed |= self.set_value(feature.key, value)
        return changed

    def _set(self, name: str, value) -> set[str]:
        if getattr(self, name) == value:
            return set()
        setattr(self, name, value)
        return {name}


def _is(frame: Frame, command: int, sub: int) -> bool:
    return frame.command == command and frame.payload[:1] == bytes([sub])
