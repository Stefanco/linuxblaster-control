from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import GlobalStatus
from linuxblaster_control.ui.window import MainWindow

from tests.ui.test_panes import FakeController


def state(scout=False):
    return DeviceState(
        connection=Connection.CONNECTED,
        values={key: 0.0 for key in FEATURES},
        status=GlobalStatus(sbx=True, scout=scout, noise_reduction=True),
        output=0x02,
        dac_filter=0x01,
    )


def make(qtbot):
    window = MainWindow(FakeController())
    qtbot.addWidget(window)
    return window


def test_starts_on_the_connection_page(qtbot):
    window = make(qtbot)
    assert window.pages.currentIndex() == 0
    assert window.connection_page.text() == "Looking for the G6…"


def test_not_found_says_what_to_do(qtbot):
    window = make(qtbot)
    window.show_connection(Connection.NOT_FOUND)
    assert "No Sound BlasterX G6 found" in window.connection_page.text()


def test_connected_lost_connected(qtbot):
    window = make(qtbot)
    window.show_connection(Connection.CONNECTED)
    assert window.pages.currentIndex() == 1
    window.show_connection(Connection.NOT_FOUND)
    assert window.pages.currentIndex() == 0
    assert "No Sound BlasterX G6 found" in window.connection_page.text()
    window.show_connection(Connection.CONNECTED)
    assert window.pages.currentIndex() == 1
    assert window.status_text.text() == "G6: connected"


def test_no_permission_says_what_to_do(qtbot):
    window = make(qtbot)
    window.show_connection(Connection.NO_PERMISSION)
    assert "access rule" in window.connection_page.text()


def test_connected_shows_the_panes_and_values(qtbot):
    window = make(qtbot)
    window.show_connection(Connection.CONNECTED)
    window.show_device_state(frozenset(FEATURES) | {"status", "output", "dac_filter"}, state())
    assert window.pages.currentIndex() == 1
    assert window.sbx_pane.device_controls["bass"].isEnabled()
    assert "Speakers" in window.status_text.text()


def test_scout_disables_the_effects(qtbot):
    window = make(qtbot)
    window.show_device_state(frozenset(FEATURES) | {"status"}, state(scout=True))
    assert not window.sbx_pane.device_controls["bass"].isEnabled()


def test_direct_mode_disables_the_effects(qtbot):
    window = make(qtbot)
    window.show_connection(Connection.CONNECTED)
    window.show_device_state(frozenset(FEATURES) | {"status"}, state())
    window.show_mixer_values(frozenset({"clock_source"}), {"clock_source": 1})
    assert not window.sbx_pane.device_controls["bass"].isEnabled()
    assert "Direct Mode" in window.sbx_pane.note.text()


def test_mixer_missing_disables_mixer_controls(qtbot):
    window = make(qtbot)
    window.show_mixer_values(frozenset({"speaker_volume"}), {"speaker_volume": -31.0})
    window.show_mixer_available(False)
    assert not window.mixer_pane.mixer_controls["speaker_volume"].isEnabled()


def test_write_failed_is_shown(qtbot):
    window = make(qtbot)
    window.show_write_failed("bass", "not connected")
    assert "Bass" in window.statusBar().currentMessage()


def test_navigation(qtbot):
    window = make(qtbot)
    window.nav.setCurrentRow(2)
    assert window.stack.currentIndex() == 2


def test_scout_keeps_the_sbx_switch_enabled(qtbot):
    window = make(qtbot)
    window.show_connection(Connection.CONNECTED)
    window.show_device_state(frozenset(FEATURES) | {"status"}, state(scout=True))
    assert window.sbx_pane.sbx.isEnabled()
    assert "Switch SBX on" in window.sbx_pane.note.text()


def test_direct_mode_disables_the_sbx_switch_too(qtbot):
    window = make(qtbot)
    window.show_device_state(frozenset(FEATURES) | {"status"}, state())
    window.show_mixer_values(frozenset({"clock_source"}), {"clock_source": 1})
    assert not window.sbx_pane.sbx.isEnabled()


def test_write_failures_use_readable_names(qtbot):
    window = make(qtbot)
    window.show_write_failed("reselect_output", "not connected")
    assert window.statusBar().currentMessage() == "Could not change the output: not connected"
    window.show_write_failed("sbx", "not connected")
    assert window.statusBar().currentMessage() == "Could not change SBX: not connected"


def test_show_message(qtbot):
    window = make(qtbot)
    window.show_message("hello")
    assert window.statusBar().currentMessage() == "hello"


def test_mixer_missing_says_so_on_the_mixer_panes(qtbot):
    window = make(qtbot)
    window.show_mixer_available(False)
    assert "mixer is not available" in window.mixer_pane.note.text()
    assert "mixer is not available" in window.recording_pane.note.text()
    window.show_mixer_available(True)
    assert window.mixer_pane.note.text() == "" and window.recording_pane.note.text() == ""


def test_losing_the_mixer_resets_direct_mode(qtbot):
    window = make(qtbot)
    window.show_connection(Connection.CONNECTED)
    window.show_device_state(frozenset(FEATURES) | {"status"}, state())
    window.show_mixer_values(frozenset({"clock_source"}), {"clock_source": 1})
    assert not window.sbx_pane.device_controls["bass"].isEnabled()
    window.show_mixer_available(False)
    assert window.sbx_pane.device_controls["bass"].isEnabled()
    assert "Direct Mode" not in window.status_text.text()


