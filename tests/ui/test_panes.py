from linuxblaster_control.device.state import DeviceState
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import GlobalStatus
from linuxblaster_control.ui.availability import effect_availability
from linuxblaster_control.ui.panes import MixerPane, PlaybackPane, RecordingPane, SbxPane


class FakeController:
    def __init__(self):
        self.calls = []

    class _Signal:
        def __init__(self):
            self.emitted = []

        def emit(self, text):
            self.emitted.append(text)

    def __getattr__(self, name):
        if name == "message":
            value = FakeController._Signal()
            self.__dict__["message"] = value
            return value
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


def test_sbx_pane_has_the_eq_card_and_effect_cards(qtbot):
    from linuxblaster_control.ui.effect_card import EffectCard
    from linuxblaster_control.ui.eq_panel import EqPanel

    pane = SbxPane(FakeController())
    qtbot.addWidget(pane)
    assert isinstance(pane.eq_panel, EqPanel)
    assert len(pane.findChildren(EffectCard)) == 5
    assert {"eq", "eq_62hz", "bass", "surround_distance"} <= set(pane.device_controls)
    pane.show_device(frozenset(FEATURES), state())
    assert pane.eq_panel.controls["eq_62hz"].value_text.text() == "+3.0 dB"


def test_other_panes_use_cards(qtbot):
    from PySide6.QtWidgets import QFrame

    pane = MixerPane(FakeController())
    qtbot.addWidget(pane)
    assert [frame for frame in pane.findChildren(QFrame) if frame.objectName() == "card"]


def test_sbx_pane_updates_the_eq_hint_when_smart_volume_changes(qtbot):
    pane = SbxPane(FakeController())
    qtbot.addWidget(pane)
    values = state()
    values.values["smart_volume"] = 1.0
    pane.show_device(frozenset({"smart_volume"}), values)
    assert not pane.eq_panel.smart_volume_hint.isHidden()


def test_reset_asks_and_applies_the_defaults(qtbot):
    from linuxblaster_control.protocol.defaults import RESET_CHANGES

    controller = FakeController()
    pane = SbxPane(controller, confirm=lambda text: True)
    qtbot.addWidget(pane)
    pane.reset_button.setEnabled(True)
    pane.reset_button.click()
    assert controller.calls == [("apply_changes", RESET_CHANGES)]


def test_reset_can_be_cancelled(qtbot):
    controller = FakeController()
    pane = SbxPane(controller, confirm=lambda text: False)
    qtbot.addWidget(pane)
    pane.reset_button.click()
    assert controller.calls == []


def test_reset_button_follows_the_availability(qtbot):
    pane = SbxPane(FakeController())
    qtbot.addWidget(pane)
    assert not pane.reset_button.isEnabled()  # nothing known yet
    pane.show_availability(effect_availability(GlobalStatus(sbx=True, scout=False, noise_reduction=True), False))
    assert pane.reset_button.isEnabled()
    pane.show_availability(effect_availability(GlobalStatus(sbx=True, scout=True, noise_reduction=True), False))
    assert not pane.reset_button.isEnabled()  # Scout
    pane.show_availability(effect_availability(GlobalStatus(sbx=True, scout=False, noise_reduction=True), True))
    assert not pane.reset_button.isEnabled()  # Direct Mode
