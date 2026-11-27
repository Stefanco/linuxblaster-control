"""What the panes call to change something.

Device settings go to the device worker, mixer settings to the mixer.
Direct Mode needs both: it is a mixer control, and leaving it leaves the
speakers silent until the output is selected again (docs/protocol.md).
"""

from PySide6.QtCore import QObject, Signal

from linuxblaster_control.mixer.controls import MIXER_CONTROLS
from linuxblaster_control.profiles.apply import apply_changes

DIRECT_MODE_ON = MIXER_CONTROLS["clock_source"].items.index("Stereo Direct")
DIRECT_MODE_OFF = MIXER_CONTROLS["clock_source"].items.index("DSP Clock")
DIRECT_MODE_OFF_MESSAGE = "Direct Mode off: output selected again so the speakers keep playing."


class Controller(QObject):
    message = Signal(str)  # something to tell the user briefly

    def __init__(self, device, mixer):
        super().__init__()
        self._device = device  # DeviceBridge
        self._mixer = mixer  # MixerBridge

    def set_feature(self, key: str, value: float) -> None:
        self._device.worker.set_feature(key, value)

    def set_sbx(self, on: bool) -> None:
        self._device.worker.set_sbx(on)

    def set_choice(self, key: str, code: int) -> None:
        self._device.worker.set_choice(key, code)

    def set_mixer(self, key: str, value) -> None:
        self._mixer.set(key, value)

    def set_direct_mode(self, on: bool) -> None:
        self._mixer.set("clock_source", DIRECT_MODE_ON if on else DIRECT_MODE_OFF)
        if not on:
            self._device.worker.reselect_output()
            self.message.emit(DIRECT_MODE_OFF_MESSAGE)

    def apply_changes(self, changes: dict) -> None:
        """Apply several settings at once (a preset, a profile) in the verified order."""
        for note in apply_changes(changes, self._device.worker, self._mixer):
            self.message.emit(note)
