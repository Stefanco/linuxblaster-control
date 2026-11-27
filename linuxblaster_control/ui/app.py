"""Start the app: build the window and the bridges, wire them, run."""

import logging
import sys

from PySide6.QtWidgets import QApplication

from linuxblaster_control.cli import parse_args
from linuxblaster_control.device.worker import DeviceWorker
from linuxblaster_control.ui.controller import Controller
from linuxblaster_control.ui.device_bridge import DeviceBridge
from linuxblaster_control.ui.mixer_bridge import MixerBridge, open_g6_mixer
from linuxblaster_control.ui.icon import app_icon
from linuxblaster_control.ui.single_instance import SingleInstance
from linuxblaster_control.ui.startup import StartupProfile
from linuxblaster_control.ui.theme import apply_theme
from linuxblaster_control.ui.tray import Tray, start_tray_when_ready
from linuxblaster_control.ui.usb_warning import UsbFallbackWarning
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
    options = parse_args(sys.argv[1:] if argv is None else argv)
    if options.self_test:  # before anything that touches the device or the running app
        from linuxblaster_control.self_test import run

        return run()
    logging.basicConfig(
        level=logging.DEBUG if options.debug else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    app = QApplication.instance() or QApplication([sys.argv[0]])
    app.setApplicationName("linuxblaster-control")
    app.setDesktopFileName("linuxblaster-control")

    instance = SingleInstance()
    if not instance.acquire():
        shown = instance.ask_running_instance_to_show()
        print("Linuxblaster Control is already running" + ("; showed its window." if shown else "."), file=sys.stderr)
        return 0

    apply_theme(app)
    icon = app_icon()
    app.setWindowIcon(icon)
    window, device, mixer = build()
    instance.show_requested.connect(lambda: _bring_to_front(window))
    tray = Tray(window, window.controller, icon) if options.tray else None
    show_messages = _message_shower(window, tray)
    usb_warning = UsbFallbackWarning(show_messages)  # lives as long as main()
    device.connection_changed.connect(usb_warning.on_connection)
    if tray is not None:
        window.availability_changed.connect(tray.show_availability)
    if options.notes:
        show_messages(list(options.notes))
    if options.apply_profile is not None:
        startup = StartupProfile(options.apply_profile, window.controller, show_messages)
        device.state_changed.connect(startup.on_device_state)
        mixer.values_changed.connect(startup.on_mixer_values)
    app.aboutToQuit.connect(device.stop)
    app.aboutToQuit.connect(mixer.stop)
    app.aboutToQuit.connect(instance.release)
    device.start()
    mixer.start()
    if tray is not None:
        device.state_changed.connect(tray.show_state)
        start_tray_when_ready(tray, window, options.start_hidden, options.minimize_to_tray)
    else:
        window.show()
    return app.exec()


def _message_shower(window, tray):
    """Show messages in the window; with a tray and a hidden window, also as a balloon."""

    def show_messages(messages: list[str]) -> None:
        window.show_messages(messages)
        if tray is not None and not window.isVisible():
            tray.notify(messages)

    return show_messages


def _bring_to_front(window) -> None:
    window.showNormal()
    window.raise_()
    window.activateWindow()
