"""The equalizer card: switch, presets, response curve, preamp and band sliders."""

from functools import partial

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QInputDialog, QLabel, QMessageBox, QPushButton, QVBoxLayout

from linuxblaster_control.autoeq.fit import BAND_KEYS
from linuxblaster_control.eq.presets import (
    BUILT_IN,
    PresetError,
    current_preset,
    delete_user_preset,
    find_user_preset,
    load_user_presets,
    preset_changes,
    save_user_preset,
)
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.ui.controls import ValueSlider
from linuxblaster_control.ui.eq_curve import EqCurve
from linuxblaster_control.ui.feature_controls import decibels, feature_control

CUSTOM = "Custom"  # shown when the EQ matches no preset
SMART_VOLUME_HINT = "Smart Volume is on: it evens out loudness and makes EQ changes harder to hear."


def _short_label(key: str) -> str:
    """The band's frequency without its unit, e.g. "62 Hz" -> "62", "1 kHz" -> "1k"."""
    return FEATURES[key].label.replace(" Hz", "").replace(" kHz", "k")


# Narrow labels for the vertical sliders.
SHORT_LABELS = {"eq_preamp": "Pre"} | {key: _short_label(key) for key in BAND_KEYS}


def _ask_name_with_a_dialog(parent) -> str | None:
    name, ok = QInputDialog.getText(parent, "Save preset", "Name for this equalizer preset:")
    return name if ok else None


def _confirm_with_a_dialog(parent, text: str) -> bool:
    answer = QMessageBox.question(parent, "Replace preset", text)
    return answer == QMessageBox.StandardButton.Yes


class _PresetBox(QComboBox):
    """A combo box that ignores the mouse wheel.

    Qt sends `activated` when the wheel changes a closed box, which would
    write a preset to the device while the user only scrolls the page.
    """

    def wheelEvent(self, event) -> None:
        event.ignore()  # lets the scroll area scroll instead


class EqPanel(QFrame):
    message = Signal(str)  # something to tell the user briefly
    autoeq_requested = Signal()

    def __init__(self, controller, presets_dir=None, ask_name=None, confirm=None):
        super().__init__()
        self.setObjectName("card")
        self._controller = controller
        self._presets_dir = presets_dir
        self._ask_name = ask_name or (lambda: _ask_name_with_a_dialog(self))
        self._confirm = confirm or (lambda text: _confirm_with_a_dialog(self, text))
        self._values: dict = {}
        self._available = True
        self._user_presets = []
        self.controls: dict = {}

        title = QLabel("Equalizer")
        title.setProperty("role", "heading")
        self.switch = feature_control("eq")
        self.switch.setText("")
        self.switch.value_chosen.connect(partial(controller.set_feature, "eq"))
        self.controls["eq"] = self.switch
        self.presets = _PresetBox()
        self.presets.setPlaceholderText(CUSTOM)
        self.presets.setMinimumWidth(150)
        self.presets.activated.connect(self._apply_preset)
        self.presets.currentIndexChanged.connect(self._update_delete_button)
        self.save_button = QPushButton("Save as…")
        self.save_button.setEnabled(False)  # until the device has told us the values
        self.save_button.clicked.connect(self._save_current)
        self.delete_button = QPushButton("Delete")
        self.delete_button.clicked.connect(self._delete_selected)
        self.autoeq_button = QPushButton("AutoEq…")
        self.autoeq_button.clicked.connect(self.autoeq_requested.emit)

        header = QHBoxLayout()
        header.addWidget(self.switch)
        header.addWidget(title)
        header.addStretch(1)
        for widget in (self.presets, self.save_button, self.delete_button, self.autoeq_button):
            header.addWidget(widget)

        self.curve = EqCurve()
        bands = QHBoxLayout()
        for key in ["eq_preamp", *BAND_KEYS]:
            feature = FEATURES[key]
            slider = ValueSlider(SHORT_LABELS[key], feature.minimum, feature.maximum, feature.step, decibels, layout="column")
            slider.value_chosen.connect(partial(controller.set_feature, key))
            self.controls[key] = slider
            bands.addWidget(slider)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.addLayout(header)
        self.smart_volume_hint = QLabel(SMART_VOLUME_HINT)
        self.smart_volume_hint.setProperty("role", "note")
        self.smart_volume_hint.setWordWrap(True)
        self.smart_volume_hint.hide()
        layout.addWidget(self.smart_volume_hint)
        layout.addWidget(self.curve)
        layout.addLayout(bands)
        self.reload_presets()

    # --- presets ---------------------------------------------------------------

    def reload_presets(self, select: str | None = None) -> None:
        self._user_presets, warnings = load_user_presets(self._presets_dir)
        for warning in warnings:
            self.message.emit(warning)
        self.presets.clear()
        for preset in [*BUILT_IN, *self._user_presets]:
            self.presets.addItem(preset.name, preset)
        if select is not None:
            self.presets.setCurrentIndex(self.presets.findText(select))
        else:
            self._select_matching()
        self._update_delete_button()

    def _apply_preset(self, index: int) -> None:
        self._controller.apply_changes(preset_changes(self.presets.itemData(index)))

    def _save_current(self) -> None:
        if "eq_preamp" not in self._values:
            self.message.emit("The equalizer values are not known yet, so there is nothing to save.")
            return
        name = self._ask_name()
        if not name:
            return
        existing = find_user_preset(name, self._user_presets)
        if existing and not self._confirm(f"A preset named {existing.name!r} exists. Replace it?"):
            return
        gains = [self._values.get(key, 0.0) for key in BAND_KEYS]
        try:
            preset = save_user_preset(name, self._values["eq_preamp"], gains, self._presets_dir)
        except (PresetError, OSError) as error:
            self.message.emit(f"Could not save the preset: {error}")
            return
        self.reload_presets(select=preset.name)
        self.message.emit(f"Saved the preset {preset.name!r}.")

    def _delete_selected(self) -> None:
        preset = self.presets.currentData()
        if preset is None or preset.built_in:
            return
        try:
            delete_user_preset(preset)
        except PresetError as error:
            self.message.emit(str(error))
            return
        self.reload_presets()

    def _update_save_button(self) -> None:
        self.save_button.setEnabled(self._available and "eq_preamp" in self._values)

    def _update_delete_button(self, *_) -> None:
        preset = self.presets.currentData()
        self.delete_button.setEnabled(preset is not None and not preset.built_in)

    # --- values from the device ------------------------------------------------

    def show_values(self, values: dict) -> None:
        self._values = dict(values)
        for key, control in self.controls.items():
            if key in values:
                control.set_value(values[key])
        gains = [values.get(key, 0.0) for key in BAND_KEYS]
        self.curve.set_curve(values.get("eq_preamp", 0.0), gains, active=values.get("eq") == 1.0)
        self.smart_volume_hint.setVisible(values.get("smart_volume") == 1.0)
        self._update_save_button()
        self._select_matching()

    def _select_matching(self) -> None:
        match = current_preset(self._values, [*BUILT_IN, *self._user_presets])
        self.presets.setCurrentIndex(self.presets.findText(match.name) if match else -1)

    def set_available(self, available: bool) -> None:
        self._available = available
        for control in self.controls.values():
            control.set_available(available)
        self.presets.setEnabled(available)
        self.autoeq_button.setEnabled(available)
        self._update_save_button()
        if available:
            self._update_delete_button()
        else:
            self.delete_button.setEnabled(False)
