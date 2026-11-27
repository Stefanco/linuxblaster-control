"""The main window: navigation on the left, one pane at a time on the right.

Until the G6 is connected, a page says what's wrong and what to do.
"""

from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from linuxblaster_control import access
from linuxblaster_control.access import InstallResult
from linuxblaster_control.autoeq.cache import Cache, default_cache_dir
from linuxblaster_control.autoeq.database import load_bundled
from linuxblaster_control.autoeq.update import load_cached_index
from linuxblaster_control.device.state import Connection
from linuxblaster_control.protocol.commands import OUTPUT_SPEAKERS
from linuxblaster_control.protocol.features import FEATURES, OUTPUT
from linuxblaster_control.mixer.controls import MIXER_CONTROLS
from linuxblaster_control.profiles.paths import profiles_dir
from linuxblaster_control.ui.autostart_box import AutostartBox
from linuxblaster_control.ui.autoeq_dialog import AutoEqDialog
from linuxblaster_control.ui.background import run_in_background
from linuxblaster_control.ui.availability import EFFECTS_UNAVAILABLE, effect_availability
from linuxblaster_control.ui.controller import DIRECT_MODE_ON
from linuxblaster_control.ui.panes import MixerPane, PlaybackPane, RecordingPane, SbxPane
from linuxblaster_control.ui.profile_actions import load_profile, save_profile

CONNECTION_TEXT = {
    Connection.NOT_FOUND: "No Sound BlasterX G6 found.\n\nConnect it with a USB data cable and switch it on. "
    "The app connects by itself.",
    Connection.NO_PERMISSION: "No permission to control the G6.\n\nClick “Allow access” to install the "
    "access rule (asks for your password). Without it, see the README.",
    Connection.NOT_ANSWERING: "The G6 is not answering.\n\nUnplug it and plug it back in.",
}
RULE_PRESENT_TEXT = (
    "No permission to control the G6, although the access rule is installed.\n\n"
    "Unplug the G6 and plug it back in. Access is only given to the active local session "
    "(not over SSH or from another user's session)."
)
MESSAGE_MS = 5000
STARTING_TEXT = "Looking for the G6…"
MIXER_MISSING_NOTE = "The G6's mixer is not available (no G6 sound card, or python-pyalsa is missing)."
WRITE_LABELS = {"reselect_output": "the output", "sbx": "SBX"}
NAVIGATION = ["SBX & EQ", "Playback", "Recording", "Mixer"]


def _label(key: str) -> str:
    """What to call a setting that failed, in the user's words."""
    if key in WRITE_LABELS:
        return WRITE_LABELS[key]
    if key in FEATURES:
        return FEATURES[key].label
    if key in MIXER_CONTROLS:
        return MIXER_CONTROLS[key].label
    return key


def _on(flag: bool) -> str:
    return "on" if flag else "off"


