"""Run slow work (downloads) in a thread pool and hand the result to the UI thread.

The callbacks run on the UI thread, so they may touch widgets and the AutoEq
database. The work itself must not touch either.
"""

from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

# Jobs whose signals are still waiting to be delivered; without a reference
# Python could delete the signal object before Qt delivers the result.
_running: set = set()


class _Signals(QObject):
    done = Signal(object)
    failed = Signal(object)


class _Job(QRunnable):
    def __init__(self, work: Callable[[], object], signals: _Signals):
        super().__init__()
        self._work = work
        self._signals = signals

    def run(self) -> None:  # in a pool thread
        try:
            result = self._work()
        except Exception as error:  # any failure goes back to the UI as a value
            self._signals.failed.emit(error)
        else:
            self._signals.done.emit(result)


def run_in_background(work: Callable[[], object], on_done: Callable[[object], None], on_failed: Callable[[Exception], None]) -> None:
    signals = _Signals()
    _running.add(signals)

    def finish(callback, value):
        _running.discard(signals)
        callback(value)

    signals.done.connect(lambda result: finish(on_done, result))
    signals.failed.connect(lambda error: finish(on_failed, error))
    QThreadPool.globalInstance().start(_Job(work, signals))
