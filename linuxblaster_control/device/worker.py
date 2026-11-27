"""Background worker that owns the G6.

Everything that talks to the device runs on one thread. Other threads (the
UI) call the request methods, which only queue the request and wake the
worker. Results come back as events through `on_event`, which is called on
the worker thread and must not raise.
"""

import os
import select
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass

from linuxblaster_control.device.connection import Connected, connect, read_all
from linuxblaster_control.device.session import DeviceError
from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.features import CHOICES, DAC_FILTER, FEATURES, OUTPUT
from linuxblaster_control.protocol.rules import SBX, decode_status_mask

RETRY_INTERVAL = 2.0  # seconds between connection attempts
REFRESH = "refresh"  # request key: read everything again


@dataclass(frozen=True)
class ConnectionChanged:
    connection: Connection


@dataclass(frozen=True)
class StateChanged:
    keys: frozenset[str]
    state: DeviceState  # a copy, safe to keep


@dataclass(frozen=True)
class WriteFailed:
    key: str
    message: str


Event = ConnectionChanged | StateChanged | WriteFailed


class DeviceWorker:
    def __init__(
        self,
        on_event: Callable[[Event], None],
        connect: Callable[[], Connected | Connection] = connect,
        retry_interval: float = RETRY_INTERVAL,
    ):
        self._on_event = on_event
        self._connect = connect
        self._retry_interval = retry_interval
        self._state = DeviceState()
        self._reported_connection: Connection | None = None
        self._link: Connected | None = None
        self._pending: OrderedDict[str, float | None] = OrderedDict()
        self._lock = threading.Lock()
        self._wake_read, self._wake_write = os.pipe()
        os.set_blocking(self._wake_read, False)
        self._stopping = False
        self._thread: threading.Thread | None = None

    # --- requests: safe to call from any thread ------------------------------

    def set_feature(self, key: str, value: float) -> None:
        feature = FEATURES[key]  # KeyError for unknown keys
        self._queue(key, feature.clamp(value))

    def set_sbx(self, on: bool) -> None:
        self._queue(SBX, 1.0 if on else 0.0)

    def set_choice(self, key: str, code: int) -> None:
        if code not in CHOICES[key].options:
            raise ValueError(f"{code:#04x} is not a valid {key}")
        self._queue(key, float(code))

    def refresh(self) -> None:
        self._queue(REFRESH, None)

    def _queue(self, key: str, value: float | None) -> None:
        with self._lock:
            # The newest value wins: a dragged slider sends many values,
            # only the last one matters.
            self._pending.pop(key, None)
            self._pending[key] = value
        os.write(self._wake_write, b"x")

    # --- the thread ---------------------------------------------------------

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="g6-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stopping = True
        os.write(self._wake_write, b"x")
        if self._thread is not None:
            self._thread.join(timeout=5)
        self.close()

    def close(self) -> None:
        """Release the device and the wake-up pipe (also used by tests)."""
        if self._link is not None:
            self._close_device()
        if self._wake_read >= 0:
            os.close(self._wake_read)
            os.close(self._wake_write)
            self._wake_read = self._wake_write = -1

    def _run(self) -> None:
        while not self._stopping:
            self.step(timeout=None)

    # --- one round of work --------------------------------------------------

    def step(self, timeout: float | None) -> None:
        """Do one round of work, waiting up to `timeout` seconds (None: until woken)."""
        if self._link is None:
            self._try_connect()
        if self._link is None:
            self._wait([self._wake_read], self._retry_interval if timeout is None else timeout)
            self._drain_wake()
            self._fail_pending("not connected")
            return
        try:
            self._wait([self._link.device.fd, self._wake_read], timeout)
            self._drain_wake()
            self._run_pending()
            self._handle_notifications()
        except OSError:
            # hidraw reports an unplugged device as an I/O error.
            self._close_device()
            self._set_connection(Connection.NOT_FOUND)

    def _try_connect(self) -> None:
        result = self._connect()
        if isinstance(result, Connection):
            self._set_connection(result)
            return
        self._link = result
        try:
            changed = read_all(result.session, self._state)
        except (DeviceError, OSError):
            self._close_device()
            self._set_connection(Connection.NOT_ANSWERING)
            return
        self._set_connection(Connection.CONNECTED)
        self._emit_state(changed)

    def _run_pending(self) -> None:
        with self._lock:
            pending = list(self._pending.items())
            self._pending.clear()
        for key, value in pending:
            try:
                changed = self._perform(key, value)
            except DeviceError as error:
                self._on_event(WriteFailed(key, str(error)))
                changed = self._read_back(key)
            self._emit_state(changed)

    def _perform(self, key: str, value: float | None) -> set[str]:
        session = self._link.session
        if key == REFRESH:
            return read_all(session, self._state)
        if key == SBX:
            session.write(commands.sbx_master_request(value >= 0.5))
            return self._state.set_status(decode_status_mask(session.read_status_mask()))
        if key == OUTPUT.key:
            session.write(commands.output_write_request(int(value)))
            # The device keeps separate settings per output: read everything again.
            return read_all(session, self._state)
        if key == DAC_FILTER.key:
            session.write(commands.filter_write_request(int(value)))
            return self._state.set_dac_filter(session.read_filter())
        feature = FEATURES[key]
        session.write_param(feature.param, value)
        return self._state.set_value(key, session.read_param(feature.param))

    def _read_back(self, key: str) -> set[str]:
        """After a failed write: show what the device actually has."""
        session = self._link.session
        try:
            if key == SBX:
                return self._state.set_status(decode_status_mask(session.read_status_mask()))
            if key == OUTPUT.key:
                return self._state.set_output(session.read_output())
            if key == DAC_FILTER.key:
                return self._state.set_dac_filter(session.read_filter())
            if key in FEATURES:
                return self._state.set_value(key, session.read_param(FEATURES[key].param))
        except DeviceError:
            pass
        return set()

    def _handle_notifications(self) -> None:
        session = self._link.session
        session.drain()
        changed: set[str] = set()
        for frame in session.take_notifications():
            changed |= self._state.apply(frame)
        if "output" in changed:
            # Switched on the device: the other output has its own settings.
            changed |= read_all(session, self._state)
        self._emit_state(changed)

    # --- helpers --------------------------------------------------------------

    def _fail_pending(self, message: str) -> None:
        with self._lock:
            keys = list(self._pending)
            self._pending.clear()
        for key in keys:
            if key != REFRESH:
                self._on_event(WriteFailed(key, message))

    def _set_connection(self, connection: Connection) -> None:
        self._state.connection = connection
        # Report the first result, and every change after it.
        if connection != self._reported_connection:
            self._reported_connection = connection
            self._on_event(ConnectionChanged(connection))

    def _emit_state(self, changed: set[str]) -> None:
        if changed:
            self._on_event(StateChanged(frozenset(changed), self._state.copy()))

    def _close_device(self) -> None:
        try:
            self._link.device.close()
        except OSError:
            pass
        self._link = None

    def _wait(self, fds: list[int], timeout: float | None) -> None:
        poller = select.poll()
        for fd in fds:
            poller.register(fd, select.POLLIN)
        poller.poll(None if timeout is None else timeout * 1000)

    def _drain_wake(self) -> None:
        try:
            while os.read(self._wake_read, 64):
                pass
        except BlockingIOError:
            pass
