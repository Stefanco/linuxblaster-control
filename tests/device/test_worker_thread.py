import threading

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
