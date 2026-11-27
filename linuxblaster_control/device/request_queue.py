"""Requests waiting for the worker thread, and the pipe that wakes it.

Any thread may put a request; only the worker thread takes them. Putting a
request writes a byte to the wake pipe, so a worker waiting in poll() on
`wake_fd` wakes up.
"""

import logging
import os
import threading
from collections import OrderedDict

log = logging.getLogger(__name__)

Request = tuple[str, float | None]  # (key, value)


class RequestQueue:
    def __init__(self):
        self._lock = threading.Lock()  # guards _pending and the pipe's file descriptors
        self._pending: OrderedDict[str, float | None] = OrderedDict()
        self._wake_read, self._wake_write = os.pipe()
        os.set_blocking(self._wake_read, False)
        # Non-blocking, so a full pipe never blocks the thread that puts a request.
        os.set_blocking(self._wake_write, False)

    @property
    def wake_fd(self) -> int:
        """Readable when requests are waiting. -1 after close()."""
        return self._wake_read

    def put(self, key: str, value: float | None) -> None:
        """Queue a request and wake the worker. The newest value for a key wins."""
        with self._lock:
            if self._is_closed():
                # E.g. a UI slot firing during shutdown: not worth a crash.
                log.warning("request %r ignored: the worker is stopped", key)
                return
            # A dragged slider sends many values; only the last one matters.
            # Removing the key first moves it to the end of the queue.
            self._pending.pop(key, None)
            self._pending[key] = value
            self._write_wake_byte()

    def take_all(self) -> list[Request]:
        """Remove and return every waiting request, oldest first."""
        with self._lock:
            requests = list(self._pending.items())
            self._pending.clear()
        return requests

    def put_back(self, requests: list[Request]) -> None:
        """Put requests back at the front of the queue. A newer request for the same key wins."""
        if not requests:
            return
        with self._lock:
            newer = self._pending
            self._pending = OrderedDict((key, value) for key, value in requests if key not in newer)
            self._pending.update(newer)
            # The worker already emptied the wake pipe this round; refill it
            # so its next wait doesn't sleep while requests are waiting.
            self._write_wake_byte()

    def clear(self) -> list[str]:
        """Forget every waiting request and return their keys."""
        with self._lock:
            keys = list(self._pending)
            self._pending.clear()
        return keys

    def wake(self) -> None:
        """Wake the worker without a request (e.g. to make it stop). Does nothing after close()."""
        with self._lock:
            self._write_wake_byte()

    def drain_wake(self) -> None:
        """Empty the wake pipe. Only the worker thread calls this."""
        try:
            while os.read(self._wake_read, 64):
                pass
        except BlockingIOError:
            pass  # empty

    def close(self) -> None:
        """Close the wake pipe. Safe to call more than once."""
        with self._lock:
            if not self._is_closed():
                os.close(self._wake_read)
                os.close(self._wake_write)
                self._wake_read = self._wake_write = -1

    def _is_closed(self) -> bool:
        return self._wake_write < 0

    def _write_wake_byte(self) -> None:
        """Call with the lock held, so close() can't close the pipe meanwhile."""
        if self._is_closed():
            return
        try:
            os.write(self._wake_write, b"x")
        except BlockingIOError:
            pass  # the pipe is full, which already means "wake up"
