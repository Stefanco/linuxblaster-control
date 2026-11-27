"""The "Start at log-in" checkbox in the sidebar."""

from collections.abc import Callable

from PySide6.QtWidgets import QCheckBox

from linuxblaster_control import autostart


class AutostartBox(QCheckBox):
    def __init__(self, show_message: Callable[[str], None]):
        super().__init__("Start at log-in")
        self.setObjectName("autostart")  # styled in theme.py: a plain checkbox on the dark sidebar
        self.setToolTip("Starts hidden in the tray and applies the profile you loaded or saved last.")
        self._show_message = show_message
        self.setChecked(autostart.is_enabled())
        self.toggled.connect(self._switch)

    def _switch(self, on: bool) -> None:
        try:
            if on:
                autostart.enable()
            else:
                autostart.disable()
        except (OSError, ValueError) as error:
            self.blockSignals(True)  # going back must not try again
            self.setChecked(not on)
            self.blockSignals(False)
            self._show_message(f"Could not change autostart: {error}")
