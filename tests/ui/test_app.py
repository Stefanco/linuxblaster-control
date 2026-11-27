from linuxblaster_control.device.state import Connection
from linuxblaster_control.device.worker import ConnectionChanged
from linuxblaster_control.ui.app import build

from tests.ui.test_bridges import FakeWorker


def test_build_wires_everything(qtbot):
    window, device, mixer = build(make_worker=FakeWorker, open_mixer=lambda: None)
    qtbot.addWidget(window)
    device.worker.send_from_another_thread(ConnectionChanged(Connection.CONNECTED))
    qtbot.waitUntil(lambda: window.pages.currentIndex() == 1)
    mixer.stop()
