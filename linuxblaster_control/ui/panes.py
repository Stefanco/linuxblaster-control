"""The panes of the main window: one column of controls per area."""

from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from linuxblaster_control.autoeq.fit import BAND_KEYS
from linuxblaster_control.protocol.features import DAC_FILTER, OUTPUT
from linuxblaster_control.ui.availability import Availability
from linuxblaster_control.ui.controller import DIRECT_MODE_ON
from linuxblaster_control.ui.controls import ChoiceBox, SwitchButton
from linuxblaster_control.ui.feature_controls import feature_control, mixer_control

# Each effect: its switch, then its other settings.
EFFECTS = [
    ("surround", ["surround_level", "surround_distance"]),
    ("dialog_plus", ["dialog_plus_level"]),
    ("smart_volume", ["smart_volume_level"]),
    ("crystalizer", ["crystalizer_level"]),
    ("bass", ["bass_level"]),
]
MONITOR_KEYS = ["monitor_line_in", "monitor_mic", "monitor_spdif"]
RECORD_KEYS = ["record_line_in", "record_mic", "record_spdif", "record_what_u_hear"]


def _heading(text: str) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    font = QFont(label.font())
    font.setBold(True)
    label.setFont(font)
    return label


class SettingsPane(QWidget):
    """A column of controls. Device and mixer values flow in; changes go to the controller."""

    def __init__(self, title: str, controller):
        super().__init__()
        self._controller = controller
        self.device_controls: dict = {}
        self.mixer_controls: dict = {}
        self._layout = QVBoxLayout(self)
        self._layout.addWidget(_heading(title))
        self.note = QLabel("")
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        self.note.hide()
        self._layout.addWidget(self.note)

    # --- building --------------------------------------------------------------

    def add_heading(self, text: str) -> None:
        self._layout.addWidget(_heading(text))

    def add_widget(self, widget) -> None:
        self._layout.addWidget(widget)

    def add_feature(self, key: str) -> None:
        control = feature_control(key)
        control.value_chosen.connect(partial(self._controller.set_feature, key))
        self.device_controls[key] = control
        self._layout.addWidget(control)

    def add_mixer(self, key: str) -> None:
        control = mixer_control(key)
        control.value_chosen.connect(partial(self._controller.set_mixer, key))
        self.mixer_controls[key] = control
        self._layout.addWidget(control)

    def finish(self) -> None:
        self._layout.addStretch(1)

    # --- values from the device -------------------------------------------------

    def show_device(self, keys, state) -> None:
        for key in keys:
            control = self.device_controls.get(key)
            if control is not None and key in state.values:
                control.set_value(state.values[key])

    def show_mixer(self, keys, values) -> None:
        for key in keys:
            control = self.mixer_controls.get(key)
            if control is not None and key in values:
                control.set_value(values[key])

    def set_note(self, text: str) -> None:
        self.note.setText(text)
        self.note.setVisible(bool(text))


class SbxPane(SettingsPane):
    def __init__(self, controller):
        super().__init__("SBX effects and equalizer", controller)
        self.sbx = SwitchButton("SBX")
        self.sbx.value_chosen.connect(lambda value: controller.set_sbx(value >= 0.5))
        self.add_widget(self.sbx)
        for switch, settings in EFFECTS:
            self.add_feature(switch)
            for key in settings:
                self.add_feature(key)
        self.add_heading("Equalizer")
        self.add_feature("eq")
        self.add_feature("eq_preamp")
        for key in BAND_KEYS:
            self.add_feature(key)
        self.finish()

    def show_status(self, status) -> None:
        self.sbx.set_value(1.0 if status.sbx else 0.0)

    def show_availability(self, availability: Availability) -> None:
        for control in self.device_controls.values():
            control.set_available(availability.effects)
        self.sbx.set_available(availability.effects)
        self.set_note(availability.note)


class PlaybackPane(SettingsPane):
    def __init__(self, controller):
        super().__init__("Playback", controller)
        self.output = ChoiceBox(OUTPUT.label, OUTPUT.options)
        self.output.value_chosen.connect(partial(controller.set_choice, OUTPUT.key))
        self.dac_filter = ChoiceBox(DAC_FILTER.label, DAC_FILTER.options)
        self.dac_filter.value_chosen.connect(partial(controller.set_choice, DAC_FILTER.key))
        self.direct_mode = SwitchButton("Direct Mode (bypasses all effects and EQ)")
        self.direct_mode.value_chosen.connect(lambda value: controller.set_direct_mode(value >= 0.5))
        for widget in (self.output, self.dac_filter, self.direct_mode):
            self.add_widget(widget)
        self.finish()

    def show_device(self, keys, state) -> None:
        if OUTPUT.key in keys and state.output is not None:
            self.output.set_value(state.output)
        if DAC_FILTER.key in keys and state.dac_filter is not None:
            self.dac_filter.set_value(state.dac_filter)

    def show_mixer(self, keys, values) -> None:
        if "clock_source" in keys and "clock_source" in values:
            self.direct_mode.set_value(1.0 if values["clock_source"] == DIRECT_MODE_ON else 0.0)

    def set_mixer_available(self, available: bool) -> None:
        self.direct_mode.set_available(available)


class RecordingPane(SettingsPane):
    def __init__(self, controller):
        super().__init__("Recording", controller)
        self.add_feature("noise_reduction")
        self.add_feature("noise_reduction_level")
        self.add_heading("Recording source and levels")
        self.add_mixer("capture_source")
        for key in RECORD_KEYS:
            self.add_mixer(key + "_switch")
            self.add_mixer(key + "_volume")
        self.finish()


class MixerPane(SettingsPane):
    def __init__(self, controller):
        super().__init__("Mixer", controller)
        self.add_mixer("speaker_switch")
        self.add_mixer("speaker_volume")
        self.add_heading("Monitoring (hear an input on the output)")
        for key in MONITOR_KEYS:
            self.add_mixer(key + "_switch")
            self.add_mixer(key + "_volume")
        self.finish()
