"""Background worker that owns the G6.

Everything that talks to the device runs on one thread. Other threads (the
UI) call the request methods, which only queue the request and wake the
worker. Results come back as events through `on_event`, which is called on
the worker thread. If it raises, the worker logs the error and connects
again; it does not stop.

What a request does is in requests.py, how the state is read in reads.py,
and how the queue wakes the thread in request_queue.py.
"""

import logging
import select
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from linuxblaster_control.device import requests
from linuxblaster_control.device.connection import Connected, connect
from linuxblaster_control.device.reads import apply_notifications, read_all, sbx_or_scout_changed
from linuxblaster_control.device.request_queue import RequestQueue
from linuxblaster_control.device.requests import REFRESH, RESELECT_OUTPUT
from linuxblaster_control.device.session import DeviceError
from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.protocol.features import CHOICES, FEATURES
from linuxblaster_control.protocol.rules import SBX

log = logging.getLogger(__name__)

RETRY_INTERVAL = 2.0  # seconds between connection attempts
STOP_TIMEOUT = 5.0  # seconds stop() waits for the thread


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
        # Called as connect(should_stop=...), like connection.connect.
        connect: Callable[..., Connected | Connection] = connect,
        retry_interval: float = RETRY_INTERVAL,
        clock: Callable[[], float] = time.monotonic,  # tests pass a fake clock
    ):
        self._on_event = on_event
        self._connect = connect
        self._retry_interval = retry_interval
        self._clock = clock
        self._last_attempt: float | None = None  # clock() when the last connection attempt ended
        self._state = DeviceState()
        self._reported_connection: Connection | None = None
        self._link: Connected | None = None
        self._requests = RequestQueue()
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

    def reselect_output(self) -> None:
        """Select the current output again (needed after leaving Direct Mode)."""
        self._queue(RESELECT_OUTPUT, None)

    def _queue(self, key: str, value: float | None) -> None:
        if self._stopping:
            # The thread is on its way out and would never run it.
            log.warning("request %r ignored: the worker is stopping", key)
            return
        self._requests.put(key, value)

    # --- the thread ---------------------------------------------------------

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="g6-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the thread and release everything. Safe to call more than once."""
        self._stopping = True
        self._requests.wake()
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
        self._requests.close()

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
        return self._clock() - self._last_attempt >= self._retry_interval

    def _wait_while_disconnected(self, timeout: float | None) -> None:
        # Wake up for a request (to fail it at once) or when the next attempt is due.
        until_retry = max(0.0, self._last_attempt + self._retry_interval - self._clock())
        self._wait([self._requests.wake_fd], until_retry if timeout is None else min(timeout, until_retry))
        self._requests.drain_wake()
        self._fail_pending("not connected")

    def _try_connect(self) -> None:
        try:
            result = self._connect(should_stop=self._is_stopping)
        finally:
            # Count the pause from the end of the attempt: connecting to a silent
            # device takes several ping timeouts, longer than the retry interval.
            # Also when connect() raised, so a bug there can't make the thread spin.
            self._last_attempt = self._clock()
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
        # How errors end up:
        #   OSError                         -> the device is gone: NOT_FOUND
        #                                      (hidraw reports an unplugged device as an I/O error)
        #   DeviceError, ping not answered  -> NOT_ANSWERING (raised as NotAnswering)
        #   DeviceError, ping answered      -> keep the connection and go on
        # The ping runs inside _work(), so an OSError during the ping is caught
        # here as well and still means NOT_FOUND.
        try:
            self._work(timeout)
        except NotAnswering:
            self._give_up(Connection.NOT_ANSWERING, "not answering")
        except OSError:
            self._give_up(Connection.NOT_FOUND, "disconnected")

    def _work(self, timeout: float | None) -> None:
        try:
            self._wait([self._link.device.fd, self._requests.wake_fd], timeout)
            self._requests.drain_wake()
            self._run_pending()
            self._handle_notifications()
        except DeviceError:
            # A read outside a single write timed out, e.g. during a full read.
            self._check_answering()

    # --- requests -------------------------------------------------------------

    def _run_pending(self) -> None:
        batch = self._requests.take_all()
        try:
            while batch and not self._stopping:
                key, value = batch.pop(0)
                self._run_request(key, value)
        finally:
            # If something went wrong, what wasn't sent goes back in the queue:
            # the error handler fails it, or the next round sends it.
            self._requests.put_back(batch)

    def _run_request(self, key: str, value: float | None) -> None:
        # Always report the written key, so the UI shows the device's value
        # again even if it didn't change (e.g. after a failed write).
        changed = requests.state_keys(key)
        status_before = self._state.status
        try:
            self._perform_or_read_back(key, value, changed)
            if requests.needs_full_read(key, status_before, self._state.status):
                read_all(self._link.session, self._state, changed)
        finally:
            # Also when a read failed midway: the state already holds what was read.
            self._emit_state(changed)

    def _perform_or_read_back(self, key: str, value: float | None, changed: set[str]) -> None:
        session = self._link.session
        try:
            requests.perform(session, self._state, key, value, changed)
        except DeviceError as error:
            # Rejected or timed out. If the device still answers, show what it has.
            self._send_failures([key], str(error))
            self._check_answering()
            requests.read_back(session, self._state, key, changed)

    def _handle_notifications(self) -> None:
        session = self._link.session
        session.drain()
        changed: set[str] = set()
        status_before = self._state.status
        try:
            apply_notifications(session, self._state, changed)
            # Output switched on the device: the other output has its own settings.
            # SBX or Scout switched: the effect values read differently now.
            if "output" in changed or sbx_or_scout_changed(status_before, self._state.status):
                read_all(session, self._state, changed)
        finally:
            self._emit_state(changed)

    # --- helpers --------------------------------------------------------------

    def _is_stopping(self) -> bool:
        return self._stopping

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

    def _fail_pending(self, message: str) -> None:
        self._send_failures(self._requests.clear(), message)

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
