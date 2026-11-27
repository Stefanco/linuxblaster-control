from linuxblaster_control.device.state import DeviceState
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import GlobalStatus
from linuxblaster_control.ui.availability import effect_availability
from linuxblaster_control.ui.panes import MixerPane, PlaybackPane, RecordingPane, SbxPane


class FakeController:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *args: self.calls.append((name, *args))


def state():
    values = {key: 0.0 for key in FEATURES}
    values["bass"] = 1.0
    values["eq_62hz"] = 3.0
    return DeviceState(values=values, status=GlobalStatus(True, False, True), output=0x02, dac_filter=0x01)


def test_sbx_pane_shows_values_and_sends_changes(qtbot):
    controller = FakeController()
    pane = SbxPane(controller)
    qtbot.addWidget(pane)
    pane.show_device(frozenset(FEATURES), state())
    pane.show_status(state().status)
    assert pane.device_controls["bass"].isChecked()
    assert pane.device_controls["eq_62hz"].value_text.text() == "+3.0 dB"
    pane.device_controls["bass"].click()
    pane.sbx.click()
    assert controller.calls == [("set_feature", "bass", 0.0), ("set_sbx", False)]


def test_sbx_pane_availability(qtbot):
    pane = SbxPane(FakeController())
    qtbot.addWidget(pane)
    pane.show_device(frozenset(FEATURES), state())
    pane.show_status(GlobalStatus(False, True, False))
    pane.show_availability(effect_availability(GlobalStatus(False, True, False), direct_mode=False))
    assert not pane.device_controls["bass"].isEnabled()
    assert "Scout button" in pane.note.text()
    assert pane.sbx.isEnabled()  # SBX on is the way out of Scout


def test_playback_pane(qtbot):
    controller = FakeController()
    pane = PlaybackPane(controller)
    qtbot.addWidget(pane)
    pane.show_device(frozenset({"output", "dac_filter"}), state())
    pane.show_mixer(frozenset({"clock_source"}), {"clock_source": 1})
    assert pane.output.combo.currentText() == "Speakers"
    assert pane.direct_mode.isChecked()
    pane.direct_mode.click()  # switch Direct Mode off
    pane.dac_filter.combo.activated.emit(2)  # third item
    assert controller.calls[0] == ("set_direct_mode", False)
    assert controller.calls[1][:2] == ("set_choice", "dac_filter")


def test_recording_and_mixer_panes(qtbot):
    controller = FakeController()
    recording, mixer = RecordingPane(controller), MixerPane(controller)
    qtbot.addWidget(recording)
    qtbot.addWidget(mixer)
    values = {"capture_source": 1, "record_mic_volume": -6.0, "speaker_volume": -31.0, "speaker_switch": True}
    recording.show_mixer(frozenset(values), values)
    mixer.show_mixer(frozenset(values), values)
    assert recording.mixer_controls["capture_source"].combo.currentText() == "External Mic"
    assert mixer.mixer_controls["speaker_volume"].value_text.text() == "-31.0 dB"
    mixer.mixer_controls["speaker_switch"].click()
    assert controller.calls == [("set_mixer", "speaker_switch", 0.0)]
