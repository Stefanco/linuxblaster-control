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
    assert "No Sound BlasterX G6 found" in window.connection_page.text()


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
