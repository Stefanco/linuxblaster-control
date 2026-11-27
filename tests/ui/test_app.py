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


def test_second_launch_shows_the_first_and_exits(qtbot, tmp_path_factory, monkeypatch):
    from linuxblaster_control.ui import app as app_module
    from linuxblaster_control.ui.single_instance import SingleInstance

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path_factory.mktemp("app")))  # never the real app's socket
    first = SingleInstance()
    assert first.acquire()
    with qtbot.waitSignal(first.show_requested, timeout=3000):
        assert app_module.main(["--no-tray"]) == 0  # returns at once: another copy runs
    first.release()
