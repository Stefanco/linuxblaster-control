"""Talk to the G6 one request at a time.

The device sends change notifications whenever a value changes, and they
can arrive before the answer to a request. Every frame that isn't the
answer is kept in `notifications`, in arrival order. `traffic` keeps
every report sent (">") and received ("<") for evidence logs. Reports
that are not valid frames are kept in `unparsed` and otherwise ignored.
"""

import time
from collections import deque
from collections.abc import Callable

from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.frames import Frame, FrameError, parse_ack, parse_frame
from linuxblaster_control.protocol.params import (
    READ_PARAM,
    Param,
    parse_values,
    read_request,
    write_request,
)

DRAIN_QUIET_TIME = 0.02  # seconds without a frame that count as "nothing more waiting"
# Keep only the newest frames: the worker runs for hours.
TRAFFIC_LIMIT = 500
# A device that keeps sending must not hang drain() forever.
MAX_DRAIN_FRAMES = 64


class DeviceError(Exception):
    """The device rejected a request or didn't answer in time."""


class Session:
    def __init__(self, device, timeout: float = 2.0):
        # 0.5 s was too short: a write ack once took longer while audio was playing
        # (docs/evidence/listen-crystalizer-2026-11-27.txt).
        # Answers usually come within a few ms, so a long limit costs nothing.
        self.device = device
        self.timeout = timeout
        # Read from the module here, not as a default argument, so tests can shorten it.
        self.drain_quiet_time = DRAIN_QUIET_TIME
        self.notifications: list[Frame] = []
        self.traffic: deque[tuple[str, bytes]] = deque(maxlen=TRAFFIC_LIMIT)
        self.unparsed: list[bytes] = []

    # --- generic -------------------------------------------------------

    def drain(self) -> None:
        """Move frames that are already waiting into `notifications`.

        Without this, an old notification for the same parameter could be
        taken as the answer to the next read. A notification that arrives
        after the quiet window can still be taken as the answer to a read of
        the same parameter; it carries the current value, so that is fine.
        Stops after MAX_DRAIN_FRAMES frames.
        """
        for _ in range(MAX_DRAIN_FRAMES):
            report = self.device.read_report(timeout=self.drain_quiet_time)
            if report is None:
                return
            frame = self._read_frame(report)
            if frame is not None:
                self.notifications.append(frame)

    def take_notifications(self) -> list[Frame]:
        """Return the notifications received so far and forget them."""
        taken = self.notifications
        self.notifications = []
        return taken

    def request(self, request: bytes, is_answer: Callable[[Frame], bool]) -> Frame:
        """Send `request` and return the first frame for which `is_answer` is true."""
        self.drain()
        self.device.write_report(request)
        self.traffic.append((">", request))

        deadline = time.monotonic() + self.timeout
        while (remaining := deadline - time.monotonic()) > 0:
            report = self.device.read_report(timeout=remaining)
            if report is None:
                break
            frame = self._read_frame(report)
            if frame is None:
                continue
            if is_answer(frame):
                return frame
            self.notifications.append(frame)
        raise DeviceError(f"no answer to {request.hex(' ')} within {self.timeout} s")

    def write(self, request: bytes) -> None:
        """Send a write and require an ok ack for it."""
        command = request[1]
        frame = self.request(request, lambda f: _is_ack_for(f, command))
        ack = parse_ack(frame)
        if not ack.ok:
            raise DeviceError(f"device rejected {request.hex(' ')}: status {ack.status:02x}")

    # --- typed helpers -------------------------------------------------

    def ping(self) -> None:
        self.request(commands.ping_request(), commands.is_ping_reply)

    def read_param(self, param: Param) -> float:
        frame = self.request(read_request(param), lambda f: _reports_param(f, param))
        return parse_values(frame)[param]

    def write_param(self, param: Param, value: float) -> None:
        self.write(write_request(param, value))

    def read_status_mask(self) -> int:
        frame = self.request(commands.status_mask_request(), _has_sub(commands.GLOBAL, commands.GLOBAL_STATUS_MASK))
        return commands.parse_status_mask(frame)

    def read_output(self) -> int:
        frame = self.request(commands.output_read_request(), _has_sub(commands.OUTPUT, commands.SUB_READ))
        return commands.parse_output(frame)

    def read_filter(self) -> int:
        frame = self.request(commands.filter_read_request(), _has_sub(commands.DAC_FILTER, commands.SUB_READ))
        return commands.parse_filter(frame)

    # --- internals -----------------------------------------------------

    def _read_frame(self, report: bytes) -> Frame | None:
        """Log a received report and parse it. A malformed report gives None."""
        self.traffic.append(("<", report))
        try:
            return parse_frame(report)
        except FrameError:
            self.unparsed.append(report)
            return None


def _is_ack_for(frame: Frame, command: int) -> bool:
    ack = parse_ack(frame)
    return ack is not None and ack.command == command


def _reports_param(frame: Frame, param: Param) -> bool:
    if frame.command != READ_PARAM:
        return False
    try:
        return param in parse_values(frame)
    except FrameError:
        return False


def _has_sub(command: int, sub: int) -> Callable[[Frame], bool]:
    def matches(frame: Frame) -> bool:
        return frame.command == command and frame.payload[:1] == bytes([sub])

    return matches
