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

    def must_not_start(*args, **kwargs):
        raise AssertionError("must not start")  # a second copy must not open the device

    monkeypatch.setattr(app_module, "build", must_not_start)
    monkeypatch.setattr(app_module, "apply_theme", must_not_start)
    first = SingleInstance()
    assert first.acquire()
    with qtbot.waitSignal(first.show_requested, timeout=3000):
        assert app_module.main(["--no-tray"]) == 0  # returns at once: another copy runs
    first.release()


def test_messages_also_go_to_the_tray_while_the_window_is_hidden(qtbot):
    from linuxblaster_control.ui.app import _message_shower
    from linuxblaster_control.ui.window import MainWindow
    from tests.ui.test_panes import FakeController

    class FakeTray:
        def __init__(self):
            self.notified = []

        def notify(self, messages):
            self.notified.append(messages)

    window = MainWindow(FakeController())
    qtbot.addWidget(window)
    tray = FakeTray()
    show_messages = _message_shower(window, tray)
    show_messages(["hidden"])
    assert tray.notified == [["hidden"]]
    window.show()
    show_messages(["visible"])
    assert tray.notified == [["hidden"]]
    _message_shower(window, None)(["no tray"])  # must not fail


def test_self_test_runs_before_anything_else_starts(monkeypatch):
    from linuxblaster_control import self_test
    from linuxblaster_control.ui import app as app_module

    def must_not_start(*args, **kwargs):
        raise AssertionError("--self-test must not start the app")

    monkeypatch.setattr(app_module, "SingleInstance", must_not_start)
    monkeypatch.setattr(app_module.DeviceBridge, "start", must_not_start)
    monkeypatch.setattr(self_test, "run", lambda: 7)
    assert app_module.main(["--self-test"]) == 7
