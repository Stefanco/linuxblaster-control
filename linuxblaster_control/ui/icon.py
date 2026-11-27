"""The app icon, shipped as ui/icon.svg."""

from importlib import resources

from PySide6.QtGui import QIcon


def app_icon() -> QIcon:
    with resources.as_file(resources.files("linuxblaster_control.ui") / "icon.svg") as path:
        return QIcon(str(path))
