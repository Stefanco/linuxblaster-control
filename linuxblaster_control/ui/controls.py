"""Small controls that show a device value and report what the user chooses.

Rules for all of them:
- A shown value always comes from the device (set_value). Setting a value
  never emits value_chosen; only the user's input does.
- A control stays disabled until the device has reported a value, and while
  the setting is not available (set_available).
"""

from collections.abc import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QSlider, QWidget


class _DeviceValue:
    """Enabled only when the device reported a value and the setting is available."""

    _known = False
    _available = True

    def set_available(self, available: bool) -> None:
        self._available = available
        self._update_enabled()

    def _mark_known(self) -> None:
        self._known = True
        self._update_enabled()

    def _update_enabled(self) -> None:
        self.setEnabled(self._known and self._available)


def _plain_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


class ValueSlider(QWidget, _DeviceValue):
    """A labelled slider. While the user drags, device updates wait until release."""

    value_chosen = Signal(float)

    def __init__(self, label: str, minimum: float, maximum: float, step: float, describe: Callable[[float], str]):
        super().__init__()
        self._minimum = minimum
        self._step = step
        self._describe = describe
        self._pending: float | None = None
        self.label = _plain_label(label)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, round((maximum - minimum) / step))
        self.value_text = _plain_label("—")
        self.value_text.setMinimumWidth(70)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.label, 2)
        layout.addWidget(self.slider, 5)
        layout.addWidget(self.value_text, 1)
        self.slider.valueChanged.connect(self._on_slider_moved)
        self.slider.sliderReleased.connect(self._on_released)
        self._update_enabled()

    def set_value(self, value: float) -> None:
        if self.slider.isSliderDown():
            # Don't fight the user's hand: show it when they let go,
            # unless they choose something newer meanwhile.
            self._pending = value
            return
        self._show(value)

    def _show(self, value: float) -> None:
        self.slider.blockSignals(True)  # a device update is not a user choice
        self.slider.setValue(round((value - self._minimum) / self._step))
        self.slider.blockSignals(False)
        self.value_text.setText(self._describe(value))
        self._mark_known()

    def _on_slider_moved(self, position: int) -> None:
        value = self._minimum + position * self._step
        self._pending = None  # the user's choice is newer than any waiting update
        self.value_text.setText(self._describe(value))
        self.value_chosen.emit(value)

    def _on_released(self) -> None:
        if self._pending is not None:
            value, self._pending = self._pending, None
            self._show(value)


class SwitchButton(QCheckBox, _DeviceValue):
    """An on/off control. Emits 1.0 (on) or 0.0 (off)."""

    value_chosen = Signal(float)

    def __init__(self, label: str):
        super().__init__(label)
        # clicked is only sent for the user's clicks, not for setChecked().
        self.clicked.connect(self._on_clicked)
        self._update_enabled()

    def set_value(self, value: float) -> None:
        self.setChecked(value >= 0.5)
        self._mark_known()

    def _on_clicked(self, checked: bool) -> None:
        self.value_chosen.emit(1.0 if checked else 0.0)


class ChoiceBox(QWidget, _DeviceValue):
    """A labelled list of options. Emits the chosen option's code."""

    value_chosen = Signal(int)

    def __init__(self, label: str, options: dict[int, str]):
        super().__init__()
        self.label = _plain_label(label)
        self.combo = QComboBox()
        for code, name in options.items():
            self.combo.addItem(name, code)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.label, 2)
        layout.addWidget(self.combo, 6)
        # activated is only sent for the user's choices, not for setCurrentIndex().
        self.combo.activated.connect(self._on_activated)
        self._update_enabled()

    def set_value(self, code: int) -> None:
        index = self.combo.findData(code)
        if index < 0:
            self.combo.setPlaceholderText(f"Unknown (0x{code:02x})")  # shown while nothing is selected
        self.combo.setCurrentIndex(index)
        self._mark_known()

    def _on_activated(self, index: int) -> None:
        self.value_chosen.emit(self.combo.itemData(index))
