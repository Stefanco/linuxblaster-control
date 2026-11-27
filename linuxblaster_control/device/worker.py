"""Background worker that owns the G6.

Everything that talks to the device runs on one thread. Other threads (the
UI) call the request methods, which only queue the request and wake the
worker. Results come back as events through `on_event`, which is called on
the worker thread. If it raises, the worker logs the error and connects
again; it does not stop.
"""

import logging
import os
import select
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass

from linuxblaster_control.device.connection import (
    Connected,
    apply_notifications,
    connect,
    read_all,
    update_dac_filter,
    update_feature,
    update_output,
    update_status,
)
from linuxblaster_control.device.session import DeviceError
from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.protocol import commands
from linuxblaster_control.protocol.features import CHOICES, DAC_FILTER, FEATURES, OUTPUT
from linuxblaster_control.protocol.rules import SBX, GlobalStatus

log = logging.getLogger(__name__)

RETRY_INTERVAL = 2.0  # seconds between connection attempts
STOP_TIMEOUT = 5.0  # seconds stop() waits for the thread
REFRESH = "refresh"  # request key: read everything again
# Requests that read everything anyway, so they need no extra full read.
FULL_READ_REQUESTS = {REFRESH, OUTPUT.key}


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


class NotAnswering(Exception):
    """The device stopped answering, even a ping."""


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
        self._last_attempt: float | None = None  # time.monotonic() of the last connection attempt
        self._state = DeviceState()
        self._reported_connection: Connection | None = None
        self._link: Connected | None = None
        self._pending: OrderedDict[str, float | None] = OrderedDict()
        self._lock = threading.Lock()  # guards _pending and the wake-up pipe
        self._wake_read, self._wake_write = os.pipe()
        os.set_blocking(self._wake_read, False)
        os.set_blocking(self._wake_write, False)
        self._stopping = False
        self._thread: threading.Thread | None = None

    # --- requests: safe to call from any thread ------------------------------

    def set_feature(self, key: str, value: float) -> None:
        feature = FEATURES[key]  # KeyError for unknown keys
        self._queue(key, feature.clamp(value))  # ValueError for NaN and infinity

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
            if self._stopping or self._wake_write < 0:
                raise RuntimeError("worker is stopped")
            # The newest value wins: a dragged slider sends many values,
            # only the last one matters.
            self._pending.pop(key, None)
            self._pending[key] = value
            self._wake()

    def _wake(self) -> None:
        """Wake the thread. Call with the lock held, so close() can't close the pipe meanwhile."""
        try:
            os.write(self._wake_write, b"x")
        except BlockingIOError:
            pass  # the pipe is full, which already means "wake up"

    # --- the thread ---------------------------------------------------------

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="g6-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the thread and release everything. Safe to call more than once."""
        with self._lock:
            self._stopping = True
            if self._wake_write >= 0:
                self._wake()
        if self._thread is not None:
            self._thread.join(timeout=STOP_TIMEOUT)
            if self._thread.is_alive():
                # Closing the pipe now could hand its number to another file
                # the thread would then read. Leave it; a later stop() closes it.
                log.warning("device worker did not stop within %s s", STOP_TIMEOUT)
                return
        self.close()

    def close(self) -> None:
        """Release the device and the wake-up pipe. Only while the thread isn't running (tests call it)."""
        self._close_device()
        with self._lock:
            if self._wake_read >= 0:
                os.close(self._wake_read)
                os.close(self._wake_write)
                self._wake_read = self._wake_write = -1

    def _run(self) -> None:
        try:
            while not self._stopping:
                self._step_safely()
        finally:
            # The thread owns the device, so it closes it.
            self._close_device()

    def _step_safely(self) -> None:
        try:
            self.step(timeout=None)
        except Exception:
            # A bug here or in on_event must not kill the thread. Start over
            # with a fresh connection.
            log.exception("device worker failed; connecting again")
            self._close_device()

    # --- one round of work --------------------------------------------------

    def step(self, timeout: float | None) -> None:
        """Do one round of work, waiting up to `timeout` seconds (None: until there is work)."""
        if self._link is None and self._time_to_retry():
            self._try_connect()
        if self._link is None:
            self._wait_while_disconnected(timeout)
        else:
            self._step_connected(timeout)

    def _time_to_retry(self) -> bool:
        if self._last_attempt is None:
            return True
        return time.monotonic() - self._last_attempt >= self._retry_interval

    def _wait_while_disconnected(self, timeout: float | None) -> None:
        # Wake up for a request (to fail it at once) or when the next attempt is due.
        until_retry = max(0.0, self._last_attempt + self._retry_interval - time.monotonic())
        self._wait([self._wake_read], until_retry if timeout is None else min(timeout, until_retry))
        self._drain_wake()
        self._fail_pending("not connected")

    def _try_connect(self) -> None:
        self._last_attempt = time.monotonic()
        result = self._connect()
        if isinstance(result, Connection):
            self._set_connection(result)
            return
        self._link = result
        changed: set[str] = set()
        try:
            read_all(result.session, self._state, changed)
        except OSError:
            self._drop_connection(Connection.NOT_FOUND)  # unplugged while reading
        except DeviceError:
            self._drop_connection(Connection.NOT_ANSWERING)
        else:
            self._set_connection(Connection.CONNECTED)
        self._emit_state(changed)

    def _step_connected(self, timeout: float | None) -> None:
        try:
            self._talk(timeout)
        except NotAnswering:
            self._give_up(Connection.NOT_ANSWERING, "not answering")
        except OSError:
            # hidraw reports an unplugged device as an I/O error.
            self._give_up(Connection.NOT_FOUND, "disconnected")

    def _talk(self, timeout: float | None) -> None:
        try:
            self._wait([self._link.device.fd, self._wake_read], timeout)
            self._drain_wake()
            self._run_pending()
            self._handle_notifications()
        except DeviceError:
            # A read outside a single write timed out, e.g. during a full read.
            self._check_answering()

    # --- requests -------------------------------------------------------------

    def _run_pending(self) -> None:
        with self._lock:
            batch = list(self._pending.items())
            self._pending.clear()
        try:
            while batch and not self._stopping:
                key, value = batch.pop(0)
                self._run_request(key, value)
        finally:
            # If something went wrong, what wasn't sent goes back in the queue:
            # the error handler fails it, or the next round sends it.
            self._requeue(batch)

    def _run_request(self, key: str, value: float | None) -> None:
        # Always report the written key, so the UI shows the device's value
        # again even if it didn't change (e.g. after a failed write).
        changed = _state_keys(key)
        status_before = self._state.status
        try:
            self._perform_or_read_back(key, value, changed)
            if key not in FULL_READ_REQUESTS and _sbx_or_scout_changed(status_before, self._state.status):
                read_all(self._link.session, self._state, changed)
        finally:
            # Also when a read failed midway: the state already holds what was read.
            self._emit_state(changed)

    def _perform_or_read_back(self, key: str, value: float | None, changed: set[str]) -> None:
        try:
            self._perform(key, value, changed)
        except DeviceError as error:
            # Rejected or timed out. If the device still answers, show what it has.
            self._send_failures([key], str(error))
            self._check_answering()
            self._read_back(key, changed)

    def _perform(self, key: str, value: float | None, changed: set[str]) -> None:
        session = self._link.session
        if key == REFRESH:
            read_all(session, self._state, changed)
        elif key == SBX:
            session.write(commands.sbx_master_request(value >= 0.5))
            update_status(session, self._state, changed)
        elif key == OUTPUT.key:
            session.write(commands.output_write_request(int(value)))
            # The device keeps separate settings per output: read everything again.
            read_all(session, self._state, changed)
        elif key == DAC_FILTER.key:
            session.write(commands.filter_write_request(int(value)))
            update_dac_filter(session, self._state, changed)
        else:
            session.write_param(FEATURES[key].param, value)
            update_feature(session, self._state, key, changed)

    def _read_back(self, key: str, changed: set[str]) -> None:
        """After a failed write: show what the device actually has."""
        session = self._link.session
        if key == SBX:
            update_status(session, self._state, changed)
        elif key == OUTPUT.key:
            update_output(session, self._state, changed)
        elif key == DAC_FILTER.key:
            update_dac_filter(session, self._state, changed)
        elif key in FEATURES:
            update_feature(session, self._state, key, changed)

    def _handle_notifications(self) -> None:
        session = self._link.session
        session.drain()
        changed: set[str] = set()
        status_before = self._state.status
        try:
            apply_notifications(session, self._state, changed)
            # Output switched on the device: the other output has its own settings.
            # SBX or Scout switched: the effect values read differently now.
            if "output" in changed or _sbx_or_scout_changed(status_before, self._state.status):
                read_all(session, self._state, changed)
        finally:
            self._emit_state(changed)

    # --- helpers --------------------------------------------------------------

    def _check_answering(self) -> None:
        """Raise NotAnswering if the device doesn't answer a ping."""
        try:
            self._link.session.ping()
        except DeviceError as error:
            raise NotAnswering() from error

    def _give_up(self, connection: Connection, message: str) -> None:
        """Drop the device and fail every request still waiting."""
        self._drop_connection(connection)
        self._fail_pending(message)

    def _requeue(self, requests: list[tuple[str, float | None]]) -> None:
        """Put requests back at the front of the queue. A newer request for the same key wins."""
        if not requests:
            return
        with self._lock:
            newer = self._pending
            self._pending = OrderedDict((key, value) for key, value in requests if key not in newer)
            self._pending.update(newer)
            # This round already emptied the wake-up pipe; refill it so the next round doesn't sleep.
            self._wake()

    def _fail_pending(self, message: str) -> None:
        with self._lock:
            keys = list(self._pending)
            self._pending.clear()
        self._send_failures(keys, message)

    def _send_failures(self, keys: list[str], message: str) -> None:
        for key in keys:
            if key != REFRESH:  # a refresh is not a write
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

    def _drop_connection(self, connection: Connection) -> None:
        self._close_device()
        self._set_connection(connection)

    def _close_device(self) -> None:
        if self._link is None:
            return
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


def _state_keys(request_key: str) -> set[str]:
    """The state names a request writes."""
    if request_key == REFRESH:
        return set()
    if request_key == SBX:
        return {"status"}
    return {request_key}


def _sbx_or_scout_changed(before: GlobalStatus | None, after: GlobalStatus | None) -> bool:
    """Whether reads of the effect values now mean something else (see DeviceState.values)."""
    if before is None or after is None:
        return False
    return before.sbx != after.sbx or before.scout != after.scout
