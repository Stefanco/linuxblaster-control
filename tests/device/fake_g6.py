"""A simulated G6 for tests. Behaves like the real device for the commands we use.

Answers and notifications are queued; `fd` becomes readable when something
is waiting, so code that polls the device works unchanged.
"""

import errno
import os
import select

from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.features import FEATURES, Kind
from linuxblaster_control.protocol.frames import ACK_COMMAND, build_frame, parse_frame
from linuxblaster_control.protocol.params import READ_PARAM, VALUE, WRITE_PARAM, Param

ACK_REJECTED = 0x81
SBX_BIT = 0x01
SCOUT_BIT = 0x02
# Switching an SBX effect on also switches SBX on (docs/protocol.md).
SBX_EFFECT_SWITCHES = {f.param for f in FEATURES.values() if f.kind is Kind.SWITCH and f.group == "sbx"}
# The real device follows a button press or output switch with batched `11`
# reports of many values; a few are enough here.
BATCH_PARAMS = [FEATURES[key].param for key in ("crystalizer", "eq", "noise_reduction")]


class FakeG6:
    def __init__(self):
        self.params: dict[Param, float] = {feature.param: 0.0 for feature in FEATURES.values()}
        self.mask = 0x04  # noise reduction on, as on the real device
        self.output = commands.OUTPUT_SPEAKERS
        self.filter = 0x01
        self.reject_writes = False
        self.notify_before_ack = False  # True: a param write's value report comes before the ack
        self.silent = False  # True: accept requests but never answer
        # A param: Scout is pressed (once) just before the device answers a read of it.
        self.press_scout_on_read: Param | None = None
        self.unplugged = False
        self.written: list[bytes] = []
        self._queue: list[bytes] = []
        self._read_fd, self._write_fd = os.pipe()
        self.closed = False

    # --- the device interface (same as HidrawDevice) -----------------------

    @property
    def fd(self) -> int:
        return self._read_fd

    def write_report(self, payload: bytes) -> None:
        if self.unplugged:
            raise OSError(errno.ENODEV, "unplugged")
        self.written.append(payload)
        if not self.silent:
            for reply in self._respond(parse_frame(payload)):
                self._push(reply)

    def read_report(self, timeout: float) -> bytes | None:
        if self.unplugged:
            raise OSError(errno.ENODEV, "unplugged")
        poller = select.poll()
        poller.register(self._read_fd, select.POLLIN)
        if not poller.poll(timeout * 1000):
            return None
        os.read(self._read_fd, 1)
        return self._queue.pop(0).ljust(64, b"\x00")

    def close(self) -> None:
        if not self.closed:
            os.close(self._read_fd)
            os.close(self._write_fd)
            self.closed = True

    # --- things a user does on the hardware --------------------------------

    def press_scout(self) -> None:
        if self.mask & SCOUT_BIT:
            self.mask &= ~SCOUT_BIT
        else:
            self.mask = (self.mask | SCOUT_BIT) & ~SBX_BIT  # Scout and SBX exclude each other
        self._push(self._mask_report())
        self._push(self._value_report(*BATCH_PARAMS))

    def switch_output_on_device(self, code: int) -> None:
        self.output = code
        self._push(self._output_report())
        self._push(self._value_report(*BATCH_PARAMS))

    def report_values(self, *params: Param) -> None:
        """Send a value report on its own, as when other software changes a value."""
        self._push(self._value_report(*params))

    def unplug(self) -> None:
        self.unplugged = True
        os.write(self._write_fd, b"x")  # wake anyone polling, like a hang-up

    # --- answers ------------------------------------------------------------

    def _respond(self, frame) -> list[bytes]:
        command, payload = frame.command, frame.payload
        if command == commands.PING:
            return [build_frame(commands.PING, payload)]
        if command == READ_PARAM:
            param = Param(payload[1], payload[2])
            if param == self.press_scout_on_read:
                self.press_scout_on_read = None
                self.press_scout()  # its reports arrive before the answer
            return [self._value_report(param)]
        if command == WRITE_PARAM:
            return self._write_param(Param(payload[1], payload[2]), VALUE.unpack(payload[3:7])[0])
        if command == commands.GLOBAL and payload[0] == commands.GLOBAL_STATUS_MASK:
            return [self._mask_report()]
        if command == commands.GLOBAL and payload[0] == commands.GLOBAL_SBX_MASTER:
            if payload[3] == 0x01:
                self._switch_sbx_on()
            else:
                self.mask &= ~SBX_BIT
            return [self._ack(command), self._mask_report()]
        if command == commands.OUTPUT and payload[0] == commands.SUB_READ:
            return [self._output_report()]
        if command == commands.OUTPUT and payload[0] == commands.SUB_WRITE:
            self.output = payload[1]
            return [self._ack(command), self._output_report()]
        if command == commands.DAC_FILTER and payload[0] == commands.SUB_READ:
            return [build_frame(commands.DAC_FILTER, bytes([commands.SUB_READ, self.filter, 0x00]))]
        if command == commands.DAC_FILTER and payload[0] == commands.SUB_WRITE:
            self.filter = payload[1]
            return [self._ack(command)]
        return [self._ack(command, ACK_REJECTED)]

    def _write_param(self, param: Param, value: float) -> list[bytes]:
        if self.reject_writes:
            return [self._ack(WRITE_PARAM, ACK_REJECTED)]
        self.params[param] = value
        notifications = [self._value_report(param)]
        if param in SBX_EFFECT_SWITCHES and value == 1.0 and not self.mask & SBX_BIT:
            self._switch_sbx_on()
            notifications.append(self._mask_report())
        if self.notify_before_ack:
            return notifications + [self._ack(WRITE_PARAM)]
        return [self._ack(WRITE_PARAM)] + notifications

    def _switch_sbx_on(self) -> None:
        self.mask = (self.mask | SBX_BIT) & ~SCOUT_BIT  # Scout and SBX exclude each other

    def _value_report(self, *params: Param) -> bytes:
        """A `11` report: count, 00, then (family, id, float32) per value."""
        payload = bytes([len(params), 0x00])
        for param in params:
            payload += bytes([param.family, param.id]) + VALUE.pack(self.params.get(param, 0.0))
        return build_frame(READ_PARAM, payload)

    def _mask_report(self) -> bytes:
        return build_frame(commands.GLOBAL, bytes([commands.GLOBAL_STATUS_MASK, 0xFF, 0xFF, self.mask]) + bytes(7))

    def _output_report(self) -> bytes:
        return build_frame(commands.OUTPUT, bytes([commands.SUB_READ, self.output, 0x00, 0x00, 0x00]))

    def _ack(self, command: int, status: int = 0x00) -> bytes:
        return build_frame(ACK_COMMAND, bytes([command, status]) + bytes(8))

    def _push(self, report: bytes) -> None:
        self._queue.append(report)
        os.write(self._write_fd, b"x")
