"""Run the device worker and turn its events into Qt signals.

The worker calls on_event on its own thread. Emitting a signal of an object
that lives on the UI thread queues the call there, so slots run on the UI
thread and may touch widgets.
"""

from PySide6.QtCore import QObject, Signal

from linuxblaster_control.device.worker import ConnectionChanged, DeviceWorker, StateChanged, WriteFailed


class DeviceBridge(QObject):
    connection_changed = Signal(object)  # Connection
    state_changed = Signal(object, object)  # frozenset of keys, DeviceState copy
    write_failed = Signal(str, str)  # key, message

    def __init__(self, make_worker=DeviceWorker):
        super().__init__()
        self.worker = make_worker(self._on_event)

    def start(self) -> None:
        self.worker.start()

    def stop(self) -> None:
        self.worker.stop()

    def _on_event(self, event) -> None:  # runs on the worker thread
        if isinstance(event, ConnectionChanged):
            self.connection_changed.emit(event.connection)
        elif isinstance(event, StateChanged):
            self.state_changed.emit(event.keys, event.state)
        elif isinstance(event, WriteFailed):
            self.write_failed.emit(event.key, event.message)
