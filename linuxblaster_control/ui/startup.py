"""Apply a profile given on the command line, once, writing only what differs.

The device part waits until the G6 is connected and its state is known; the
mixer part waits for the first mixer values. Each part runs once.
"""

from collections.abc import Callable
from pathlib import Path

from linuxblaster_control.device.state import Connection
from linuxblaster_control.profiles.profile import ProfileFileError, load
from linuxblaster_control.profiles.sync import device_changes, mixer_changes, scout_note
from linuxblaster_control.ui.profile_actions import VOLUME_RANGES


class StartupProfile:
    def __init__(self, path: Path, controller, show_messages: Callable[[list[str]], None]):
        self._name = Path(path).name
        self._controller = controller
        self._show_messages = show_messages
        self._device_done = self._mixer_done = False
        try:
            self._profile = load(path, VOLUME_RANGES)
        except ProfileFileError as error:
            self._profile = None
            show_messages([f"Start-up profile: {error}"])

    def on_device_state(self, keys, state) -> None:
        if self._profile is None or self._device_done:
            return
        if state.connection is not Connection.CONNECTED or state.status is None:
            return
        self._device_done = True
        changes = device_changes(self._profile, state)
        messages = [self._summary(changes)]
        note = scout_note(self._profile, state, changes)
        if note:
            messages.append(note)
        if changes:
            self._controller.apply_changes(changes)
        self._show_messages(messages)

    def on_mixer_values(self, keys, values) -> None:
        if self._profile is None or self._mixer_done:
            return
        self._mixer_done = True
        changes = mixer_changes(self._profile, values)
        if changes:
            self._controller.apply_changes(changes)

    def _summary(self, changes: dict) -> str:
        if not changes:
            return f"The G6 already matches the start-up profile {self._name}."
        return f"Start-up profile {self._name}: {len(changes)} settings applied."