class MainWindow(QMainWindow):
    # Class-level defaults: Qt calls changeEvent while the window is still being constructed.
    hide_on_close = False  # set by the tray: closing then only hides the window
    minimize_to_tray = False  # --minimize-to-tray (X11; Wayland may not report minimising)

    availability_changed = Signal(object)  # an Availability; the tray follows it

    def __init__(self, controller, open_autoeq=None, pick_save_path=None, pick_open_path=None,
                 rule_installed=None, install_rule=None, run=None):
        super().__init__()
        self._rule_installed = rule_installed or access.rule_installed
        self._install_rule = install_rule or access.install_rule
        self._run = run or run_in_background
        self.setWindowTitle("Linuxblaster Control")
        self._controller = controller
        self._open_autoeq = open_autoeq or self._open_autoeq_dialog
        self._pick_save_path = pick_save_path or self._ask_save_path
        self._pick_open_path = pick_open_path or self._ask_open_path
        self._mixer_values: dict = {}
        self._autoeq_database = None
        self._autoeq_cache = None
        self.sbx_pane = SbxPane(controller)
        self.playback_pane = PlaybackPane(controller)
        self.recording_pane = RecordingPane(controller)
        self.mixer_pane = MixerPane(controller)
        self.panes = [self.sbx_pane, self.playback_pane, self.recording_pane, self.mixer_pane]
        self.sbx_pane.eq_panel.autoeq_requested.connect(self._autoeq_requested)

        self.nav = QListWidget()
        self.nav.addItems(NAVIGATION)
        self.nav.setObjectName("nav")
        self.stack = QStackedWidget()
        for pane in self.panes:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            # Cards shrink to the window width; only vertical scrolling.
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setWidget(pane)
            self.stack.addWidget(scroll)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)

        self.title = QLabel("Linuxblaster")
        self.title.setProperty("role", "title")
        self.status_text = QLabel()
        self.status_text.setTextFormat(Qt.TextFormat.PlainText)
        self.status_text.setProperty("role", "muted")
        self.status_text.setWordWrap(True)
        self.sidebar = QWidget()
        self.sidebar.setFixedWidth(190)
        side = QVBoxLayout(self.sidebar)
        side.setContentsMargins(12, 16, 8, 16)
        side.addWidget(self.title)
        side.addSpacing(12)
        side.addWidget(self.nav, 1)
        self.save_profile_button = QPushButton("Save profile…")
        self.load_profile_button = QPushButton("Load profile…")
        self.save_profile_button.clicked.connect(self._save_profile)
        self.load_profile_button.clicked.connect(self._load_profile)
        side.addWidget(self.save_profile_button)
        side.addWidget(self.load_profile_button)
        self.autostart_box = AutostartBox(self.show_message)
        side.addWidget(self.autostart_box)
        side.addWidget(self.status_text)
        self.status_text.setParent(self.sidebar)

        main = QWidget()
        layout = QHBoxLayout(main)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.sidebar)
        layout.addWidget(self.stack, 1)

        self.connection_page = QLabel()
        self.connection_page.setTextFormat(Qt.TextFormat.PlainText)
        self.connection_page.setWordWrap(True)
        self.connection_page.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pages = QStackedWidget()
        self.allow_access_button = QPushButton("Allow access")
        self.allow_access_button.hide()
        self.allow_access_button.clicked.connect(self._allow_access)
        connection_widget = QWidget()
        connection_layout = QVBoxLayout(connection_widget)
        connection_layout.addStretch(1)
        connection_layout.addWidget(self.connection_page)
        connection_layout.addWidget(self.allow_access_button, 0, Qt.AlignmentFlag.AlignHCenter)
        connection_layout.addStretch(1)
        self.pages.addWidget(connection_widget)
        self.pages.addWidget(main)
        self.setCentralWidget(self.pages)

        self._state = None
        self._availability = effect_availability(None, False)
        self._connected = False
        self._direct_mode = False
        self.resize(1100, 760)
        self.connection_page.setText(STARTING_TEXT)
        self.status_text.setText("G6: looking")

    @property
    def controller(self):
        return self._controller

    def closeEvent(self, event) -> None:
        # At log-out Qt closes all windows; refusing would cancel the log-out.
        # isSavingSession() is only true with X11 session management. On Plasma
        # Wayland, log-out ends the app with SIGTERM, so it isn't blocked either.
        if self.hide_on_close and not QApplication.instance().isSavingSession():
            event.ignore()
            self.hide()
        else:
            event.accept()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if self.minimize_to_tray and event.type() == QEvent.Type.WindowStateChange and self.isMinimized():
            QTimer.singleShot(0, self.hide)  # hide after Qt has finished minimising

    def _autoeq_requested(self) -> None:
        if not self._availability.effects:
            self.show_message(EFFECTS_UNAVAILABLE)
            return
        output = self._state.output if self._state is not None else None
        self._open_autoeq(output == OUTPUT_SPEAKERS)

    def _open_autoeq_dialog(self, output_is_speakers: bool) -> None:
        # The database is loaded on first use, so starting the app stays quick.
        if self._autoeq_database is None:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                self._autoeq_cache = Cache(default_cache_dir())
                self._autoeq_database = load_bundled()
                load_cached_index(self._autoeq_database, self._autoeq_cache)
            finally:
                QApplication.restoreOverrideCursor()
        dialog = AutoEqDialog(
            self._controller,
            self._autoeq_database,
            self._autoeq_cache,
            output_is_speakers,
            can_apply=lambda: self._availability.effects,
            parent=self,
        )
        dialog.exec()
        dialog.deleteLater()

    def _save_profile(self) -> None:
        if self._state is None:
            self.show_message("The G6's settings haven't been read yet.")
            return
        path = self._pick_save_path()
        if path is not None:
            self.show_messages(save_profile(self._state, self._mixer_values, path))

    def _load_profile(self) -> None:
        if self._state is None or self._state.connection is not Connection.CONNECTED:
            self.show_message("The G6's settings haven't been read yet.")
            return
        path = self._pick_open_path()
        if path is not None:
            scout = self._state.status is not None and self._state.status.scout
            self.show_messages(load_profile(path, self._controller, scout))

    def _ask_save_path(self):
        profiles_dir().mkdir(parents=True, exist_ok=True)
        name, _ = QFileDialog.getSaveFileName(self, "Save profile", str(profiles_dir()), "Profiles (*.json)")
        if not name:
            return None
        return Path(name) if name.lower().endswith(".json") else Path(name + ".json")

    def _ask_open_path(self):
        name, _ = QFileDialog.getOpenFileName(self, "Load profile", str(profiles_dir()), "Profiles (*.json)")
        return Path(name) if name else None

    # --- slots for the bridges ---------------------------------------------------

    def show_connection(self, connection: Connection) -> None:
        self._connected = connection is Connection.CONNECTED
        self._update_availability()
        if connection is Connection.CONNECTED:
            self.pages.setCurrentIndex(1)
        else:
            self.connection_page.setText(CONNECTION_TEXT[connection])
            needs_rule = connection is Connection.NO_PERMISSION and not self._rule_installed()
            if connection is Connection.NO_PERMISSION and not needs_rule:
                self.connection_page.setText(RULE_PRESENT_TEXT)
            self.allow_access_button.setVisible(needs_rule)
            self.pages.setCurrentIndex(0)
        self.status_text.setText(f"G6: {connection.value}")

    def _allow_access(self) -> None:
        self.allow_access_button.setEnabled(False)
        self.connection_page.setText("Waiting for the password dialog…")
        self._run(self._install_rule, self._access_result, lambda error: self._access_result(InstallResult(False, str(error))))

    def _access_result(self, result) -> None:
        self.allow_access_button.setEnabled(True)
        self.connection_page.setText(result.message)
        if result.ok:
            self.allow_access_button.hide()

    def show_device_state(self, keys, state) -> None:
        self._state = state
        for pane in self.panes:
            pane.show_device(keys, state)
        if "status" in keys and state.status is not None:
            self.sbx_pane.show_status(state.status)
        self._update_availability()
        self._update_status_text()

    def show_mixer_values(self, keys, values) -> None:
        self._mixer_values.update(values)
        for pane in self.panes:
            pane.show_mixer(keys, values)
        if "clock_source" in keys:
            self._direct_mode = values.get("clock_source") == DIRECT_MODE_ON
            self._update_availability()
            self._update_status_text()

    def show_mixer_available(self, available: bool) -> None:
        for pane in self.panes:
            for control in pane.mixer_controls.values():
                control.set_available(available)
        self.playback_pane.set_mixer_available(available)
        for pane in (self.recording_pane, self.mixer_pane):
            pane.set_note("" if available else MIXER_MISSING_NOTE)
        if not available:
            self._direct_mode = False  # unknown now: don't keep the effects locked
            self._update_availability()
            self._update_status_text()

    def show_write_failed(self, key: str, message: str) -> None:
        self.show_message(f"Could not change {_label(key)}: {message}")

    def show_message(self, text: str) -> None:
        self.statusBar().showMessage(text, MESSAGE_MS)

    def show_messages(self, texts: list[str]) -> None:
        """Several messages as one, so the first isn't replaced at once by the next."""
        self.show_message(" ".join(texts))

    # --- helpers ---------------------------------------------------------------------

    def _update_availability(self) -> None:
        # Without a connection the last state is stale: treat the status as unknown.
        status = self._state.status if self._state is not None and self._connected else None
        self._availability = effect_availability(status, self._direct_mode)
        self.sbx_pane.show_availability(self._availability)
        self.availability_changed.emit(self._availability)

    def _update_status_text(self) -> None:
        state = self._state
        if state is None or state.status is None:
            return
        parts = [
            "G6: connected",
            OUTPUT.options.get(state.output, "unknown output"),
            f"SBX {_on(state.status.sbx)}",
            f"Scout {_on(state.status.scout)}",
        ]
        if self._direct_mode:
            parts.append("Direct Mode")
        self.status_text.setText("\n".join(parts))
