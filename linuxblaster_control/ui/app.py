"""Start the app: build the window and the bridges, wire them, run."""

import logging
import sys

from PySide6.QtWidgets import QApplication

from linuxblaster_control.device.worker import DeviceWorker
from linuxblaster_control.ui.controller import Controller
from linuxblaster_control.ui.device_bridge import DeviceBridge
from linuxblaster_control.ui.mixer_bridge import MixerBridge, open_g6_mixer
from linuxblaster_control.ui.theme import apply_theme
from linuxblaster_control.ui.window import MainWindow


def build(make_worker=DeviceWorker, open_mixer=open_g6_mixer):
    """The window and its bridges, connected (not started). Tests pass fakes."""
    device = DeviceBridge(make_worker=make_worker)
    mixer = MixerBridge(open_mixer=open_mixer)
    controller = Controller(device, mixer)
    window = MainWindow(controller)
    controller.message.connect(window.show_message)
    device.connection_changed.connect(window.show_connection)
    device.state_changed.connect(window.show_device_state)
    device.write_failed.connect(window.show_write_failed)
    mixer.values_changed.connect(window.show_mixer_values)
    mixer.available_changed.connect(window.show_mixer_available)
    return window, device, mixer


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    app = QApplication(argv if argv is not None else sys.argv)
    apply_theme(app)
    window, device, mixer = build()
    app.aboutToQuit.connect(device.stop)
    app.aboutToQuit.connect(mixer.stop)
    window.show()
    device.start()
    mixer.start()
    return app.exec()
