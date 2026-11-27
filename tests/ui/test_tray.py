from PySide6.QtWidgets import QSystemTrayIcon, QWidget

from linuxblaster_control.device.state import DeviceState
from linuxblaster_control.eq.presets import BUILT_IN, preset_changes
from linuxblaster_control.protocol.rules import GlobalStatus
from linuxblaster_control.ui.availability import Availability
from linuxblaster_control.ui.icon import app_icon
from linuxblaster_control.ui.tray import Tray, start_tray_when_ready

from tests.ui.test_panes import FakeController


class FakeWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.hide_on_close = False
        self.minimize_to_tray = False


def make(qtbot):
    window, controller = FakeWindow(), FakeController()
    qtbot.addWidget(window)
    no_user_presets = lambda: ([], [])  # noqa: E731  (don't read the real preset folder)
    return Tray(window, controller, app_icon(), load_presets=no_user_presets), window, controller


def test_icon_loads():
    assert not app_icon().isNull()


def test_menu(qtbot):
    tray, _, _ = make(qtbot)
    texts = [action.text() for action in tray.menu.actions() if not action.isSeparator()]
    assert texts == ["Show window", "SBX", "EQ preset", "Quit"]
    assert [action.text() for action in tray.presets_menu.actions()] == [p.name for p in BUILT_IN]


def test_left_click_toggles_the_window(qtbot):
    tray, window, _ = make(qtbot)
    tray.icon.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
    assert window.isVisible()
    tray.icon.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
    assert not window.isVisible()


def test_sbx_follows_the_device_and_switches_it(qtbot):
    tray, _, controller = make(qtbot)
    tray.show_availability(Availability(True, True, ""))
    tray.show_state(frozenset({"status"}), DeviceState(status=GlobalStatus(sbx=True, scout=False, noise_reduction=False)))
    assert tray.sbx_action.isChecked()
    tray.sbx_action.trigger()  # unchecks
    assert controller.calls == [("set_sbx", False)]


def test_sbx_and_presets_are_disabled_until_available(qtbot):
    tray, _, _ = make(qtbot)
    assert not tray.sbx_action.isEnabled() and not tray.presets_menu.isEnabled()
    tray.show_availability(Availability(True, True, ""))
    assert tray.sbx_action.isEnabled() and tray.presets_menu.isEnabled()
    tray.show_availability(Availability(False, False, ""))
    assert not tray.sbx_action.isEnabled() and not tray.presets_menu.isEnabled()


def test_scout_allows_sbx_but_not_presets(qtbot):
    tray, _, _ = make(qtbot)
    tray.show_availability(Availability(False, True, "scout"))
    assert tray.sbx_action.isEnabled() and not tray.presets_menu.isEnabled()


def test_notify_shows_the_messages_in_one_balloon(qtbot):
    tray, _, _ = make(qtbot)
    shown = []
    tray.icon.showMessage = lambda title, text: shown.append((title, text))
    tray.notify(["one", "two"])
    assert shown == [("Linuxblaster Control", "one\ntwo")]


def test_preset_from_the_tray(qtbot):
    tray, _, controller = make(qtbot)
    metal = next(action for action in tray.presets_menu.actions() if action.text() == "Metal")
    metal.trigger()
    assert controller.calls == [("apply_changes", preset_changes(next(p for p in BUILT_IN if p.name == "Metal")))]


def test_start_hidden_when_the_tray_is_ready(qtbot):
    tray, window, _ = make(qtbot)
    start_tray_when_ready(tray, window, start_hidden=True, minimize_to_tray=False, is_available=lambda: True)
    assert window.hide_on_close and not window.isVisible()


def test_without_a_tray_the_window_shows_after_the_timeout(qtbot):
    tray, window, _ = make(qtbot)
    start_tray_when_ready(tray, window, start_hidden=True, minimize_to_tray=False, is_available=lambda: False, timeout_ms=50, interval_ms=10)
    qtbot.waitUntil(window.isVisible, timeout=2000)
    assert not window.hide_on_close