def test_sidebar_has_title_navigation_and_status(qtbot):
    window = make(qtbot)
    assert window.title.text() == "Linuxblaster"
    assert window.nav.objectName() == "nav"
    assert window.status_text.parent() is window.sidebar


def test_panes_never_scroll_sideways(qtbot):
    from PySide6.QtCore import Qt

    window = make(qtbot)
    for index in range(window.stack.count()):
        assert window.stack.widget(index).horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff


def test_autoeq_dialog_opens_with_the_output(qtbot):
    opened = []
    window = MainWindow(FakeController(), open_autoeq=lambda output_is_speakers: opened.append(output_is_speakers))
    qtbot.addWidget(window)
    window.show_connection(Connection.CONNECTED)
    window.show_device_state(frozenset(FEATURES) | {"status", "output"}, state())
    window.sbx_pane.eq_panel.autoeq_button.click()
    assert opened == [True]  # the sample state's output is Speakers


def test_profile_buttons_use_the_pickers(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    path = tmp_path / "p.json"
    window = MainWindow(FakeController(), pick_save_path=lambda: path, pick_open_path=lambda: None)
    qtbot.addWidget(window)
    window.show_device_state(frozenset(FEATURES) | {"status", "output", "dac_filter"}, state())
    window.show_mixer_values(frozenset({"capture_source"}), {"capture_source": 0})
    window.save_profile_button.click()
    assert path.exists()
    window.load_profile_button.click()  # picker cancelled: nothing happens


def connected_window(qtbot, **kwargs):
    window = MainWindow(FakeController(), **kwargs)
    qtbot.addWidget(window)
    window.show_device_state(frozenset(FEATURES) | {"status", "output"}, state())
    return window


def test_autoeq_is_refused_while_effects_are_unavailable(qtbot):
    opened = []
    window = MainWindow(FakeController(), open_autoeq=opened.append)
    qtbot.addWidget(window)
    window.show_device_state(frozenset(FEATURES) | {"status", "output"}, state(scout=True))
    window.sbx_pane.eq_panel.autoeq_requested.emit()
    assert opened == []
    assert "Effects are not available right now" in window.statusBar().currentMessage()


def test_load_is_refused_until_the_state_is_known(qtbot, tmp_path):
    controller = FakeController()
    window = MainWindow(controller, pick_open_path=lambda: tmp_path / "p.json")
    qtbot.addWidget(window)
    window.load_profile_button.click()
    assert controller.calls == []
    assert "haven't been read yet" in window.statusBar().currentMessage()


def test_load_in_scout_mode_loads_and_warns(qtbot, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    path = tmp_path / "p.json"
    window = connected_window(qtbot, pick_save_path=lambda: path, pick_open_path=lambda: path)
    window.show_mixer_values(frozenset({"capture_source"}), {"capture_source": 0})
    window.save_profile_button.click()
    window.show_device_state(frozenset({"status"}), state(scout=True))
    window.load_profile_button.click()
    assert any(call[0] == "apply_changes" for call in window._controller.calls)
    assert "Scout Mode is on" in window.statusBar().currentMessage()


def test_several_messages_share_one_status_bar_message(qtbot):
    window = connected_window(qtbot)
    window.show_messages(["One.", "Two."])
    assert window.statusBar().currentMessage() == "One. Two."


def test_close_hides_when_a_tray_is_active(qtbot):
    window = make(qtbot)
    window.show()
    window.hide_on_close = True
    assert window.close() is False  # the close was turned into a hide
    assert not window.isVisible()


def test_close_quits_without_a_tray(qtbot):
    window = make(qtbot)
    window.show()
    assert window.close() is True


def test_controller_is_available_for_the_tray(qtbot):
    controller = FakeController()
    window = MainWindow(controller)
    qtbot.addWidget(window)
    assert window.controller is controller


def test_allow_access_button_only_without_a_rule(qtbot):
    from linuxblaster_control.access import InstallResult

    installed = []
    window = MainWindow(
        FakeController(),
        rule_installed=lambda: False,
        install_rule=lambda: installed.append(True) or InstallResult(True, "Access allowed."),
        run=lambda work, on_done, on_failed: on_done(work()),
    )
    qtbot.addWidget(window)
    window.show_connection(Connection.NO_PERMISSION)
    assert not window.allow_access_button.isHidden()
    window.allow_access_button.click()
    assert installed == [True]
    assert "Access allowed" in window.connection_page.text()


def test_rule_installed_but_no_permission_explains(qtbot):
    window = MainWindow(FakeController(), rule_installed=lambda: True)
    qtbot.addWidget(window)
    window.show_connection(Connection.NO_PERMISSION)
    assert window.allow_access_button.isHidden()
    assert "plug it back in" in window.connection_page.text()


def test_availability_changed_is_emitted_and_false_without_the_g6(qtbot):
    window = make(qtbot)
    seen = []
    window.availability_changed.connect(seen.append)
    window.show_connection(Connection.NOT_FOUND)
    assert (seen[-1].effects, seen[-1].sbx) == (False, False)


def test_availability_follows_the_state_once_connected(qtbot):
    window = make(qtbot)
    seen = []
    window.availability_changed.connect(seen.append)
    window.show_connection(Connection.CONNECTED)
    window.show_device_state(frozenset({"status"}), state())
    assert (seen[-1].effects, seen[-1].sbx) == (True, True)
    window.show_connection(Connection.NOT_FOUND)  # a stale state must not count
    assert (seen[-1].effects, seen[-1].sbx) == (False, False)
