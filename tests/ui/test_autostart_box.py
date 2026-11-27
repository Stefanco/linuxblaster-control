import pytest

from linuxblaster_control import autostart
from linuxblaster_control.ui.autostart_box import AutostartBox
from linuxblaster_control.ui.window import MainWindow

from tests.ui.test_panes import FakeController


@pytest.fixture(autouse=True)
def config_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))  # never the real ~/.config
    return tmp_path


def test_shows_and_switches_autostart(qtbot):
    messages = []
    box = AutostartBox(messages.append)
    qtbot.addWidget(box)
    assert not box.isChecked()
    box.click()
    assert autostart.is_enabled() and box.isChecked()
    box.click()
    assert not autostart.is_enabled() and not box.isChecked()
    assert messages == []


def test_a_failure_is_reported_and_the_box_goes_back(qtbot, monkeypatch):
    def broken(command=None):
        raise OSError("read-only file system")

    monkeypatch.setattr(autostart, "enable", broken)
    messages = []
    box = AutostartBox(messages.append)
    qtbot.addWidget(box)
    box.click()
    assert not box.isChecked()
    assert "read-only file system" in messages[0]


def test_the_window_has_the_box(qtbot):
    window = MainWindow(FakeController())
    qtbot.addWidget(window)
    assert window.autostart_box.text() == "Start at log-in"
