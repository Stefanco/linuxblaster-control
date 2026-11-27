"""What the panes call to change something.

Device settings go to the device worker, mixer settings to the mixer.
Direct Mode needs both: it is a mixer control, and leaving it leaves the
speakers silent until the output is selected again (docs/protocol.md).
"""

from linuxblaster_control.mixer.controls import MIXER_CONTROLS

DIRECT_MODE_ON = MIXER_CONTROLS["clock_source"].items.index("Stereo Direct")
DIRECT_MODE_OFF = MIXER_CONTROLS["clock_source"].items.index("DSP Clock")


class Controller:
    def __init__(self, device, mixer):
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
