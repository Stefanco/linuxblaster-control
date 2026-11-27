"""Only one running copy (spec §5.6).

hidraw gives every input report to every open file descriptor, so two
copies would read each other's answers. A lock file in $XDG_RUNTIME_DIR
decides who runs; a second launch connects to the first copy's local
socket, which asks it to show its window, and exits. Both files live in
the user's runtime directory, so other users and test runs don't collide.
"""

import logging
import os
import tempfile
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

TIMEOUT_MS = 1000
log = logging.getLogger(__name__)


class SingleInstance(QObject):
    show_requested = Signal()

    def __init__(self, runtime_dir: Path | None = None):
        super().__init__()
        runtime = Path(runtime_dir or os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir())
        self._lock = QLockFile(str(runtime / f"linuxblaster-control-{os.getuid()}.lock"))  # per user: /tmp is shared
        self._lock.setStaleLockTime(0)  # never stale by age; Qt still takes over a lock whose process is gone
        self._name = str(runtime / f"linuxblaster-control-{os.getuid()}.sock")  # a full path: QLocalServer uses it as is
        self._server: QLocalServer | None = None

    def acquire(self) -> bool:
        """True if this is the only running copy (it then listens for others)."""
        if not self._lock.tryLock(100):
            return False
        QLocalServer.removeServer(self._name)  # a socket left behind by a crash
        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._on_connection)
        if not self._server.listen(self._name):
            # Still the only copy; a second launch just can't ask us to show the window.
            log.warning("Could not listen for second launches: %s", self._server.errorString())
        return True

    def ask_running_instance_to_show(self) -> bool:
        socket = QLocalSocket()
        socket.connectToServer(self._name)
        if not socket.waitForConnected(TIMEOUT_MS):
            return False
        socket.write(b"show\n")
        socket.waitForBytesWritten(TIMEOUT_MS)
        socket.disconnectFromServer()
        return True

    def release(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None
        self._lock.unlock()

    def _on_connection(self) -> None:
        # Any connection means "another launch happened": show the window.
        while self._server is not None and self._server.hasPendingConnections():
            self._server.nextPendingConnection().deleteLater()
            self.show_requested.emit()
