"""Small controls that show a device value and report what the user chooses.

Rules for all of them:
- A shown value always comes from the device (set_value). Setting a value
  never emits value_chosen; only the user's input does.
- A control stays disabled until the device has reported a value, and while
  the setting is not available (set_available).
"""

from collections.abc import Callable

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QSlider, QVBoxLayout, QWidget

from linuxblaster_control.ui import theme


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


LAYOUTS = ("row", "column", "stacked")


class ValueSlider(QWidget, _DeviceValue):
    """A labelled slider. While the user drags, device updates wait until release."""

    value_chosen = Signal(float)

    def __init__(self, label: str, minimum: float, maximum: float, step: float, describe: Callable[[float], str], layout: str = "row"):
        """layout: "row" (label, slider, value), "column" (a vertical EQ band) or "stacked" (narrow cards)."""
        if layout not in LAYOUTS:
            raise ValueError(f"layout must be one of {LAYOUTS}, not {layout!r}")
        super().__init__()
        self._minimum = minimum
        self._step = step
        self._describe = describe
        self._pending: float | None = None
        self.label = _plain_label(label)
        orientation = Qt.Orientation.Vertical if layout == "column" else Qt.Orientation.Horizontal
        self.slider = QSlider(orientation)
        self.slider.setRange(0, round((maximum - minimum) / step))
        self.value_text = _plain_label("—")
        if layout == "column":
            # A band of a hardware-style EQ: value on top, slider, name below.
            self.slider.setMinimumHeight(140)
            layout = QVBoxLayout(self)
            for text in (self.value_text, self.label):
                text.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            layout.addWidget(self.value_text)
            layout.addWidget(self.slider, 1, Qt.AlignmentFlag.AlignHCenter)
            layout.addWidget(self.label)
        elif layout == "stacked":
            # For narrow cards: name and value on one row, the slider below at full width.
            layout = QVBoxLayout(self)
            top = QHBoxLayout()
            top.addWidget(self.label, 1)
            top.addWidget(self.value_text)
            layout.addLayout(top)
            layout.addWidget(self.slider)
        else:
            self.value_text.setMinimumWidth(70)
            layout = QHBoxLayout(self)
            layout.addWidget(self.label, 2)
            layout.addWidget(self.slider, 5)
            layout.addWidget(self.value_text, 1)
        layout.setContentsMargins(0, 0, 0, 0)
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
    """An on/off control drawn as a toggle switch. Emits 1.0 (on) or 0.0 (off)."""

    value_chosen = Signal(float)
    TRACK_WIDTH = 36
    TRACK_HEIGHT = 20
    GAP = 8

    def __init__(self, label: str):
        super().__init__(label)
        # clicked is only sent for the user's clicks, not for setChecked().
        self.clicked.connect(self._on_clicked)
        self._update_enabled()

    def set_value(self, value: float) -> None:
        self.setChecked(value >= 0.5)
        self._mark_known()

    def sizeHint(self) -> QSize:
        text_width = self.fontMetrics().horizontalAdvance(self.text())
        height = max(self.TRACK_HEIGHT, self.fontMetrics().height()) + 4
        return QSize(self.TRACK_WIDTH + self.GAP + text_width + 2, height)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def _track_colour(self) -> str:
        if not self.isEnabled():
            return theme.BORDER
        return theme.ACCENT if self.isChecked() else theme.DISABLED

    def hitButton(self, pos) -> bool:
        return self.rect().contains(pos)  # the whole widget, not just Qt's checkbox square

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        enabled, on = self.isEnabled(), self.isChecked()
        top = (self.height() - self.TRACK_HEIGHT) / 2
        track = QRectF(0, top, self.TRACK_WIDTH, self.TRACK_HEIGHT)
        if self.hasFocus():
            # Keyboard users see where they are: a 1 px accent ring around the track.
            painter.setPen(QPen(QColor(theme.ACCENT), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(track.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
            track = track.adjusted(2, 2, -2, -2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self._track_colour()))
        painter.drawRoundedRect(track, track.height() / 2, track.height() / 2)
        knob = self.TRACK_HEIGHT - 4
        knob_left = self.TRACK_WIDTH - knob - 2 if on else 2
        painter.setBrush(QColor("#ffffff" if enabled else theme.MUTED))
        painter.drawEllipse(QRectF(knob_left, top + 2, knob, knob))
        painter.setPen(QColor(theme.TEXT if enabled else theme.DISABLED))
        text_area = QRectF(self.TRACK_WIDTH + self.GAP, 0, self.width() - self.TRACK_WIDTH - self.GAP, self.height())
        painter.drawText(text_area, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())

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
