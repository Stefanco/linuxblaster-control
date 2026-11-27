"""Render the main window offscreen to a PNG, with sample values. No device needed.

Usage:
    QT_QPA_PLATFORM=offscreen python -m linuxblaster_control.tools.screenshot OUT.png [--pane N]
"""

import argparse
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from linuxblaster_control.device.state import Connection, DeviceState
from linuxblaster_control.eq.presets import BUILT_IN, preset_changes
from linuxblaster_control.mixer.controls import MIXER_CONTROLS, MixerKind
from linuxblaster_control.protocol.features import FEATURES
from linuxblaster_control.protocol.rules import GlobalStatus
from linuxblaster_control.ui.theme import apply_theme
from linuxblaster_control.ui.window import MainWindow


class _NoController:
    """Accepts every request and does nothing: the screenshot only shows values."""

    class _Signal:
        def emit(self, *args):
            pass

        def connect(self, *args):
            pass

    message = _Signal()

    def __getattr__(self, name):
        return lambda *args: None


def sample_state() -> DeviceState:
    values = {key: 0.0 for key in FEATURES}
    values.update(surround=1.0, surround_level=0.4, surround_distance=80.0, crystalizer_level=0.5, bass=1.0, bass_level=0.6)
    values.update(preset_changes(next(preset for preset in BUILT_IN if preset.name == "Metal")))
    return DeviceState(Connection.CONNECTED, values, GlobalStatus(sbx=True, scout=False, noise_reduction=True), 0x02, 0x01)


def sample_mixer() -> dict:
    values = {}
    for key, control in MIXER_CONTROLS.items():
        if control.kind is MixerKind.VOLUME:
            values[key] = -20.0
        elif control.kind is MixerKind.SWITCH:
            values[key] = True
        else:
            values[key] = 0
    return values


def render(path: Path, pane: int = 0) -> None:
    app = QApplication.instance() or QApplication([])
    apply_theme(app)
    window = MainWindow(_NoController())
    state = sample_state()
    window.show_connection(Connection.CONNECTED)
    window.show_device_state(frozenset(FEATURES) | {"status", "output", "dac_filter"}, state)
    mixer = sample_mixer()
    window.show_mixer_values(frozenset(mixer), mixer)
    window.nav.setCurrentRow(pane)
    window.resize(1100, 760)
    window.show()
    app.processEvents()
    window.grab().save(str(path))
    window.close()
    window.deleteLater()  # not left to the garbage collector (it crashes PySide6 6.8 on teardown)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render the main window to a PNG.")
    parser.add_argument("output", type=Path)
    parser.add_argument("--pane", type=int, default=0, help="0 SBX & EQ, 1 Playback, 2 Recording, 3 Mixer")
    args = parser.parse_args(argv)
    render(args.output, args.pane)
    return 0


if __name__ == "__main__":
    sys.exit(main())
