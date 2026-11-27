"""A simulated G6 for tests. Behaves like the real device for the commands we use.

Answers and notifications are queued; `fd` becomes readable when something
is waiting, so code that polls the device works unchanged.
"""

import errno
import os
import select

from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.frames import ACK_COMMAND, build_frame, parse_frame
from linuxblaster_control.protocol.params import READ_PARAM, VALUE, WRITE_PARAM, Param

ACK_REJECTED = 0x81


class FakeG6:
    def __init__(self):
        self.params: dict[Param, float] = {feature.param: 0.0 for feature in FEATURES.values()}
        self.mask = 0x04  # noise reduction on, as on the real device
        self.output = commands.OUTPUT_SPEAKERS
        self.filter = 0x01
        self.reject_writes = False
        self.silent = False  # True: accept requests but never answer
        self.unplugged = False
        self.written: list[bytes] = []
        self._queue: list[bytes] = []
        self._read_fd, self._write_fd = os.pipe()
        self._closed = False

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
        if not self._closed:
            os.close(self._read_fd)
            os.close(self._write_fd)
            self._closed = True

    # --- things a user does on the hardware --------------------------------

    def press_scout(self) -> None:
        self.mask ^= 0x02
        self._push(self._mask_report())

    def switch_output_on_device(self, code: int) -> None:
        self.output = code
        self._push(self._output_report())

    def unplug(self) -> None:
        self.unplugged = True
        os.write(self._write_fd, b"x")  # wake anyone polling, like a hang-up

    # --- answers ------------------------------------------------------------

    def _respond(self, frame) -> list[bytes]:
        command, payload = frame.command, frame.payload
        if command == commands.PING:
            return [build_frame(commands.PING, payload)]
        if command == READ_PARAM:
            return [self._value_report(Param(payload[1], payload[2]))]
        if command == WRITE_PARAM:
            return self._write_param(Param(payload[1], payload[2]), VALUE.unpack(payload[3:7])[0])
        if command == commands.GLOBAL and payload[0] == commands.GLOBAL_STATUS_MASK:
            return [self._mask_report()]
        if command == commands.GLOBAL and payload[0] == commands.GLOBAL_SBX_MASTER:
            self.mask = (self.mask | 0x01) if payload[3] == 0x01 else (self.mask & ~0x01)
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
        return [self._ack(WRITE_PARAM), self._value_report(param)]

    def _value_report(self, param: Param) -> bytes:
        value = VALUE.pack(self.params.get(param, 0.0))
        return build_frame(READ_PARAM, bytes([0x01, 0x00, param.family, param.id]) + value)

    def _mask_report(self) -> bytes:
        return build_frame(commands.GLOBAL, bytes([commands.GLOBAL_STATUS_MASK, 0xFF, 0xFF, self.mask]) + bytes(7))

    def _output_report(self) -> bytes:
        return build_frame(commands.OUTPUT, bytes([commands.SUB_READ, self.output, 0x00, 0x00, 0x00]))

    def _ack(self, command: int, status: int = 0x00) -> bytes:
        return build_frame(ACK_COMMAND, bytes([command, status]) + bytes(8))

    def _push(self, report: bytes) -> None:
        self._queue.append(report)
        os.write(self._write_fd, b"x")
