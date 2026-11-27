"""The panes of the main window: one column of controls per area."""

from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from linuxblaster_control.autoeq.fit import BAND_KEYS
from linuxblaster_control.protocol.defaults import RESET_CHANGES
from linuxblaster_control.protocol.features import DAC_FILTER, OUTPUT
from linuxblaster_control.ui.availability import Availability
from linuxblaster_control.ui.controller import DIRECT_MODE_ON
from linuxblaster_control.ui.controls import ChoiceBox, SwitchButton
from linuxblaster_control.ui.effect_card import EffectCard
from linuxblaster_control.ui.eq_panel import EqPanel
from linuxblaster_control.ui.feature_controls import feature_control, mixer_control

# Each effect: its switch, then its other settings.
EFFECTS = [
    ("surround", ["surround_level", "surround_distance"]),
    ("dialog_plus", ["dialog_plus_level"]),
    ("smart_volume", ["smart_volume_level"]),
    ("crystalizer", ["crystalizer_level"]),
    ("bass", ["bass_level"]),
]
EQ_KEYS = frozenset({"eq", "eq_preamp", *BAND_KEYS})
# The EQ card also shows a hint while Smart Volume is on.
EQ_PANEL_KEYS = EQ_KEYS | {"smart_volume"}
MONITOR_KEYS = ["monitor_line_in", "monitor_mic", "monitor_spdif"]
RECORD_KEYS = ["record_line_in", "record_mic", "record_spdif", "record_what_u_hear"]


RESET_QUESTION = (
    "Reset all SBX effects, the equalizer and noise reduction to the G6's own defaults?\n"
    "The output, DAC filter, mixer and Direct Mode stay as they are."
)


def _confirm_with_a_dialog(parent, text: str) -> bool:
    answer = QMessageBox.question(parent, "Reset All", text)
    return answer == QMessageBox.StandardButton.Yes


def _heading(text: str) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setProperty("role", "heading")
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
        self.note.setProperty("role", "note")
        self.note.hide()
        self._layout.setContentsMargins(18, 16, 18, 16)
        self._layout.setSpacing(12)
        self._layout.addWidget(self.note)
        self._target = self._layout

    # --- building --------------------------------------------------------------

    def add_heading(self, text: str) -> None:
        self._layout.addWidget(_heading(text))

    def begin_card(self, title: str) -> None:
        """Following controls go into a new card with this title."""
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.addWidget(_heading(title))
        self._layout.addWidget(card)
        self._target = layout

    def add_widget(self, widget) -> None:
        self._target.addWidget(widget)

    def add_feature(self, key: str) -> None:
        control = feature_control(key)
        control.value_chosen.connect(partial(self._controller.set_feature, key))
        self.device_controls[key] = control
        self._target.addWidget(control)

    def add_mixer(self, key: str) -> None:
        control = mixer_control(key)
        control.value_chosen.connect(partial(self._controller.set_mixer, key))
        self.mixer_controls[key] = control
        self._target.addWidget(control)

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
    def __init__(self, controller, confirm=None):
        super().__init__("SBX effects and equalizer", controller)
        self.sbx = SwitchButton("SBX")
        self.sbx.value_chosen.connect(lambda value: controller.set_sbx(value >= 0.5))
        self._confirm = confirm or (lambda text: _confirm_with_a_dialog(self, text))
        self.reset_button = QPushButton("Reset All")
        self.reset_button.setEnabled(False)  # until the G6 says effects are available
        self.reset_button.clicked.connect(self._reset_all)
        header = QHBoxLayout()
        header.addWidget(self.sbx)
        header.addStretch(1)
        header.addWidget(self.reset_button)
        self._layout.addLayout(header)
        self.eq_panel = EqPanel(controller)
        self.eq_panel.message.connect(controller.message.emit)
        self.add_widget(self.eq_panel)
        self.device_controls.update(self.eq_panel.controls)
        grid = QGridLayout()
        grid.setSpacing(12)
        for index, (switch, settings) in enumerate(EFFECTS):
            card = EffectCard(switch, settings, controller)
            self.device_controls.update(card.controls)
            grid.addWidget(card, index // 3, index % 3)
        self._layout.addLayout(grid)
        self.finish()

    def _reset_all(self) -> None:
        if self._confirm(RESET_QUESTION):
            self._controller.apply_changes(RESET_CHANGES)

    def show_device(self, keys, state) -> None:
        super().show_device(keys, state)
        if keys & EQ_PANEL_KEYS:
            self.eq_panel.show_values(state.values)

    def show_status(self, status) -> None:
        self.sbx.set_value(1.0 if status.sbx else 0.0)

    def show_availability(self, availability: Availability) -> None:
        for control in self.device_controls.values():
            control.set_available(availability.effects)
        self.eq_panel.set_available(availability.effects)
        self.reset_button.setEnabled(availability.effects)
        self.sbx.set_available(availability.sbx)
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
        self.begin_card("Output")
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
        self.begin_card("Microphone")
        self.add_feature("noise_reduction")
        self.add_feature("noise_reduction_level")
        self.begin_card("Recording source and levels")
        self.add_mixer("capture_source")
        for key in RECORD_KEYS:
            self.add_mixer(key + "_switch")
            self.add_mixer(key + "_volume")
        self.finish()


class MixerPane(SettingsPane):
    def __init__(self, controller):
        super().__init__("Mixer", controller)
        self.begin_card("Output")
        self.add_mixer("speaker_switch")
        self.add_mixer("speaker_volume")
        self.begin_card("Monitoring (hear an input on the output)")
        for key in MONITOR_KEYS:
            self.add_mixer(key + "_switch")
            self.add_mixer(key + "_volume")
        self.finish()
