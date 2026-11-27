"""The tray icon: show/hide the window, SBX, EQ presets, quit.

A left click shows or hides the window. With a tray, closing the window
only hides it (see MainWindow.hide_on_close).
"""

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from linuxblaster_control.eq.presets import BUILT_IN, load_user_presets, preset_changes

TRAY_WAIT_MS = 10_000  # at log-in the tray may appear a little after the app
TRAY_POLL_MS = 500


class Tray(QObject):
    def __init__(self, window, controller, icon, load_presets=load_user_presets):
        super().__init__()
        self._window = window
        self._controller = controller
        self._load_presets = load_presets
        self.icon = QSystemTrayIcon(icon)
        self.icon.setToolTip("Linuxblaster Control")
        self.menu = QMenu()
        self.show_action = self.menu.addAction("Show window")
        self.show_action.triggered.connect(self.toggle_window)
        self.sbx_action = self.menu.addAction("SBX")
        self.sbx_action.setCheckable(True)
        self.sbx_action.setEnabled(False)  # until the window says it can be used
        self.sbx_action.triggered.connect(lambda checked: controller.set_sbx(checked))
        self.presets_menu = self.menu.addMenu("EQ preset")
        self.presets_menu.setEnabled(False)
        self.menu.addSeparator()
        self.menu.addAction("Quit").triggered.connect(QApplication.quit)
        self.menu.aboutToShow.connect(self._refresh)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._on_activated)
        self._fill_presets()

    def show(self) -> None:
        self.icon.show()

    def toggle_window(self) -> None:
        if self._window.isVisible():
            self._window.hide()
        else:
            self._window.showNormal()
            self._window.raise_()
            self._window.activateWindow()

    def show_availability(self, availability) -> None:
        self.sbx_action.setEnabled(availability.sbx)
        self.presets_menu.setEnabled(availability.effects)

    def notify(self, messages: list[str]) -> None:
        """A balloon message, for start-up news while the window is hidden."""
        self.icon.showMessage("Linuxblaster Control", "\n".join(messages))

    def show_state(self, keys, state) -> None:
        if "status" in keys and state.status is not None:
            self.sbx_action.setChecked(state.status.sbx)  # setChecked doesn't emit triggered

    def _on_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_window()

    def _refresh(self) -> None:
        self.show_action.setText("Hide window" if self._window.isVisible() else "Show window")
        self._fill_presets()  # pick up presets saved since

    def _fill_presets(self) -> None:
        self.presets_menu.clear()
        user_presets, _ = self._load_presets()  # broken preset files are reported in the EQ panel
        for preset in [*BUILT_IN, *user_presets]:
            action = self.presets_menu.addAction(preset.name)
            # triggered passes `checked`; the default argument binds this preset
            action.triggered.connect(lambda _checked=False, preset=preset: self._apply_preset(preset))

    def _apply_preset(self, preset) -> None:
        self._controller.apply_changes(preset_changes(preset))


def start_tray_when_ready(
    tray: Tray,
    window,
    start_hidden: bool,
    minimize_to_tray: bool,
    is_available=QSystemTrayIcon.isSystemTrayAvailable,
    timeout_ms: int = TRAY_WAIT_MS,
    interval_ms: int = TRAY_POLL_MS,
) -> None:
    """Show the tray icon as soon as the desktop has a tray.

    Hidden start: wait up to timeout_ms for the tray; without one, show the
    window after all (otherwise the app would be unreachable).
    """
    if not start_hidden:
        window.show()
    waited_ms = 0

    def attempt() -> bool:
        if is_available():
            tray.show()
            window.hide_on_close = True
            window.minimize_to_tray = minimize_to_tray
            return True
        return False

    if attempt():
        return
    timer = QTimer(tray)
    timer.setInterval(interval_ms)

    def poll() -> None:
        nonlocal waited_ms
        waited_ms += interval_ms
        if attempt():
            timer.stop()
        elif waited_ms >= timeout_ms:
            timer.stop()
            if not window.isVisible():
                window.show()

    timer.timeout.connect(poll)
    timer.start()
