import logging
import threading

from linuxblaster_control.device import worker as worker_module
from linuxblaster_control.device.connection import connect
from linuxblaster_control.device.state import Connection
from linuxblaster_control.device.worker import ConnectionChanged, DeviceWorker, StateChanged
from linuxblaster_control.protocol.params import Param

from tests.device.fake_g6 import FakeG6


def test_thread_connects_applies_a_request_and_stops():
    fake = FakeG6()
    connected = threading.Event()
    bass_changed = threading.Event()

    def on_event(event):
        if event == ConnectionChanged(Connection.CONNECTED):
            connected.set()
        if isinstance(event, StateChanged) and "bass" in event.keys and event.state.values["bass"] == 1.0:
            bass_changed.set()

    worker = DeviceWorker(on_event, connect=lambda: connect(lambda: fake))
    worker.start()
    try:
        assert connected.wait(timeout=5)
        worker.set_feature("bass", 1.0)
        assert bass_changed.wait(timeout=5)
        assert fake.params[Param(0x96, 0x18)] == 1.0
    finally:
        worker.stop()


def test_thread_survives_an_exception_in_on_event(caplog):
    fakes = []
    bass_changed = threading.Event()

    def open_fake():
        fakes.append(FakeG6())
        return fakes[-1]

    def on_event(event):
        if isinstance(event, StateChanged) and len(fakes) == 1:
            raise RuntimeError("bug in the UI")
        if isinstance(event, StateChanged) and "bass" in event.keys and event.state.values["bass"] == 1.0:
            bass_changed.set()

    worker = DeviceWorker(on_event, connect=lambda: connect(open_fake), retry_interval=0)
    worker.start()
    try:
        with caplog.at_level(logging.ERROR):
            worker.set_feature("bass", 1.0)  # fails "not connected" or runs after the reconnect
            while not bass_changed.wait(timeout=0.05):
                if len(fakes) > 1:
                    worker.set_feature("bass", 1.0)
        assert any("bug in the UI" in record.exc_text for record in caplog.records if record.exc_text)
        assert fakes[0].closed  # the broken connection was dropped
    finally:
        worker.stop()


def test_stop_closes_the_device_and_is_safe_twice(caplog):
    fake = FakeG6()
    connected = threading.Event()
    worker = DeviceWorker(
        lambda event: connected.set() if event == ConnectionChanged(Connection.CONNECTED) else None,
        connect=lambda: connect(lambda: fake),
    )
    worker.start()
    assert connected.wait(timeout=5)
    worker.stop()
    worker.stop()
    assert fake.closed
    with caplog.at_level(logging.WARNING):
        worker.refresh()  # ignored, not raised
    assert "ignored" in caplog.text


def test_stop_leaves_the_wake_pipe_open_while_the_thread_hangs(monkeypatch, caplog):
    monkeypatch.setattr(worker_module, "STOP_TIMEOUT", 0.05)
    fake = FakeG6()
    hanging = threading.Event()
    release = threading.Event()

    def on_event(event):
        if event == ConnectionChanged(Connection.CONNECTED):
            hanging.set()
            release.wait(timeout=5)

    worker = DeviceWorker(on_event, connect=lambda: connect(lambda: fake))
    worker.start()
    assert hanging.wait(timeout=5)
    with caplog.at_level(logging.WARNING):
        worker.stop()
    assert "did not stop" in caplog.text
    assert worker._requests.wake_fd >= 0  # still open: the thread may still use it
    release.set()
    worker.stop()
    assert worker._requests.wake_fd < 0
